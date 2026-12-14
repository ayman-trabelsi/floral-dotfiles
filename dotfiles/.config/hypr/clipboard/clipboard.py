#!/usr/bin/env python3
"""Floral clipboard history (Super+C): search, filters, image previews and pins.

Enter pastes the item into the app you were using, Shift+Enter only copies it,
Ctrl+P pins or unpins, Del removes, Tab cycles the filters, Esc closes.
"""
import json
from pathlib import Path
import shutil
import subprocess
import sys

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, Pango
try:
    gi.require_version('GtkLayerShell', '0.1')
    from gi.repository import GtkLayerShell
except (ValueError, ImportError):
    GtkLayerShell = None

sys.path.insert(0, str(Path(__file__).resolve().parent))
import history  # noqa: E402

CSS = Path.home() / '.config/design/clipboard.css'
# Enter pastes straight into the previous app; set False to only copy (Shift+Enter copies either way).
AUTO_PASTE = True
ICONS = {'text': '\U000f0262', 'link': '\U000f0337', 'image': '\U000f02e9'}
PIN = '\U000f0403'
THUMB_W, THUMB_H = 72, 44
PREVIEW_W, PREVIEW_H = 260, 200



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

class Row(Gtk.ListBoxRow):
    def __init__(self, item):
        super().__init__()
        self.item = item
        box = Gtk.Box(spacing=12)
        box.get_style_context().add_class('clip-row')
        self.thumb = Gtk.Box()
        self.thumb.get_style_context().add_class('clip-thumb' if item['kind'] == 'image' else 'clip-icon')
        self.thumb.set_size_request(THUMB_W if item['kind'] == 'image' else THUMB_H, THUMB_H)
        if item['kind'] != 'image':
            glyph = Gtk.Label(label=ICONS[item['kind']])
            glyph.get_style_context().add_class('clip-glyph')
            self.thumb.pack_start(glyph, True, True, 0)
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
        title = Gtk.Label(label=item['title'][:300], xalign=0)
        title.set_ellipsize(Pango.EllipsizeMode.END)
        title.get_style_context().add_class('clip-title')
        meta = Gtk.Label(label=item['meta'] + (' · pinned' if item['source'] == 'pin' else ''), xalign=0)
        meta.get_style_context().add_class('clip-meta')
        text.pack_start(title, False, False, 0)
        text.pack_start(meta, False, False, 0)
        pin = Gtk.Label(label=PIN)
        pin.get_style_context().add_class('clip-pin')
        if item['source'] == 'pin':
            pin.get_style_context().add_class('on')
        box.pack_start(self.thumb, False, False, 0)
        box.pack_start(text, True, True, 0)
        box.pack_start(pin, False, False, 0)
        self.add(box)

    def set_thumbnail(self, pixbuf):
        for child in self.thumb.get_children():
            child.destroy()
        scaled = scale(pixbuf, THUMB_W, THUMB_H, cover=True)
        self.thumb.pack_start(Gtk.Image.new_from_pixbuf(scaled), True, True, 0)
        self.thumb.show_all()


