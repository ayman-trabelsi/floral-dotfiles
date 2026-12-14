import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from backend import split_nm, desktop_lua, save_desktop

class BackendTests(unittest.TestCase):
    def test_network_names_preserve_colons_and_backslashes(self):
        self.assertEqual(split_nm(r'yes:Cafe\:5G:80:WPA2'), ['yes','Cafe:5G','80','WPA2'])
        self.assertEqual(split_nm(r'no:a\\b:10:'), ['no','a\\b','10',''])
    def test_untrusted_options_cannot_become_lua(self):
        with self.assertRaises(ValueError): desktop_lua({'bad': 'os.execute("bad")'})
        with self.assertRaises(ValueError): desktop_lua({'general.gaps_in': 999})
    def test_saved_overrides_are_valid_and_preserve_values(self):
        with TemporaryDirectory() as d:
            save_desktop({'general.gaps_in': 7}, Path(d))
            save_desktop({'animations.enabled': False}, Path(d))
            text=(Path(d)/'desktop.lua').read_text()
            self.assertIn('gaps_in = 7', text)
            self.assertIn('enabled = false', text)
            self.assertNotIn('True', text)

if __name__=='__main__': unittest.main()
