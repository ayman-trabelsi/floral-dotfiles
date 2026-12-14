#!/usr/bin/env python3
"""Floral desktop widgets: a clock, the weather, the song playing, system rings and a
quote or note, drawn on the wallpaper under your windows.

    desktop_widgets.py            run the widgets (floral-widgets.service does this)
    desktop_widgets.py --edit     drag widgets to move them; Esc or Done saves
    desktop_widgets.py --reload   read hypr/custom/widgets.json again
    desktop_widgets.py --quit

Right-click on the empty desktop opens a small menu: Edit widgets, Change wallpaper,
Change theme and Desktop widgets settings (turn it off in Settings › Desktop widgets).

Everything waits for events: the clock wakes once a minute, the weather every half hour
(fetched off the main thread), the quote at midnight, the music card follows
playerctl, the rings read /proc every few seconds, and the sound bars run cava only
while music plays. In gaming mode and battery saver the timers and cava pause.
"""
import locale
import math
import os
from pathlib import Path
import shutil
import signal
import sys
import threading
import time

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
gi.require_version('GdkPixbuf', '2.0')
gi.require_version('Pango', '1.0')
gi.require_version('PangoCairo', '1.0')
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, Pango, PangoCairo  # noqa: E402
try:
    gi.require_version('GtkLayerShell', '0.1')
    from gi.repository import GtkLayerShell
except (ValueError, ImportError):  # plain windows, e.g. a headless preview
    GtkLayerShell = None

HERE = Path(__file__).resolve().parent
CONFIG = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(CONFIG / 'desktop'))
import widget_state as state  # noqa: E402
import icons  # noqa: E402

CSS = Path.home() / '.config/design/widgets.css'
APP_ID = 'org.floral.Widgets'
SYSTEM_EVERY = 3  # seconds between ring readings
QUIET_EVERY = 10  # seconds between gaming mode / battery saver checks
RING_FRAMES = 18  # a ring eases to its new value over this many frames
COVER = 72


def motion_ms(role='emphasized', fallback=320):
    """A motion duration from design.json, so the widgets move like the rest of Floral."""
    try:
        import json
        import motion
        tokens = json.loads((CONFIG / 'design/design.json').read_text())
        return motion.roles(tokens)[role][0]
    except Exception:
        return fallback


def label(text='', *classes, xalign=0):
    widget = Gtk.Label(label=text, xalign=xalign)
    for name in classes:
        widget.get_style_context().add_class(name)
    return widget


class Clock(Gtk.Box):
    """Hours and minutes over the date. A new minute rolls up into place."""
    interactive = False

    def __init__(self, conf):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self.greeting = label('', 'widget-greeting')
        self.pack_start(self.greeting, False, False, 0)
        self.digits = Gtk.Stack()
        self.digits.set_transition_type(Gtk.StackTransitionType.SLIDE_UP)
        self.digits.set_transition_duration(motion_ms())
        self.faces = [label('', 'widget-time'), label('', 'widget-time')]
        for index, face in enumerate(self.faces):
            self.digits.add_named(face, str(index))
        self.date = label('', 'widget-date')
        self.pack_start(self.digits, False, False, 0)
        self.pack_start(self.date, False, False, 0)
        self.shown = None
        self.tick()
        self.faces[1].set_text(self.shown)  # both faces start on the time, whichever shows first

    def text(self):
        try:
            import region
            twelve = region.clock(CONFIG) == '12'
        except Exception:
            twelve = False
        now = time.localtime()
        clock = time.strftime('%I:%M', now).lstrip('0') if twelve else time.strftime('%H:%M', now)
        return clock, time.strftime('%A %-d %B', now)

    def tick(self):
        clock, date = self.text()
        if clock != self.shown:
            hidden = self.faces[1] if self.digits.get_visible_child() is self.faces[0] else self.faces[0]
            hidden.set_text(clock)
            self.digits.set_visible_child(hidden)
            self.shown = clock
        self.date.set_text(date)
        self.greeting.set_text(state.greeting(time.localtime().tm_hour))
        # Wake again just after the next minute starts.
        GLib.timeout_add((61 - time.localtime().tm_sec) * 1000, self.tick)
        return False