def scale(pixbuf, width, height, cover=False):
    ratio = (max if cover else min)(width / pixbuf.get_width(), height / pixbuf.get_height())
    scaled = pixbuf.scale_simple(max(1, int(pixbuf.get_width() * ratio)),
                                 max(1, int(pixbuf.get_height() * ratio)), GdkPixbuf.InterpType.BILINEAR)
    if not cover:
        return scaled
    x = max(0, (scaled.get_width() - width) // 2)
    y = max(0, (scaled.get_height() - height) // 2)
    return scaled.new_subpixbuf(x, y, min(width, scaled.get_width()), min(height, scaled.get_height()))


def pixbuf_from(data):
    loader = GdkPixbuf.PixbufLoader()
    try:
        loader.write(data)
        loader.close()
    except GLib.Error:
        return None
    return loader.get_pixbuf()


class Clipboard(Gtk.Application):
    def __init__(self):
        super().__init__(application_id='desktop.floral.Clipboard', flags=Gio.ApplicationFlags.FLAGS_NONE)
        self.window = None
        self.view = 'All'
        self.images = {}
        self.wipe_armed = False

    def do_activate(self):
        if self.window:  # Super+C again closes it
            self.close()
            return
        self.load_css()
        self.window = window = Gtk.ApplicationWindow(application=self)
        window.set_name('floral-clipboard')
        window.set_decorated(False)
        window.set_app_paintable(True)
        visual = window.get_screen().get_rgba_visual()
        if visual:
            window.set_visual(visual)
        if GtkLayerShell and GtkLayerShell.is_supported():
            GtkLayerShell.init_for_window(window)
            GtkLayerShell.set_namespace(window, 'floral-clipboard')
            GtkLayerShell.set_layer(window, GtkLayerShell.Layer.OVERLAY)
            GtkLayerShell.set_keyboard_mode(window, GtkLayerShell.KeyboardMode.EXCLUSIVE)
        window.connect('key-press-event', self.on_key)
        window.connect('focus-out-event', lambda *_: None)

        panel = Gtk.Box(spacing=16)
        panel.get_style_context().add_class('clip-panel')
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        left.set_size_request(520, -1)
        self.search = Gtk.SearchEntry(placeholder_text='Search clipboard')
        self.search.get_style_context().add_class('clip-search')
        self.search.connect('search-changed', lambda *_: self.refill())
        left.pack_start(self.search, False, False, 0)
        chips = Gtk.Box(spacing=6)
        chips.get_style_context().add_class('clip-chips')
        self.chips = {}
        for name in history.FILTERS:
            chip = Gtk.Button(label=name)
            chip.get_style_context().add_class('clip-chip')
            chip.set_can_focus(False)
            chip.connect('clicked', lambda _b, n=name: self.set_view(n))
            chips.pack_start(chip, False, False, 0)
            self.chips[name] = chip
        left.pack_start(chips, False, False, 0)
        self.list = Gtk.ListBox()
        self.list.get_style_context().add_class('clip-list')
        self.list.set_selection_mode(Gtk.SelectionMode.BROWSE)
        self.list.set_header_func(self.header)
        self.list.connect('row-selected', self.on_selected)
        self.list.connect('row-activated', lambda _l, row: self.use(row, paste=AUTO_PASTE))
        self.list.set_can_focus(False)
        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroller.set_size_request(-1, 420)
        scroller.add(self.list)
        self.scroller = scroller
        scroller.show_all()
        scroller.set_no_show_all(True)  # refill() shows it only when there are rows
        left.pack_start(scroller, True, True, 0)
        self.empty = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        middle = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, valign=Gtk.Align.CENTER)
        middle.get_style_context().add_class('clip-empty')
        self.empty.pack_start(middle, True, True, 0)
        glyph = Gtk.Label(label='\U000f014c')
        glyph.get_style_context().add_class('clip-empty-glyph')
        self.empty_title = Gtk.Label(label='Nothing copied yet')
        self.empty_title.get_style_context().add_class('clip-empty-title')
        self.empty_hint = Gtk.Label(label='Copy some text or an image and it shows up here.')
        self.empty_hint.get_style_context().add_class('clip-empty-hint')
        for child in (glyph, self.empty_title, self.empty_hint):
            middle.pack_start(child, False, False, 0)
        self.empty.set_no_show_all(True)
        middle.show_all()
        self.empty.set_size_request(-1, 420)
        left.pack_start(self.empty, True, True, 0)
        footer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        footer.get_style_context().add_class('clip-footer')
        enter = 'paste' if AUTO_PASTE else 'copy'
        self.hints = key_hints(((
            'Enter', enter), ('Shift+Enter', 'copy'), ('Ctrl+P', 'pin'), ('Del', 'remove'),
            ('Tab', 'filter'), ('Esc', 'close')), 'clip')
        self.footer = Gtk.Label()
        self.footer.set_no_show_all(True)
        footer.pack_start(self.hints, False, False, 0)
        footer.pack_start(self.footer, False, False, 0)
        left.pack_start(footer, False, False, 0)
        panel.pack_start(left, True, True, 0)

        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        right.get_style_context().add_class('clip-preview')
        right.set_size_request(PREVIEW_W + 24, -1)
        self.preview_image = Gtk.Image()
        self.preview_text = Gtk.Label(xalign=0, yalign=0)
        self.preview_text.set_line_wrap(True)
        self.preview_text.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        self.preview_text.set_max_width_chars(30)
        self.preview_text.set_selectable(False)
        self.preview_text.get_style_context().add_class('clip-preview-text')
        self.preview_meta = Gtk.Label(xalign=0)
        self.preview_meta.set_line_wrap(True)
        self.preview_meta.get_style_context().add_class('clip-meta')
        for child in (self.preview_image, self.preview_text, self.preview_meta):
            right.pack_start(child, False, False, 0)
        self.preview_image.set_no_show_all(True)
        self.preview_text.set_no_show_all(True)
        panel.pack_start(right, False, False, 0)
        window.add(panel)

        self.pinned = history.pins()
        self.recent = history.history()
        self.idle_footer()
        self.refill()
        window.show_all()
        self.search.grab_focus()

    def load_css(self):
        provider = Gtk.CssProvider()
        try:
            provider.load_from_path(str(CSS))
        except GLib.Error as error:
            print(f'Clipboard: {CSS} could not be loaded ({error.message}); run: floral theme apply',
                  file=sys.stderr)
            return
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_USER)

    def idle_footer(self):
        self.footer.hide()
        self.hints.show()

    def message(self, markup):
        self.footer.set_markup(markup)
        self.hints.hide()
        self.footer.show()

    # --- list -------------------------------------------------------------------------
    def set_view(self, name):
        self.view = name
        self.refill()

    def refill(self):
        for name, chip in self.chips.items():
            context = chip.get_style_context()
            (context.add_class if name == self.view else context.remove_class)('on')
        for child in self.list.get_children():
            child.destroy()
        pinned, recent = history.listing(self.pinned, self.recent, self.search.get_text(), self.view)
        rows = [Row(item) for item in pinned + recent]
        for row in rows:
            self.list.add(row)
        self.list.show_all()
        self.empty.set_visible(not rows)
        self.scroller.set_visible(bool(rows))
        if not rows:
            filtered = bool(self.search.get_text()) or self.view != 'All'
            self.empty_title.set_text('No matches' if filtered else 'Nothing copied yet')
            self.empty_hint.set_text('Try another word or the All filter.' if filtered
                                     else 'Copy some text or an image and it shows up here.')
            self.preview_image.hide()
            self.preview_text.hide()
            self.preview_meta.set_text('')
        if rows:
            self.list.select_row(rows[0])
        # Thumbnails for the first images, decoded in the background.
        for row in [r for r in rows if r.item['kind'] == 'image'][:24]:
            self.thumbnail(row)

    def header(self, row, before):
        if before is None or before.item['source'] != row.item['source']:
            label = Gtk.Label(label='Pinned' if row.item['source'] == 'pin' else 'Recent', xalign=0)
            label.get_style_context().add_class('clip-section')
            row.set_header(label)
        else:
            row.set_header(None)

    def key_of(self, item):
        return item.get('file') or item['id']

    def thumbnail(self, row):
        key = self.key_of(row.item)
        if key in self.images:
            if self.images[key]:
                row.set_thumbnail(self.images[key])
            return
        if row.item['source'] == 'pin':
            self.images[key] = pixbuf_from(history.decode(row.item))
            if self.images[key]:
                row.set_thumbnail(self.images[key])
            return
        self.images[key] = None
        try:
            process = Gio.Subprocess.new(['cliphist', 'decode'],
                                         Gio.SubprocessFlags.STDIN_PIPE | Gio.SubprocessFlags.STDOUT_PIPE
                                         | Gio.SubprocessFlags.STDERR_SILENCE)
        except GLib.Error:
            return

        def done(proc, result):
            try:
                _ok, out, _err = proc.communicate_finish(result)
            except GLib.Error:
                return
            pixbuf = pixbuf_from(out.get_data()) if out else None
            self.images[key] = pixbuf
            if pixbuf and row.get_parent():
                row.set_thumbnail(pixbuf)
                if self.list.get_selected_row() is row:
                    self.on_selected(self.list, row)
        process.communicate_async(GLib.Bytes.new(row.item['line'].encode()), None, done)

    def on_selected(self, _list, row):
        if not row:
            return
        item = row.item
        self.preview_meta.set_text(item['meta'] + (' · pinned' if item['source'] == 'pin' else ''))
        if item['kind'] == 'image':
            pixbuf = self.images.get(self.key_of(item))
            self.preview_text.hide()
            if pixbuf:
                self.preview_image.set_from_pixbuf(scale(pixbuf, PREVIEW_W, PREVIEW_H))
                self.preview_image.show()
            else:
                self.preview_image.hide()
        else:
            self.preview_image.hide()
            self.preview_text.set_text(item['preview'][:900])
            self.preview_text.show()

    def move(self, delta):
        rows = self.list.get_children()
        if not rows:
            return
        current = self.list.get_selected_row()
        index = rows.index(current) if current in rows else 0
        row = rows[max(0, min(len(rows) - 1, index + delta))]
        self.list.select_row(row)
        adjustment = self.scroller.get_vadjustment()
        allocation = row.get_allocation()
        if allocation.y < adjustment.get_value():
            adjustment.set_value(allocation.y)
        elif allocation.y + allocation.height > adjustment.get_value() + adjustment.get_page_size():
            adjustment.set_value(allocation.y + allocation.height - adjustment.get_page_size())

    # --- actions ---------------------------------------------------------------------
    def use(self, row, paste):
        if not row:
            return
        try:
            data = history.decode(row.item)
        except (OSError, subprocess.SubprocessError):
            return
        try:
            copier = subprocess.Popen(['wl-copy', '--type', history.mime(row.item, data)],
                                      stdin=subprocess.PIPE, start_new_session=True)
            copier.communicate(data, timeout=5)
        except (OSError, subprocess.SubprocessError):
            return
        target = self.active_class() if paste else None
        paste = paste and shutil.which('wtype')
        if paste:
            self.hold()  # closing the last window would end the app before the paste is typed
        self.close()
        if paste:
            # Give focus back to the app before typing the paste shortcut.
            GLib.timeout_add(160, self.type_paste, target)

    def type_paste(self, target):
        try:
            subprocess.Popen(['wtype', *history.paste_keys(target)], start_new_session=True)
        except OSError:
            pass
        finally:
            self.release()
        return False

    def active_class(self):
        try:
            return json.loads(subprocess.run(['hyprctl', 'activewindow', '-j'], capture_output=True,
                                             text=True, timeout=2).stdout or '{}').get('class', '')
        except (OSError, ValueError, subprocess.SubprocessError):
            return ''

    def toggle_pin(self):
        row = self.list.get_selected_row()
        if not row:
            return
        if row.item['source'] == 'pin':
            history.unpin(row.item)
        else:
            try:
                history.pin(row.item, history.decode(row.item))
            except (OSError, subprocess.SubprocessError):
                return
        self.pinned = history.pins()
        self.refill()

    def remove(self):
        row = self.list.get_selected_row()
        if not row:
            return
        rows = self.list.get_children()
        index = rows.index(row)
        history.delete(row.item)
        if row.item['source'] == 'pin':
            self.pinned = history.pins()
        else:
            self.recent = [r for r in self.recent if r['line'] != row.item['line']]
        self.refill()
        rows = self.list.get_children()
        if rows:
            self.list.select_row(rows[min(index, len(rows) - 1)])

    def wipe(self):
        if not self.wipe_armed:
            self.wipe_armed = True
            self.message('<b>Clear the whole history?</b>   Press <b>Ctrl+Shift+Del</b> again. '
                                   'Pinned items stay.   <b>Esc</b> cancels')
            return
        history.wipe()
        self.wipe_armed = False
        self.recent = []
        self.idle_footer()
        self.refill()

    def close(self):
        if self.window:
            self.window.destroy()
            self.window = None
            GLib.timeout_add(400, self.quit)

    def on_key(self, _window, event):
        key = Gdk.keyval_name(event.keyval) or ''
        ctrl = event.state & Gdk.ModifierType.CONTROL_MASK
        shift = event.state & Gdk.ModifierType.SHIFT_MASK
        if key == 'Escape':
            if self.wipe_armed:
                self.wipe_armed = False
                self.idle_footer()
            elif self.search.get_text():
                self.search.set_text('')
            else:
                self.close()
        elif key in ('Return', 'KP_Enter'):
            self.use(self.list.get_selected_row(), paste=AUTO_PASTE and not shift)
        elif key in ('Down', 'Up', 'Page_Down', 'Page_Up'):
            self.move({'Down': 1, 'Up': -1, 'Page_Down': 6, 'Page_Up': -6}[key])
        elif key in ('Tab', 'ISO_Left_Tab'):
            names = history.FILTERS
            step = -1 if shift or key == 'ISO_Left_Tab' else 1
            self.set_view(names[(names.index(self.view) + step) % len(names)])
        elif ctrl and key.lower() == 'p':
            self.toggle_pin()
        elif key == 'Delete' and ctrl and shift:
            self.wipe()
        elif key == 'Delete' and not self.search.get_text():
            self.remove()
        elif key == 'Delete' and ctrl:
            self.remove()
        else:
            return False
        return True


if __name__ == '__main__':
    raise SystemExit(Clipboard().run(sys.argv[:1]))
