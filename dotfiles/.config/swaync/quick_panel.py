#!/usr/bin/env python3
"""Compact GNOME-inspired quick settings, separate from notification history."""
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import threading

# Forward CLI requests before importing GTK; the service owns the UI runtime.
if __name__ == '__main__':
    option = '--close-quick-settings' if '--close' in sys.argv[1:] else '--quick-settings'
    os.execv(sys.executable, [sys.executable,
                            str(Path(__file__).resolve().with_name('calendar_pane.py')), option])

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
gi.require_version('GtkLayerShell', '0.1')
from gi.repository import Gdk, Gio, GLib, Gtk, GtkLayerShell

from panel import quick_settings_toggles
from dropdown_layout import bar_anchor

ROOT = Path(__file__).resolve().parent
SHADOW_ROOM = 12  # matches .quick-settings margin in design/templates/quicksettings.css


def command(text, state=None):
    environment = os.environ.copy()
    if state is not None:
        environment['SWAYNC_TOGGLE_STATE'] = str(state).lower()
    return subprocess.check_output(shlex.split(text), env=environment,
                                   text=True, stderr=subprocess.PIPE, timeout=8).strip()


def split_label(label):
    """'<glyph>  Wi-Fi' from right.json -> ('<glyph>', 'Wi-Fi'); a plain label has no glyph."""
    head, gap, tail = label.strip().partition('  ')
    if gap and len(head) <= 2:
        return head, tail.strip()
    return '', label.strip()


