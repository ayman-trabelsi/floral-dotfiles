#!/usr/bin/env python3
"""Floral app launcher (Super + Space): search, categories, favorites and frequently used apps.

    launcher.py            open, or close when already open
    launcher.py show|hide  open or close
    launcher.py --service  stay resident (floral-launcher.service), hidden until asked

The resident service listens on a socket so the key opens it instantly. Colors, corners,
focus ring and speeds come from design/launcher.css, which design/apply.py renders from the
theme tokens; the window reloads it live when the theme changes.
"""
import os
from pathlib import Path
import socket
import sys

SOCKET = Path(os.environ.get('XDG_RUNTIME_DIR') or f'/tmp/{os.getuid()}') / 'floral-launcher.sock'
COMMANDS = ('toggle', 'show', 'hide')


def send(command):
    """Hand the request to the running service. False when there is none."""
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(1)
            client.connect(str(SOCKET))
            client.sendall(command.encode())
        return True
    except OSError:
        return False


if __name__ == '__main__' and '--service' not in sys.argv[1:]:
    # Stay light: forward to the service before loading GTK.
    request = sys.argv[1] if len(sys.argv) > 1 else 'toggle'
    if request not in COMMANDS:
        sys.exit(f'usage: {Path(sys.argv[0]).name} [toggle|show|hide|--service]')
    if send(request):
        sys.exit(0)
    if request == 'hide':
        sys.exit(0)

import json  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402

import gi  # noqa: E402
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gdk, Gio, GLib, Gtk, Pango  # noqa: E402
try:
    gi.require_version('GtkLayerShell', '0.1')
    from gi.repository import GtkLayerShell
except (ValueError, ImportError):  # plain window, for headless previews
    GtkLayerShell = None

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / 'desktop'))
import apps as catalog  # noqa: E402
sys.path.insert(0, str(HERE.parent / 'calculator'))
import calc  # noqa: E402
from floral_paths import CONFIG  # noqa: E402

DEFAULTS = {'launcher_icon_size': 48, 'launcher_columns': 6, 'launcher_spacing': 12, 'transition_ms': 150}
SEARCH_TOOLS = CONFIG / 'hypr/scripts/launcher_tools.sh'
SIDEBAR_WIDTH = 210


def tokens(root=CONFIG):
    """Shipped launcher tokens, with personal overrides from dark-floral/design.json."""
    values = dict(DEFAULTS)
    for path in (root / 'design/design.json', root / 'dark-floral/design.json'):
        try:
            data = json.loads(path.read_text())
        except (OSError, ValueError):
            continue
        for key in DEFAULTS:
            if isinstance(data.get(key), int) and not isinstance(data.get(key), bool):
                values[key] = data[key]
    return values


