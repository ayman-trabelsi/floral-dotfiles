"""The gallery's "New theme" page: four steps to your own theme.

1 Picture: pick a wallpaper; its palette is worked out right away.
2 Colors:  every color as a swatch you can change, over a small live desktop. Contrast
           is checked as you go and "Fix contrast" lifts what is too faint.
3 Look:    corners, the font, and optionally a top bar layout that comes with the theme.
4 Extras:  the terminal picture, the song on the lock screen and the desktop widgets.
5 Name:    save it, or save and switch to it.

Opened on one of your themes (gallery.py edit SLUG, or E on its card), it changes that
theme in place.

The theme goes to themes/<slug>/ through desktop/theme_maker.py, like `floral theme new`.
"""
from pathlib import Path
import threading

from gi.repository import Gdk, GLib, Gtk, Pango

import theme_maker  # desktop/theme_maker.py (desktop/ is on the path in gallery.py)

STEPS = ('Picture', 'Colors', 'Look', 'Extras', 'Name')
SWATCHES = ('accent1', 'accent2', 'accent3', 'accent4', 'bg', 'surface', 'overlay', 'fg', 'muted', 'warn', 'error')
CORNER_LABELS = (('sharp', 'Sharp'), ('soft', 'Soft'), ('round', 'Round'))
PREVIEW = (420, 236)
THUMB = (176, 99)


def rgba_of(color):
    value = Gdk.RGBA()
    value.parse(color)
    return value


def hex_of(rgba):
    return '#' + ''.join(f'{round(c * 255):02x}' for c in (rgba.red, rgba.green, rgba.blue))


