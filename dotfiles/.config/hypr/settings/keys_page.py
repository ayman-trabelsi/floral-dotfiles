"""Settings › Keys: change, turn off or add keyboard shortcuts (see keys.py)."""
import copy
import re

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Gdk

import keys

CONFIG = keys.CONFIG
MOD_LABELS = (('SUPER', 'Super'), ('CTRL', 'Ctrl'), ('ALT', 'Alt'), ('SHIFT', 'Shift'))
MODIFIER_KEYS = {'Shift_L', 'Shift_R', 'Control_L', 'Control_R', 'Alt_L', 'Alt_R', 'Super_L', 'Super_R',
                 'Meta_L', 'Meta_R', 'ISO_Level3_Shift', 'Hyper_L', 'Hyper_R', 'Caps_Lock', 'Num_Lock'}


class KeysPage:
    def build_keys(self, data):
        state, rows = data['state'], data['rows']
        self.label('Change, turn off or add keyboard shortcuts. Your choices are saved in hypr/custom/, '
                   'so Floral updates never undo them, and they apply as soon as you save.', 'muted')
        groups = {}
        for row in rows:
            groups.setdefault(row['group'], []).append(row)
        for group, items in groups.items():
            self.section(group)
            for row in items:
                if row['combo'] is None:
                    detail = 'Off. Default: ' + keys.pretty(row['default'])
                elif row['changed']:
                    detail = 'Changed. Default: ' + keys.pretty(row['default'])
                else:
                    detail = ''
                button = Gtk.Button(label=keys.pretty(row['combo']) if row['combo'] else 'Off')
                button.get_style_context().add_class('shortcut')
                button.connect('clicked', lambda _b, r=row: self.edit_shortcut(state, r))
                self.row(row['label'], detail, button, icon='preferences-desktop-keyboard-shortcuts-symbolic')

        self.section('Your shortcuts')
        for index, extra in enumerate(state['add']):
            button = Gtk.Button(label=keys.pretty(extra['keys']))
            button.get_style_context().add_class('shortcut')
            button.connect('clicked', lambda _b, i=index: self.edit_added(state, i))
            self.row(extra.get('label') or extra['command'], extra['command'], button, icon='system-run-symbolic')
        add = Gtk.Button(label='Add…')
        add.connect('clicked', lambda *_: self.edit_added(state, None))
        self.row('Add shortcut', 'Run any command with a key combination of your choice.', add)

        self.section('More')
        sheet = Gtk.Button(label='Show')
        sheet.connect('clicked', lambda *_: self.launch([str(CONFIG / 'hypr/scripts/keybinds_cheatsheet.sh')]))
        self.row('Cheat sheet', 'Every active shortcut in one list, also with Super + /.', sheet)
        reset = Gtk.Button(label='Reset…')
        reset.set_sensitive(bool(state['change'] or state['off'] or state['add']))
        reset.connect('clicked', lambda *_: self.reset_shortcuts())
        self.row('Reset all shortcuts', 'Go back to the shipped keys and remove the ones you added.', reset)

    # ── Saving ──────────────────────────────────────────────────────────────

    def save_shortcuts(self, state, success):
        self.work(lambda: keys.save(CONFIG, state), lambda _: self.select('Keys'), success=success)

    def reset_shortcuts(self):
        dialog = Gtk.MessageDialog(transient_for=self.window, modal=True, message_type=Gtk.MessageType.QUESTION,
                                   buttons=Gtk.ButtonsType.NONE, text='Reset every shortcut?')
        dialog.get_style_context().add_class('shortcut-editor')
        dialog.format_secondary_text('Changed and turned-off keys go back to Floral’s defaults, '
                                     'and the shortcuts you added are removed.')
        dialog.add_buttons('Cancel', Gtk.ResponseType.CANCEL, 'Reset', Gtk.ResponseType.ACCEPT)
        answer = dialog.run()
        dialog.destroy()
        if answer == Gtk.ResponseType.ACCEPT:
            self.save_shortcuts(keys.empty(), 'Shortcuts reset')

    # ── Editors ─────────────────────────────────────────────────────────────

    def edit_shortcut(self, state, row):
        """Change or turn off one shipped key."""
        current = row['combo'] or row['default']
        editor = ShortcutEditor(self.window, row['label'], current,
                                lambda combo: keys.owner(CONFIG, state, combo, skip=row['id']))
        editor.add_button('Cancel', Gtk.ResponseType.CANCEL)
        editor.add_button('Turn on' if row['combo'] is None else 'Turn off', 1)
        if row['changed'] and row['combo'] is not None:
            editor.add_button('Use default', 2)
        save = editor.add_button('Save', Gtk.ResponseType.ACCEPT)
        editor.bind_save(save)
        answer, combo = editor.ask()
        new = copy.deepcopy(state)
        ident = row['id']
        if answer == Gtk.ResponseType.ACCEPT and combo:
            new['off'] = [k for k in new['off'] if k != ident]
            new['change'][ident] = combo
            self.save_shortcuts(new, f'{row["label"]}: {keys.pretty(combo)}')
        elif answer == 1:
            if row['combo'] is None:
                new['off'] = [k for k in new['off'] if k != ident]
                self.save_shortcuts(new, f'{row["label"]} is on')
            else:
                new['off'].append(ident)
                self.save_shortcuts(new, f'{row["label"]} is off')
        elif answer == 2:
            new['change'].pop(ident, None)
            self.save_shortcuts(new, f'{row["label"]}: back to {keys.pretty(row["default"])}')

    def edit_added(self, state, index):
        """Add a shortcut that runs a command, or change or remove one you added."""
        extra = state['add'][index] if index is not None else {'keys': '', 'command': '', 'label': ''}
        skip = f'add:{index}' if index is not None else None
        editor = ShortcutEditor(self.window, 'New shortcut' if index is None else (extra['label'] or 'Shortcut'),
                                extra['keys'], lambda combo: keys.owner(CONFIG, state, combo, skip=skip),
                                command=extra['command'], name=extra['label'])
        editor.add_button('Cancel', Gtk.ResponseType.CANCEL)
        if index is not None:
            editor.add_button('Remove', 1)
        save = editor.add_button('Save' if index is not None else 'Add', Gtk.ResponseType.ACCEPT)
        editor.bind_save(save)
        answer, combo = editor.ask()
        new = copy.deepcopy(state)
        if answer == Gtk.ResponseType.ACCEPT and combo:
            item = dict(keys=combo, command=editor.command_text(), label=editor.name_text())
            if index is None:
                new['add'].append(item)
            else:
                new['add'][index] = item
            self.save_shortcuts(new, f'{item["label"] or item["command"]}: {keys.pretty(combo)}')
        elif answer == 1 and index is not None:
            removed = new['add'].pop(index)
            self.save_shortcuts(new, f'Removed {removed.get("label") or removed["command"]}')


