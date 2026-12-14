#!/usr/bin/env python3
"""Every shortcut at a glance (Super + /): grouped cards with key caps and a search field.

The list comes from hypr/settings/keys.py, so keys changed, turned off or added in
Settings › Keys show as they are now. Type to filter, Enter opens Settings › Keys,
Esc closes. Colors, corners and speed come from design/cheatsheet.css.
"""
import json
from pathlib import Path
import subprocess
import sys

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gdk, GLib, Gtk, Pango  # noqa: E402
try:
    gi.require_version('GtkLayerShell', '0.1')
    from gi.repository import GtkLayerShell
except (ValueError, ImportError):  # plain window, for headless previews
    GtkLayerShell = None

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'settings'))
import keys  # noqa: E402
from floral_paths import CONFIG  # noqa: E402

COLUMNS = 3
WIDTH, HEIGHT = 1120, 700


def matches(query, combo, label, group):
    words = query.casefold().split()
    text = f'{combo} {label} {group}'.casefold()
    return all(word in text for word in words)


def balance(groups, columns=COLUMNS):
    """Spread groups over columns, each to the shortest one so far (heading counts as two rows)."""
    heights = [0] * columns
    placed = [[] for _ in range(columns)]
    for group in groups:
        index = heights.index(min(heights))
        placed[index].append(group)
        heights[index] += len(group[1]) + 2
    return placed


class CheatSheet(Gtk.Application):
    def __init__(self):
        super().__init__(application_id='local.floral.CheatSheet')
        self.groups = keys.cheat_groups()
        self.connect('activate', self.on_activate)

    def on_activate(self, _):
        style = Gtk.CssProvider()
        try:
            style.load_from_path(str(CONFIG / 'design/cheatsheet.css'))
        except GLib.Error as error:
            print('cheatsheet: style skipped:', error.message, file=sys.stderr)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), style,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)
        if self.get_windows():
            self.get_windows()[0].present()
            return
        window = Gtk.ApplicationWindow(application=self, title='Shortcuts')
        window.set_name('floral-cheatsheet')
        visual = window.get_screen().get_rgba_visual()
        if visual:
            window.set_visual(visual)
        window.set_app_paintable(True)
        if GtkLayerShell is not None and GtkLayerShell.is_supported():
            GtkLayerShell.init_for_window(window)
            GtkLayerShell.set_layer(window, GtkLayerShell.Layer.OVERLAY)
            GtkLayerShell.set_namespace(window, 'floral-cheatsheet')
            GtkLayerShell.set_keyboard_mode(window, GtkLayerShell.KeyboardMode.EXCLUSIVE)
        else:
            window.set_decorated(False)
        window.connect('key-press-event', self.on_key)
        self.window = window

        panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        panel.get_style_context().add_class('cheatsheet')
        panel.set_size_request(WIDTH, HEIGHT)
        window.add(panel)

        header = Gtk.Box(spacing=12)
        header.get_style_context().add_class('cheat-header')
        title = Gtk.Label(label='Shortcuts', xalign=0)
        title.get_style_context().add_class('cheat-title')
        header.pack_start(title, False, False, 0)
        self.search = Gtk.SearchEntry()
        self.search.set_placeholder_text('Search shortcuts…')
        self.search.set_width_chars(36)
        self.search.get_style_context().add_class('cheat-search')
        self.search.connect('search-changed', lambda *_: self.fill())
        self.search.connect('activate', self.open_keys)
        header.set_center_widget(self.search)
        count = sum(len(items) for _, items in self.groups)
        total = Gtk.Label(label=f'{count} shortcuts', xalign=1)
        total.get_style_context().add_class('cheat-count')
        header.pack_end(total, False, False, 0)
        panel.pack_start(header, False, False, 0)

        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.columns = Gtk.Box(spacing=14, homogeneous=True)
        self.columns.get_style_context().add_class('cheat-body')
        scroll.add(self.columns)
        panel.pack_start(scroll, True, True, 0)

        footer = Gtk.Box(spacing=6)
        footer.get_style_context().add_class('cheat-footer')
        for hint, action in (('Type', 'search'), ('Enter', 'change keys in Settings'), ('Esc', 'close')):
            key = Gtk.Label(label=hint)
            key.set_valign(Gtk.Align.CENTER)
            key.get_style_context().add_class('key-hint')
            what = Gtk.Label(label=action)
            what.get_style_context().add_class('key-action')
            footer.pack_start(key, False, False, 0)
            footer.pack_start(what, False, False, 0)
        panel.pack_start(footer, False, False, 0)

        self.fill()
        window.show_all()
        self.search.grab_focus()

    def fill(self):
        query = self.search.get_text().strip()
        for child in self.columns.get_children():
            child.destroy()
        shown = []
        for group, items in self.groups:
            kept = [(c, l) for c, l in items if not query or matches(query, c, l, group)]
            if kept:
                shown.append((group, kept))
        if not shown:
            empty = Gtk.Label(label=f'No shortcut matches “{query}”.')
            empty.get_style_context().add_class('cheat-empty')
            self.columns.pack_start(empty, True, True, 0)
            self.columns.show_all()
            return
        for index, column in enumerate(balance(shown)):
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
            box.set_valign(Gtk.Align.START)
            for group, items in column:
                box.pack_start(self.card(group, items, index), False, False, 0)
            self.columns.pack_start(box, True, True, 0)
        self.columns.show_all()

    def card(self, group, items, index):
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        card.get_style_context().add_class('cheat-card')
        card.get_style_context().add_class(f'rise-{min(index, 3)}')
        heading = Gtk.Label(label=group, xalign=0)
        heading.get_style_context().add_class('cheat-group')
        card.pack_start(heading, False, False, 0)
        for combo, label in items:
            row = Gtk.Box(spacing=10)
            row.get_style_context().add_class('cheat-row')
            text = Gtk.Label(label=label, xalign=0)
            text.set_ellipsize(Pango.EllipsizeMode.END)
            text.set_tooltip_text(label)
            row.pack_start(text, True, True, 0)
            caps = Gtk.Box(spacing=3)
            for n, part in enumerate(p.strip() for p in combo.split(' + ')):
                if n:
                    plus = Gtk.Label(label='+')
                    plus.get_style_context().add_class('cap-plus')
                    caps.pack_start(plus, False, False, 0)
                cap = Gtk.Label(label=part)
                cap.get_style_context().add_class('cap')
                caps.pack_start(cap, False, False, 0)
            row.pack_end(caps, False, False, 0)
            card.pack_start(row, False, False, 0)
        return card

    def on_key(self, _, event):
        if event.keyval == Gdk.KEY_Escape:
            if self.search.get_text():
                self.search.set_text('')
            else:
                self.quit()
            return True
        return False

    def open_keys(self, *_):
        subprocess.Popen([str(CONFIG / 'desktop/floral'), 'settings', 'Keys'], start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.quit()


if __name__ == '__main__':
    GLib.set_prgname('floral-cheatsheet')
    sys.exit(CheatSheet().run([sys.argv[0]]))
