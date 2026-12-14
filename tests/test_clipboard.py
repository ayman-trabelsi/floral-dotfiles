from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import history

ROOT = Path(__file__).resolve().parents[1] / 'dotfiles/.config'
LIST = ('12\thttps://example.org/page\n11\t[[ binary data 412 KiB png 1920x1080 ]]\n'
        '10\tssh me@server -p 2222\nbroken line\n')


class ClipboardTests(unittest.TestCase):
    def test_cliphist_entries_are_classified(self):
        items = history.entries(LIST)
        self.assertEqual([i['id'] for i in items], ['12', '11', '10'])
        self.assertEqual([i['kind'] for i in items], ['link', 'image', 'text'])
        self.assertEqual(items[1]['meta'], 'Image · 1920×1080 PNG · 412 KiB')
        self.assertEqual(items[2]['meta'], 'Text · 21 characters')

    def test_search_and_filters(self):
        items = history.entries(LIST)
        pinned, recent = history.listing([], items, 'SERVER')
        self.assertEqual([i['id'] for i in recent], ['10'])
        self.assertEqual([i['id'] for i in history.listing([], items, view='Images')[1]], ['11'])
        self.assertEqual([i['id'] for i in history.listing([], items, view='Links')[1]], ['12'])
        self.assertEqual(history.listing([], items, view='Pinned')[1], [])

    def test_pins_survive_and_are_not_repeated_in_history(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(history, 'STATE', Path(temp) / 'clip'):
            items = history.entries(LIST)
            name = history.pin(items[2], b'ssh me@server -p 2222')
            pins = history.pins()
            self.assertEqual([p['file'] for p in pins], [name])
            pinned, recent = history.listing(pins, items)
            self.assertEqual(len(pinned), 1)
            self.assertNotIn('10', [r['id'] for r in recent])
            self.assertEqual(history.decode(pins[0]), b'ssh me@server -p 2222')
            self.assertEqual((Path(temp) / 'clip/pins' / name).stat().st_mode & 0o777, 0o600)
            with patch.object(history, 'cliphist') as calls:
                history.wipe()
            self.assertEqual(calls.call_args.args, ('wipe',))
            self.assertEqual(len(history.pins()), 1)  # wipe keeps pins
            history.unpin(pins[0])
            self.assertEqual(history.pins(), [])
            self.assertFalse((Path(temp) / 'clip/pins' / name).exists())

    def test_terminals_paste_with_shift(self):
        self.assertIn('shift', history.paste_keys('kitty'))
        self.assertNotIn('shift', history.paste_keys('firefox'))

    def test_image_mime_from_bytes(self):
        item = {'kind': 'image'}
        self.assertEqual(history.mime(item, b'\x89PNG....'), 'image/png')
        self.assertEqual(history.mime(item, b'\xff\xd8\xff\xe0'), 'image/jpeg')
        self.assertEqual(history.mime({'kind': 'text'}, b'hi'), 'text/plain;charset=utf-8')

    def test_super_c_opens_the_picker_and_keeps_the_rofi_fallback(self):
        script = (ROOT / 'hypr/scripts/clipboard_manager.sh').read_text()
        self.assertIn('hypr/clipboard/clipboard.py', script)
        self.assertIn('rofi -dmenu', script)
        self.assertIn('clipboard_manager.sh', (ROOT / 'hypr/modules/keybinds.lua').read_text())
        # Sensitive copies (password managers) are still never stored.
        self.assertIn('sensitive', (ROOT / 'hypr/scripts/cliphist_store.sh').read_text())

    def test_auto_paste_keeps_the_app_alive_until_it_types(self):
        # Destroying the last window ends a Gtk.Application, so the delayed paste needs a hold.
        source = (ROOT / 'hypr/clipboard/clipboard.py').read_text()
        self.assertLess(source.index('self.hold()'), source.index('GLib.timeout_add(160, self.type_paste'))
        self.assertIn('self.release()', source[source.index('def type_paste'):])


if __name__ == '__main__':
    unittest.main()
