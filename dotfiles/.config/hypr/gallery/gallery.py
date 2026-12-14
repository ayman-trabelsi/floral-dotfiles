#!/usr/bin/env python3
"""Floral gallery: pick a theme, a wallpaper or a top bar layout with big previews.

    gallery.py              open on Themes (Super + Shift + T)
    gallery.py wallpapers   open on Wallpapers (Super + Shift + W)
    gallery.py bars         open on Bars, the top bar layouts (Super + Shift + B)
    gallery.py new          make a new theme (also the last card on Themes)
    gallery.py edit SLUG    change one of your own themes (also E on its card)

Themes show each palette over its own wallpaper, as a small desktop. Moving over a
wallpaper shows it on the desktop right away; Enter keeps it, Esc puts the old one back.
Colors, corners and speeds come from design/gallery.css (rendered by design/apply.py).
"""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
gi.require_version('GdkPixbuf', '2.0')
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, Pango  # noqa: E402
try:
    gi.require_version('GtkLayerShell', '0.1')
    from gi.repository import GtkLayerShell
except (ValueError, ImportError):  # plain window, for headless previews
    GtkLayerShell = None

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / 'desktop'))
from floral_paths import CONFIG  # noqa: E402
import bar  # noqa: E402  (top bar layouts)
sys.path.insert(0, str(HERE))

THEMES = CONFIG / 'themes'
IMAGE_TYPES = ('.jpg', '.jpeg', '.png', '.webp')
CACHE = Path(os.environ.get('XDG_CACHE_HOME') or Path.home() / '.cache') / 'floral/gallery'
SWITCH_DELAY_MS = 260  # the layer's fade-out, so the cross-fade snapshot is the desktop
PREVIEW_DELAY_MS = 260
CARD = (288, 162)
THUMB = (208, 117)
PAGES = ('themes', 'wallpapers', 'bars')


def wallpaper_folders(home=None):
    """Floral's wallpapers, then the usual personal folders that exist."""
    home = Path(home or Path.home())
    folders = [CONFIG / 'wallpapers', home / 'Pictures/Wallpapers', home / 'Pictures/wallpapers',
               home / 'Pictures/Wallpaper']
    seen, found = set(), []
    for folder in folders:
        try:
            key = folder.resolve()
        except OSError:
            continue
        if folder.is_dir() and key not in seen:
            seen.add(key)
            found.append(folder)
    return found


def list_wallpapers(folders):
    images = []
    for folder in folders:
        try:
            entries = sorted(folder.iterdir(), key=lambda p: p.name.casefold())
        except OSError:
            continue
        images += [p for p in entries if p.suffix.lower() in IMAGE_TYPES and p.is_file()]
    return images


def palette(slug):
    colors = {}
    try:
        text = (THEMES / slug / 'colors.conf').read_text()
    except OSError:
        return colors
    for line in text.splitlines():
        key, sep, value = line.partition('=')
        if sep and re.fullmatch(r'#[0-9a-fA-F]{6}', value.strip()):
            colors[key.strip()] = value.strip()
    return colors


def current_wallpaper():
    text = ''
    try:
        text = (CONFIG / 'hypr/hyprpaper.conf').read_text()
    except OSError:
        pass
    match = re.search(r'(?m)^\s*(?:path\s*=|wallpaper\s*=\s*[^,]*,)\s*(.+?)\s*$', text)
    if match:
        path = Path(match[1].split(',')[0].strip()).expanduser()
        if path.is_file():
            return path
    return None


def theme_wallpaper(slug):
    for folder in (THEMES / slug, CONFIG / 'wallpapers'):
        for suffix in IMAGE_TYPES:
            path = folder / (('wallpaper' if folder.name == slug else slug) + suffix)
            if path.is_file():
                return path
    return current_wallpaper() if slug == 'adaptive' else None


def list_themes():
    themes = []
    if not THEMES.is_dir():
        return themes
    for folder in sorted(THEMES.iterdir()):
        try:
            data = json.loads((folder / 'theme.json').read_text())
        except (OSError, ValueError):
            continue
        colors = palette(folder.name)
        if data.get('mode', 'dark') != 'dark' or not {'bg', 'surface', 'overlay', 'fg', 'accent1'} <= set(colors):
            continue
        themes.append(dict(slug=folder.name, name=data.get('name', folder.name), personal=bool(data.get('personal')),
                           description=data.get('description', ''), colors=colors,
                           wallpaper=theme_wallpaper(folder.name)))
    return themes