class Rings(Gtk.DrawingArea):
    """Processor, memory and battery as three rings with their share in the middle."""
    interactive = False
    SIZE = 64
    GAP = 22

    def __init__(self, conf):
        super().__init__()
        self.names = ['CPU', 'Memory']
        self.values = [0.0, 0.0]
        self.targets = [0.0, 0.0]
        self.charging = False
        if state.battery() is not None:
            self.names.append('Battery')
            self.values.append(0.0)
            self.targets.append(0.0)
        self.set_size_request(len(self.names) * (self.SIZE + self.GAP) - self.GAP, self.SIZE + 26)
        self.connect('draw', self.draw)
        self.before = state.cpu_times()
        self.frames = 0
        self.read()
        GLib.timeout_add_seconds(SYSTEM_EVERY, self.read)

    def read(self):
        if not getattr(self.get_toplevel(), 'paused', False):
            after = state.cpu_times()
            self.targets[0] = state.cpu_share(self.before, after)
            self.before = after
            self.targets[1] = state.memory_share()
            if len(self.targets) > 2:
                found = state.battery()
                if found:
                    self.targets[2], self.charging = found
            self.frames = RING_FRAMES
            GLib.timeout_add(16, self.ease)
        return True

    def ease(self):
        self.frames -= 1
        for index, target in enumerate(self.targets):
            self.values[index] += (target - self.values[index]) * 0.25
        self.queue_draw()
        if self.frames <= 0:
            self.values = list(self.targets)
            return False
        return True

    def draw(self, area, cr):
        context = self.get_style_context()
        fg = context.get_color(Gtk.StateFlags.NORMAL)
        accent = context.lookup_color('accent')[1] if context.lookup_color('accent')[0] else fg
        track = context.lookup_color('track')[1] if context.lookup_color('track')[0] else fg
        layout_font = self.get_pango_context().get_font_description()
        for index, (name, value) in enumerate(zip(self.names, self.values)):
            x = index * (self.SIZE + self.GAP) + self.SIZE / 2
            y = self.SIZE / 2
            radius = self.SIZE / 2 - 5
            cr.set_line_width(6)
            cr.set_source_rgba(track.red, track.green, track.blue, track.alpha)
            cr.new_sub_path()
            cr.arc(x, y, radius, 0, 2 * math.pi)
            cr.stroke()
            cr.set_source_rgba(accent.red, accent.green, accent.blue, 1)
            cr.set_line_cap(1)  # round
            start = -math.pi / 2
            if value > 0.005:
                cr.new_sub_path()
                cr.arc(x, y, radius, start, start + 2 * math.pi * value)
                cr.stroke()
            share = f'{round(value * 100)}%'
            self.text(cr, share, x, y, fg, layout_font, 1.15, bold=True)
            caption = name + (' ⚡' if name == 'Battery' and self.charging else '')
            self.text(cr, caption, x, self.SIZE + 14, fg, layout_font, 0.85, alpha=0.7)

    def text(self, cr, text, x, y, color, font, scale, bold=False, alpha=1.0):
        layout = self.create_pango_layout(text)
        description = font.copy()
        description.set_size(int(font.get_size() * scale))
        if bold:
            description.set_weight(Pango.Weight.BOLD)
        layout.set_font_description(description)
        width, height = layout.get_pixel_size()
        cr.set_source_rgba(color.red, color.green, color.blue, alpha)
        cr.move_to(x - width / 2, y - height / 2)
        PangoCairo.show_layout(cr, layout)


