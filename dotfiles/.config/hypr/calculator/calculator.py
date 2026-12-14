#!/usr/bin/env python3
"""Floral calculator (Super + =): type a sum, see the answer as you type.

Enter copies the answer and closes, Shift+Enter keeps it in the history and clears the
field for the next sum, arrows pick an earlier answer from the history, Ctrl+Delete clears
the history, Esc closes. Colors and corners come from design/calculator.css.
"""
from pathlib import Path
import subprocess
import sys

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gdk, Gio, GLib, Gtk, Pango  # noqa: E402
try:
    gi.require_version('GtkLayerShell', '0.1')
    from gi.repository import GtkLayerShell
except (ValueError, ImportError):  # plain window, for headless previews
    GtkLayerShell = None

sys.path.insert(0, str(Path(__file__).resolve().parent))
import calc  # noqa: E402

CSS = Path.home() / '.config/design/calculator.css'
HINT = 'Try 12% of 80, 5 km to mi, 20 USD to EUR, sqrt(2)'


def key_hints(pairs):
    box = Gtk.Box(spacing=6, halign=Gtk.Align.CENTER)
    for keys, what in pairs:
        key = Gtk.Label(label=keys)
        key.set_valign(Gtk.Align.CENTER)
        key.get_style_context().add_class('key-hint')
        label = Gtk.Label(label=what)
        label.get_style_context().add_class('key-action')
        box.pack_start(key, False, False, 0)
        box.pack_start(label, False, False, 0)
    return box


