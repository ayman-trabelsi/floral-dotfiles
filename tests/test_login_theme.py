"""Floral's SDDM login screen: theme.conf.user follows the desktop theme."""
from pathlib import Path
import tempfile
import unittest

import login_theme

VALUES = {'bg': '#0d0f12', 'surface': '#161a1e', 'overlay': '#252b31', 'fg': '#ede6e3', 'muted': '#929ba3',
          'accent1': '#d98279', 'accent2': '#e89288', 'error': '#cf5c5c', 'warn': '#e2a569',
          'font': 'Noto Sans', 'panel_radius': 12}


class LoginThemeTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.theme = self.root / 'floral'
        (self.theme / 'user').mkdir(parents=True)
        (self.theme / 'Main.qml').write_text('// test')
        self.wallpaper = self.root / 'garden.JPG'
        self.wallpaper.write_bytes(b'\xff\xd8 picture')

    def test_sync_writes_colors_and_copies_the_wallpaper_once(self):
        self.assertTrue(login_theme.sync(VALUES, self.wallpaper, theme=self.theme))
        conf = (self.theme / 'user/theme.conf.user').read_text()
        self.assertIn('background=user/background.jpg', conf)
        self.assertIn('accent1=#d98279', conf)
        self.assertIn('radius=12', conf)
        copied = self.theme / 'user/background.jpg'
        self.assertEqual(copied.read_bytes(), self.wallpaper.read_bytes())
        stamp = copied.stat().st_mtime_ns
        login_theme.sync(VALUES, self.wallpaper, theme=self.theme)
        self.assertEqual(copied.stat().st_mtime_ns, stamp)

    def test_a_new_wallpaper_replaces_the_old_copy(self):
        login_theme.sync(VALUES, self.wallpaper, theme=self.theme)
        other = self.root / 'night.png'
        other.write_bytes(b'\x89PNG night')
        login_theme.sync(VALUES, other, theme=self.theme)
        self.assertEqual(sorted(p.name for p in (self.theme / 'user').glob('background.*')), ['background.png'])

    def test_nothing_happens_before_install(self):
        self.assertFalse(login_theme.sync(VALUES, self.wallpaper, theme=self.root / 'missing'))

    def test_install_selects_the_theme_and_hands_you_its_user_folder(self):
        steps = '\n'.join(login_theme.install_steps('dana', theme=self.theme, conf=self.root / 'sddm.conf'))
        self.assertIn('-o "dana"', steps)
        self.assertIn('Current=floral', steps)
        self.assertIn('ln -sfn user/theme.conf.user', steps)
        self.assertNotIn('tee', steps)

    def test_qml_reads_every_key_the_sync_writes(self):
        qml = (login_theme.SOURCE / 'Main.qml').read_text()
        for key in login_theme.KEYS + ('font', 'radius', 'background'):
            self.assertIn(f'config.{key}', qml)


if __name__ == '__main__':
    unittest.main()