class Music(Gtk.Box):
    """The song playing: cover, title, artist, controls and sound bars. The card rises in
    when a player starts and goes away when the last one stops."""
    interactive = True

    def __init__(self, conf):
        super().__init__()
        self.playing = False
        card = Gtk.Box(spacing=14)
        card.get_style_context().add_class('music-card')
        self.cover = Gtk.Stack()
        self.cover.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.cover.set_transition_duration(motion_ms())
        self.cover.set_size_request(COVER, COVER)
        self.covers = [Gtk.Image(), Gtk.Image()]
        for index, image in enumerate(self.covers):
            image.get_style_context().add_class('widget-cover')
            self.cover.add_named(image, str(index))
        self.art = None
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self.title = label('', 'widget-song')
        self.title.set_max_width_chars(26)
        self.title.set_width_chars(22)
        self.title.set_ellipsize(3)
        self.artist = label('', 'widget-artist')
        self.artist.set_max_width_chars(28)
        self.artist.set_ellipsize(3)
        self.bars = Gtk.DrawingArea()
        self.bars.set_size_request(state.BARS * 6, 18)
        self.bars.connect('draw', self.draw_bars)
        self.heights = []
        controls = Gtk.Box(spacing=4)
        self.play = None
        for glyph, action in (('\U000f04ae', 'previous'), ('\U000f040a', 'play-pause'), ('\U000f04ad', 'next')):
            button = Gtk.Button(label=glyph)
            button.get_style_context().add_class('widget-control')
            button.set_relief(Gtk.ReliefStyle.NONE)
            button.connect('clicked', lambda _b, a=action: self.run('playerctl', a))
            controls.pack_start(button, False, False, 0)
            if action == 'play-pause':
                self.play = button
        for child in (self.title, self.artist, self.bars, controls):
            text.pack_start(child, False, False, 0)
        card.pack_start(self.cover, False, False, 0)
        card.pack_start(text, True, True, 0)
        self.pack_start(card, True, True, 0)
        self.cava = None
        self.cava_file = Path(os.environ.get('XDG_RUNTIME_DIR') or '/tmp') / 'floral-widgets-cava.conf'
        self.follow()

    @staticmethod
    def run(*args):
        try:
            Gio.Subprocess.new(list(args), Gio.SubprocessFlags.STDOUT_SILENCE | Gio.SubprocessFlags.STDERR_SILENCE)
        except GLib.Error:
            pass

    def follow(self):
        if not shutil.which('playerctl'):
            return
        process = Gio.Subprocess.new(['playerctl', '--follow', 'metadata', '--format', state.PLAYER_FORMAT],
                                     Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE)
        stream = Gio.DataInputStream.new(process.get_stdout_pipe())
        stream.read_line_async(GLib.PRIORITY_DEFAULT, None, self.line, process)

    def line(self, stream, result, process):
        try:
            data, _ = stream.read_line_finish_utf8(result)
        except GLib.Error:
            data = None
        if data is None:  # playerctl ended (no session bus yet?): try again shortly
            GLib.timeout_add_seconds(5, lambda: self.follow() and False)
            return
        self.show(state.player_line(data))
        stream.read_line_async(GLib.PRIORITY_DEFAULT, None, self.line, process)

    def show(self, song):
        window = self.get_toplevel()
        if song is None:
            self.stop_bars()
            if isinstance(window, Gtk.Window):
                window.hide()
            self.playing = False
            return
        self.title.set_text(song['title'])
        self.artist.set_text(song['artist'] or song['player'].capitalize())
        self.play.set_label('\U000f03e4' if song['playing'] else '\U000f040a')
        if song['art'] != self.art:
            self.art = song['art']
            hidden = self.covers[1] if self.cover.get_visible_child() is self.covers[0] else self.covers[0]
            try:
                pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(song['art'], COVER, COVER, True)
                hidden.set_from_pixbuf(pixbuf)
            except (GLib.Error, TypeError):
                hidden.set_from_icon_name('audio-x-generic-symbolic', Gtk.IconSize.DIALOG)
            self.cover.set_visible_child(hidden)
        if not self.playing and isinstance(window, Gtk.Window):
            self.playing = True
            window.show()
            window.rise()
        if song['playing'] and not getattr(self.get_toplevel(), 'paused', False):
            self.start_bars()
        else:
            self.stop_bars()

    def start_bars(self):
        if self.cava or not shutil.which('cava'):
            return
        state.cava_config(self.cava_file)
        try:
            self.cava = Gio.Subprocess.new(['cava', '-p', str(self.cava_file)],
                                           Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE)
        except GLib.Error:
            self.cava = None
            return
        stream = Gio.DataInputStream.new(self.cava.get_stdout_pipe())
        stream.read_line_async(GLib.PRIORITY_LOW, None, self.frame, self.cava)

    def frame(self, stream, result, process):
        try:
            data, _ = stream.read_line_finish_utf8(result)
        except GLib.Error:
            data = None
        if data is None or process is not self.cava:
            return
        self.heights = state.cava_frame(data)
        self.bars.queue_draw()
        stream.read_line_async(GLib.PRIORITY_LOW, None, self.frame, process)

    def stop_bars(self):
        if self.cava:
            self.cava.force_exit()
            self.cava = None
        self.heights = []
        self.bars.queue_draw()

    def draw_bars(self, area, cr):
        context = self.get_style_context()
        found, accent = context.lookup_color('accent')
        if not found:
            accent = context.get_color(Gtk.StateFlags.NORMAL)
        height = area.get_allocated_height()
        heights = self.heights or [0.08] * state.BARS
        cr.set_source_rgba(accent.red, accent.green, accent.blue, 0.85)
        for index, value in enumerate(heights):
            bar = max(2, value * height)
            cr.rectangle(index * 6, height - bar, 4, bar)
        cr.fill()