class Calculator(Gtk.Application):
    def __init__(self, start=''):
        super().__init__(application_id='desktop.floral.Calculator', flags=Gio.ApplicationFlags.FLAGS_NONE)
        self.window = None
        self.start = start
        self.result = None
        self.pending = 0
        self.history = calc.history()

    def do_activate(self):
        if self.window:  # Super + = again closes it
            self.close()
            return
        self.load_css()
        self.window = window = Gtk.ApplicationWindow(application=self, title='Calculator')
        window.set_name('floral-calculator')
        window.set_decorated(False)
        window.set_app_paintable(True)
        visual = window.get_screen().get_rgba_visual()
        if visual:
            window.set_visual(visual)
        if GtkLayerShell is not None and GtkLayerShell.is_supported():
            GtkLayerShell.init_for_window(window)
            GtkLayerShell.set_namespace(window, 'floral-calculator')
            GtkLayerShell.set_layer(window, GtkLayerShell.Layer.OVERLAY)
            GtkLayerShell.set_keyboard_mode(window, GtkLayerShell.KeyboardMode.EXCLUSIVE)
        window.connect('key-press-event', self.on_key)

        panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        panel.get_style_context().add_class('calc-panel')
        panel.set_size_request(480, -1)
        window.add(panel)

        display = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        display.get_style_context().add_class('calc-display')
        self.entry = Gtk.Entry(placeholder_text='Type a sum')
        self.entry.get_style_context().add_class('calc-entry')
        self.entry.set_has_frame(False)
        self.entry.connect('changed', self.on_changed)
        display.pack_start(self.entry, False, False, 0)
        self.answer = Gtk.Label(xalign=1)
        self.answer.get_style_context().add_class('calc-answer')
        self.answer.set_ellipsize(Pango.EllipsizeMode.START)
        self.answer.set_selectable(False)
        display.pack_start(self.answer, False, False, 0)
        self.note = Gtk.Label(label=HINT, xalign=1)
        self.note.get_style_context().add_class('calc-note')
        self.note.set_ellipsize(Pango.EllipsizeMode.END)
        display.pack_start(self.note, False, False, 0)
        panel.pack_start(display, False, False, 0)

        heading = Gtk.Box()
        heading.get_style_context().add_class('calc-heading')
        title = Gtk.Label(label='History', xalign=0)
        title.get_style_context().add_class('calc-group')
        heading.pack_start(title, True, True, 0)
        panel.pack_start(heading, False, False, 0)

        self.list = Gtk.ListBox()
        self.list.get_style_context().add_class('calc-list')
        self.list.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.list.set_can_focus(False)
        self.list.set_activate_on_single_click(True)
        self.list.connect('row-activated', lambda _l, row: self.copy(row.item['result'], row.item['expression']))
        self.list.set_placeholder(self.placeholder())
        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroller.set_size_request(-1, 220)
        scroller.add(self.list)
        self.scroller = scroller
        panel.pack_start(scroller, True, True, 0)

        self.hints = key_hints((('Enter', 'copy'), ('Shift+Enter', 'keep'), ('↑↓', 'history'),
                                ('Ctrl+Del', 'clear'), ('Esc', 'close')))
        self.hints.get_style_context().add_class('calc-footer')
        panel.pack_start(self.hints, False, False, 0)

        self.fill_history()
        window.show_all()
        if self.start:
            self.entry.set_text(self.start)
            self.entry.set_position(-1)
        self.entry.grab_focus()

    def load_css(self):
        provider = Gtk.CssProvider()
        try:
            provider.load_from_path(str(CSS))
        except GLib.Error as error:
            print(f'Calculator: {CSS} could not be loaded ({error.message}); run: floral theme apply',
                  file=sys.stderr)
            return
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_USER)

    def placeholder(self):
        label = Gtk.Label(label='Answers you keep or copy show up here.')
        label.get_style_context().add_class('calc-empty')
        label.show()
        return label

    def fill_history(self):
        for row in self.list.get_children():
            self.list.remove(row)
        for item in self.history:
            row = Gtk.ListBoxRow()
            row.item = item
            row.get_style_context().add_class('calc-row')
            box = Gtk.Box(spacing=12)
            expression = Gtk.Label(label=item['expression'], xalign=0)
            expression.set_ellipsize(Pango.EllipsizeMode.END)
            expression.get_style_context().add_class('calc-expression')
            result = Gtk.Label(label=item['result'], xalign=1)
            result.set_ellipsize(Pango.EllipsizeMode.START)
            result.get_style_context().add_class('calc-result')
            box.pack_start(expression, True, True, 0)
            box.pack_end(result, False, False, 0)
            row.add(box)
            self.list.add(row)
        self.list.show_all()

    # --- typing ----------------------------------------------------------------------
    def on_changed(self, _entry):
        self.list.unselect_all()
        if self.pending:
            GLib.source_remove(self.pending)
        self.pending = GLib.timeout_add(90, self.calculate)

    def calculate(self):
        self.pending = 0
        text = self.entry.get_text()
        self.result = calc.evaluate(text)
        context = self.answer.get_style_context()
        if self.result is not None:
            self.answer.set_text(f'= {self.result}')
            context.remove_class('waiting')
            self.note.set_text('Enter copies the answer')
        else:
            self.answer.set_text('= …' if text.strip() else '')
            context.add_class('waiting')
            self.note.set_text('Keep typing…' if text.strip() else HINT)
        return False

    # --- actions ---------------------------------------------------------------------
    def keep(self):
        if self.pending:
            GLib.source_remove(self.pending)
            self.calculate()
        if self.result is None:
            return
        self.history = calc.remember(self.entry.get_text(), self.result)
        self.fill_history()
        self.entry.set_text('')

    def copy(self, result, expression=None):
        if expression:
            calc.remember(expression, result)
        try:
            subprocess.run(['wl-copy', '--', result], timeout=5, check=False)
        except (OSError, subprocess.SubprocessError):
            pass
        self.close()

    def enter(self):
        row = self.list.get_selected_row()
        if row is not None:
            self.copy(row.item['result'], row.item['expression'])
            return
        if self.pending:
            GLib.source_remove(self.pending)
            self.calculate()
        if self.result is not None:
            self.copy(self.result, self.entry.get_text())

    def move(self, step):
        rows = self.list.get_children()
        if not rows:
            return
        current = self.list.get_selected_row()
        index = current.get_index() + step if current else (0 if step > 0 else -1)
        if index < 0:
            self.list.unselect_all()
            return
        row = rows[min(index, len(rows) - 1)]
        self.list.select_row(row)
        allocation = row.get_allocation()
        adjustment = self.scroller.get_vadjustment()
        adjustment.clamp_page(allocation.y, allocation.y + allocation.height)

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
            if self.list.get_selected_row():
                self.list.unselect_all()
            elif self.entry.get_text():
                self.entry.set_text('')
            else:
                self.close()
        elif key in ('Return', 'KP_Enter'):
            self.keep() if shift else self.enter()
        elif key in ('Down', 'Up'):
            self.move(1 if key == 'Down' else -1)
        elif key == 'Delete' and ctrl:
            calc.clear()
            self.history = []
            self.fill_history()
        else:
            return False
        return True


if __name__ == '__main__':
    GLib.set_prgname('floral-calculator')
    sys.exit(Calculator(' '.join(sys.argv[1:])).run([sys.argv[0]]))
