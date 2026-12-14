#!/usr/bin/env python3
"""Floral emoji picker (Super + .): a themed grid with tabs, search and recently used.

Type to search, arrows to move, Tab for the next group, Enter types the emoji into the
app you were using (it is copied too), Shift+Enter only copies it, Esc closes.
Colors and corners come from design/emoji.css.
"""
from pathlib import Path
import shutil
import subprocess
import sys

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402
try:
    gi.require_version('GtkLayerShell', '0.1')
    from gi.repository import GtkLayerShell
except (ValueError, ImportError):  # plain window, for headless previews
    GtkLayerShell = None

sys.path.insert(0, str(Path(__file__).resolve().parent))
import emojis as catalog  # noqa: E402

CSS = Path.home() / '.config/design/emoji.css'
COLUMNS = 10


def key_hints(pairs):
    box = Gtk.Box(spacing=6)
    for keys, what in pairs:
        key = Gtk.Label(label=keys)
        key.set_valign(Gtk.Align.CENTER)
        key.get_style_context().add_class('key-hint')
        label = Gtk.Label(label=what)
        label.get_style_context().add_class('key-action')
        box.pack_start(key, False, False, 0)
        box.pack_start(label, False, False, 0)
    return box


class Picker(Gtk.Application):
    def __init__(self):
        super().__init__(application_id='desktop.floral.Emoji', flags=Gio.ApplicationFlags.FLAGS_NONE)
        self.window = None
        self.emojis = catalog.load()
        self.recent = catalog.recent()
        self.group = catalog.RECENT if self.recent else catalog.GROUP_NAMES[1]
        self.shown = []

    def do_activate(self):
        if self.window:  # Super + . again closes it
            self.close()
            return
        self.load_css()
        self.window = window = Gtk.ApplicationWindow(application=self, title='Emoji')
        window.set_name('floral-emoji')
        window.set_decorated(False)
        window.set_app_paintable(True)
        visual = window.get_screen().get_rgba_visual()
        if visual:
            window.set_visual(visual)
        if GtkLayerShell is not None and GtkLayerShell.is_supported():
            GtkLayerShell.init_for_window(window)
            GtkLayerShell.set_namespace(window, 'floral-emoji')
            GtkLayerShell.set_layer(window, GtkLayerShell.Layer.OVERLAY)
            GtkLayerShell.set_keyboard_mode(window, GtkLayerShell.KeyboardMode.EXCLUSIVE)
        window.connect('key-press-event', self.on_key)

        panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        panel.get_style_context().add_class('emoji-panel')
        window.add(panel)
        self.search = Gtk.SearchEntry(placeholder_text='Search emoji: heart, party, cat…')
        self.search.get_style_context().add_class('emoji-search')
        self.search.connect('search-changed', lambda *_: self.refill())
        self.search.connect('activate', lambda *_: self.use(paste=True))
        panel.pack_start(self.search, False, False, 0)

        tabs = Gtk.Box(spacing=2, homogeneous=True)
        tabs.get_style_context().add_class('emoji-tabs')
        self.tabs = {}
        for name, icon, label in catalog.GROUPS:
            tab = Gtk.Button(label=icon)
            tab.set_tooltip_text(label)
            tab.set_can_focus(False)
            tab.get_style_context().add_class('emoji-tab')
            tab.connect('clicked', lambda _b, n=name: self.set_group(n))
            tabs.pack_start(tab, True, True, 0)
            self.tabs[name] = tab
        panel.pack_start(tabs, False, False, 0)

        self.heading = Gtk.Label(xalign=0)
        self.heading.get_style_context().add_class('emoji-heading')
        panel.pack_start(self.heading, False, False, 0)

        self.grid = Gtk.FlowBox()
        self.grid.get_style_context().add_class('emoji-grid')
        self.grid.set_homogeneous(True)
        self.grid.set_min_children_per_line(COLUMNS)
        self.grid.set_max_children_per_line(COLUMNS)
        self.grid.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.grid.set_activate_on_single_click(True)
        self.grid.set_can_focus(False)
        self.grid.set_valign(Gtk.Align.START)
        self.grid.connect('child-activated', lambda _g, child: self.use(paste=True, child=child))
        self.grid.connect('selected-children-changed', lambda *_: self.show_preview())
        self.scroller = Gtk.ScrolledWindow()
        self.scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.scroller.set_size_request(-1, 312)
        self.scroller.get_style_context().add_class('emoji-scroll')
        self.scroller.add(self.grid)
        # The grid and the "nothing found" note share one place, so the panel keeps its size.
        self.body = Gtk.Stack()
        self.body.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.body.add_named(self.scroller, 'grid')
        panel.pack_start(self.body, True, True, 0)

        self.empty = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, valign=Gtk.Align.CENTER)
        self.empty.get_style_context().add_class('emoji-empty')
        self.empty_title = Gtk.Label()
        self.empty_title.get_style_context().add_class('emoji-empty-title')
        self.empty_hint = Gtk.Label()
        self.empty_hint.get_style_context().add_class('emoji-empty-hint')
        self.empty.pack_start(self.empty_title, False, False, 0)
        self.empty.pack_start(self.empty_hint, False, False, 0)
        self.body.add_named(self.empty, 'empty')

        footer = Gtk.Box(spacing=12)
        footer.get_style_context().add_class('emoji-footer')
        self.big = Gtk.Label()
        self.big.get_style_context().add_class('emoji-big')
        footer.pack_start(self.big, False, False, 0)
        words = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
        self.name = Gtk.Label(xalign=0)
        self.name.get_style_context().add_class('emoji-name')
        self.name.set_ellipsize(3)  # Pango.EllipsizeMode.END
        self.group_label = Gtk.Label(xalign=0)
        self.group_label.get_style_context().add_class('emoji-group')
        words.pack_start(self.name, False, False, 0)
        words.pack_start(self.group_label, False, False, 0)
        footer.pack_start(words, True, True, 0)
        panel.pack_start(footer, False, False, 0)
        enter = 'type it' if shutil.which('wtype') else 'copy'
        hints = key_hints((('↑↓←→', 'move'), ('Enter', enter), ('Shift+Enter', 'copy'),
                           ('Tab', 'next group'), ('Esc', 'close')))
        hints.set_halign(Gtk.Align.CENTER)
        hints.get_style_context().add_class('emoji-hints')
        panel.pack_start(hints, False, False, 0)

        window.show_all()
        self.refill()
        self.search.grab_focus()

    def load_css(self):
        provider = Gtk.CssProvider()
        try:
            provider.load_from_path(str(CSS))
        except GLib.Error as error:
            print(f'Emoji: {CSS} could not be loaded ({error.message}); run: floral theme apply',
                  file=sys.stderr)
            return
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_USER)

    # --- grid ------------------------------------------------------------------------
    def set_group(self, name):
        self.group = name
        if self.search.get_text():
            self.search.set_text('')  # search-changed refills
        else:
            self.refill()

    def step_group(self, step):
        names = [n for n in catalog.GROUP_NAMES if n != catalog.RECENT or self.recent]
        index = names.index(self.group) if self.group in names else 0
        self.set_group(names[(index + step) % len(names)])

    def refill(self):
        query = self.search.get_text().strip()
        if query:
            self.shown = catalog.search(self.emojis, query, self.recent)
            count = len(self.shown)
            self.heading.set_text(f'{count} result{"" if count == 1 else "s"}' if count else '')
        else:
            self.shown = catalog.in_group(self.emojis, self.group, self.recent)
            self.heading.set_text(catalog.SHORT[self.group])
        for name, tab in self.tabs.items():
            context = tab.get_style_context()
            (context.add_class if name == self.group and not query else context.remove_class)('on')
            tab.set_sensitive(name != catalog.RECENT or bool(self.recent))
        for child in self.grid.get_children():
            self.grid.remove(child)
        for emoji in self.shown:
            cell = Gtk.Label(label=emoji.char)
            cell.get_style_context().add_class('emoji-cell')
            cell.set_tooltip_text(emoji.name)
            child = Gtk.FlowBoxChild()
            child.emoji = emoji
            child.add(cell)
            self.grid.add(child)
        self.grid.show_all()
        self.scroller.get_vadjustment().set_value(0)
        if self.shown:
            self.body.set_visible_child_name('grid')
            self.grid.select_child(self.grid.get_child_at_index(0))
        else:
            self.body.set_visible_child_name('empty')
            self.empty_title.set_text(f'No emoji match “{query}”' if query else 'Nothing here yet')
            self.empty_hint.set_text('Try another word, like smile, food or flag.' if query
                                     else 'Emoji you use show up here.')
        self.show_preview()

    def selected(self):
        children = self.grid.get_selected_children()
        return children[0] if children else None

    def show_preview(self):
        child = self.selected()
        self.big.set_opacity(1 if child else 0)
        if child is None:
            self.big.set_text('')
            self.name.set_text('')
            self.group_label.set_text('')
            return
        emoji = child.emoji
        self.big.set_text(emoji.char)
        self.name.set_text(emoji.name[:1].upper() + emoji.name[1:])
        self.group_label.set_text(catalog.SHORT.get(emoji.group, emoji.group))

    def move(self, step):
        if not self.shown:
            return
        child = self.selected()
        index = child.get_index() if child else 0
        target = max(0, min(len(self.shown) - 1, index + step))
        new = self.grid.get_child_at_index(target)
        self.grid.select_child(new)
        allocation = new.get_allocation()
        adjustment = self.scroller.get_vadjustment()
        if allocation.y < adjustment.get_value():
            adjustment.set_value(allocation.y)
        elif allocation.y + allocation.height > adjustment.get_value() + adjustment.get_page_size():
            adjustment.set_value(allocation.y + allocation.height - adjustment.get_page_size())

    # --- actions ---------------------------------------------------------------------
    def use(self, paste, child=None):
        child = child or self.selected()
        if child is None:
            return
        char = child.emoji.char
        catalog.remember(char)
        try:
            subprocess.run(['wl-copy', '--', char], timeout=5, check=False)
        except (OSError, subprocess.SubprocessError):
            pass
        paste = paste and shutil.which('wtype')
        if paste:
            self.hold()  # closing the last window would end the app before the emoji is typed
        self.close()
        if paste:
            # Give focus back to the app before typing.
            GLib.timeout_add(160, self.type_emoji, char)

    def type_emoji(self, char):
        try:
            subprocess.Popen(['wtype', '--', char], start_new_session=True)
        except OSError:
            pass
        finally:
            self.release()
        return False

    def close(self):
        if self.window:
            self.window.destroy()
            self.window = None
            GLib.timeout_add(400, self.quit)

    def on_key(self, _window, event):
        key = Gdk.keyval_name(event.keyval) or ''
        shift = event.state & Gdk.ModifierType.SHIFT_MASK
        if key == 'Escape':
            if self.search.get_text():
                self.search.set_text('')
            else:
                self.close()
        elif key in ('Return', 'KP_Enter'):
            self.use(paste=not shift)
        elif key in ('Left', 'Right', 'Up', 'Down', 'Page_Up', 'Page_Down'):
            self.move({'Left': -1, 'Right': 1, 'Up': -COLUMNS, 'Down': COLUMNS,
                       'Page_Up': -COLUMNS * 4, 'Page_Down': COLUMNS * 4}[key])
        elif key in ('Tab', 'ISO_Left_Tab'):
            self.step_group(-1 if shift or key == 'ISO_Left_Tab' else 1)
        else:
            return False
        return True


if __name__ == '__main__':
    GLib.set_prgname('floral-emoji')
    sys.exit(Picker().run([sys.argv[0]]))
