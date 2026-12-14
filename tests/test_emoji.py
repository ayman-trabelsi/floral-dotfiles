"""Emoji picker: the shipped list, search order and recently used emoji."""
from pathlib import Path
import tempfile
import unittest

import emojis as catalog

ROOT = Path(__file__).resolve().parents[1] / 'dotfiles/.config'


class EmojiTests(unittest.TestCase):
    def setUp(self):
        self.emojis = catalog.load()

    def test_list_covers_every_group_once(self):
        self.assertGreater(len(self.emojis), 1500)
        self.assertEqual(len({e.char for e in self.emojis}), len(self.emojis))
        groups = {e.group for e in self.emojis}
        self.assertEqual(groups, set(catalog.GROUP_NAMES) - {catalog.RECENT})

    def test_search_puts_whole_name_words_first(self):
        found = catalog.search(self.emojis, 'cat')
        self.assertIn(found[0].name, ('cat', 'cat face'))
        self.assertIn('🎉', [e.char for e in catalog.search(self.emojis, 'party')][:3])
        self.assertTrue(all('heart' in (e.name + e.keywords) for e in catalog.search(self.emojis, 'heart')))
        self.assertEqual(catalog.search(self.emojis, 'zzqx nothing'), [])
        self.assertEqual(catalog.search(self.emojis, '  '), [])

    def test_recent_is_newest_first_without_repeats(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'floral/emoji.json'
            self.assertEqual(catalog.recent(path), [])
            catalog.remember('😀', path)
            catalog.remember('🎉', path)
            catalog.remember('😀', path)
            self.assertEqual(catalog.recent(path), ['😀', '🎉'])
            for index in range(catalog.RECENT_COUNT + 5):
                catalog.remember(chr(0x1F600 + index), path)
            self.assertEqual(len(catalog.recent(path)), catalog.RECENT_COUNT)
            shown = catalog.in_group(self.emojis, catalog.RECENT, ['🎉', 'not an emoji'])
            self.assertEqual([e.char for e in shown], ['🎉'])

    def test_shortcut_opens_the_picker_with_a_rofi_fallback(self):
        script = (ROOT / 'hypr/scripts/launcher_tools.sh').read_text()
        self.assertIn('hypr/emoji/emoji.py', script)
        self.assertIn('rofi -show emoji', script)
        self.assertIn('launcher_tools.sh emoji', (ROOT / 'hypr/modules/keybinds.lua').read_text())


if __name__ == '__main__':
    unittest.main()
