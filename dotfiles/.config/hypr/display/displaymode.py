#!/usr/bin/env python3
"""Display mode picker: how to use a projector or second screen.

    displaymode.py --output HDMI-A-1 --current extend

Shows five tiles (mirror, extend right, extend left, projector only, laptop only), each
with a small drawing of the two screens, and prints the chosen mode to stdout. Arrows or
1-5 pick, Enter confirms, Esc prints nothing (still exit 0;
any other status tells the script to fall back to Rofi). waybar/scripts/display-mode.sh applies the
choice, so this file only asks. Colors and corners come from design/displaymode.css.
"""
import argparse
from pathlib import Path
import sys

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gdk, GLib, Gtk  # noqa: E402
try:
    gi.require_version('GtkLayerShell', '0.1')
    from gi.repository import GtkLayerShell
except (ValueError, ImportError):  # plain window, for headless previews
    GtkLayerShell = None

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / 'desktop'))
from floral_paths import CONFIG  # noqa: E402

# key, title, subtitle, drawing: (screen, x, y, on) with screen 'laptop' or 'projector'
MODES = (
    ('mirror', 'Mirror', 'Same picture on both',
     (('projector', 34, 4, True), ('laptop', 12, 24, True))),
    ('right', 'Extend', 'Projector on the right',
     (('laptop', 4, 20, True), ('projector', 60, 10, True))),
    ('left', 'Extend', 'Projector on the left',
     (('projector', 0, 10, True), ('laptop', 68, 20, True))),
    ('external', 'Projector only', 'Laptop screen off',
     (('laptop', 4, 20, False), ('projector', 60, 10, True))),
    ('laptop', 'Laptop only', 'Projector off',
     (('laptop', 4, 20, True), ('projector', 60, 10, False))),
)
SIZES = {'laptop': (52, 34), 'projector': (60, 40)}


def current_key(mode):
    """Which tile shows the mode display-mode.sh reports (extend means projector right)."""
    return {'mirror': 'mirror', 'extend': 'right', 'external': 'external', 'laptop': 'laptop'}.get(mode, '')


def step(index, delta, count=len(MODES)):
    return max(0, min(count - 1, index + delta))


def drawing(screens):
    area = Gtk.Fixed()
    area.set_size_request(124, 64)
    area.set_halign(Gtk.Align.CENTER)
    for screen, x, y, on in screens:
        box = Gtk.Box()
        width, height = SIZES[screen]
        box.set_size_request(width, height)
        context = box.get_style_context()
        context.add_class('screen')
        context.add_class(screen)
        context.add_class('on' if on else 'off')
        area.put(box, x, y)
    return area


class Picker(Gtk.Application):
    def __init__(self, output, current):
        super().__init__(application_id='local.floral.DisplayMode')
        self.output, self.current = output, current_key(current)
        self.choice = ''
        self.connect('activate', self.on_activate)

    def on_activate(self, _):
        if self.get_windows():
            self.get_windows()[0].present()
            return
        style = Gtk.CssProvider()
        try:
            style.load_from_path(str(CONFIG / 'design/displaymode.css'))
        except GLib.Error as error:
            print('displaymode: style skipped:', error.message, file=sys.stderr)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), style,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)
        window = Gtk.ApplicationWindow(application=self, title='Display mode')
        window.set_name('floral-display')
        visual = window.get_screen().get_rgba_visual()
        if visual:
            window.set_visual(visual)
        window.set_app_paintable(True)
        if GtkLayerShell is not None and GtkLayerShell.is_supported():
            GtkLayerShell.init_for_window(window)
            GtkLayerShell.set_layer(window, GtkLayerShell.Layer.OVERLAY)
            GtkLayerShell.set_namespace(window, 'floral-display')
            GtkLayerShell.set_keyboard_mode(window, GtkLayerShell.KeyboardMode.EXCLUSIVE)
        else:
            window.set_decorated(False)
        window.connect('key-press-event', self.on_key)

        panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        panel.get_style_context().add_class('floral-display')
        window.add(panel)
        title = Gtk.Label(label='Display mode', xalign=0)
        title.get_style_context().add_class('display-title')
        panel.pack_start(title, False, False, 0)
        subtitle = Gtk.Label(label=f'{self.output} is connected. How should it be used?', xalign=0)
        subtitle.get_style_context().add_class('display-subtitle')
        panel.pack_start(subtitle, False, False, 0)

        row = Gtk.Box(spacing=10)
        row.get_style_context().add_class('display-tiles')
        self.tiles = []
        for number, (key, name, detail, screens) in enumerate(MODES, 1):
            tile = Gtk.Button()
            tile.key = key
            tile.set_relief(Gtk.ReliefStyle.NONE)
            tile.get_style_context().add_class('display-tile')
            if key == self.current:
                tile.get_style_context().add_class('current')
            content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            content.pack_start(drawing(screens), False, False, 0)
            label = Gtk.Label(label=name)
            label.get_style_context().add_class('tile-title')
            content.pack_start(label, False, False, 0)
            hint = Gtk.Label(label=detail)
            hint.get_style_context().add_class('tile-detail')
            content.pack_start(hint, False, False, 0)
            badge = Gtk.Label(label='Now' if key == self.current else str(number))
            badge.get_style_context().add_class('tile-badge')
            badge.set_halign(Gtk.Align.CENTER)
            content.pack_start(badge, False, False, 0)
            tile.add(content)
            tile.connect('clicked', lambda button: self.pick(button.key))
            row.pack_start(tile, False, False, 0)
            self.tiles.append(tile)
        panel.pack_start(row, False, False, 0)

        footer = Gtk.Box(spacing=6)
        footer.get_style_context().add_class('display-footer')
        for hint, what in (('←→', 'move'), ('1–5', 'pick'), ('Enter', 'apply'), ('Esc', 'keep as is')):
            key = Gtk.Label(label=hint)
            key.get_style_context().add_class('key-hint')
            label = Gtk.Label(label=what)
            label.get_style_context().add_class('key-action')
            footer.pack_start(key, False, False, 0)
            footer.pack_start(label, False, False, 0)
        panel.pack_start(footer, False, False, 0)
        window.show_all()
        keys = [tile.key for tile in self.tiles]
        self.tiles[keys.index(self.current) if self.current in keys else 0].grab_focus()

    def focused_index(self):
        for index, tile in enumerate(self.tiles):
            if tile.has_focus():
                return index
        return 0

    def on_key(self, _, event):
        if event.keyval == Gdk.KEY_Escape:
            self.quit()
            return True
        if event.keyval in (Gdk.KEY_Left, Gdk.KEY_Right, Gdk.KEY_Up, Gdk.KEY_Down):
            delta = -1 if event.keyval in (Gdk.KEY_Left, Gdk.KEY_Up) else 1
            self.tiles[step(self.focused_index(), delta)].grab_focus()
            return True
        if Gdk.KEY_1 <= event.keyval <= Gdk.KEY_5:
            self.pick(MODES[event.keyval - Gdk.KEY_1][0])
            return True
        return False

    def pick(self, key):
        self.choice = key
        self.quit()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--output', default='Display')
    parser.add_argument('--current', default='')
    args = parser.parse_args(argv)
    GLib.set_prgname('floral-display')
    picker = Picker(args.output, args.current)
    picker.run([sys.argv[0]])
    if picker.choice:
        print(picker.choice)
    return 0


if __name__ == '__main__':
    sys.exit(main())