class QuickSettings:
    """Windows owned by the calendar application, sharing its GTK runtime."""
    def __init__(self, application):
        self.application = application
        self.window = None
        self.backdrop = None
        self.refreshing = False
        self.pending = {}

    def close(self, *_):
        if self.window:
            self.window.hide()
            self.backdrop.hide()
            self.application.schedule_release()

    def layer_window(self, namespace, keyboard=False):
        window = Gtk.ApplicationWindow(application=self.application)
        window.set_decorated(False)
        window.set_app_paintable(True)
        visual = window.get_screen().get_rgba_visual()
        if visual:
            window.set_visual(visual)
        GtkLayerShell.init_for_window(window)
        GtkLayerShell.set_namespace(window, namespace)
        GtkLayerShell.set_layer(window, GtkLayerShell.Layer.TOP)
        GtkLayerShell.set_exclusive_zone(window, -1)
        GtkLayerShell.set_keyboard_mode(window, GtkLayerShell.KeyboardMode.EXCLUSIVE
                                       if keyboard else GtkLayerShell.KeyboardMode.NONE)
        # Follow the focused output, including desktops with multiple monitors.
        try:
            monitors = json.loads(command('hyprctl monitors -j'))
            focused = next(m for m in monitors if m['focused'])
            display = Gdk.Display.get_default()
            for index in range(display.get_n_monitors()):
                monitor = display.get_monitor(index)
                geometry = monitor.get_geometry()
                if (geometry.x, geometry.y) == (focused['x'], focused['y']):
                    GtkLayerShell.set_monitor(window, monitor)
                    break
        except (OSError, ValueError, StopIteration, subprocess.SubprocessError):
            pass
        return window

    def on_activate(self, *_):
        self.application.cancel_release()
        if self.window and self.window.get_visible():
            self.close()
            return
        if not self.window:
            self.build()
        self.css.load_from_path(str(ROOT.parent/'design/quicksettings.css'))
        self.backdrop.show_all()
        self.window.show_all()
        self.refresh()

    def build(self):
        provider = Gtk.CssProvider()
        self.css = provider
        provider.load_from_path(str(ROOT.parent/'design/quicksettings.css'))
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)
        self.backdrop = self.layer_window('dark-floral-quick-settings-backdrop')
        self.backdrop.set_name('floral-quick-backdrop')
        for edge in (GtkLayerShell.Edge.TOP, GtkLayerShell.Edge.BOTTOM,
                     GtkLayerShell.Edge.LEFT, GtkLayerShell.Edge.RIGHT):
            GtkLayerShell.set_anchor(self.backdrop, edge, True)
        event = Gtk.EventBox()
        event.set_visible_window(False)
        event.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        event.connect('button-press-event', lambda *_: self.close())
        self.backdrop.add(event)
        self.window = self.layer_window('dark-floral-quick-settings', keyboard=True)
        self.window.set_name('floral-quick-settings')
        # Opens from the bar: top right under a top bar, bottom right above a bottom bar,
        # beside a side bar.
        edge = bar_anchor()
        for name in (edge['vertical'], edge['horizontal']):
            side = getattr(GtkLayerShell.Edge, name.upper())
            GtkLayerShell.set_anchor(self.window, side, True)
            margin = edge['offset'] if name == edge['edge'] else 12
            GtkLayerShell.set_margin(self.window, side, max(0, margin - SHADOW_ROOM))
        self.window.connect('delete-event', lambda *_: (self.close(), True)[1])
        self.window.connect('key-press-event', self.on_key)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_size_request(332, -1)
        box.get_style_context().add_class('quick-settings')
        self.window.add(box)
        title = Gtk.Label(label='Quick settings', xalign=0)
        title.get_style_context().add_class('quick-title')
        box.pack_start(title, False, False, 2)
        config = json.loads((ROOT/'right.json').read_text())['widget-config']
        self.backlight_device = config['backlight'].get('device')
        grid = Gtk.Grid(column_spacing=8, row_spacing=8, column_homogeneous=True)
        self.toggles = []
        # Wi-Fi, Bluetooth, Night light, Stay awake and Silent live here, not above notifications.
        actions = quick_settings_toggles(json.loads((ROOT/'right.json').read_text()))
        for index, action in enumerate(actions):
            glyph, name = split_label(action['label'])
            button = Gtk.ToggleButton()
            button.get_style_context().add_class('quick-toggle')
            tile = Gtk.Box(spacing=10)
            icon = Gtk.Label(label=glyph)
            icon.get_style_context().add_class('quick-tile-icon')
            icon.set_no_show_all(not glyph)
            icon.set_size_request(32, 32)
            icon.set_valign(Gtk.Align.CENTER)
            tile.pack_start(icon, False, False, 0)
            words = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
            title_label = Gtk.Label(label=name, xalign=0)
            title_label.set_ellipsize(3)  # Pango.EllipsizeMode.END
            title_label.get_style_context().add_class('quick-tile-name')
            state = Gtk.Label(label='Off', xalign=0)
            state.get_style_context().add_class('quick-tile-state')
            words.pack_start(title_label, False, False, 0)
            words.pack_start(state, False, False, 0)
            tile.pack_start(words, True, True, 0)
            button.add(tile)
            button.state_label = state
            button.set_tooltip_text(name)
            button.get_accessible().set_name(name)
            button.connect('toggled', self.toggle, action)
            last_alone = index == len(actions) - 1 and index % 2 == 0
            grid.attach(button, index % 2, index // 2, 2 if last_alone else 1, 1)
            self.toggles.append((button, action))
        if actions:
            box.pack_start(grid, False, False, 0)
        self.volume = self.slider(box, 'audio-volume-high-symbolic', 'Volume', 'volume')
        self.brightness = self.slider(box, 'display-brightness-symbolic', 'Brightness', 'brightness')
        utilities = Gtk.Box(spacing=8, homogeneous=True)
        utilities.get_style_context().add_class('quick-utilities')
        titles = ['Screenshot', 'Settings', 'Lock', 'Power']
        for title, action in zip(titles, config['buttons-grid#shortcuts']['actions']):
            button = Gtk.Button()
            column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            glyph = Gtk.Label(label=action['label'].strip())
            glyph.get_style_context().add_class('quick-utility-icon')
            name = Gtk.Label(label=title)
            name.get_style_context().add_class('quick-utility-name')
            column.pack_start(glyph, False, False, 0)
            column.pack_start(name, False, False, 0)
            button.add(column)
            button.get_style_context().add_class('quick-utility')
            button.set_tooltip_text(title)
            button.get_accessible().set_name(title)
            button.connect('clicked', self.utility, action['command'])
            utilities.pack_start(button, True, True, 0)
        box.pack_start(utilities, False, False, 0)
        self.message = Gtk.Label(xalign=0)
        self.message.set_line_wrap(True)
        self.message.set_no_show_all(True)
        self.message.get_style_context().add_class('muted')
        box.pack_start(self.message, False, False, 0)

    def on_key(self, window, event):
        if event.keyval == Gdk.KEY_Escape:
            self.close()
            return True
        return False

    def slider(self, box, icon, title, key):
        row = Gtk.Box(spacing=10)
        row.get_style_context().add_class('quick-slider-row')
        row.set_no_show_all(True)  # shown once a reading arrives; a PC without a backlight hides brightness
        image = Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.MENU)
        # Same 32px column as the tile badges above, so the icons line up on one axis.
        image.set_size_request(32, 32)
        image.set_halign(Gtk.Align.CENTER)
        image.set_valign(Gtk.Align.CENTER)
        image.get_style_context().add_class('quick-slider-icon')
        row.pack_start(image, False, False, 0)
        slider = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0 if key == 'volume' else 5, 100, 1)
        slider.set_hexpand(True)
        slider.set_draw_value(False)
        slider.set_tooltip_text(title)
        slider.get_accessible().set_name(title)
        slider.connect('value-changed', self.slide, key)
        row.pack_start(slider, True, True, 0)
        value = Gtk.Label(xalign=1)
        value.set_width_chars(4)
        value.get_style_context().add_class('quick-value')
        row.pack_start(value, False, False, 0)
        for child in row.get_children():
            child.show()
        box.pack_start(row, False, False, 0)
        slider.row, slider.value_label = row, value
        return slider

    def work(self, task, done=None, on_error=None):
        def worker():
            try:
                result = task()
            except Exception as error:
                GLib.idle_add(self.error, str(error))
                if on_error:
                    GLib.idle_add(on_error)
            else:
                if done:
                    GLib.idle_add(done, result)
        threading.Thread(target=worker, daemon=True).start()

    def error(self, text):
        self.message.set_text(text[:180])
        self.message.show()
        for button, _ in self.toggles:
            button.set_sensitive(True)
        return False

    def refresh(self):
        def safe(read_value):
            try:
                return read_value()
            except (OSError, ValueError, TypeError, ZeroDivisionError, subprocess.SubprocessError):
                return None

        def read():
            states = [command(a['update-command']) == 'true' for _, a in self.toggles]
            volume = safe(lambda: float(re.search(r'Volume: ([\d.]+)',
                                                  command('wpctl get-volume @DEFAULT_AUDIO_SINK@'))[1]) * 100)
            device = (' -d ' + shlex.quote(self.backlight_device)) if self.backlight_device else ''
            brightness = safe(lambda: int(command('brightnessctl' + device + ' get'))
                              / int(command('brightnessctl' + device + ' max')) * 100)
            return states, volume, brightness
        def render(values):
            self.refreshing = True
            for (button, _), active in zip(self.toggles, values[0]):
                button.set_active(active)
                button.state_label.set_text('On' if active else 'Off')
                button.set_sensitive(True)
            for slider, value in ((self.volume, values[1]), (self.brightness, values[2])):
                if value is None:
                    slider.row.hide()
                    continue
                slider.set_value(min(value, 100))
                slider.value_label.set_text(f'{round(min(value, 100))}%')
                slider.row.show()
            self.refreshing = False
            return False
        self.work(read, render)

    def toggle(self, button, action):
        if self.refreshing:
            return
        state = button.get_active()
        button.state_label.set_text('On' if state else 'Off')
        button.set_sensitive(False)
        self.message.hide()
        self.work(lambda: command(action['command'], state), lambda _: self.refresh(), self.refresh)

    def slide(self, slider, key):
        if self.refreshing:
            return
        if key in self.pending:
            GLib.source_remove(self.pending.pop(key))
        value = round(slider.get_value())
        slider.value_label.set_text(f'{value}%')
        def commit():
            self.pending.pop(key, None)
            text = (f'wpctl set-volume -l 1 @DEFAULT_AUDIO_SINK@ {value}%'
                    if key == 'volume' else 'brightnessctl' + ((' -d ' + shlex.quote(self.backlight_device)) if self.backlight_device else '') + f' set {value}%')
            self.work(lambda: command(text))
            return False
        self.pending[key] = GLib.timeout_add(180, commit)

    def utility(self, button, text):
        self.close()
        subprocess.Popen(shlex.split(text), start_new_session=True)
