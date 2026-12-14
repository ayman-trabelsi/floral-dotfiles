#!/usr/bin/env python3
"""Floral power menu: a centred panel to lock, sleep, log out, restart or shut down.

Running it again while it is open closes it (Super+Esc toggles). Restart, Log out
and Shut down count down on their tile first: press it again to act now, Esc to cancel.
"""
from pathlib import Path
import sys

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gdk, Gio, GLib, Gtk
try:
    gi.require_version('GtkLayerShell', '0.1')
    from gi.repository import GtkLayerShell
except (ValueError, ImportError):  # plain window, e.g. a headless preview
    GtkLayerShell = None

sys.path.insert(0, str(Path(__file__).resolve().parent))
import session  # noqa: E402

CSS = Path.home() / '.config/design/powermenu.css'
TICK_MS = 50


class Tile(Gtk.Button):
    def __init__(self, menu, spec, index):
        super().__init__()
        self.action, self.label, self.key, icon, self.asks, self.verb = spec
        self.menu = menu
        self.get_style_context().add_class('power-tile')
        self.get_style_context().add_class(f'rise-{index}')
        self.set_can_focus(True)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.ring = Gtk.DrawingArea()
        self.ring.set_size_request(88, 88)
        self.ring.connect('draw', self.draw_ring)
        overlay = Gtk.Overlay()
        disc = Gtk.Label(label=icon)
        disc.get_style_context().add_class('power-icon')
        overlay.add(disc)
        overlay.add_overlay(self.ring)
        overlay.set_halign(Gtk.Align.CENTER)
        name = Gtk.Label(label=self.label)
        name.get_style_context().add_class('power-label')
        key = Gtk.Label(label=self.key.upper())
        key.get_style_context().add_class('power-key')
        key.set_halign(Gtk.Align.CENTER)
        for child in (overlay, name, key):
            box.pack_start(child, False, False, 0)
        self.add(box)
        self.progress = 0.0
        self.connect('clicked', lambda *_: menu.choose(self))

    def draw_ring(self, area, cr):
        if not self.progress:
            return
        width, height = area.get_allocated_width(), area.get_allocated_height()
        color = self.get_style_context().get_color(Gtk.StateFlags.NORMAL)
        radius = min(width, height) / 2 - 6
        cr.set_line_width(4)
        cr.set_source_rgba(color.red, color.green, color.blue, 0.9)
        start = -3.14159 / 2
        cr.arc(width / 2, height / 2, radius, start, start + 2 * 3.14159 * self.progress)
        cr.stroke()


def key_hints(pairs, prefix):
    """A row of key caps with what they do, styled like the other Floral overlays."""
    box = Gtk.Box(spacing=6, halign=Gtk.Align.CENTER)
    box.get_style_context().add_class(f'{prefix}-hints')
    for keys, what in pairs:
        key = Gtk.Label(label=keys)
        key.set_valign(Gtk.Align.CENTER)
        key.get_style_context().add_class('key-hint')
        label = Gtk.Label(label=what)
        label.get_style_context().add_class('key-action')
        box.pack_start(key, False, False, 0)
        box.pack_start(label, False, False, 0)
    return box