class Note(Gtk.Box):
    """Your own line of text, or a quote that changes at midnight (it fades to the new one)."""
    interactive = False

    def __init__(self, conf):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.conf = conf
        self.fade = Gtk.Revealer()
        self.fade.set_transition_type(Gtk.RevealerTransitionType.CROSSFADE)
        self.fade.set_transition_duration(motion_ms())
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        if conf.get('mode') == 'quote':
            box.pack_start(label('\U000f0757', 'note-mark'), False, False, 0)
        self.text = label('', 'note-text')
        self.text.set_max_width_chars(32)
        self.text.set_line_wrap(True)
        self.author = label('', 'note-author')
        box.pack_start(self.text, False, False, 0)
        box.pack_start(self.author, False, False, 0)
        self.fade.add(box)
        self.pack_start(self.fade, False, False, 0)
        self.fill()
        self.fade.set_reveal_child(True)
        if conf.get('mode') == 'quote':
            self.at_midnight()

    def fill(self):
        words, author = state.note_text(self.conf)
        self.text.set_text(words)
        self.text.set_width_chars(min(32, len(words)))
        self.author.set_text(f'— {author}' if author else '')
        self.author.set_visible(bool(author))
        self.author.set_no_show_all(not author)

    def at_midnight(self):
        now = time.localtime()
        seconds = (24 - now.tm_hour) * 3600 - now.tm_min * 60 - now.tm_sec + 2
        GLib.timeout_add_seconds(max(60, seconds), self.next_day)

    def next_day(self):
        self.fade.set_reveal_child(False)

        def swap():
            self.fill()
            self.fade.set_reveal_child(True)
            return False
        GLib.timeout_add(motion_ms(), swap)
        self.at_midnight()
        return False


class Weather(Gtk.Box):
    """The weather now (icon, temperature, words) and today's high and low. Hidden until
    there is a forecast; the numbers fade in when a new one comes."""
    interactive = False

    def __init__(self, conf):
        super().__init__(spacing=14)
        self.conf = conf
        self.icon = label('', 'weather-icon')
        self.icon.set_valign(Gtk.Align.CENTER)
        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        top = Gtk.Box(spacing=10)
        self.temperature = label('', 'weather-temp')
        self.words = label('', 'weather-words')
        self.words.set_valign(Gtk.Align.CENTER)
        top.pack_start(self.temperature, False, False, 0)
        top.pack_start(self.words, False, False, 0)
        self.detail = label('', 'weather-detail')
        right.pack_start(top, False, False, 0)
        right.pack_start(self.detail, False, False, 0)
        self.fade = Gtk.Revealer()
        self.fade.set_transition_type(Gtk.RevealerTransitionType.CROSSFADE)
        self.fade.set_transition_duration(motion_ms())
        inner = Gtk.Box(spacing=14)
        inner.pack_start(self.icon, False, False, 0)
        inner.pack_start(right, False, False, 0)
        self.fade.add(inner)
        self.pack_start(self.fade, False, False, 0)
        self.found = None
        self.busy = False
        self.refresh()
        GLib.timeout_add_seconds(state.WEATHER_EVERY, self.refresh)

    def refresh(self):
        if self.busy or getattr(self.get_toplevel(), 'paused', False):
            return True
        self.busy = True
        conf = dict(self.conf)

        def work():
            try:
                found = state.weather(conf)
            except Exception:
                found = None
            GLib.idle_add(self.show, found)
        threading.Thread(target=work, daemon=True).start()
        return True

    def show(self, found):
        self.busy = False
        window = self.get_toplevel()
        if not found:
            if self.found is None and isinstance(window, Gtk.Window):
                window.hide()
            return False
        degree = '°F' if found['unit'] == 'fahrenheit' else '°C'
        self.icon.set_text(icons.weather(found['kind'], found['day']))
        self.temperature.set_text(f"{found['temperature']}°")
        self.words.set_text(found['words'])
        self.detail.set_text(f"{found['city']} · {found['high']}° / {found['low']}{degree} · "
                             f"feels {found['feels']}°")
        first = self.found is None
        self.found = found
        if isinstance(window, Gtk.Window) and not window.get_visible():
            window.show_all()
            window.rise()
        if first:
            self.fade.set_reveal_child(True)
        return False


