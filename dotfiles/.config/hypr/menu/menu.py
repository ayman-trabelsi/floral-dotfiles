#!/usr/bin/env python3
"""Floral menu (Super + Alt + Space): every desktop control in one searchable list.

The actions come from `floral menu --json`; choosing one runs `floral menu --run LABEL`,
so the list and what each entry does stay in desktop/floral. Type to filter, arrows to
move, Enter to run, Esc to close. Colors and corners come from design/menu.css.

    menu.py --pick [--prompt TEXT] < choices

is a themed stand-in for `rofi -dmenu` that scripts can use: one choice per line, optionally
`ICON<TAB>LABEL`; the chosen label is printed, and Esc exits with 1 and prints nothing.
"""
import json
from pathlib import Path
import subprocess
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

FLORAL = CONFIG / 'desktop/floral'


def load_actions():
    output = subprocess.run([sys.executable, str(FLORAL), 'menu', '--json'], capture_output=True, text=True, timeout=10)
    return json.loads(output.stdout or '[]')


def read_choices(text):
    """Choices from `--pick` input: 'LABEL' or 'ICON<TAB>LABEL' per line, blank lines skipped."""
    choices = []
    for line in text.splitlines():
        icon, _tab, label = line.rpartition('\t')
        if label.strip():
            choices.append({'label': label.strip(), 'icon': icon.strip() or 'go-next-symbolic', 'group': ''})
    return choices


def matches(query, action):
    text = f"{action['label']} {action['group']}".casefold()
    return all(word in text for word in query.casefold().split())


