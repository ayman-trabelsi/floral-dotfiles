"""Now playing on the lock screen: the generated widgets and hypr/scripts/lock_media.sh."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import apply

ROOT = (Path(__file__).resolve().parents[1] / 'dotfiles/.config')
SCRIPT = ROOT / 'hypr/scripts/lock_media.sh'
FAKE_PLAYERCTL = '''#!/bin/sh
case "$*" in
  *status*) [ -n "$STATUS" ] && echo "$STATUS" || exit 1 ;;
  *"{{title}}"*) echo 'Rock & Roll <Live>' ;;
  *"{{artist}}"*) echo 'AC/DC' ;;
  *mpris:artUrl*) echo "$URL" ;;
esac
'''


class LockWidgetsTests(unittest.TestCase):
    def generate(self, personal=None):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        shutil.copytree(apply.ROOT / 'design/templates', root / 'design/templates')
        shutil.copy2(apply.ROOT / 'design/design.json', root / 'design/design.json')
        if personal:
            (root / 'dark-floral').mkdir()
            (root / 'dark-floral/design.json').write_text(json.dumps(personal))
        apply.apply(root)
        return root, (root / 'design/hyprlock.conf').read_text()

    def test_now_playing_widgets_and_blank_cover(self):
        root, conf = self.generate()
        self.assertIn(f'reload_cmd = {root}/hypr/scripts/lock_media.sh art', conf)
        self.assertIn(f'cmd[update:2000] {root}/hypr/scripts/lock_media.sh title', conf)
        self.assertIn(f'path = {root}/design/lock-blank.png', conf)
        self.assertEqual((root / 'design/lock-blank.png').read_bytes()[:8], b'\x89PNG\r\n\x1a\n')

    def test_fade_follows_the_motion_tokens(self):
        root, conf = self.generate({'transition_ms': 200})
        self.assertIn('bezier = floral, 0.4, 0, 0.2, 1', conf)
        self.assertIn('animation = fadeIn, 1, 4, floral', conf)
        self.assertIn('animation = inputFieldColors, 1, 2, floral', conf)
        self.assertIn(f'cmd[update:30000] {root}/hypr/scripts/lock_status.sh', conf)
        self.assertNotIn('$', conf.replace('$(date', '').replace('$LAYOUT', '').replace('$USER', '')
                         .replace('$FAIL', '').replace('$ATTEMPTS', ''))

    def test_lock_status_prints_nothing_without_a_battery(self):
        script = ROOT / 'hypr/scripts/lock_status.sh'
        self.assertTrue(os.access(script, os.X_OK))
        result = subprocess.run(['bash', '-n', str(script)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_can_be_turned_off(self):
        _, conf = self.generate({'lock_now_playing': False})
        self.assertNotIn('lock_media.sh', conf)


class LockMediaScriptTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        (self.home / 'bin').mkdir()
        fake = self.home / 'bin/playerctl'
        fake.write_text(FAKE_PLAYERCTL)
        fake.chmod(0o755)
        self.cover = self.home / 'My Cover.jpg'
        self.cover.write_bytes(b'\xff\xd8jpeg')

    def run_script(self, mode, status='Playing', url=''):
        env = dict(os.environ, HOME=str(self.home), PATH=f'{self.home}/bin:{os.environ["PATH"]}',
                   STATUS=status, URL=url, XDG_CACHE_HOME=str(self.home / 'cache'))
        return subprocess.run(['bash', str(SCRIPT), mode], env=env, capture_output=True, text=True,
                              timeout=20).stdout.strip()

    def test_playing_track_is_escaped_for_the_lock(self):
        self.assertEqual(self.run_script('title'), 'Rock &amp; Roll &lt;Live&gt;')
        self.assertEqual(self.run_script('artist'), 'AC/DC')
        self.assertEqual(self.run_script('artist', 'Paused'), 'AC/DC · Paused')

    def test_cover_from_a_local_file_or_blank(self):
        url = 'file://' + str(self.cover).replace(' ', '%20')
        self.assertEqual(self.run_script('art', url=url), str(self.cover))
        blank = str(self.home / '.config/design/lock-blank.png')
        self.assertEqual(self.run_script('art', url='file:///missing.jpg'), blank)
        self.assertEqual(self.run_script('art', url=''), blank)

    def test_nothing_playing_shows_nothing(self):
        for status in ('Stopped', ''):
            with self.subTest(status=status):
                self.assertEqual(self.run_script('title', status), '')
                self.assertEqual(self.run_script('artist', status), '')
                self.assertTrue(self.run_script('art', status).endswith('lock-blank.png'))


if __name__ == '__main__':
    unittest.main()