KINDS = {'clock': Clock, 'weather': Weather, 'music': Music, 'system': Rings, 'note': Note}


class Widget(Gtk.Window):
    """One widget on the bottom layer, held at a distance from a screen corner."""

    def __init__(self, app, name, conf, index):
        super().__init__()
        self.app, self.name, self.conf = app, name, dict(conf)
        self.paused = False
        self.set_title(f'Floral widget: {name}')
        self.set_decorated(False)
        self.set_app_paintable(True)
        visual = self.get_screen().get_rgba_visual()
        if visual:
            self.set_visual(visual)
        app.add_window(self)
        self.events = Gtk.EventBox()
        self.events.set_visible_window(False)
        self.frame = Gtk.Box()  # carries the style: an EventBox without a window draws none
        style = self.frame.get_style_context()
        style.add_class('widget')
        style.add_class(f'widget-{name}')
        style.add_class(f'rise-{index}')
        self.body = KINDS[name](conf)
        self.frame.pack_start(self.body, True, True, 0)
        self.events.add(self.frame)
        self.add(self.events)
        self.drag = None
        self.events.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK
                               | Gdk.EventMask.POINTER_MOTION_MASK)
        self.events.connect('button-press-event', self.press)
        self.events.connect('motion-notify-event', self.move)
        self.events.connect('button-release-event', self.release)
        self.connect('key-press-event', self.key)
        if GtkLayerShell:
            GtkLayerShell.init_for_window(self)
            GtkLayerShell.set_layer(self, GtkLayerShell.Layer.BOTTOM)
            GtkLayerShell.set_namespace(self, f'floral-widget-{name}')
            GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.NONE)
        self.place()
        self.connect('realize', lambda *_: self.set_editing(False))
        self.show_all()
        if isinstance(self.body, Music) and not self.body.playing:
            self.hide()  # until a player starts
        if isinstance(self.body, Weather) and self.body.found is None:
            self.hide()  # until the first forecast

    def rise(self):
        """Play the rise-in again (GTK restarts an animation when its class comes back)."""
        style = self.frame.get_style_context()
        for name in [c for c in style.list_classes() if c.startswith('rise-')]:
            style.remove_class(name)
        GLib.idle_add(style.add_class, 'rise-0')

    def place(self):
        if not GtkLayerShell:
            return
        vertical, horizontal = self.conf['corner'].split('-')
        for edge in ('TOP', 'BOTTOM', 'LEFT', 'RIGHT'):
            GtkLayerShell.set_anchor(self, getattr(GtkLayerShell.Edge, edge), edge.lower() in (vertical, horizontal))
        GtkLayerShell.set_margin(self, getattr(GtkLayerShell.Edge, horizontal.upper()), self.conf['x'])
        GtkLayerShell.set_margin(self, getattr(GtkLayerShell.Edge, vertical.upper()), self.conf['y'])

    def set_editing(self, editing):
        """Edit mode takes clicks and keys; otherwise only the music card's buttons do."""
        style = self.frame.get_style_context()
        (style.add_class if editing else style.remove_class)('editing')
        if GtkLayerShell:
            GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.ON_DEMAND if editing
                                            else GtkLayerShell.KeyboardMode.NONE)
        if self.get_window():
            if editing or self.body.interactive:
                self.input_shape_combine_region(None)
            else:
                import cairo
                self.input_shape_combine_region(cairo.Region())  # clicks fall through

    def press(self, _widget, event):
        if not self.app.editing or event.button != 1:
            return False
        self.drag = (event.x, event.y)
        return True

    def move(self, _widget, event):
        if not self.drag:
            return False
        vertical, horizontal = self.conf['corner'].split('-')
        dx, dy = event.x - self.drag[0], event.y - self.drag[1]
        self.conf['x'] = max(0, round(self.conf['x'] + (dx if horizontal == 'left' else -dx)))
        self.conf['y'] = max(0, round(self.conf['y'] + (dy if vertical == 'top' else -dy)))
        self.place()
        return True

    def release(self, _widget, _event):
        if not self.drag:
            return False
        self.drag = None
        self.settle()
        return True

    def settle(self):
        """Hold the widget from the corner it ended up nearest to, then save."""
        display = Gdk.Display.get_default()
        monitor = display.get_monitor_at_window(self.get_window()) if self.get_window() else None
        if monitor:
            area = monitor.get_geometry()
            width, height = self.get_allocated_width(), self.get_allocated_height()
            vertical, horizontal = self.conf['corner'].split('-')
            x = self.conf['x'] if horizontal == 'left' else area.width - self.conf['x'] - width
            y = self.conf['y'] if vertical == 'top' else area.height - self.conf['y'] - height
            corner, mx, my = state.nearest_corner(x, y, width, height, area.width, area.height)
            self.conf.update(corner=corner, x=mx, y=my)
            self.place()
        state.change(CONFIG, self.name, corner=self.conf['corner'], x=self.conf['x'], y=self.conf['y'])

    def key(self, _widget, event):
        if self.app.editing and event.keyval in (Gdk.KEY_Escape, Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            self.app.edit(False)
            return True
        return False

    def pause(self, paused):
        self.paused = paused
        if isinstance(self.body, Music) and paused:
            self.body.stop_bars()


class Backdrop(Gtk.Window):
    """A clear surface over the wallpaper, under the widgets, that answers a right-click
    on the empty desktop with a small menu. Other clicks do nothing, as before."""

    def __init__(self, app):
        super().__init__()
        self.app = app
        app.add_window(self)
        self.set_decorated(False)
        self.set_app_paintable(True)
        visual = self.get_screen().get_rgba_visual()
        if visual:
            self.set_visual(visual)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.connect('button-press-event', self.press)
        self.connect('draw', lambda _w, cr: (cr.set_source_rgba(0, 0, 0, 0), cr.set_operator(1), cr.paint()) and False)
        if GtkLayerShell:
            GtkLayerShell.init_for_window(self)
            GtkLayerShell.set_layer(self, GtkLayerShell.Layer.BOTTOM)
            GtkLayerShell.set_namespace(self, 'floral-desktop')
            for edge in ('TOP', 'BOTTOM', 'LEFT', 'RIGHT'):
                GtkLayerShell.set_anchor(self, getattr(GtkLayerShell.Edge, edge), True)
            GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.NONE)
        self.menu = Gtk.Menu()
        self.menu.get_style_context().add_class('widget-menu')
        gallery = str(CONFIG / 'hypr/gallery/gallery.py')
        for label, action in (('Edit widgets', lambda: app.edit(True)),
                              ('Change wallpaper', lambda: Music.run(sys.executable, gallery, 'wallpapers')),
                              ('Change theme', lambda: Music.run(sys.executable, gallery, 'themes')),
                              ('Desktop widgets settings',
                               lambda: Music.run(str(CONFIG / 'desktop/floral'), 'settings', 'Desktop widgets'))):
            item = Gtk.MenuItem(label=label)
            item.connect('activate', lambda _i, a=action: a())
            self.menu.append(item)
        self.menu.show_all()
        self.show_all()

    def press(self, _widget, event):
        if event.button == 3:
            self.menu.popup_at_pointer(event)
            return True
        return False


