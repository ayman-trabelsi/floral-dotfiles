"""Night light: one script for the shortcut, quick settings and Settings, with a popup."""
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1] / 'dotfiles/.config'
SCRIPT = ROOT / 'hypr/scripts/night_light.sh'


class NightLightTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.home = Path(self.temp.name)
        bin_dir = self.home / 'bin'
        bin_dir.mkdir()
        self.log = self.home / 'log'
        # pgrep finds nothing, hyprsunset and the popup only write down how they were called.
        for name, body in (('pgrep', 'exit 1'), ('pkill', 'exit 1'), ('uwsm', 'exit 1'),
                           ('hyprsunset', f'echo "hyprsunset $*" >> {self.log}')):
            (bin_dir / name).write_text(f'#!/bin/sh\n{body}\n')
            (bin_dir / name).chmod(0o755)
        (bin_dir / 'uwsm').unlink()
        osd = self.home / '.config/osd/osd-ctl'
        osd.parent.mkdir(parents=True)
        osd.write_text(f'#!/bin/sh\necho "osd $*" >> {self.log}\n')
        osd.chmod(0o755)
        self.env = dict(os.environ, HOME=str(self.home), XDG_STATE_HOME=str(self.home / 'state'),
                        PATH=f'{bin_dir}:/usr/bin:/bin')

    def tearDown(self):
        self.temp.cleanup()

    def run_script(self, *args):
        return subprocess.run(['bash', str(SCRIPT), *args], env=self.env, capture_output=True, text=True, timeout=20)

    def logged(self):
        for _ in range(50):
            if self.log.exists() and 'hyprsunset' in self.log.read_text():
                break
            time.sleep(0.05)
        return self.log.read_text().splitlines() if self.log.exists() else []

    def test_warmth_is_remembered_and_checked(self):
        self.assertEqual(self.run_script('temperature').stdout.strip(), '4500')
        self.assertEqual(self.run_script('temperature', '3200').returncode, 0)
        self.assertEqual(self.run_script('temperature').stdout.strip(), '3200')
        for bad in ('900', '9000', 'warm'):
            self.assertEqual(self.run_script('temperature', bad).returncode, 2, bad)
        self.assertEqual(self.run_script('temperature').stdout.strip(), '3200')
        self.assertEqual(self.run_script('status').stdout.strip(), 'false')

    def test_toggle_starts_with_the_saved_warmth_and_shows_a_popup(self):
        self.run_script('temperature', '3800')
        result = self.run_script('toggle')
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = self.logged()
        self.assertIn('osd night on 3800', lines)
        self.assertIn('hyprsunset -t 3800', lines)

    def test_bar_icon_shows_only_while_on(self):
        import json
        self.assertEqual(json.loads(self.run_script('json').stdout)['class'], 'off')
        (self.home / 'bin/pgrep').write_text('#!/bin/sh\nexit 0\n')
        self.run_script('temperature', '3400')
        shown = json.loads(self.run_script('json').stdout)
        self.assertEqual(shown['class'], 'on')
        self.assertIn('3400 K', shown['tooltip'])
        self.assertIn('\n', shown['tooltip'])

    def test_every_entry_point_uses_the_script(self):
        self.assertIn('night_light.sh toggle', (ROOT / 'hypr/modules/keybinds.lua').read_text())
        self.assertIn('night_light.sh', (ROOT / 'swaync/quick.sh').read_text())
        self.assertIn('night)', (ROOT / 'osd/osd-ctl').read_text())


if __name__ == '__main__':
    unittest.main()