def current_theme():
    try:
        return (THEMES / '.current').read_text().strip()
    except OSError:
        return ''


def thumbnail(path, width, height):
    """A cover-cropped picture of path, cached by size and modification time."""
    try:
        stamp = path.stat().st_mtime_ns
    except OSError:
        return None
    key = hashlib.sha1(f'{path.resolve()}:{stamp}:{width}x{height}'.encode()).hexdigest()
    cached = CACHE / f'{key}.png'
    try:
        if cached.is_file():
            return GdkPixbuf.Pixbuf.new_from_file(str(cached))
        source = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(path), width * 2, -1, True)
        scale = max(width * 2 / source.get_width(), height * 2 / source.get_height())
        scaled = source.scale_simple(max(1, round(source.get_width() * scale)),
                                     max(1, round(source.get_height() * scale)), GdkPixbuf.InterpType.BILINEAR)
        x = (scaled.get_width() - width * 2) // 2
        y = (scaled.get_height() - height * 2) // 2
        picture = scaled.new_subpixbuf(max(0, x), max(0, y), width * 2, height * 2).copy()
        CACHE.mkdir(parents=True, exist_ok=True)
        picture.savev(str(cached), 'png', [], [])
        return picture
    except (GLib.Error, OSError):
        return None


def rgba(color, alpha=1.0):
    value = Gdk.RGBA()
    value.parse(color)
    return value.red, value.green, value.blue, alpha


def rounded(cr, x, y, width, height, radius):
    radius = min(radius, width / 2, height / 2)
    cr.new_sub_path()
    cr.arc(x + width - radius, y + radius, radius, -math.pi / 2, 0)
    cr.arc(x + width - radius, y + height - radius, radius, 0, math.pi / 2)
    cr.arc(x + radius, y + height - radius, radius, math.pi / 2, math.pi)
    cr.arc(x + radius, y + radius, radius, math.pi, 3 * math.pi / 2)
    cr.close_path()


def paint_picture(cr, pixbuf, width, height, fallback):
    if pixbuf is None:
        cr.set_source_rgba(*rgba(fallback))
        cr.paint()
        return
    cr.save()
    cr.scale(width / pixbuf.get_width(), height / pixbuf.get_height())
    Gdk.cairo_set_source_pixbuf(cr, pixbuf, 0, 0)
    cr.paint()
    cr.restore()


def paint_desktop(cr, width, height, colors, radius):
    """A tiny desktop in the theme's colors: top bar, a window and an accent button."""
    surface, overlay, accent = colors['surface'], colors['overlay'], colors['accent1']
    rounded(cr, 10, 8, width - 20, 14, 7)
    cr.set_source_rgba(*rgba(colors['bg'], 0.85))
    cr.fill()
    for index, color in enumerate((accent, colors.get('accent2', accent), colors.get('accent3', overlay))):
        cr.arc(22 + index * 11, 15, 3, 0, 2 * math.pi)
        cr.set_source_rgba(*rgba(color))
        cr.fill()
    x, y, w, h = width * 0.2, 36, width * 0.6, height - 58
    rounded(cr, x, y, w, h, radius)
    cr.set_source_rgba(*rgba(surface, 0.92))
    cr.fill_preserve()
    cr.set_source_rgba(*rgba(accent, 0.9))
    cr.set_line_width(1.5)
    cr.stroke()
    rounded(cr, x + 10, y + 12, w * 0.45, 8, 4)
    cr.set_source_rgba(*rgba(colors['fg'], 0.8))
    cr.fill()
    rounded(cr, x + 10, y + 26, w - 20, 6, 3)
    cr.set_source_rgba(*rgba(overlay))
    cr.fill()
    rounded(cr, x + 10, y + 38, w * 0.6, 6, 3)
    cr.set_source_rgba(*rgba(overlay))
    cr.fill()
    rounded(cr, x + w - 58, y + h - 26, 48, 16, 8)
    cr.set_source_rgba(*rgba(accent))
    cr.fill()


