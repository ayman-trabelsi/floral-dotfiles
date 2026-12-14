from pathlib import Path
import tempfile
import unittest

import autostart


class HideDuplicatesTests(unittest.TestCase):
    def test_hides_only_present_entries_and_keeps_user_files(self):
        with tempfile.TemporaryDirectory() as folder:
            system, config = Path(folder) / 'xdg', Path(folder) / 'config'
            system.mkdir()
            for name in ('nm-applet.desktop', 'polkit-kde-authentication-agent-1.desktop', 'other.desktop'):
                (system / name).write_text('[Desktop Entry]\n')
            (config / 'autostart').mkdir(parents=True)
            (config / 'autostart/polkit-kde-authentication-agent-1.desktop').write_text('mine\n')
            self.assertEqual(autostart.hide_duplicates(config, system), ['nm-applet.desktop'])
            self.assertIn('Hidden=true', (config / 'autostart/nm-applet.desktop').read_text())
            self.assertEqual((config / 'autostart/polkit-kde-authentication-agent-1.desktop').read_text(), 'mine\n')
            self.assertFalse((config / 'autostart/other.desktop').exists())
            self.assertEqual(autostart.hide_duplicates(config, system), [])


if __name__ == '__main__':
    unittest.main()
