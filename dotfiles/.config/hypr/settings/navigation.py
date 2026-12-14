"""Search and keyboard navigation for the native GTK settings panel."""
import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gtk, Gdk, GLib
from settings_search import find_settings


class SettingsNavigation:
    def build_search(self, search_parent, parent):
        self.search = Gtk.SearchEntry()
        self.search.set_placeholder_text('Search settings…')
        self.search.set_tooltip_text('Search all settings (Ctrl+F)')
        self.search.get_accessible().set_name('Search settings')
        self.search.get_style_context().add_class('settings-search')
        self.search.connect('search-changed', self.search_changed)
        self.search.connect('activate', self.activate_first_result)
        self.search.connect('stop-search', lambda *_: self.escape_search())
        self.search.connect('key-press-event', self.search_key)
        search_parent.pack_start(self.search, False, False, 0)
        self.page_stack = Gtk.Stack()
        self.page_stack.set_transition_type(Gtk.StackTransitionType.NONE)
        parent.pack_start(self.page_stack, True, True, 0)
        self.results = Gtk.ListBox()
        self.results.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.results.get_accessible().set_name('Settings search results')
        self.results.get_style_context().add_class('settings-results')
        self.results.connect('row-activated', self.open_result)
        results_scroll = Gtk.ScrolledWindow()
        results_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        results_scroll.add(self.results)
        self.page_stack.add_named(results_scroll, 'search')
        self.last_query = None
        self.focus_target = None
        self.row_controls = {}

    def search_changed(self, *_):
        query = self.search.get_text().strip()
        if query == self.last_query:
            return
        self.last_query = query
        for row in self.results.get_children():
            row.destroy()
        if not query:
            self.page_stack.set_visible_child_name('page')
            return
        for page, title in find_settings(query):
            row = Gtk.ListBoxRow()
            row.destination = (page, title)
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
            box.pack_start(Gtk.Label(label=title, xalign=0), False, False, 0)
            caption = Gtk.Label(label=page, xalign=0)
            caption.get_style_context().add_class('muted')
            box.pack_start(caption, False, False, 0)
            row.add(box)
            row.get_accessible().set_name(f'{title}, {page}')
            self.results.add(row)
        if not self.results.get_children():
            empty = Gtk.ListBoxRow()
            empty.set_selectable(False)
            empty.set_activatable(False)
            empty.set_can_focus(False)
            label = Gtk.Label(label='No settings found. Try “sound” or “wallpaper”.', xalign=0)
            label.set_line_wrap(True)
            label.get_style_context().add_class('muted')
            empty.add(label)
            self.results.add(empty)
        self.results.show_all()
        self.page_stack.set_visible_child_name('search')
        first = self.results.get_row_at_index(0)
        if first.get_selectable():
            self.results.select_row(first)

    def activate_first_result(self, *_):
        # SearchEntry's delayed search-changed may not have run before Enter.
        self.search_changed()
        row = self.results.get_selected_row()
        if self.search.get_text().strip() and row is not None:
            self.open_result(self.results, row)

    def open_result(self, _, row):
        if not hasattr(row, 'destination'):
            return
        page, title = row.destination
        self.select(page)
        self.focus_target = title
        self.nav[page].grab_focus()

    def search_key(self, _, event):
        if event.keyval == Gdk.KEY_Down and self.search.get_text().strip():
            self.search_changed()
            row = self.results.get_selected_row()
            if row is not None:
                row.grab_focus()
                return True
        return False

    def nav_key(self, button, event):
        buttons = list(self.nav.values())
        index = buttons.index(button)
        if event.keyval in (Gdk.KEY_Down, Gdk.KEY_Up, Gdk.KEY_Home, Gdk.KEY_End):
            target = {Gdk.KEY_Down: (index + 1) % len(buttons),
                      Gdk.KEY_Up: (index - 1) % len(buttons),
                      Gdk.KEY_Home: 0, Gdk.KEY_End: len(buttons) - 1}[event.keyval]
            buttons[target].grab_focus()
            buttons[target].clicked()
            return True
        return False

    def on_key(self, _, event):
        control = bool(event.state & Gdk.ModifierType.CONTROL_MASK)
        if control and event.keyval in (Gdk.KEY_f, Gdk.KEY_F):
            self.search.grab_focus()
            self.search.select_region(0, -1)
            return True
        if event.keyval == Gdk.KEY_F5:
            self.select(self.page)
            return True
        if event.keyval == Gdk.KEY_Escape:
            self.escape_search()
            return True
        return False

    def escape_search(self):
        if self.search.get_text():
            self.search.set_text('')
            self.search_changed()
            self.nav[self.page].grab_focus()
        else:
            self.window.close()

    def focus_search_target(self):
        target, self.focus_target = self.focus_target, None
        if target and not self.search.get_text().strip():
            control = self.row_controls.get(target)
            if control is not None:
                control.child_focus(Gtk.DirectionType.TAB_FORWARD)
                if control.get_can_focus():
                    control.grab_focus()
            else:
                self.content.child_focus(Gtk.DirectionType.TAB_FORWARD)
        return GLib.SOURCE_REMOVE
