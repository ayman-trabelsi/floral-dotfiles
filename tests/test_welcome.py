"""Welcome screen: once at the first login, keys as they are now."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import welcome

ROOT = Path(__file__).resolve().parents[1] / 'dotfiles/.config'


class WelcomeTests(unittest.TestCase):
    def test_tips_follow_changed_and_turned_off_keys(self):
        rows = [{'id': 'launcher', 'combo': 'SUPER + D'}, {'id': 'cheatsheet', 'combo': None},
                {'id': 'settings', 'combo': 'SUPER + COMMA'}]
        shown = welcome.tips(rows)
        self.assertEqual([t[0] for t in shown], ['SUPER + D', 'SUPER + COMMA'])
        self.assertEqual(shown[0][2], 'Apps')

    def test_every_tip_is_a_shipped_key(self):
        import keys
        ids = {row['id'] for row in keys.rows(ROOT)}
        self.assertLessEqual({key for key, *_ in welcome.TIPS}, ids)
        self.assertEqual(len(welcome.TIPS), 6)

    def test_first_run_stays_quiet_once_seen(self):
        with tempfile.TemporaryDirectory() as state:
            env = dict(os.environ, XDG_STATE_HOME=state, DISPLAY='', WAYLAND_DISPLAY='')
            Path(state, 'floral').mkdir()
            Path(state, 'floral/welcome-seen').touch()
            result = subprocess.run([sys.executable, str(ROOT / 'hypr/welcome/welcome.py'), '--first-run'],
                                    env=env, capture_output=True, text=True, timeout=20)
            self.assertEqual((result.returncode, result.stderr), (0, ''))

    def test_existing_desktops_skip_it_on_update(self):
        import migrate
        with tempfile.TemporaryDirectory() as state, patch.dict(os.environ, XDG_STATE_HOME=state):
            migrate.welcome_already_seen(Path(state))
            self.assertTrue(Path(state, 'floral/welcome-seen').exists())
        self.assertIn((28, migrate.welcome_already_seen), migrate.MIGRATIONS)
        self.assertIn('welcome.py --first-run', (ROOT / 'hypr/modules/autostart.lua').read_text())


if __name__ == '__main__':
    unittest.main()