class EditBar(Gtk.Window):
    """Shown in edit mode at the top of the screen: what to do, and Done."""

    def __init__(self, app):
        super().__init__()
        app.add_window(self)
        self.set_decorated(False)
        self.set_app_paintable(True)
        visual = self.get_screen().get_rgba_visual()
        if visual:
            self.set_visual(visual)
        box = Gtk.Box(spacing=10)
        box.get_style_context().add_class('widget-editbar')
        box.pack_start(label('\U000f01be', 'widget-edit-icon'), False, False, 0)
        box.pack_start(label('Drag widgets to move them', 'widget-edit-text'), False, False, 0)
        key = label('Esc', 'key-hint')
        box.pack_start(key, False, False, 0)
        done = Gtk.Button(label='Done')
        done.get_style_context().add_class('suggested-action')
        done.connect('clicked', lambda *_: app.edit(False))
        box.pack_start(done, False, False, 0)
        self.add(box)
        self.connect('key-press-event', self.key)
        self.app = app
        if GtkLayerShell:
            GtkLayerShell.init_for_window(self)
            GtkLayerShell.set_layer(self, GtkLayerShell.Layer.OVERLAY)
            GtkLayerShell.set_namespace(self, 'floral-widget-edit')
            GtkLayerShell.set_anchor(self, GtkLayerShell.Edge.TOP, True)
            GtkLayerShell.set_margin(self, GtkLayerShell.Edge.TOP, 72)
            GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.EXCLUSIVE)

    def key(self, _widget, event):
        if event.keyval in (Gdk.KEY_Escape, Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            self.app.edit(False)
            return True
        return False


class Widgets(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.windows = {}
        self.editing = False
        self.editbar = None
        self.backdrop = None
        self.quiet = False
        self.started = False

    def do_command_line(self, command_line):
        args = command_line.get_arguments()[1:]
        if not self.started:
            self.started = True
            self.hold()
            self.load_css()
            self.build()
            GLib.timeout_add_seconds(QUIET_EVERY, self.check_quiet)
            GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, self.load_css)  # new theme colors
        if '--quit' in args:
            self.release()
            self.quit()
        elif '--reload' in args:
            self.build()
        elif '--edit' in args:
            self.edit(not self.editing)
        return 0

    def load_css(self):
        provider = Gtk.CssProvider()
        try:
            provider.load_from_path(str(CSS))
        except GLib.Error as error:
            print('widgets: CSS not loaded:', error, file=sys.stderr)
            return True
        old = getattr(self, 'provider', None)
        screen = Gdk.Screen.get_default()
        if old:
            Gtk.StyleContext.remove_provider_for_screen(screen, old)
        Gtk.StyleContext.add_provider_for_screen(screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
        self.provider = provider
        return True

    def build(self):
        for window in self.windows.values():
            if isinstance(window.body, Music):
                window.body.stop_bars()
            window.destroy()
        self.windows = {}
        config = state.load(CONFIG)
        wants_menu = config['enabled'] and config['menu']
        if wants_menu and not self.backdrop:
            self.backdrop = Backdrop(self)  # first, so the widgets stack above it
        elif not wants_menu and self.backdrop:
            self.backdrop.destroy()
            self.backdrop = None
        if not config['enabled']:
            return
        index = 0
        for name in state.NAMES:
            if config[name]['on']:
                self.windows[name] = Widget(self, name, config[name], index)
                index += 1
        if self.editing:
            for window in self.windows.values():
                window.set_editing(True)

    def edit(self, editing):
        self.editing = editing
        for window in self.windows.values():
            window.set_editing(editing)
        if editing and not self.editbar:
            self.editbar = EditBar(self)
            self.editbar.show_all()
        elif not editing and self.editbar:
            self.editbar.destroy()
            self.editbar = None

    def check_quiet(self):
        quiet = state.quiet()
        if quiet != self.quiet:
            self.quiet = quiet
            for window in self.windows.values():
                window.pause(quiet)
        return True


def main():
    try:
        locale.setlocale(locale.LC_TIME, '')  # the date in your language
    except locale.Error:
        pass
    return Widgets().run(sys.argv)


if __name__ == '__main__':
    sys.exit(main())