class ShortcutEditor(Gtk.Dialog):
    """Pick modifiers with check boxes and press the key itself, so Hyprland never catches
    the combo before this window sees it. For added shortcuts it also asks for a command."""

    def __init__(self, parent, title, combo, conflict, command=None, name=None):
        super().__init__(title=title, transient_for=parent, modal=True)
        self.get_style_context().add_class('shortcut-editor')
        self.set_default_size(420, -1)
        self.conflict = conflict
        self.save = None
        self.capturing = False
        mods, key = self.split(combo)
        self.key = key
        box = self.get_content_area()
        box.set_spacing(12)
        for side in ('top', 'bottom', 'start', 'end'):
            getattr(box, 'set_margin_' + side)(16)

        # Hyprland draws no title bars, so the dialog names what it edits itself.
        heading = Gtk.Label(label=title, xalign=0)
        heading.get_style_context().add_class('setting-title')
        box.pack_start(heading, False, False, 0)

        self.command = self.name = None
        if command is not None:
            self.name = Gtk.Entry(text=name or '', placeholder_text='Name (optional), like “Draw.io”')
            self.command = Gtk.Entry(text=command, placeholder_text='Command to run, like “drawio”')
            self.command.connect('changed', lambda *_: self.refresh())
            box.pack_start(self.name, False, False, 0)
            box.pack_start(self.command, False, False, 0)

        row = Gtk.Box(spacing=6)
        self.mods = {}
        for value, label in MOD_LABELS:
            check = Gtk.CheckButton(label=label)
            check.set_active(value in mods)
            check.connect('toggled', lambda *_: self.refresh())
            self.mods[value] = check
            row.pack_start(check, False, False, 0)
        box.pack_start(row, False, False, 0)

        self.key_button = Gtk.Button()
        self.key_button.connect('clicked', self.start_capture)
        box.pack_start(self.key_button, False, False, 0)
        self.preview = Gtk.Label(xalign=0)
        self.preview.get_style_context().add_class('setting-title')
        box.pack_start(self.preview, False, False, 0)
        self.warning = Gtk.Label(xalign=0)
        self.warning.set_line_wrap(True)
        self.warning.get_style_context().add_class('muted')
        box.pack_start(self.warning, False, False, 0)
        self.connect('key-press-event', self.on_key)
        self.refresh()
        self.show_all()

    @staticmethod
    def split(combo):
        if not combo:
            return [], ''
        parts = [p.strip() for p in keys.normalize(combo).split('+')]
        return parts[:-1], parts[-1]

    def bind_save(self, button):
        self.save = button
        self.set_default_response(Gtk.ResponseType.ACCEPT)
        self.refresh()

    def start_capture(self, *_):
        self.capturing = True
        self.key_button.set_label('Press the key now…')

    def on_key(self, _widget, event):
        if not self.capturing:
            return False
        name = Gdk.keyval_name(event.keyval) or ''
        if name in MODIFIER_KEYS:
            return True
        if name == 'Escape' and self.key:
            self.capturing = False  # Escape cancels the capture, not the dialog
            self.refresh()
            return True
        # The key without Shift and friends: Shift+/ is still SLASH, not QUESTION.
        keymap = Gdk.Keymap.get_for_display(self.get_display())
        found, plain, *_rest = keymap.translate_keyboard_state(event.hardware_keycode, 0, event.group)
        if found:
            name = Gdk.keyval_name(plain) or name
        self.key = name.upper()
        self.capturing = False
        self.refresh()
        return True

    def combo(self):
        if not self.key:
            return None
        try:
            return keys.normalize(' + '.join([m for m, c in self.mods.items() if c.get_active()] + [self.key]))
        except keys.ShortcutError:
            return None

    def command_text(self):
        return self.command.get_text().strip() if self.command else ''

    def name_text(self):
        return self.name.get_text().strip() if self.name else ''

    def refresh(self):
        combo = self.combo()
        self.key_button.set_label('Press the key now…' if self.capturing else
                                  f'Key: {keys.pretty(self.key)} (click to change)' if self.key else 'Click, then press a key')
        self.preview.set_text(keys.pretty(combo) if combo else 'No key chosen yet')
        problem = ''
        if combo:
            used = self.conflict(combo)
            if used:
                problem = f'Already used by “{used}”. Choose another combination.'
            elif not any(c.get_active() for c in self.mods.values()) and not re.fullmatch(r'F\d+|PRINT|PAUSE|INSERT|XF86\w+', self.key):
                problem = 'Without Super, Ctrl or Alt this key stops typing in every app. Add a modifier.'
        if self.command is not None and not self.command_text():
            problem = problem or 'Write the command this shortcut runs.'
        self.warning.set_text(problem)
        if self.save:
            self.save.set_sensitive(bool(combo) and not problem)

    def ask(self):
        answer = self.run()
        combo = self.combo()
        self.destroy()
        return answer, combo