class Menu(Gtk.Application):
    def __init__(self, actions, prompt=None):
        # A picker has no fixed id: two scripts may each ask a question at the same time.
        super().__init__(application_id=None if prompt is not None else 'local.floral.Menu')
        self.actions = actions
        self.prompt = prompt      # set for --pick: print the choice instead of running it
        self.picked = None
        self.connect('activate', self.on_activate)

    def on_activate(self, _):
        if self.get_windows():
            self.get_windows()[0].present()
            return
        style = Gtk.CssProvider()
        try:
            style.load_from_path(str(CONFIG / 'design/menu.css'))
        except GLib.Error as error:
            print('menu: style skipped:', error.message, file=sys.stderr)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), style,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)
        window = Gtk.ApplicationWindow(application=self, title='Floral menu')
        window.set_name('floral-menu')
        visual = window.get_screen().get_rgba_visual()
        if visual:
            window.set_visual(visual)
        window.set_app_paintable(True)
        if GtkLayerShell is not None and GtkLayerShell.is_supported():
            GtkLayerShell.init_for_window(window)
            GtkLayerShell.set_layer(window, GtkLayerShell.Layer.OVERLAY)
            GtkLayerShell.set_namespace(window, 'floral-menu')
            GtkLayerShell.set_keyboard_mode(window, GtkLayerShell.KeyboardMode.EXCLUSIVE)
        else:
            window.set_decorated(False)
        window.connect('key-press-event', self.on_key)

        panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        panel.get_style_context().add_class('floral-menu')
        panel.set_size_request(560, 600 if self.prompt is None else min(600, 150 + 44 * len(self.actions)))
        window.add(panel)
        self.search = Gtk.SearchEntry()
        self.search.set_placeholder_text(self.prompt or 'Settings, modes, tools…')
        self.search.get_style_context().add_class('menu-search')
        self.search.connect('search-changed', lambda *_: self.refilter())
        self.search.connect('activate', lambda *_: self.run_selected())
        panel.pack_start(self.search, False, False, 0)

        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.list = Gtk.ListBox()
        self.list.get_style_context().add_class('menu-list')
        self.list.set_selection_mode(Gtk.SelectionMode.BROWSE)
        self.list.set_header_func(self.header)
        self.list.set_filter_func(lambda row: not self.search.get_text().strip()
                                  or matches(self.search.get_text().strip(), row.item))
        self.list.connect('row-activated', lambda _, row: self.launch(row.item))
        for action in self.actions:
            row = Gtk.ListBoxRow()
            row.item = action
            row.get_style_context().add_class('menu-row')
            box = Gtk.Box(spacing=12)
            tile = Gtk.Box()
            tile.get_style_context().add_class('menu-icon')
            image = Gtk.Image.new_from_icon_name(action.get('icon') or 'emblem-system-symbolic', Gtk.IconSize.MENU)
            image.set_pixel_size(16)
            tile.pack_start(image, True, True, 0)
            box.pack_start(tile, False, False, 0)
            box.pack_start(Gtk.Label(label=action['label'], xalign=0), True, True, 0)
            row.add(box)
            self.list.add(row)
        scroll.add(self.list)
        panel.pack_start(scroll, True, True, 0)

        footer = Gtk.Box(spacing=6)
        footer.get_style_context().add_class('menu-footer')
        for hint, what in (('↑↓', 'move'), ('Enter', 'run' if self.prompt is None else 'choose'), ('Esc', 'close')):
            key = Gtk.Label(label=hint)
            key.set_valign(Gtk.Align.CENTER)
            key.get_style_context().add_class('key-hint')
            label = Gtk.Label(label=what)
            label.get_style_context().add_class('key-action')
            footer.pack_start(key, False, False, 0)
            footer.pack_start(label, False, False, 0)
        panel.pack_start(footer, False, False, 0)
        window.show_all()
        self.refilter()
        self.search.grab_focus()

    def header(self, row, before):
        group = row.item['group']
        if not group or (before is not None and before.item['group'] == group):
            row.set_header(None)
            return
        label = Gtk.Label(label=group, xalign=0)
        label.get_style_context().add_class('menu-group')
        row.set_header(label)

    def visible_rows(self):
        query = self.search.get_text().strip()
        return [r for r in self.list.get_children() if not query or matches(query, r.item)]

    def refilter(self):
        self.list.invalidate_filter()
        self.list.invalidate_headers()
        rows = self.visible_rows()
        if rows:
            self.list.select_row(rows[0])

    def move(self, step):
        rows = self.visible_rows()
        if not rows:
            return
        current = self.list.get_selected_row()
        index = rows.index(current) if current in rows else -1
        target = rows[max(0, min(len(rows) - 1, index + step))]
        self.list.select_row(target)
        adjustment = self.list.get_parent().get_vadjustment() if self.list.get_parent() else None
        allocation = target.get_allocation()
        if adjustment is not None:
            adjustment.clamp_page(allocation.y - 32, allocation.y + allocation.height)

    def on_key(self, _, event):
        if event.keyval == Gdk.KEY_Escape:
            if self.search.get_text():
                self.search.set_text('')
            else:
                self.quit()
            return True
        if event.keyval in (Gdk.KEY_Down, Gdk.KEY_Up):
            self.move(1 if event.keyval == Gdk.KEY_Down else -1)
            return True
        return False

    def run_selected(self):
        row = self.list.get_selected_row()
        if row is not None:
            self.launch(row.item)

    def launch(self, action):
        if self.prompt is not None:
            self.picked = action['label']
            self.quit()
            return
        subprocess.Popen([sys.executable, str(FLORAL), 'menu', '--run', action['label']], start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.quit()


def pick(argv, stdin=sys.stdin):
    prompt = argv[argv.index('--prompt') + 1] if '--prompt' in argv[:-1] else 'Choose'
    choices = read_choices(stdin.read())
    if not choices:
        return 1
    menu = Menu(choices, prompt=prompt)
    menu.run([sys.argv[0]])
    if menu.picked is None:
        return 1
    print(menu.picked)
    return 0


if __name__ == '__main__':
    GLib.set_prgname('floral-menu')
    if '--pick' in sys.argv[1:]:
        sys.exit(pick(sys.argv[1:]))
    sys.exit(Menu(load_actions()).run([sys.argv[0]]))