class PowerMenu(Gtk.Application):
    def __init__(self):
        super().__init__(application_id='desktop.floral.PowerMenu', flags=Gio.ApplicationFlags.FLAGS_NONE)
        self.window = None
        self.armed = None
        self.timer = 0
        self.elapsed = 0

    def do_activate(self):
        if self.window:  # second launch toggles the menu closed
            self.close()
            return
        self.load_css()
        self.window = window = Gtk.ApplicationWindow(application=self)
        window.set_name('floral-power-menu')
        window.set_decorated(False)
        window.set_app_paintable(True)
        visual = window.get_screen().get_rgba_visual()
        if visual:
            window.set_visual(visual)
        if GtkLayerShell and GtkLayerShell.is_supported():
            GtkLayerShell.init_for_window(window)
            GtkLayerShell.set_namespace(window, 'floral-power-menu')
            GtkLayerShell.set_layer(window, GtkLayerShell.Layer.OVERLAY)
            GtkLayerShell.set_keyboard_mode(window, GtkLayerShell.KeyboardMode.EXCLUSIVE)
            GtkLayerShell.set_exclusive_zone(window, -1)
            for edge in (GtkLayerShell.Edge.TOP, GtkLayerShell.Edge.BOTTOM,
                         GtkLayerShell.Edge.LEFT, GtkLayerShell.Edge.RIGHT):
                GtkLayerShell.set_anchor(window, edge, True)
        else:
            window.set_default_size(1100, 560)
        window.connect('key-press-event', self.on_key)
        window.connect('button-press-event', self.on_backdrop)

        panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        panel.get_style_context().add_class('power-panel')
        panel.set_halign(Gtk.Align.CENTER)
        panel.set_valign(Gtk.Align.CENTER)
        self.panel = panel

        header = Gtk.Box(spacing=14)
        header.get_style_context().add_class('power-header')
        avatar = self.avatar()
        header.pack_start(avatar, False, False, 0)
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
        title = Gtk.Label(label='See you soon', xalign=0)
        title.get_style_context().add_class('power-title')
        self.subtitle = Gtk.Label(label=session.summary(), xalign=0)
        self.subtitle.get_style_context().add_class('power-subtitle')
        text.pack_start(title, False, False, 0)
        text.pack_start(self.subtitle, False, False, 0)
        header.pack_start(text, False, False, 0)
        panel.pack_start(header, False, False, 0)

        row = Gtk.Box(spacing=12, homogeneous=True)
        row.get_style_context().add_class('power-row')
        self.tiles = [Tile(self, spec, index) for index, spec in enumerate(session.ACTIONS)]
        for tile in self.tiles:
            row.pack_start(tile, True, True, 0)
        panel.pack_start(row, False, False, 0)

        self.footer = Gtk.Label(xalign=0.5)
        self.footer.get_style_context().add_class('power-footer')
        self.footer.set_use_markup(True)
        self.footer.set_no_show_all(True)
        self.hints = key_hints((('← →', 'move'), ('Enter', 'choose'), ('L S O R P', 'shortcuts'),
                                ('Esc', 'close')), 'power')
        panel.pack_start(self.hints, False, False, 0)
        panel.pack_start(self.footer, False, False, 0)

        # Clicks on the panel stop here; clicks on the dimmed backdrop close the menu.
        holder = Gtk.EventBox(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        holder.connect('button-press-event', lambda *_: True)
        holder.add(panel)
        backdrop = Gtk.EventBox()
        backdrop.get_style_context().add_class('power-backdrop')
        backdrop.add(holder)
        window.add(backdrop)
        window.show_all()
        self.tiles[0].grab_focus()

    def load_css(self):
        provider = Gtk.CssProvider()
        try:
            provider.load_from_path(str(CSS))
        except GLib.Error as error:
            print(f'Power menu: {CSS} could not be loaded ({error.message}); run: floral theme apply',
                  file=sys.stderr)
            return
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_USER)

    def avatar(self):
        face = Path.home() / '.face'
        if face.is_file():
            try:
                from gi.repository import GdkPixbuf
                pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(face), 48, 48, True)
                image = Gtk.Image.new_from_pixbuf(pixbuf)
                image.get_style_context().add_class('power-avatar-image')
                return image
            except GLib.Error:
                pass
        label = Gtk.Label(label=session.initial())
        label.get_style_context().add_class('power-avatar')
        return label

    def kbd(self, text):
        return f'<span font_weight="600">{GLib.markup_escape_text(text)}</span>'

    def idle_footer(self):
        self.footer.hide()
        self.hints.show()

    def message(self, markup):
        self.footer.set_markup(markup)
        self.hints.hide()
        self.footer.show()

    # --- choosing -------------------------------------------------------------
    def choose(self, tile):
        if self.armed is tile or not tile.asks:
            self.act(tile)
            return
        self.disarm()
        self.armed = tile
        self.elapsed = 0
        tile.get_style_context().add_class('armed')
        for other in self.tiles:
            if other is not tile:
                other.get_style_context().add_class('dimmed')
        self.timer = GLib.timeout_add(TICK_MS, self.tick)
        self.tick()

    def tick(self):
        tile = self.armed
        if not tile:
            return False
        total = session.COUNTDOWN * 1000
        tile.progress = min(1.0, self.elapsed / total)
        tile.ring.queue_draw()
        left = max(1, -(-(total - self.elapsed) // 1000))
        self.message(f'<b>{tile.verb} in {left} s</b>  ·  press {self.kbd(tile.key.upper())} '
                               f'or click again to go now  ·  {self.kbd("Esc")} cancels')
        if self.elapsed >= total:
            self.timer = 0
            self.act(tile)
            return False
        self.elapsed += TICK_MS
        return True

    def disarm(self):
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0
        if self.armed:
            self.armed.progress = 0.0
            self.armed.ring.queue_draw()
        self.armed = None
        for tile in self.tiles:
            tile.get_style_context().remove_class('armed')
            tile.get_style_context().remove_class('dimmed')
        self.idle_footer()

    def act(self, tile):
        # Destroying the last window ends a Gtk.Application at once, so hold it open until
        # the action has started (after the menu's exit animation), or nothing would run.
        self.hold()
        self.close()
        GLib.timeout_add(180, self.finish, tile.action)

    def finish(self, action):
        try:
            session.run(action)
        finally:
            self.release()
            self.quit()
        return False

    def close(self):
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0
        if self.window:
            self.window.destroy()
            self.window = None
            GLib.timeout_add(400, self.quit)

    # --- input ----------------------------------------------------------------
    def on_key(self, _window, event):
        key = Gdk.keyval_name(event.keyval) or ''
        if key == 'Escape':
            if self.armed:
                self.disarm()
            else:
                self.close()
            return True
        for tile in self.tiles:
            if key.lower() == tile.key and not event.state & Gdk.ModifierType.CONTROL_MASK:
                tile.grab_focus()
                self.choose(tile)
                return True
        if key in ('Left', 'Right', 'Tab', 'ISO_Left_Tab'):
            focus = self.window.get_focus()
            index = self.tiles.index(focus) if focus in self.tiles else 0
            step = -1 if key in ('Left', 'ISO_Left_Tab') else 1
            self.tiles[(index + step) % len(self.tiles)].grab_focus()
            return True
        return False

    def on_backdrop(self, _window, event):
        if event.button == 1:
            self.close()
        return True


if __name__ == '__main__':
    raise SystemExit(PowerMenu().run(sys.argv[:1]))