def layout(width, height, design):
    """Panel size, columns and icon size for a monitor of width x height (logical pixels)."""
    icon = max(24, min(96, design['launcher_icon_size']))
    panel_w = max(480, min(1040, width - 64))
    panel_h = max(400, min(700, height - 120))
    sidebar = SIDEBAR_WIDTH if panel_w >= 720 else 0
    tile = max(124, int(icon * 2.6))
    columns = max(2, min(design['launcher_columns'], (panel_w - sidebar - 56) // tile))
    return {'width': panel_w, 'height': panel_h, 'icon': icon, 'columns': columns,
            'sidebar': sidebar > 0, 'spacing': max(0, min(40, design['launcher_spacing']))}


def load_apps():
    found = []
    for info in Gio.AppInfo.get_all():
        if not isinstance(info, Gio.DesktopAppInfo) or not info.should_show():
            continue
        found.append(catalog.App(
            id=info.get_id() or info.get_filename() or info.get_name(),
            name=info.get_display_name() or info.get_name() or '',
            generic=info.get_generic_name() or '',
            keywords=tuple(info.get_keywords() or ()),
            executable=info.get_executable() or '',
            categories=tuple(c for c in (info.get_categories() or '').split(';') if c),
            icon=info.get_icon(), info=info,
            commandline=info.get_commandline() or '',
            workdir=info.get_string('Path') or '',
            terminal=bool(info.has_key('Terminal') and info.get_boolean('Terminal')),
            filename=info.get_filename() or ''))
    return found


def focused_monitor():
    try:
        monitors = json.loads(subprocess.check_output(['hyprctl', 'monitors', '-j'], timeout=3))
        focused = next(m for m in monitors if m.get('focused'))
    except (OSError, ValueError, StopIteration, subprocess.SubprocessError):
        return None
    display = Gdk.Display.get_default()
    for index in range(display.get_n_monitors()):
        monitor = display.get_monitor(index)
        geometry = monitor.get_geometry()
        if (geometry.x, geometry.y) == (focused['x'], focused['y']):
            return monitor
    return None


class Launcher:
    def __init__(self):
        self.design = tokens()
        self.state = catalog.State()
        self.apps = load_apps()
        self.group = catalog.ALL[0]
        self.query = ''
        self.layout = layout(1280, 800, self.design)
        self.top = None          # the app Enter opens while searching
        self.answer = None       # the result when the search is a sum; Enter copies it
        self.files = []          # recent and home-folder files that match the search
        self.home_index = []     # files in Documents, Downloads… (built in the background)
        self.indexed = 0         # when home_index was last built
        self.style = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), self.style,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)
        self.css = CONFIG / 'design/launcher.css'
        self.reload_css()
        self.css_monitor = Gio.File.new_for_path(str(self.css)).monitor_file(Gio.FileMonitorFlags.NONE, None)
        self.css_monitor.connect('changed', lambda *_: GLib.timeout_add(120, self.reload_css))
        self.app_monitor = Gio.AppInfoMonitor.get()
        self.app_monitor.connect('changed', self.on_apps_changed)
        self.build()

    # ── Window ────────────────────────────────────────────────────────────
    def build(self):
        self.window = Gtk.Window(title='Launcher')
        self.window.set_name('launcher-window')
        self.window.set_decorated(False)
        self.window.set_app_paintable(True)
        visual = self.window.get_screen().get_rgba_visual()
        if visual:
            self.window.set_visual(visual)
        if GtkLayerShell and GtkLayerShell.is_supported():
            GtkLayerShell.init_for_window(self.window)
            GtkLayerShell.set_namespace(self.window, 'floral-launcher')
            GtkLayerShell.set_layer(self.window, GtkLayerShell.Layer.OVERLAY)
            for edge in (GtkLayerShell.Edge.TOP, GtkLayerShell.Edge.BOTTOM,
                         GtkLayerShell.Edge.LEFT, GtkLayerShell.Edge.RIGHT):
                GtkLayerShell.set_anchor(self.window, edge, True)
            GtkLayerShell.set_exclusive_zone(self.window, -1)
            GtkLayerShell.set_keyboard_mode(self.window, GtkLayerShell.KeyboardMode.EXCLUSIVE)
        self.window.connect('key-press-event', self.on_key)
        self.window.connect('delete-event', lambda *_: self.hide() or True)

        # A click outside the panel closes it; the panel swallows its own clicks.
        backdrop = Gtk.EventBox(name='launcher-backdrop')
        backdrop.connect('button-press-event', lambda *_: self.hide() or True)
        self.window.add(backdrop)
        holder = Gtk.EventBox(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        holder.connect('button-press-event', lambda *_: True)
        backdrop.add(holder)
        self.panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, name='launcher')
        holder.add(self.panel)

        header = Gtk.Box(name='launcher-header')
        self.entry = Gtk.SearchEntry(name='launcher-search', hexpand=True)
        self.entry.set_placeholder_text('Search apps')
        self.entry.connect('search-changed', self.on_search)
        self.entry.connect('activate', lambda *_: self.open_top())
        header.pack_start(self.entry, True, True, 0)
        self.panel.pack_start(header, False, False, 0)

        body = Gtk.Box(name='launcher-body', vexpand=True)
        self.panel.pack_start(body, True, True, 0)
        # hexpand set on purpose: the row labels would otherwise make the sidebar grab spare width.
        side_scroll = Gtk.ScrolledWindow(name='launcher-sidebar-scroll', hexpand=False)
        side_scroll.set_size_request(SIDEBAR_WIDTH, -1)
        side_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.sidebar = Gtk.ListBox(name='launcher-sidebar')
        self.sidebar.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.sidebar.connect('row-selected', self.on_category)
        side_scroll.add(self.sidebar)
        self.side_scroll = side_scroll
        body.pack_start(side_scroll, False, False, 0)

        self.stack = Gtk.Stack(name='launcher-stack', hexpand=True)
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_transition_duration(int(self.design['transition_ms'] * 1.5))
        self.stack.connect('notify::transition-running', self.drop_old_pages)
        body.pack_start(self.stack, True, True, 0)

        footer = Gtk.Box(name='launcher-footer')
        for keys, label in (('↑↓←→', 'move'), ('Enter', 'open'), ('Tab', 'category'),
                            ('Ctrl F', 'favorite'), ('Esc', 'close')):
            footer.pack_start(self.hint(keys, label), False, False, 0)
        footer.pack_end(self.hint('Super .', 'emoji'), False, False, 0)
        self.panel.pack_start(footer, False, False, 0)
        self.panel.show_all()
        backdrop.show_all()

    @staticmethod
    def hint(keys, label):
        box = Gtk.Box(spacing=6)
        box.get_style_context().add_class('launcher-hint')
        key = Gtk.Label(label=keys)
        key.get_style_context().add_class('launcher-key')
        box.pack_start(key, False, False, 0)
        box.pack_start(Gtk.Label(label=label), False, False, 0)
        return box

    def reload_css(self):
        try:
            self.style.load_from_path(str(self.css))
        except GLib.Error as error:
            print(f'launcher: {self.css}: {error.message}', file=sys.stderr)
        return False

    # ── Sidebar ───────────────────────────────────────────────────────────
    def fill_sidebar(self):
        self.filling = True
        for row in self.sidebar.get_children():
            self.sidebar.remove(row)
        selected = None
        for key, label, icon, count in catalog.sidebar(self.apps, self.state):
            row = Gtk.ListBoxRow()
            row.group = key
            row.get_style_context().add_class('launcher-category')
            box = Gtk.Box(spacing=10)
            image = Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.MENU)
            image.set_pixel_size(16)
            box.pack_start(image, False, False, 0)
            box.pack_start(Gtk.Label(label=label, xalign=0, hexpand=True,
                                     ellipsize=Pango.EllipsizeMode.END), True, True, 0)
            number = Gtk.Label(label=str(count))
            number.get_style_context().add_class('launcher-count')
            box.pack_end(number, False, False, 0)
            row.add(box)
            self.sidebar.add(row)
            if key == self.group:
                selected = row
        self.sidebar.show_all()
        if selected is None:
            self.group = catalog.ALL[0]
            selected = self.sidebar.get_row_at_index(0)
        self.sidebar.select_row(selected)
        self.filling = False

    def on_category(self, _listbox, row):
        if row is None or getattr(self, 'filling', False):
            return
        changed = row.group != self.group
        self.group = row.group
        if self.query:
            self.entry.set_text('')  # picking a category leaves the search
        elif changed:
            self.show_page()

    def step_category(self, offset):
        rows = self.sidebar.get_children()
        current = self.sidebar.get_selected_row()
        index = rows.index(current) if current in rows else 0
        row = rows[(index + offset) % len(rows)]
        self.sidebar.select_row(row)
        self.on_category(self.sidebar, row)

    # ── Pages ─────────────────────────────────────────────────────────────
    def sections(self):
        if self.query:
            found = catalog.search(self.apps, self.state, self.query)
            self.top = found[0] if found else None
            return [(f'Results for “{self.query.strip()}”', found)] if found else []
        self.top = None
        if self.group == catalog.ALL[0]:
            shown = catalog.visible(self.apps, self.state)
            frequent = catalog.frequent(shown, self.state)
            return ([('Frequently used', frequent)] if frequent else []) + [('All apps', shown)]
        label = next((r[1] for r in catalog.sidebar(self.apps, self.state) if r[0] == self.group), '')
        return [(label, catalog.in_group(self.apps, self.state, self.group))]

    def show_page(self, enter=False):
        page = Gtk.ScrolledWindow()
        page.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        page.get_style_context().add_class('launcher-page')
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        content.get_style_context().add_class('launcher-content')
        page.add(content)
        self.grids = []
        sections = self.sections()
        if self.answer is not None:
            content.pack_start(self.answer_card(), False, False, 0)
        for title, items in sections:
            heading = Gtk.Label(label=title, xalign=0)
            heading.get_style_context().add_class('launcher-heading')
            content.pack_start(heading, False, False, 0)
            content.pack_start(self.grid(items), False, False, 0)
        if self.files:
            heading = Gtk.Label(label='Files', xalign=0)
            heading.get_style_context().add_class('launcher-heading')
            content.pack_start(heading, False, False, 0)
            content.pack_start(self.file_grid(), False, False, 0)
        if not sections and self.answer is None and not self.files:
            content.pack_start(self.empty(), True, True, 0)
        page.show_all()
        context = page.get_style_context()
        # Tiles rise in, row by row; on open and on every category or search change.
        context.add_class('launcher-enter')
        if enter:
            context.add_class('launcher-open')
        old = self.stack.get_visible_child()
        self.stack.add(page)
        self.stack.set_visible_child(page)
        if old is None or not self.window.get_visible():
            self.drop_old_pages()
        if self.top is not None and self.grids:
            self.grids[0].get_child_at_index(0).get_style_context().add_class('launcher-top')

    def drop_old_pages(self, *_):
        if self.stack.get_transition_running():
            return
        visible = self.stack.get_visible_child()
        for child in self.stack.get_children():
            if child is not visible:
                self.stack.remove(child)
                child.destroy()

    def grid(self, items):
        grid = Gtk.FlowBox(homogeneous=True, valign=Gtk.Align.START)
        grid.get_style_context().add_class('launcher-grid')
        grid.set_selection_mode(Gtk.SelectionMode.NONE)
        grid.set_activate_on_single_click(True)
        columns = self.layout['columns']
        grid.set_min_children_per_line(columns)
        grid.set_max_children_per_line(columns)
        grid.set_row_spacing(self.layout['spacing'] // 2)
        grid.set_column_spacing(self.layout['spacing'] // 2)
        grid.connect('child-activated', lambda _g, child: self.launch(child.app))
        for index, app in enumerate(items):
            grid.add(self.tile(app, index // columns))
        self.grids.append(grid)
        return grid

    def tile(self, app, row):
        child = Gtk.FlowBoxChild()
        child.app = app
        context = child.get_style_context()
        context.add_class('launcher-tile')
        context.add_class(f'row-{min(row, 5)}')
        if app.id in self.state.favorites:
            context.add_class('favorite')
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=self.layout['spacing'] // 2)
        image = Gtk.Image()
        if app.icon is not None:
            image.set_from_gicon(app.icon, Gtk.IconSize.DIALOG)
        else:
            image.set_from_icon_name('application-x-executable', Gtk.IconSize.DIALOG)
        image.set_pixel_size(self.layout['icon'])
        box.pack_start(image, False, False, 0)
        label = Gtk.Label(label=app.name, justify=Gtk.Justification.CENTER, wrap=True,
                          lines=2, max_width_chars=14, ellipsize=Pango.EllipsizeMode.END)
        label.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        box.pack_start(label, False, False, 0)
        child.set_tooltip_text(app.generic or app.name)
        events = Gtk.EventBox()  # catches the right-click for the tile's menu
        events.add(box)
        child.add(events)
        events.connect('button-press-event', self.on_tile_click, app)
        return child

    def recent_files(self):
        """(name, folder, modified, uri) for local files GTK apps have opened lately."""
        files = []
        for item in Gtk.RecentManager.get_default().get_items():
            if not item.is_local() or not item.exists():
                continue
            path = Path(GLib.filename_from_uri(item.get_uri())[0])
            folder = str(path.parent).replace(str(Path.home()), '~', 1)
            files.append((item.get_display_name() or path.name, folder, item.get_modified(), item.get_uri()))
        return files

    def file_grid(self):
        grid = Gtk.FlowBox(homogeneous=True, valign=Gtk.Align.START)
        grid.get_style_context().add_class('launcher-files')
        grid.set_selection_mode(Gtk.SelectionMode.NONE)
        grid.set_activate_on_single_click(True)
        grid.set_min_children_per_line(2)
        grid.set_max_children_per_line(2)
        grid.set_column_spacing(self.layout['spacing'] // 2)
        grid.connect('child-activated', lambda _g, child: self.open_file(child.uri))
        for name, folder, uri in self.files:
            child = Gtk.FlowBoxChild()
            child.uri = uri
            child.get_style_context().add_class('launcher-file')
            box = Gtk.Box(spacing=12)
            content_type, _uncertain = Gio.content_type_guess(name, None)
            image = Gtk.Image.new_from_gicon(Gio.content_type_get_icon(content_type), Gtk.IconSize.DND)
            image.set_pixel_size(32)
            box.pack_start(image, False, False, 0)
            words = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
            title = Gtk.Label(label=name, xalign=0, ellipsize=Pango.EllipsizeMode.MIDDLE)
            where = Gtk.Label(label=folder, xalign=0, ellipsize=Pango.EllipsizeMode.START)
            where.get_style_context().add_class('launcher-file-folder')
            words.pack_start(title, False, False, 0)
            words.pack_start(where, False, False, 0)
            box.pack_start(words, True, True, 0)
            child.add(box)
            child.set_tooltip_text(f'{folder}/{name}')
            grid.add(child)
        return grid

    def open_file(self, uri):
        self.hide()
        try:
            Gio.AppInfo.launch_default_for_uri(uri, Gdk.Display.get_default().get_app_launch_context())
        except GLib.Error as error:
            print(f'launcher: {uri}: {error.message}', file=sys.stderr)

    def answer_card(self):
        """The sum's answer above the apps: click it or press Enter to copy."""
        card = Gtk.Button()
        card.set_relief(Gtk.ReliefStyle.NONE)
        card.get_style_context().add_class('launcher-answer')
        card.connect('clicked', lambda *_: self.copy_answer())
        box = Gtk.Box(spacing=16)
        icon = Gtk.Image.new_from_icon_name('accessories-calculator', Gtk.IconSize.DIALOG)
        icon.set_pixel_size(40)
        box.pack_start(icon, False, False, 0)
        words = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
        expression = Gtk.Label(label=self.query.strip().removeprefix('='), xalign=0,
                               ellipsize=Pango.EllipsizeMode.END)
        expression.get_style_context().add_class('launcher-answer-sum')
        result = Gtk.Label(label=f'= {self.answer}', xalign=0, ellipsize=Pango.EllipsizeMode.START)
        result.get_style_context().add_class('launcher-answer-result')
        words.pack_start(expression, False, False, 0)
        words.pack_start(result, False, False, 0)
        box.pack_start(words, True, True, 0)
        hint = self.hint('Enter', 'copy')
        hint.set_valign(Gtk.Align.CENTER)
        box.pack_end(hint, False, False, 0)
        card.add(box)
        return card

    def copy_answer(self):
        if self.answer is None:
            return
        calc.remember(self.query.strip().removeprefix('='), self.answer)
        try:
            subprocess.run(['wl-copy', '--', self.answer], timeout=5, check=False)
        except (OSError, subprocess.SubprocessError):
            pass
        self.hide()

    def empty(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8,
                      valign=Gtk.Align.CENTER, halign=Gtk.Align.CENTER)
        box.get_style_context().add_class('launcher-empty')
        image = Gtk.Image.new_from_icon_name('system-search-symbolic', Gtk.IconSize.DIALOG)
        box.pack_start(image, False, False, 0)
        if self.query:
            title, detail = f'No apps match “{self.query.strip()}”', 'Press Enter to look further, or try fewer words'
        else:
            title, detail = 'Nothing here yet', 'Right-click an app and add it to Favorites'
        heading = Gtk.Label(label=title)
        heading.get_style_context().add_class('launcher-empty-title')
        box.pack_start(heading, False, False, 0)
        box.pack_start(Gtk.Label(label=detail), False, False, 0)
        return box

    # ── Actions ───────────────────────────────────────────────────────────
    def launch(self, app):
        self.hide()
        self.state.launched(app.id)
        command, cwd = catalog.launch_command(app, bool(shutil.which('uwsm')))
        if command:
            subprocess.Popen(command, cwd=cwd, start_new_session=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            context = Gdk.Display.get_default().get_app_launch_context()
            try:
                app.info.launch([], context)
            except GLib.Error as error:
                print(f'launcher: {app.id}: {error.message}', file=sys.stderr)

    def open_top(self):
        if self.answer is not None:
            self.copy_answer()
        elif self.top is not None:
            self.launch(self.top)
        elif self.files:
            self.open_file(self.files[0][2])
        elif self.query.strip():
            text = self.query.strip()
            self.hide()
            subprocess.Popen([str(SEARCH_TOOLS), 'search', text], start_new_session=True)
        elif self.grids and self.grids[0].get_child_at_index(0):
            self.grids[0].get_child_at_index(0).grab_focus()

    def focused_app(self):
        widget = self.window.get_focus()
        while widget is not None and not hasattr(widget, 'app'):
            widget = widget.get_parent()
        if widget is not None:
            return widget.app
        return self.top

    def toggle(self, name, app):
        self.state.toggle(name, app.id)
        self.fill_sidebar()
        self.show_page()

    def on_tile_click(self, _widget, event, app):
        if event.button != Gdk.BUTTON_SECONDARY:
            return False
        menu = Gtk.Menu()
        menu.get_style_context().add_class('launcher-menu')
        favorite = app.id in self.state.favorites
        hidden = app.id in self.state.hidden
        for label, action in (('Open', lambda *_: self.launch(app)),
                              ('Remove from favorites' if favorite else 'Add to favorites',
                               lambda *_: self.toggle('favorites', app)),
                              ('Show in launcher' if hidden else 'Hide from launcher',
                               lambda *_: self.toggle('hidden', app))):
            item = Gtk.MenuItem(label=label)
            item.connect('activate', action)
            menu.append(item)
        menu.show_all()
        menu.attach_to_widget(self.window, None)
        menu.popup_at_pointer(event)
        return True

    def on_search(self, entry):
        self.query = entry.get_text()
        self.answer = calc.evaluate(self.query) if calc.looks_like_sum(self.query) else None
        self.files = (catalog.match_files(self.recent_files() + self.home_index, self.query)
                      if self.query.strip() else [])
        self.sidebar.get_style_context().remove_class('searching')
        if self.query.strip():
            self.sidebar.get_style_context().add_class('searching')
        self.show_page()

    def on_key(self, _window, event):
        key = event.keyval
        state = event.state & Gtk.accelerator_get_default_mod_mask()
        ctrl = state & Gdk.ModifierType.CONTROL_MASK
        if key == Gdk.KEY_Escape:
            if self.entry.get_text():
                self.entry.set_text('')
                self.entry.grab_focus()
            else:
                self.hide()
            return True
        if key in (Gdk.KEY_Tab, Gdk.KEY_ISO_Left_Tab) and not ctrl:
            self.step_category(-1 if key == Gdk.KEY_ISO_Left_Tab or state & Gdk.ModifierType.SHIFT_MASK else 1)
            return True
        if ctrl and key in (Gdk.KEY_f, Gdk.KEY_F):
            app = self.focused_app()
            if app is not None:
                self.toggle('favorites', app)
            return True
        focus = self.window.get_focus()
        if focus is self.entry and key == Gdk.KEY_Down:
            if self.grids and self.grids[0].get_child_at_index(0):
                self.grids[0].get_child_at_index(0).grab_focus()
            return True
        if focus is not self.entry and not ctrl and (event.string or '').isprintable() and event.string:
            # Typing anywhere searches.
            self.entry.grab_focus_without_selecting()
            self.entry.set_position(-1)
            return self.entry.event(event)
        if focus is not self.entry and key == Gdk.KEY_BackSpace:
            self.entry.grab_focus_without_selecting()
            return self.entry.event(event)
        return False

    def on_apps_changed(self, *_):
        self.apps = load_apps()
        if self.window.get_visible():
            self.fill_sidebar()
            self.show_page()

    # ── Show and hide ─────────────────────────────────────────────────────
    def show(self):
        if self.window.get_visible():
            return
        monitor = focused_monitor()
        if monitor is None:
            display = Gdk.Display.get_default()
            monitor = display.get_primary_monitor() or display.get_monitor(0)
        if monitor is not None:
            if GtkLayerShell and GtkLayerShell.is_supported():
                GtkLayerShell.set_monitor(self.window, monitor)
            geometry = monitor.get_geometry()
            self.layout = layout(geometry.width, geometry.height, self.design)
        self.panel.set_size_request(self.layout['width'], self.layout['height'])
        self.side_scroll.set_visible(self.layout['sidebar'])
        self.group, self.query = catalog.ALL[0], ''
        self.entry.set_text('')
        self.sidebar.get_style_context().remove_class('searching')
        self.fill_sidebar()
        self.show_page(enter=True)
        self.index_home()
        if not (GtkLayerShell and GtkLayerShell.is_supported()):
            self.window.set_default_size(self.layout['width'] + 160, self.layout['height'] + 160)
        self.window.show()
        self.entry.grab_focus()

    def index_home(self):
        """Rebuild the home-folder file list in the background, at most once a minute."""
        if time.monotonic() - self.indexed < 60 and self.indexed:
            return
        self.indexed = time.monotonic()
        folders = [GLib.get_user_special_dir(d) for d in (
            GLib.UserDirectory.DIRECTORY_DESKTOP, GLib.UserDirectory.DIRECTORY_DOCUMENTS,
            GLib.UserDirectory.DIRECTORY_DOWNLOAD, GLib.UserDirectory.DIRECTORY_MUSIC,
            GLib.UserDirectory.DIRECTORY_PICTURES, GLib.UserDirectory.DIRECTORY_VIDEOS)]
        folders = [f for f in folders if f]

        def work():
            files = catalog.home_files(folders)
            GLib.idle_add(lambda: setattr(self, 'home_index', files) and False)
        threading.Thread(target=work, daemon=True).start()

    def hide(self):
        if self.window.get_visible():
            self.window.hide()

    def command(self, request):
        {'toggle': lambda: self.hide() if self.window.get_visible() else self.show(),
         'show': self.show, 'hide': self.hide}.get(request, lambda: None)()


def serve(launcher):
    try:
        SOCKET.unlink()
    except FileNotFoundError:
        pass
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(str(SOCKET))
    os.chmod(SOCKET, 0o600)
    server.listen(4)

    def accept(*_):
        connection, _ = server.accept()
        with connection:
            connection.settimeout(1)
            try:
                request = connection.recv(64).decode(errors='ignore').strip()
            except OSError:
                request = ''
        launcher.command(request)
        return True

    GLib.io_add_watch(server.fileno(), GLib.IO_IN, accept)
    return server


def main():
    resident = '--service' in sys.argv[1:]
    launcher = Launcher()
    server = serve(launcher)
    if not resident:
        # Started by the key with no service running: show now, quit when closed.
        launcher.window.connect('hide', lambda *_: Gtk.main_quit())
        launcher.show()
    try:
        Gtk.main()
    finally:
        server.close()
        try:
            SOCKET.unlink()
        except FileNotFoundError:
            pass


if __name__ == '__main__':
    main()