class ThemeWizard(Gtk.Box):
    def __init__(self, gallery, helpers, editing=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.editing = editing  # theme_maker.load() of the theme being changed, or None
        self.gallery = gallery
        self.h = helpers  # gallery's paint_picture, paint_desktop, rounded, rgba, thumbnail
        self.get_style_context().add_class('maker')
        self.step = 0
        self.wallpaper = None
        self.picture = None
        self.colors = theme_maker.from_wallpaper(None)
        self.from_picture = dict(self.colors)
        self.corners = 'soft'
        self.layout = None
        self.font = None
        self.terminal = None
        self.lock_song = None
        self.widgets = None
        self.swatch_buttons = {}
        if editing:
            self.wallpaper = editing['wallpaper']
            self.colors = dict(editing['colors'])
            self.from_picture = dict(self.colors)
            self.corners = editing['corners'] or 'soft'
            for key in ('layout', 'font', 'terminal', 'lock_song', 'widgets'):
                setattr(self, key, editing[key])

        # Step bar: four names over a line that fills as you go.
        steps = Gtk.Box(spacing=0, homogeneous=True)
        steps.get_style_context().add_class('maker-steps')
        self.step_labels = []
        for index, name in enumerate(STEPS):
            label = Gtk.Label(label=f'{index + 1}  {name}')
            label.get_style_context().add_class('maker-step')
            steps.pack_start(label, True, True, 0)
            self.step_labels.append(label)
        self.fill = Gtk.ProgressBar()
        self.fill.get_style_context().add_class('maker-fill')
        self.fill_value = 0.0
        self.pack_start(steps, False, False, 0)
        self.pack_start(self.fill, False, False, 0)

        self.pages = Gtk.Stack()
        self.pages.set_transition_type(Gtk.StackTransitionType.SLIDE_LEFT_RIGHT)
        self.pages.set_transition_duration(gallery.motion())
        for name, build in zip(STEPS, (self.build_picture, self.build_colors, self.build_look, self.build_extras,
                                       self.build_name)):
            self.pages.add_named(build(), name)
        self.pack_start(self.pages, True, True, 0)

        actions = Gtk.Box(spacing=8)
        actions.get_style_context().add_class('maker-actions')
        self.back = Gtk.Button(label='Back')
        self.back.connect('clicked', lambda *_: self.go(self.step - 1))
        self.next = Gtk.Button(label='Next')
        self.next.get_style_context().add_class('suggested-action')
        self.next.connect('clicked', lambda *_: self.go(self.step + 1))
        self.message = Gtk.Label(xalign=0)
        self.message.get_style_context().add_class('maker-message')
        self.message.set_ellipsize(Pango.EllipsizeMode.END)
        actions.pack_start(self.message, True, True, 0)
        actions.pack_end(self.next, False, False, 0)
        actions.pack_end(self.back, False, False, 0)
        self.pack_end(actions, False, False, 0)
        self.go(0)
        if editing:
            self.name.set_text(editing['name'])
            self.about.set_text(editing['description'] if editing['description'] != 'Made with the Floral theme maker.'
                                else '')
            if self.wallpaper:
                threading.Thread(target=self.load_editing_picture, daemon=True).start()

    def load_editing_picture(self):
        picture = self.h['thumbnail'](Path(self.wallpaper), *PREVIEW)
        GLib.idle_add(self.editing_picture_ready, picture)

    def editing_picture_ready(self, picture):
        self.picture = picture
        self.preview.queue_draw()
        self.look_preview.queue_draw()
        return False

    # ── Moving between steps ────────────────────────────────────────────
    def go(self, step):
        if step < 0:
            self.gallery.leave_maker()
            return
        if step >= len(STEPS):
            return
        if step == len(STEPS) - 1 and not self.name.get_text().strip():
            GLib.idle_add(self.name.grab_focus)
        self.step = step
        self.pages.set_visible_child_name(STEPS[step])
        for index, label in enumerate(self.step_labels):
            style = label.get_style_context()
            (style.add_class if index <= step else style.remove_class)('done')
        self.back.set_label('Cancel' if step == 0 else 'Back')
        self.next.set_visible(step < len(STEPS) - 1)
        self.glide((step + 1) / len(STEPS))
        self.show_problems()

    def glide(self, target):
        """The step line slides to its new length instead of jumping."""
        def tick():
            self.fill_value += (target - self.fill_value) * 0.3
            if abs(target - self.fill_value) < 0.005:
                self.fill_value = target
            self.fill.set_fraction(self.fill_value)
            return self.fill_value != target
        GLib.timeout_add(16, tick)

    # ── 1 Picture ───────────────────────────────────────────────────────
    def build_picture(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.get_style_context().add_class('maker-page')
        intro = Gtk.Label(label='Pick the wallpaper your theme is built around. Its colors become the palette.', xalign=0)
        intro.get_style_context().add_class('maker-intro')
        box.pack_start(intro, False, False, 0)
        self.picture_grid = Gtk.FlowBox()
        self.picture_grid.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.picture_grid.set_activate_on_single_click(True)
        self.picture_grid.set_min_children_per_line(4)
        self.picture_grid.set_max_children_per_line(4)
        self.picture_grid.set_homogeneous(True)
        self.picture_grid.set_valign(Gtk.Align.START)
        self.picture_grid.get_style_context().add_class('gallery-grid')
        self.picture_grid.connect('child-activated', lambda _g, child: self.choose_picture(child.path))
        self.thumbs = {}
        for path in self.gallery.images[:24]:
            child = Gtk.FlowBoxChild()
            child.path = path
            child.get_style_context().add_class('gallery-card')
            area = Gtk.DrawingArea()
            area.set_size_request(*THUMB)
            area.connect('draw', self.draw_thumb, path)
            child.add(area)
            child.set_tooltip_text(Path(path).name)
            self.picture_grid.add(child)
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.add(self.picture_grid)
        box.pack_start(scroll, True, True, 0)
        browse = Gtk.Button(label='Choose another picture…')
        browse.get_style_context().add_class('gallery-link')
        browse.set_halign(Gtk.Align.START)
        browse.connect('clicked', self.browse)
        box.pack_start(browse, False, False, 0)
        threading.Thread(target=self.load_thumbs, daemon=True).start()
        return box

    def load_thumbs(self):
        for path in self.gallery.images[:24]:
            picture = self.h['thumbnail'](Path(path), *THUMB)
            if picture is not None:
                GLib.idle_add(self.thumb_ready, path, picture)

    def thumb_ready(self, path, picture):
        self.thumbs[path] = picture
        self.picture_grid.queue_draw()
        return False

    def draw_thumb(self, area, cr, path):
        width, height = area.get_allocated_width(), area.get_allocated_height()
        self.h['rounded'](cr, 0, 0, width, height, 8)
        cr.clip()
        self.h['paint_picture'](cr, self.thumbs.get(path), width, height, self.colors['surface'])

    def browse(self, *_):
        dialog = Gtk.FileChooserNative.new('Choose a wallpaper', self.get_toplevel(), Gtk.FileChooserAction.OPEN,
                                           'Choose', 'Cancel')
        pictures = Gtk.FileFilter()
        pictures.set_name('Pictures')
        for suffix in theme_maker.IMAGE_TYPES:
            pictures.add_pattern(f'*.{suffix}')
            pictures.add_pattern(f'*.{suffix.upper()}')
        dialog.add_filter(pictures)
        if dialog.run() == Gtk.ResponseType.ACCEPT:
            self.choose_picture(dialog.get_filename())
        dialog.destroy()

    def choose_picture(self, path):
        self.wallpaper = str(path)
        self.message.set_text('Reading the colors of ' + Path(path).name + '…')

        def work():
            colors = theme_maker.fix(theme_maker.from_wallpaper(self.wallpaper))
            picture = self.h['thumbnail'](Path(self.wallpaper), *PREVIEW)
            GLib.idle_add(self.picture_read, colors, picture)
        threading.Thread(target=work, daemon=True).start()

    def picture_read(self, colors, picture):
        self.from_picture = dict(colors)
        self.picture = picture
        self.set_colors(colors)
        self.message.set_text('')
        if not self.name.get_text().strip():
            self.name.set_text(Path(self.wallpaper).stem.replace('-', ' ').replace('_', ' ').title()[:40])
        self.go(1)
        return False

    # ── 2 Colors ────────────────────────────────────────────────────────
    def build_colors(self):
        box = Gtk.Box(spacing=18)
        box.get_style_context().add_class('maker-page')
        self.preview = Gtk.DrawingArea()
        self.preview.set_size_request(*PREVIEW)
        self.preview.set_valign(Gtk.Align.START)
        self.preview.connect('draw', self.draw_preview)
        box.pack_start(self.preview, False, False, 0)
        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        grid = Gtk.Grid(column_spacing=10, row_spacing=6)
        for index, key in enumerate(SWATCHES):
            button = Gtk.ColorButton.new_with_rgba(rgba_of(self.colors[key]))
            button.set_use_alpha(False)
            button.set_title(theme_maker.LABELS[key])
            button.get_style_context().add_class('maker-swatch')
            button.get_style_context().add_class(f'drop-{index % 6}')
            button.connect('color-set', self.swatch_set, key)
            name = Gtk.Label(label=theme_maker.LABELS[key], xalign=0)
            name.get_style_context().add_class('maker-swatch-name')
            row, column = index % 6, (index // 6) * 2
            grid.attach(button, column, row, 1, 1)
            grid.attach(name, column + 1, row, 1, 1)
            self.swatch_buttons[key] = button
        side.pack_start(grid, False, False, 0)
        buttons = Gtk.Box(spacing=8)
        fix = Gtk.Button(label='Fix contrast')
        fix.connect('clicked', lambda *_: self.set_colors(theme_maker.fix(self.colors)))
        reset = Gtk.Button(label='Back to the picture’s colors')
        reset.connect('clicked', lambda *_: self.set_colors(self.from_picture))
        buttons.pack_start(fix, False, False, 0)
        buttons.pack_start(reset, False, False, 0)
        side.pack_start(buttons, False, False, 0)
        self.checks = Gtk.Label(xalign=0)
        self.checks.set_line_wrap(True)
        self.checks.set_max_width_chars(44)
        self.checks.get_style_context().add_class('maker-checks')
        side.pack_start(self.checks, False, False, 0)
        box.pack_start(side, True, True, 0)
        return box

    def swatch_set(self, button, key):
        self.colors[key] = hex_of(button.get_rgba())
        self.colors_changed()

    def set_colors(self, colors):
        self.colors = dict(colors)
        for key, button in self.swatch_buttons.items():
            button.set_rgba(rgba_of(self.colors[key]))
        self.colors_changed()

    def colors_changed(self):
        self.preview.queue_draw()
        if hasattr(self, 'look_preview'):
            self.look_preview.queue_draw()
        self.show_problems()

    def show_problems(self):
        issues = theme_maker.problems(self.colors)
        if not hasattr(self, 'checks'):
            return
        style = self.checks.get_style_context()
        if issues:
            self.checks.set_text('\n'.join(issues[:4]) + ('' if len(issues) <= 4 else f'\n…and {len(issues) - 4} more'))
            style.add_class('warning')
        else:
            self.checks.set_text('Every color is easy to read.')
            style.remove_class('warning')
        if hasattr(self, 'save_buttons'):
            for button in self.save_buttons:
                button.set_sensitive(not issues)

    def draw_preview(self, area, cr):
        width, height = area.get_allocated_width(), area.get_allocated_height()
        radius = theme_maker.CORNERS[self.corners][0]
        self.h['rounded'](cr, 0, 0, width, height, 12)
        cr.clip()
        self.h['paint_picture'](cr, self.picture, width, height, self.colors['bg'])
        cr.set_source_rgba(*self.h['rgba'](self.colors['bg'], 0.25))
        cr.paint()
        self.h['paint_desktop'](cr, width, height, self.colors, radius)

    # ── 3 Look ──────────────────────────────────────────────────────────
    def build_look(self):
        box = Gtk.Box(spacing=18)
        box.get_style_context().add_class('maker-page')
        self.look_preview = Gtk.DrawingArea()
        self.look_preview.set_size_request(*PREVIEW)
        self.look_preview.set_valign(Gtk.Align.START)
        self.look_preview.connect('draw', self.draw_look)
        box.pack_start(self.look_preview, False, False, 0)
        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        corners = Gtk.Box()
        corners.get_style_context().add_class('linked')
        self.corner_buttons = {}
        for key, label in CORNER_LABELS:
            button = Gtk.ToggleButton(label=label)
            button.set_active(key == self.corners)
            button.connect('toggled', self.corner_set, key)
            corners.pack_start(button, False, False, 0)
            self.corner_buttons[key] = button
        side.pack_start(self.title('Corners'), False, False, 0)
        side.pack_start(corners, False, False, 0)
        side.pack_start(self.title('Top bar'), False, False, 0)
        layouts = Gtk.ComboBoxText()
        layouts.append('', 'Keep my bar as it is')
        for name, layout in self.gallery.bar_layouts().items():
            layouts.append(name, layout['label'])
        layouts.set_active_id(self.layout or '')
        layouts.connect('changed', self.layout_set)
        side.pack_start(layouts, False, False, 0)
        note = Gtk.Label(label='A layout chosen here is used each time you switch to this theme.', xalign=0)
        note.set_line_wrap(True)
        note.set_max_width_chars(40)
        note.get_style_context().add_class('maker-intro')
        side.pack_start(note, False, False, 0)
        side.pack_start(self.title('Font'), False, False, 0)
        fonts = Gtk.Box(spacing=8)
        self.font_button = Gtk.FontButton()
        self.font_button.set_show_size(False)
        self.font_button.set_level(Gtk.FontChooserLevel.FAMILY)
        if self.font:
            self.font_button.set_font(self.font + ' 11')
        self.font_button.set_sensitive(bool(self.font))
        self.font_button.connect('font-set', self.font_set)
        own = Gtk.CheckButton(label='This theme has its own font')
        own.set_active(bool(self.font))
        own.connect('toggled', self.font_toggled)
        fonts.pack_start(own, False, False, 0)
        fonts.pack_start(self.font_button, False, False, 0)
        side.pack_start(fonts, False, False, 0)
        box.pack_start(side, True, True, 0)
        return box

    def font_toggled(self, check):
        self.font_button.set_sensitive(check.get_active())
        self.font = self.family() if check.get_active() else None

    def font_set(self, _button):
        self.font = self.family()

    def family(self):
        family = self.font_button.get_font_family()
        name = family.get_name() if family else None
        return name if name and theme_maker.FONT_NAME.fullmatch(name) else None

    # ── 4 Extras ────────────────────────────────────────────────────────
    def build_extras(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.get_style_context().add_class('maker-page')
        box.set_halign(Gtk.Align.START)
        box.set_size_request(560, -1)
        box.pack_start(self.title('Terminal picture'), False, False, 0)
        terminal = Gtk.ComboBoxText()
        terminal.append('', 'Keep what you have')
        for key, label in theme_maker.TERMINAL_LABELS.items():
            terminal.append(key, label)
        terminal.set_active_id(self.terminal or '')
        terminal.connect('changed', lambda c: setattr(self, 'terminal', c.get_active_id() or None))
        box.pack_start(terminal, False, False, 0)
        box.pack_start(self.title('Lock screen'), False, False, 0)
        song = Gtk.ComboBoxText()
        for key, label in (('', 'Keep what you have'), ('on', 'Show the song playing'), ('off', 'No song')):
            song.append(key, label)
        song.set_active_id({True: 'on', False: 'off'}.get(self.lock_song, ''))
        song.connect('changed', lambda c: setattr(self, 'lock_song', {'on': True, 'off': False}.get(c.get_active_id())))
        box.pack_start(song, False, False, 0)
        box.pack_start(self.title('Desktop widgets'), False, False, 0)
        picks = Gtk.CheckButton(label='This theme picks which widgets show')
        picks.set_active(self.widgets is not None)
        box.pack_start(picks, False, False, 0)
        row = Gtk.Box(spacing=14)
        chosen = self.widgets or {'clock': True, 'weather': True, 'music': True, 'system': True, 'note': True}
        self.widget_checks = {}
        for name, label in (('clock', 'Clock'), ('weather', 'Weather'), ('music', 'Now playing'), ('system', 'System rings'),
                            ('note', 'Quote or note')):
            check = Gtk.CheckButton(label=label)
            check.set_active(chosen.get(name, False))
            check.connect('toggled', lambda *_: self.widgets_changed(picks))
            row.pack_start(check, False, False, 0)
            self.widget_checks[name] = check
        row.set_sensitive(picks.get_active())
        picks.connect('toggled', lambda c: (row.set_sensitive(c.get_active()), self.widgets_changed(c)))
        box.pack_start(row, False, False, 0)
        note = Gtk.Label(label='Each choice left as it is keeps your own setting when you switch to this theme.', xalign=0)
        note.set_line_wrap(True)
        note.get_style_context().add_class('maker-intro')
        box.pack_start(note, False, False, 8)
        return box

    def widgets_changed(self, picks):
        self.widgets = ({name: check.get_active() for name, check in self.widget_checks.items()}
                        if picks.get_active() else None)

    @staticmethod
    def title(text):
        label = Gtk.Label(label=text, xalign=0)
        label.get_style_context().add_class('maker-heading')
        return label

    def corner_set(self, button, key):
        if not button.get_active():
            if not any(b.get_active() for b in self.corner_buttons.values()):
                button.set_active(True)
            return
        self.corners = key
        for other, widget in self.corner_buttons.items():
            if other != key and widget.get_active():
                widget.set_active(False)
        self.look_preview.queue_draw()
        self.preview.queue_draw()

    def layout_set(self, combo):
        self.layout = combo.get_active_id() or None
        self.look_preview.queue_draw()

    def draw_look(self, area, cr):
        width, height = area.get_allocated_width(), area.get_allocated_height()
        radius = theme_maker.CORNERS[self.corners][0]
        self.h['rounded'](cr, 0, 0, width, height, 12)
        cr.clip()
        self.h['paint_picture'](cr, self.picture, width, height, self.colors['bg'])
        if self.layout:
            self.h['paint_bar_layout'](cr, width, height, self.layout, self.colors, radius)
        else:
            cr.set_source_rgba(*self.h['rgba'](self.colors['bg'], 0.25))
            cr.paint()
            self.h['paint_desktop'](cr, width, height, self.colors, radius)

    # ── 4 Name ──────────────────────────────────────────────────────────
    def build_name(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.get_style_context().add_class('maker-page')
        box.set_halign(Gtk.Align.START)
        box.set_size_request(520, -1)
        box.pack_start(self.title('Name'), False, False, 0)
        self.name = Gtk.Entry()
        self.name.set_max_length(40)
        self.name.set_placeholder_text('My theme')
        self.name.connect('activate', lambda *_: self.save(True))
        box.pack_start(self.name, False, False, 0)
        box.pack_start(self.title('About it (optional)'), False, False, 0)
        self.about = Gtk.Entry()
        self.about.set_max_length(120)
        self.about.set_placeholder_text('Quiet greens for late evenings')
        box.pack_start(self.about, False, False, 0)
        buttons = Gtk.Box(spacing=8)
        save = Gtk.Button(label='Save')
        save.connect('clicked', lambda *_: self.save(False))
        use = Gtk.Button(label='Save and use it')
        use.get_style_context().add_class('suggested-action')
        use.connect('clicked', lambda *_: self.save(True))
        buttons.pack_end(use, False, False, 0)
        buttons.pack_end(save, False, False, 0)
        self.save_buttons = (save, use)
        box.pack_start(buttons, False, False, 12)
        hint = Gtk.Label(label='Saved in ~/.config/themes, which Git ignores: updates never touch it. '
                               'To share it: floral theme export NAME.', xalign=0)
        hint.set_line_wrap(True)
        hint.get_style_context().add_class('maker-intro')
        box.pack_start(hint, False, False, 0)
        return box

    def save(self, use):
        name = self.name.get_text().strip()
        try:
            slug = theme_maker.create(self.gallery.config_root(), name or 'My theme', self.colors, self.wallpaper,
                                      self.about.get_text().strip(), self.layout, self.corners, font=self.font,
                                      lock_song=self.lock_song, terminal=self.terminal, widgets=self.widgets,
                                      slug=self.editing['slug'] if self.editing else None)
        except theme_maker.ThemeError as error:
            self.message.set_text(str(error))
            return
        self.message.set_text(f'Saved as {slug}.')
        self.gallery.theme_saved(slug, use)