def paint_bar_layout(cr, width, height, layout, colors, radius):
    """A tiny desktop showing one top bar layout in the active theme's colors."""
    bg, fg, accent = colors.get('bg', '#101010'), colors.get('fg', '#eeeeee'), colors.get('accent1', '#d98279')
    surface = colors.get('surface', bg)
    shade = colors.get('overlay', surface)  # bar pieces: a step lighter than the windows

    def island(x, y, w, h, alpha=0.95, r=6):
        rounded(cr, x, y, w, h, r)
        cr.set_source_rgba(*rgba(shade, alpha))
        cr.fill()

    def dots(x, y, count=3):
        for index in range(count):
            cr.arc(x + index * 9, y, 2.6 if index else 3.2, 0, 2 * math.pi)
            cr.set_source_rgba(*rgba(accent if index == 0 else fg, 1 if index == 0 else 0.45))
            cr.fill()

    def text(x, y, w, alpha=0.75):
        rounded(cr, x, y - 2.5, w, 5, 2.5)
        cr.set_source_rgba(*rgba(fg, alpha))
        cr.fill()

    top, left = 30, 14  # where the window starts
    if layout == 'islands':
        island(8, 7, 44, 16); dots(18, 15)
        island(56, 7, 52, 16); text(64, 15, 36, 0.5)
        island(width / 2 - 24, 7, 48, 16); text(width / 2 - 14, 15, 28)
        island(width - 96, 7, 46, 16); text(width - 88, 15, 30, 0.5)
        island(width - 46, 7, 38, 16); text(width - 38, 15, 22, 0.5)
    elif layout in ('solid', 'workstation'):
        cr.rectangle(0, 0, width, 22)
        cr.set_source_rgba(*rgba(shade, 0.96))
        cr.fill()
        dots(12, 11)
        text(width / 2 - 14, 11, 28)
        if layout == 'workstation':
            text(42, 11, 60, 0.4)
            for index in range(6):
                text(width - 112 + index * 17, 11, 12, 0.55)
        else:
            text(width - 60, 11, 48, 0.5)
        top = 26
    elif layout == 'pill':
        island(width / 2 - 70, 7, 140, 16, 0.95, 8)
        dots(width / 2 - 58, 15)
        text(width / 2 - 26, 15, 26)
        text(width / 2 + 8, 15, 50, 0.5)
    elif layout == 'minimal':
        island(8, 7, 40, 16); dots(18, 15)
        island(width - 54, 7, 46, 16); text(width - 46, 15, 30)
    elif layout == 'sidebar':
        island(6, 8, 20, height - 16, 0.95, 7)
        for index in range(3):
            cr.arc(16, 22 + index * 9, 2.6 if index else 3.2, 0, 2 * math.pi)
            cr.set_source_rgba(*rgba(accent if index == 0 else fg, 1 if index == 0 else 0.45))
            cr.fill()
        text(11, height / 2 - 4, 10); text(11, height / 2 + 4, 10)
        text(11, height - 24, 10, 0.5)
        top, left = 10, 34
    x, y, w, h = left, top, width - left - 14, height - top - 10
    rounded(cr, x, y, w, h, radius)
    cr.set_source_rgba(*rgba(surface, 0.9))
    cr.fill_preserve()
    cr.set_source_rgba(*rgba(accent, 0.8))
    cr.set_line_width(1.2)
    cr.stroke()
    text(x + 12, y + 14, w * 0.4, 0.7)
    text(x + 12, y + 26, w * 0.7, 0.25)
    text(x + 12, y + 36, w * 0.55, 0.25)


