"""Settings › Keys backend: shipped keys, your changes and the Lua file Hyprland reads."""
from pathlib import Path
import json
import shutil
import tempfile
import unittest

import keys

ROOT = (Path(__file__).resolve().parents[1] / 'dotfiles/.config')


class KeysTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / 'hypr/modules').mkdir(parents=True)
        shutil.copy(ROOT / keys.MODULE, self.root / keys.MODULE)

    def test_normalize_and_pretty(self):
        self.assertEqual(keys.normalize('shift+super + t'), 'SUPER + SHIFT + T')
        self.assertEqual(keys.normalize('Ctrl + Print'), 'CTRL + PRINT')
        self.assertEqual(keys.pretty('SUPER + SHIFT + RETURN'), 'Super + Shift + Return')
        self.assertEqual(keys.pretty('SUPER + KP_SUBTRACT'), 'Super + Keypad -')
        self.assertEqual(keys.pretty('KP_5'), 'Keypad 5')
        for bad in ('', 'SUPER +', 'SUPER + SHIFT', 'HYPER + T', 'SUPER + SUPER + T', 'SUPER + a b'):
            with self.subTest(bad), self.assertRaises(keys.ShortcutError):
                keys.normalize(bad)

    def test_shipped_keys_have_unique_ids_combos_and_a_group(self):
        shipped = keys.shipped(self.root)
        self.assertGreater(len(shipped), 30)
        self.assertEqual(len({k['id'] for k in shipped}), len(shipped))
        self.assertEqual(len({k['combo'] for k in shipped}), len(shipped))
        self.assertIn({'id': 'terminal', 'label': 'Open a terminal', 'combo': 'SUPER + RETURN',
                       'group': 'Applications'}, shipped)
        self.assertFalse({k['combo'] for k in shipped} & keys.fixed(self.root))

    def test_save_writes_json_and_lua_and_drops_defaults(self):
        state = keys.empty()
        state['change'] = {'terminal': 'super+t', 'close': 'SUPER + Q'}  # close: same as default
        state['off'] = ['split', 'nope']
        state['add'] = [{'keys': 'super + z', 'command': ' drawio "a\\b" ', 'label': 'Draw'}]
        keys.save(self.root, state, reload=False)
        saved = json.loads((self.root / keys.STATE).read_text())
        self.assertEqual(saved['change'], {'terminal': 'SUPER + T'})
        self.assertEqual(saved['off'], ['split'])
        self.assertEqual(saved['add'], [{'keys': 'SUPER + Z', 'command': 'drawio "a\\b"', 'label': 'Draw'}])
        lua = (self.root / keys.LUA).read_text()
        self.assertIn('["terminal"] = "SUPER + T"', lua)
        self.assertIn('["split"] = true', lua)
        self.assertIn('command = "drawio \\"a\\\\b\\""', lua)
        rows = {r['id']: r for r in keys.rows(self.root)}
        self.assertEqual(rows['terminal']['combo'], 'SUPER + T')
        self.assertTrue(rows['terminal']['changed'])
        self.assertIsNone(rows['split']['combo'])

    def test_conflicts_are_refused_and_reported(self):
        state = keys.empty()
        state['change'] = {'terminal': 'SUPER + Q'}
        with self.assertRaises(keys.ShortcutError):
            keys.save(self.root, state, reload=False)
        state = keys.empty()
        state['add'] = [{'keys': 'SUPER + code:10', 'command': 'x'}]
        self.assertEqual(keys.owner(self.root, keys.empty(), 'SUPER + Q'), 'Close window')
        self.assertEqual(keys.owner(self.root, keys.empty(), 'SUPER + Q', skip='close'), None)
        self.assertEqual(keys.owner(self.root, keys.empty(), 'SUPER + code:10'), 'a built-in Floral key')
        self.assertIsNone(keys.owner(self.root, keys.empty(), 'SUPER + ALT + Z'))

    def test_added_shortcut_needs_a_one_line_command(self):
        for command in ('', '   ', 'a\nb'):
            state = keys.empty()
            state['add'] = [{'keys': 'SUPER + Z', 'command': command}]
            with self.subTest(repr(command)), self.assertRaises(keys.ShortcutError):
                keys.save(self.root, state, reload=False)

    def test_broken_state_file_reads_as_empty(self):
        (self.root / 'hypr/custom').mkdir(parents=True)
        (self.root / keys.STATE).write_text('{not json')
        self.assertEqual(keys.load(self.root), keys.empty())

    def test_cheat_sheet_lists_active_keys(self):
        state = keys.empty()
        state['off'] = ['notes']
        state['add'] = [{'keys': 'SUPER + Z', 'command': 'drawio', 'label': 'Draw'}]
        keys.save(self.root, state, reload=False)
        sheet = keys.cheat_sheet(self.root)
        self.assertIn('Open a terminal', sheet)
        self.assertNotIn('Sticky notes', sheet)
        self.assertIn('Super + D', sheet)
        self.assertIn('Go to workspace 1–10', sheet)


if __name__ == '__main__':
    unittest.main()


class CheatGroupsTests(unittest.TestCase):
    setUp = KeysTests.setUp  # shipped keys only, not the ones changed on this machine

    def test_groups_follow_keybinds_lua_and_end_with_the_fixed_families(self):
        import keys as shortcuts
        groups = shortcuts.cheat_groups(self.root)
        names = [name for name, _ in groups]
        self.assertEqual(names[0], 'Applications')
        self.assertEqual(groups[-1][0], 'Windows and workspaces')
        self.assertIn(('Super + /', 'Show all shortcuts'), dict(groups)['Floral tools'])
        self.assertEqual(len(names), len(set(names)))


try:
    import cheatsheet
except (ImportError, ValueError):  # GTK 3 bindings are missing on this machine
    cheatsheet = None


@unittest.skipIf(cheatsheet is None, 'needs GTK 3')
class CheatSheetLayoutTests(unittest.TestCase):
    def test_search_matches_every_word_in_label_combo_or_group(self):
        self.assertTrue(cheatsheet.matches('shift print', 'Shift + Print', 'Screenshot of an area', 'Screenshots'))
        self.assertTrue(cheatsheet.matches('SCREENSHOTS area', 'Shift + Print', 'Screenshot of an area', 'Screenshots'))
        self.assertFalse(cheatsheet.matches('terminal', 'Shift + Print', 'Screenshot of an area', 'Screenshots'))

    def test_groups_go_to_the_shortest_column(self):
        groups = [('a', [1] * 10), ('b', [1] * 2), ('c', [1] * 2), ('d', [1] * 2)]
        columns = cheatsheet.balance(groups, 3)
        self.assertEqual([[g for g, _ in c] for c in columns], [['a'], ['b', 'd'], ['c']])
