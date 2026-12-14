#!/usr/bin/env python3
"""Welcome to Floral: six keys to get started, shown once at the first login.

    welcome.py             show it (floral welcome)
    welcome.py --first-run show it only if it has not been shown before (Hyprland autostart)

The keys come from hypr/settings/keys.py, so a shortcut changed in Settings › Keys shows as it
is now, and one that was turned off is left out. Enter or Esc closes, S opens Settings.
Colors and corners come from design/welcome.css.
"""
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
SEEN = Path(os.environ.get('XDG_STATE_HOME') or Path.home() / '.local/state') / 'floral/welcome-seen'

# (key id in keybinds.lua, icon, title, what it does)
TIPS = (
    ('launcher', 'view-app-grid-symbolic', 'Apps', 'Open apps, answer sums and find recent files.'),
    ('cheatsheet', 'preferences-desktop-keyboard-shortcuts-symbolic', 'Every shortcut', 'All keys at a glance, with a search.'),
    ('settings', 'emblem-system-symbolic', 'Settings', 'Wi-Fi, sound, displays, power, keys and more.'),
    ('theme', 'preferences-color-symbolic', 'Themes', 'Pick a theme; the whole desktop follows.'),
    ('floral-menu', 'open-menu-symbolic', 'Floral menu', 'Modes, tools and every Settings page.'),
    ('session-menu', 'system-shutdown-symbolic', 'Session', 'Lock, sleep, restart or shut down.'),
)


def tips(rows):
    """[(combo, icon, title, detail)] for the tips whose key is on; rows as from keys.rows()."""
    combos = {row['id']: row['combo'] for row in rows}
    return [(combos[key], icon, title, detail) for key, icon, title, detail in TIPS if combos.get(key)]


def mark_seen(path=SEEN):
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
    except OSError:
        pass


def main():
    if '--first-run' in sys.argv[1:] and SEEN.exists():
        return 0
    import gi
    gi.require_version('Gtk', '3.0')
    gi.require_version('Gdk', '3.0')
    from gi.repository import Gdk, GLib, Gtk
    try:
        gi.require_version('GtkLayerShell', '0.1')
        from gi.repository import GtkLayerShell
    except (ValueError, ImportError):  # plain window, for headless previews
        GtkLayerShell = None
    sys.path.insert(0, str(HERE.parent / 'settings'))
    import keys
    from floral_paths import CONFIG

    mark_seen()  # once is enough, even if the window is closed some other way
    style = Gtk.CssProvider()
    try:
        style.load_from_path(str(CONFIG / 'design/welcome.css'))
    except GLib.Error as error:
        print('welcome: style skipped:', error.message, file=sys.stderr)
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), style, Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)

    window = Gtk.Window(title='Welcome to Floral')
    window.set_name('floral-welcome')
    window.set_decorated(False)
    window.set_app_paintable(True)
    visual = window.get_screen().get_rgba_visual()
    if visual:
        window.set_visual(visual)
    if GtkLayerShell is not None and GtkLayerShell.is_supported():
        GtkLayerShell.init_for_window(window)
        GtkLayerShell.set_layer(window, GtkLayerShell.Layer.OVERLAY)
        GtkLayerShell.set_namespace(window, 'floral-welcome')
        GtkLayerShell.set_keyboard_mode(window, GtkLayerShell.KeyboardMode.EXCLUSIVE)
    window.connect('destroy', Gtk.main_quit)

    def settings(*_):
        subprocess.Popen([str(CONFIG / 'desktop/floral'), 'settings'], start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        window.destroy()

    def on_key(_window, event):
        if event.keyval in (Gdk.KEY_Escape, Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            window.destroy()
        elif event.keyval in (Gdk.KEY_s, Gdk.KEY_S):
            settings()
        else:
            return False
        return True
    window.connect('key-press-event', on_key)

    panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    panel.get_style_context().add_class('welcome')
    window.add(panel)
    header = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    header.get_style_context().add_class('welcome-header')
    flower = Gtk.Label(label='\U000F024A')  # nf-md-flower
    flower.get_style_context().add_class('welcome-flower')
    title = Gtk.Label(label='Welcome to Floral')
    title.get_style_context().add_class('welcome-title')
    subtitle = Gtk.Label(label='Six keys to get you started. Everything else is in Settings.')
    subtitle.get_style_context().add_class('welcome-subtitle')
    for widget in (flower, title, subtitle):
        header.pack_start(widget, False, False, 0)
    panel.pack_start(header, False, False, 0)

    grid = Gtk.Grid(column_spacing=12, row_spacing=12, column_homogeneous=True)
    grid.get_style_context().add_class('welcome-grid')
    for index, (combo, icon, name, detail) in enumerate(tips(keys.rows())):
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        card.get_style_context().add_class('welcome-card')
        card.get_style_context().add_class(f'rise-{index % 3}')
        top = Gtk.Box(spacing=10)
        tile = Gtk.Box()
        tile.get_style_context().add_class('welcome-icon')
        image = Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.MENU)
        image.set_pixel_size(18)
        tile.pack_start(image, True, True, 0)
        top.pack_start(tile, False, False, 0)
        label = Gtk.Label(label=name, xalign=0)
        label.get_style_context().add_class('welcome-card-title')
        top.pack_start(label, True, True, 0)
        card.pack_start(top, False, False, 0)
        caps = Gtk.Box(spacing=3)
        for n, part in enumerate(p.strip() for p in keys.pretty(combo).split(' + ')):
            if n:
                plus = Gtk.Label(label='+')
                plus.get_style_context().add_class('cap-plus')
                caps.pack_start(plus, False, False, 0)
            cap = Gtk.Label(label=part)
            cap.get_style_context().add_class('cap')
            caps.pack_start(cap, False, False, 0)
        card.pack_start(caps, False, False, 0)
        text = Gtk.Label(label=detail, xalign=0)
        text.set_line_wrap(True)
        text.set_max_width_chars(28)
        text.get_style_context().add_class('welcome-card-detail')
        card.pack_start(text, False, False, 0)
        grid.attach(card, index % 3, index // 3, 1, 1)
    panel.pack_start(grid, False, False, 0)

    footer = Gtk.Box(spacing=8)
    footer.get_style_context().add_class('welcome-footer')
    again = Gtk.Label(label='Open this again any time: floral welcome', xalign=0)
    again.get_style_context().add_class('welcome-again')
    footer.pack_start(again, True, True, 0)
    open_settings = Gtk.Button(label='Open Settings')
    open_settings.get_style_context().add_class('welcome-secondary')
    open_settings.connect('clicked', settings)
    start = Gtk.Button(label='Let’s go')
    start.get_style_context().add_class('welcome-primary')
    start.connect('clicked', lambda *_: window.destroy())
    footer.pack_end(start, False, False, 0)
    footer.pack_end(open_settings, False, False, 0)
    panel.pack_start(footer, False, False, 0)

    window.show_all()
    start.grab_focus()
    Gtk.main()
    return 0


if __name__ == '__main__':
    sys.exit(main())