class Gallery(Gtk.Application):
    def __init__(self, page, editing=None):
        super().__init__(application_id='local.floral.Gallery', flags=Gio.ApplicationFlags.NON_UNIQUE)
        self.start_page = page
        self.start_editing = editing
        self.original = current_wallpaper()
        self.previewing = None
        self.preview_timer = 0
        self.bar_picture = None
        self.connect('activate', self.on_activate)

    # ── Window ──────────────────────────────────────────────────────────
    def on_activate(self, _):
        self.style = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), self.style,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)
        try:
            self.style.load_from_path(str(CONFIG / 'design/gallery.css'))
        except GLib.Error as error:
            print('gallery: style skipped:', error.message, file=sys.stderr)
        self.window = Gtk.ApplicationWindow(application=self, title='Floral gallery')
        self.window.set_name('floral-gallery')
        visual = self.window.get_screen().get_rgba_visual()
        if visual:
            self.window.set_visual(visual)
        self.window.set_app_paintable(True)
        if GtkLayerShell is not None and GtkLayerShell.is_supported():
            GtkLayerShell.init_for_window(self.window)
            GtkLayerShell.set_layer(self.window, GtkLayerShell.Layer.OVERLAY)
            GtkLayerShell.set_namespace(self.window, 'floral-gallery')
            GtkLayerShell.set_keyboard_mode(self.window, GtkLayerShell.KeyboardMode.EXCLUSIVE)
        else:
            self.window.set_decorated(False)
        self.window.set_default_size(1000, 640)
        self.window.connect('key-press-event', self.on_key)

        panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        panel.get_style_context().add_class('gallery')
        panel.set_size_request(1000, 640)
        self.window.add(panel)

        header = Gtk.Box(spacing=12)
        header.get_style_context().add_class('gallery-header')
        title = Gtk.Label(label='Gallery', xalign=0)
        title.get_style_context().add_class('gallery-title')
        header.pack_start(title, False, False, 0)
        tabs = Gtk.Box()
        tabs.get_style_context().add_class('gallery-tabs')
        self.tab_buttons = {}
        for name, label in (('themes', 'Themes'), ('wallpapers', 'Wallpapers'), ('bars', 'Bars')):
            button = Gtk.ToggleButton(label=label)
            button.set_can_focus(False)
            button.connect('toggled', self.on_tab, name)
            tabs.pack_start(button, False, False, 0)
            self.tab_buttons[name] = button
        header.set_center_widget(tabs)
        self.status = Gtk.Label(xalign=1)
        self.status.get_style_context().add_class('gallery-status')
        self.status.set_ellipsize(Pango.EllipsizeMode.START)
        header.pack_end(self.status, False, False, 0)
        panel.pack_start(header, False, False, 0)

        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_transition_duration(self.motion())
        self.stack.add_named(self.build_themes(), 'themes')
        self.stack.add_named(self.build_wallpapers(), 'wallpapers')
        self.stack.add_named(self.build_bars(), 'bars')
        self.maker = None  # the New theme page, built when first opened
        panel.pack_start(self.stack, True, True, 0)
        self.title = title
        self.tabs = tabs

        footer = Gtk.Box(spacing=6)
        footer.get_style_context().add_class('gallery-footer')
        for keys, action in (('←↑↓→', 'move'), ('Enter', 'apply'), ('Tab', 'themes / wallpapers / bars'), ('Esc', 'cancel')):
            key = Gtk.Label(label=keys)
            key.set_valign(Gtk.Align.CENTER)
            key.get_style_context().add_class('key-hint')
            what = Gtk.Label(label=action)
            what.get_style_context().add_class('key-action')
            footer.pack_start(key, False, False, 0)
            footer.pack_start(what, False, False, 0)
        folder = Gtk.Button(label='Open wallpaper folder')
        folder.get_style_context().add_class('gallery-link')
        folder.set_can_focus(False)
        folder.connect('clicked', self.open_folder)
        footer.pack_end(folder, False, False, 0)
        panel.pack_start(footer, False, False, 0)
        self.footer = footer

        self.window.show_all()
        self.tab_buttons['themes' if self.start_page in ('new', 'edit') else self.start_page].set_active(True)
        self.load_pictures()
        if self.start_page in ('new', 'edit'):
            GLib.idle_add(self.open_maker, self.start_editing)

    def motion(self):
        try:
            data = json.loads((CONFIG / 'design/design.json').read_text())
            personal = CONFIG / 'dark-floral/design.json'
            if personal.is_file():
                data.update(json.loads(personal.read_text()))
            return int(data.get('transition_ms', 150)) * 2
        except (OSError, ValueError, TypeError):
            return 300

    def grid(self, columns):
        grid = Gtk.FlowBox()
        grid.set_selection_mode(Gtk.SelectionMode.SINGLE)
        grid.set_activate_on_single_click(True)
        grid.set_homogeneous(True)
        grid.set_min_children_per_line(columns)
        grid.set_max_children_per_line(columns)
        grid.set_valign(Gtk.Align.START)
        grid.get_style_context().add_class('gallery-grid')
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.add(grid)
        return grid, scroll

    # ── Themes ──────────────────────────────────────────────────────────
    def build_themes(self):
        self.themes = list_themes()
        self.theme_grid, scroll = self.grid(3)
        self.theme_grid.connect('child-activated', self.apply_theme)
        self.theme_grid.connect('selected-children-changed', self.on_theme_focus)
        active = current_theme()
        self.theme_pictures = {}
        for theme in self.themes:
            child = Gtk.FlowBoxChild()
            child.theme = theme
            child.get_style_context().add_class('gallery-card')
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            area = Gtk.DrawingArea()
            area.set_size_request(*CARD)
            area.connect('draw', self.draw_theme, theme)
            box.pack_start(area, False, False, 0)
            caption = Gtk.Box(spacing=8)
            name = Gtk.Label(label=theme['name'], xalign=0)
            name.get_style_context().add_class('card-title')
            caption.pack_start(name, False, False, 0)
            if theme['slug'] == active:
                badge = Gtk.Label(label='Active')
                badge.get_style_context().add_class('card-badge')
                caption.pack_end(badge, False, False, 0)
                child.get_style_context().add_class('active')
            elif theme['personal']:
                badge = Gtk.Label(label='Yours · E to change')
                badge.get_style_context().add_class('card-badge')
                caption.pack_end(badge, False, False, 0)
            box.pack_start(caption, False, False, 0)
            about = Gtk.Label(label=theme['description'] or ' ', xalign=0)
            about.set_ellipsize(Pango.EllipsizeMode.END)
            about.set_max_width_chars(36)
            about.get_style_context().add_class('card-detail')
            box.pack_start(about, False, False, 0)
            child.add(box)
            child.set_tooltip_text(theme['description'] or theme['name'])
            self.theme_grid.add(child)
            if theme['slug'] == active:
                self.theme_grid.select_child(child)
        self.theme_grid.add(self.new_theme_card())
        return scroll

    def new_theme_card(self):
        """The last card: make your own theme."""
        child = Gtk.FlowBoxChild()
        child.theme = None
        child.get_style_context().add_class('gallery-card')
        child.get_style_context().add_class('new-theme')
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        face = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        face.set_size_request(*CARD)
        face.get_style_context().add_class('new-theme-face')
        plus = Gtk.Label(label='\U000f0415')
        plus.get_style_context().add_class('new-theme-plus')
        face.set_center_widget(plus)
        box.pack_start(face, False, False, 0)
        name = Gtk.Label(label='New theme', xalign=0)
        name.get_style_context().add_class('card-title')
        box.pack_start(name, False, False, 0)
        about = Gtk.Label(label='From a wallpaper, your colors and corners', xalign=0)
        about.get_style_context().add_class('card-detail')
        box.pack_start(about, False, False, 0)
        child.add(box)
        return child

    # ── New theme ───────────────────────────────────────────────────────
    def open_maker(self, slug=None):
        """The New theme steps; with slug, the same steps filled in from one of your themes."""
        import theme_maker
        import theme_wizard
        editing = None
        if slug:
            try:
                editing = theme_maker.load(CONFIG, slug)
            except theme_maker.ThemeError as error:
                self.status.set_text(str(error))
                return False
        if self.maker is not None and (editing or self.maker.editing):
            self.stack.remove(self.maker)  # a fresh page for each theme you change
            self.maker = None
        if self.maker is None:
            helpers = dict(paint_picture=paint_picture, paint_desktop=paint_desktop, rounded=rounded, rgba=rgba,
                           thumbnail=thumbnail, paint_bar_layout=paint_bar_layout)
            self.maker = theme_wizard.ThemeWizard(self, helpers, editing)
            self.maker.show_all()
            self.maker.go(1 if editing else 0)
            self.stack.add_named(self.maker, 'maker')
        self.revert_preview()
        self.tabs.hide()
        self.footer.hide()  # the maker has its own Back and Next
        self.title.set_text('Change ' + editing['name'] if editing else 'New theme')
        self.stack.set_visible_child_name('maker')
        return False

    def leave_maker(self):
        self.tabs.show()
        self.footer.show()
        self.title.set_text('Gallery')
        self.stack.set_visible_child_name('themes')
        GLib.idle_add(self.focus_selected, 'themes')

    def bar_layouts(self):
        return bar.LAYOUTS

    def config_root(self):
        return CONFIG

    def theme_saved(self, slug, use):
        """Use it now through the normal theme switch, or show it among the themes."""
        if use:
            self.hold()
            if self.window:
                self.window.hide()
            command = shutil.which('theme-switch') or str(THEMES / 'theme-switch')
            GLib.timeout_add(SWITCH_DELAY_MS, self.start_switch, command, slug)
            return
        old = self.stack.get_child_by_name('themes')
        self.stack.remove(old)
        self.stack.add_named(self.build_themes(), 'themes')
        self.stack.child_set_property(self.stack.get_child_by_name('themes'), 'position', 0)
        self.stack.get_child_by_name('themes').show_all()
        self.load_pictures()
        self.leave_maker()
        self.status.set_text('Saved. Enter on the card switches to it.')
        for child in self.theme_grid.get_children():
            if child.theme and child.theme['slug'] == slug:
                self.theme_grid.select_child(child)
                child.grab_focus()

    def draw_theme(self, area, cr, theme):
        width, height = area.get_allocated_width(), area.get_allocated_height()
        rounded(cr, 0, 0, width, height, 10)
        cr.clip()
        paint_picture(cr, self.theme_pictures.get(theme['slug']), width, height, theme['colors']['bg'])
        cr.set_source_rgba(*rgba(theme['colors']['bg'], 0.25))
        cr.paint()
        paint_desktop(cr, width, height, theme['colors'], 8)

    def on_theme_focus(self, grid):
        """Moving across themes previews each one's wallpaper, like the Wallpapers tab."""
        if self.stack.get_visible_child_name() != 'themes':
            return
        chosen = grid.get_selected_children()
        if not chosen or chosen[0].theme is None:
            return
        theme = chosen[0].theme
        # The active theme shows the wallpaper already on screen (it may be a personal one).
        path = self.original if theme['slug'] == current_theme() else theme.get('wallpaper')
        if not path:
            return
        if self.preview_timer:
            GLib.source_remove(self.preview_timer)
        self.preview_timer = GLib.timeout_add(PREVIEW_DELAY_MS, self.preview, Path(path))

    def apply_theme(self, _, child):
        theme = child.theme
        if theme is None:
            self.open_maker()
            return
        command = shutil.which('theme-switch') or str(THEMES / 'theme-switch')
        if self.preview_timer:
            GLib.source_remove(self.preview_timer)
            self.preview_timer = 0
        self.previewing = None  # the theme sets its own wallpaper; no flash back to the old one
        # theme-switch photographs the screen for its cross-fade: get the gallery off screen
        # first (its fade-out included), and keep the app alive until the switch has started.
        self.hold()
        if self.window:
            self.window.hide()
        GLib.timeout_add(SWITCH_DELAY_MS, self.start_switch, command, theme['slug'])

    def start_switch(self, command, slug):
        try:
            subprocess.Popen([command, slug], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
        except OSError as error:
            print(f'Gallery: could not run theme-switch: {error}', file=sys.stderr)
        finally:
            self.release()
            self.quit()
        return False

    # ── Wallpapers ──────────────────────────────────────────────────────
    def build_wallpapers(self):
        self.folders = wallpaper_folders()
        self.images = list_wallpapers(self.folders)
        self.wall_grid, scroll = self.grid(4)
        self.wall_grid.connect('child-activated', self.apply_wallpaper)
        self.wall_grid.connect('selected-children-changed', self.on_wallpaper_focus)
        self.wall_pictures = {}
        current = self.original.resolve() if self.original else None
        for path in self.images:
            child = Gtk.FlowBoxChild()
            child.path = path
            child.get_style_context().add_class('gallery-card')
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            area = Gtk.DrawingArea()
            area.set_size_request(*THUMB)
            area.connect('draw', self.draw_wallpaper, path)
            box.pack_start(area, False, False, 0)
            name = Gtk.Label(label=path.stem.replace('-', ' ').replace('_', ' ').capitalize(), xalign=0)
            name.set_ellipsize(Pango.EllipsizeMode.END)
            name.get_style_context().add_class('card-detail')
            box.pack_start(name, False, False, 0)
            child.add(box)
            child.set_tooltip_text(str(path))
            self.wall_grid.add(child)
            if current is not None and path.resolve() == current:
                child.get_style_context().add_class('active')
                self.wall_grid.select_child(child)
        if not self.images:
            empty = Gtk.Label(label='No wallpapers yet. Put pictures in ~/Pictures/Wallpapers.')
            empty.get_style_context().add_class('card-detail')
            return empty
        return scroll

    def draw_wallpaper(self, area, cr, path):
        width, height = area.get_allocated_width(), area.get_allocated_height()
        rounded(cr, 0, 0, width, height, 8)
        cr.clip()
        color = area.get_style_context().get_color(Gtk.StateFlags.NORMAL)
        paint_picture(cr, self.wall_pictures.get(path), width, height, '#202020')
        if self.wall_pictures.get(path) is None:
            cr.set_source_rgba(color.red, color.green, color.blue, 0.06)
            cr.paint()

    def on_wallpaper_focus(self, grid):
        if self.stack.get_visible_child_name() != 'wallpapers':
            return
        chosen = grid.get_selected_children()
        if not chosen:
            return
        if self.preview_timer:
            GLib.source_remove(self.preview_timer)
        self.preview_timer = GLib.timeout_add(PREVIEW_DELAY_MS, self.preview, chosen[0].path)

    def preview(self, path):
        """Show path on every display without saving it; Esc puts the old one back."""
        self.preview_timer = 0
        if path == self.previewing or (self.previewing is None and path == self.original):
            return False
        self.previewing = path
        self.status.set_text('Previewing ' + path.name)
        hyprpaper(path)
        return False

    def revert_preview(self):
        if self.preview_timer:
            GLib.source_remove(self.preview_timer)
            self.preview_timer = 0
        if self.previewing is not None and self.original is not None and self.previewing != self.original:
            hyprpaper(self.original)
        self.previewing = None

    def apply_wallpaper(self, _, child):
        path = child.path
        self.status.set_text('Saving ' + path.name + '…')
        settings = CONFIG / 'hypr/settings'

        def save():
            try:
                sys.path.insert(0, str(settings))
                from native import set_appearance
                set_appearance({'wallpaper': str(path)})
            except Exception as error:  # still on screen: report and keep the preview
                print('gallery: could not save wallpaper:', error, file=sys.stderr)
            GLib.idle_add(self.quit)

        self.previewing = None
        threading.Thread(target=save, daemon=True).start()

    # ── Bars ────────────────────────────────────────────────────────────
    def build_bars(self):
        self.bar_grid, scroll = self.grid(3)
        self.bar_grid.connect('child-activated', self.apply_bar)
        choice = bar.load(CONFIG)
        self.bar_colors = palette(current_theme()) or {}
        for name, layout in bar.LAYOUTS.items():
            child = Gtk.FlowBoxChild()
            child.layout = name
            child.get_style_context().add_class('gallery-card')
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            area = Gtk.DrawingArea()
            area.set_size_request(*CARD)
            area.connect('draw', self.draw_bar, name)
            box.pack_start(area, False, False, 0)
            caption = Gtk.Box(spacing=8)
            title = Gtk.Label(label=layout['label'], xalign=0)
            title.get_style_context().add_class('card-title')
            caption.pack_start(title, False, False, 0)
            if name == choice['layout']:
                badge = Gtk.Label(label='Active')
                badge.get_style_context().add_class('card-badge')
                caption.pack_end(badge, False, False, 0)
                child.get_style_context().add_class('active')
            box.pack_start(caption, False, False, 0)
            about = Gtk.Label(label=layout['about'], xalign=0)
            about.set_ellipsize(Pango.EllipsizeMode.END)
            about.set_max_width_chars(36)
            about.get_style_context().add_class('card-detail')
            box.pack_start(about, False, False, 0)
            child.add(box)
            child.set_tooltip_text(layout['about'])
            self.bar_grid.add(child)
            if name == choice['layout']:
                self.bar_grid.select_child(child)
        return scroll

    def draw_bar(self, area, cr, name):
        width, height = area.get_allocated_width(), area.get_allocated_height()
        rounded(cr, 0, 0, width, height, 10)
        cr.clip()
        colors = self.bar_colors
        paint_picture(cr, self.bar_picture, width, height, colors.get('bg', '#101010'))
        cr.set_source_rgba(*rgba(colors.get('bg', '#101010'), 0.35))
        cr.paint()
        paint_bar_layout(cr, width, height, name, colors, 8)

    def apply_bar(self, _, child):
        """Switch the layout: the old bar leaves, the new one slides in from its edge."""
        name = child.layout
        self.status.set_text('Switching to ' + bar.LAYOUTS[name]['label'] + '…')
        self.hold()
        if self.window:
            self.window.hide()

        def switch():
            try:
                bar.set_choice(CONFIG, layout=name)
                bar.refresh(CONFIG)
            except Exception as error:
                print('gallery: could not switch the bar:', error, file=sys.stderr)
            GLib.idle_add(self.finish_bar)

        threading.Thread(target=switch, daemon=True).start()

    def finish_bar(self):
        self.release()
        self.quit()
        return False

    # ── Shared ──────────────────────────────────────────────────────────
    def load_pictures(self):
        jobs = [(self.theme_pictures, theme['slug'], theme['wallpaper'], CARD) for theme in self.themes if theme['wallpaper']]
        jobs += [(self.wall_pictures, path, path, THUMB) for path in self.images]
        if self.original:
            jobs.append((self, 'bar_picture', self.original, CARD))

        def work():
            for store, key, path, size in jobs:
                picture = thumbnail(Path(path), *size)
                if picture is not None:
                    GLib.idle_add(self.picture_ready, store, key, picture)

        threading.Thread(target=work, daemon=True).start()

    def picture_ready(self, store, key, picture):
        if store is self:
            setattr(self, key, picture)
        else:
            store[key] = picture
        self.window.queue_draw()
        return False

    def on_tab(self, button, name):
        if not button.get_active():
            if not any(b.get_active() for b in self.tab_buttons.values()):
                button.set_active(True)
            return
        for other, widget in self.tab_buttons.items():
            if other != name and widget.get_active():
                widget.set_active(False)
        self.stack.set_visible_child_name(name)
        self.status.set_text('')
        GLib.idle_add(self.focus_selected, name)

    def focus_selected(self, name):
        """Put the keyboard on the active theme or wallpaper, not the first card."""
        grid = {'themes': self.theme_grid, 'wallpapers': self.wall_grid, 'bars': self.bar_grid}[name]
        active = [c for c in grid.get_children() if c.get_style_context().has_class('active')]
        chosen = active or grid.get_selected_children() or grid.get_children()[:1]
        if chosen:
            grid.select_child(chosen[0])
            chosen[0].grab_focus()
        return False

    def on_key(self, _, event):
        if self.stack.get_visible_child_name() == 'maker':
            if event.keyval == Gdk.KEY_Escape:
                self.leave_maker()
                return True
            return False  # Tab moves between fields here
        if event.keyval in (Gdk.KEY_e, Gdk.KEY_E) and self.stack.get_visible_child_name() == 'themes':
            chosen = self.theme_grid.get_selected_children()
            theme = chosen[0].theme if chosen else None
            if theme and theme.get('personal'):
                self.open_maker(theme['slug'])
                return True
        if event.keyval == Gdk.KEY_Escape:
            self.revert_preview()
            self.quit()
            return True
        if event.keyval in (Gdk.KEY_Tab, Gdk.KEY_ISO_Left_Tab):
            step = -1 if event.keyval == Gdk.KEY_ISO_Left_Tab else 1
            target = PAGES[(PAGES.index(self.stack.get_visible_child_name()) + step) % len(PAGES)]
            self.tab_buttons[target].set_active(True)
            return True
        return False

    def open_folder(self, *_):
        folder = self.folders[1] if len(self.folders) > 1 else (self.folders[0] if self.folders else CONFIG / 'wallpapers')
        subprocess.Popen(['xdg-open', str(folder)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
        self.revert_preview()
        self.quit()


def hyprpaper(path):
    """Put path on every display through hyprpaper, without touching its config."""
    try:
        subprocess.run(['hyprctl', 'hyprpaper', 'wallpaper', f',{path},cover'],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
    except (OSError, subprocess.SubprocessError):
        pass


if __name__ == '__main__':
    page = sys.argv[1] if len(sys.argv) > 1 else 'themes'
    if page not in PAGES + ('new', 'edit') or (page == 'edit') != (len(sys.argv) == 3):
        sys.exit('usage: gallery.py [themes|wallpapers|bars|new|edit SLUG]')
    GLib.set_prgname('floral-gallery')
    sys.exit(Gallery(page, sys.argv[2] if page == 'edit' else None).run([sys.argv[0]]))
