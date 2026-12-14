from pathlib import Path
import unittest
from unittest.mock import patch

import windows

ROOT = Path(__file__).resolve().parents[1] / 'dotfiles/.config'


def client(address, history, workspace=1, **extra):
    return {'address': address, 'mapped': True, 'hidden': False, 'focusHistoryID': history,
            'workspace': {'id': workspace, 'name': str(workspace)}, 'at': [10, 20], 'size': [800, 600],
            'class': 'kitty', 'title': 'shell', **extra}


class SwitcherTests(unittest.TestCase):
    def test_most_recent_first_and_scratchpads_left_out(self):
        clients = [client('0x3', 2), client('0x1', 0), client('0x2', 1),
                   client('0x9', 3, workspace=-98), client('0x8', 4, hidden=True)]
        self.assertEqual([c['address'] for c in windows.ordered(clients)], ['0x1', '0x2', '0x3'])

    def test_alt_tab_starts_on_the_previous_window(self):
        self.assertEqual(windows.start_index(5), 1)
        self.assertEqual(windows.start_index(5, backwards=True), 4)
        self.assertEqual(windows.start_index(1), 0)
        self.assertEqual(windows.step(4, 5, 1), 0)
        self.assertEqual(windows.step(0, 5, -1), 4)

    def test_previews_prefer_toplevel_capture_then_the_visible_area(self):
        with patch.object(windows.shutil, 'which', return_value='/usr/bin/grim'):
            both = windows.preview_commands(client('0x1', 0, stableId='abc'), {1}, Path('/t.png'))
            area = windows.preview_commands(client('0x1', 0), {1}, Path('/t.png'))
            hidden = windows.preview_commands(client('0x1', 0, workspace=2), {1}, Path('/t.png'))
        self.assertEqual(both[0][-3:], ['-T', 'abc', '/t.png'])
        self.assertEqual(both[1][-3:], ['-g', '10,20 800x600', '/t.png'])
        self.assertEqual(len(area), 1)
        self.assertEqual(hidden, [])  # another workspace without a toplevel id: app icon instead
        with patch.object(windows.shutil, 'which', return_value=None):
            self.assertEqual(windows.preview_commands(client('0x1', 0, stableId='a'), {1}, Path('/t')), [])

    def test_focus_and_close_use_lua_dispatchers_with_a_quoted_address(self):
        calls = []
        with patch.object(windows, 'hyprctl', side_effect=lambda *a, **k: calls.append(a)):
            windows.focus(client('0xabc', 0))
            windows.close(client('0xabc', 0))
        self.assertEqual(calls[0], ('dispatch', 'hl.dsp.focus({ window = "address:0xabc" })'))
        self.assertEqual(calls[1], ('dispatch', 'hl.dsp.window.close({ window = "address:0xabc" })'))
        self.assertEqual(windows.lua_string('a"b\\c'), '"a\\"b\\\\c"')

    def test_card_label_uses_a_readable_app_name(self):
        self.assertEqual(windows.label(client('0x1', 0, **{'class': 'org.gnome.Calculator'}))[0], 'Calculator')
        self.assertEqual(windows.label(client('0x1', 0, **{'class': 'zen-browser'}))[0], 'Zen browser')

    def test_alt_tab_keys_open_the_switcher(self):
        binds = (ROOT / 'hypr/modules/keybinds.lua').read_text()
        self.assertIn('"ALT + TAB", hl.dsp.exec_cmd(home .. "/.config/hypr/switcher/switcher.py next")', binds)
        self.assertIn('"ALT + SHIFT + TAB", hl.dsp.exec_cmd(home .. "/.config/hypr/switcher/switcher.py prev")', binds)
        self.assertNotIn('hyprswitch', binds)
        self.assertIn('grim', (ROOT / 'desktop/packages.txt').read_text().split('\n[extras]')[0])


if __name__ == '__main__':
    unittest.main()
