"""Idle times picked in Settings: one hypridle listener per choice, the script picks the live one."""
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1] / 'dotfiles/.config'
SCRIPT = ROOT / 'hypr/scripts/idle_step.sh'


class IdleStepTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.log = root / 'log'
        self.bin = root / 'bin'
        self.bin.mkdir()
        for name in ('loginctl', 'hyprctl', 'brightnessctl'):
            (self.bin / name).write_text(f'#!/bin/sh\necho "{name} $*" >> {self.log}\n')
            (self.bin / name).chmod(0o755)
        scripts = root / 'scripts'
        scripts.mkdir()
        self.script = scripts / 'idle_step.sh'
        self.script.write_text(SCRIPT.read_text())
        self.on_battery = scripts / 'on_battery.sh'
        self.supplies = root / 'supplies'
        (self.supplies / 'BAT0').mkdir(parents=True)
        self.env = dict(os.environ, PATH=f'{self.bin}:/usr/bin:/bin', XDG_STATE_HOME=str(root / 'state'),
                        XDG_RUNTIME_DIR=str(root), POWER_SUPPLY_ROOT=str(self.supplies))
        self.battery(True)

    def tearDown(self):
        self.temp.cleanup()

    def battery(self, on):
        self.on_battery.write_text(f'#!/bin/sh\nexit {0 if on else 1}\n')
        self.on_battery.chmod(0o755)

    def step(self, *args):
        result = subprocess.run(['bash', str(self.script), *args], env=self.env, capture_output=True, text=True, timeout=20)
        return result

    def logged(self):
        lines = self.log.read_text().splitlines() if self.log.exists() else []
        self.log.unlink(missing_ok=True)
        return lines

    def test_defaults_lock_at_five_minutes_on_battery(self):
        for seconds in (60, 150, 300, 330, 600, 630):
            for name in ('dim', 'lock', 'screen-off'):
                self.step(name, str(seconds))
        self.assertEqual(self.logged(), ['brightnessctl -s set 10%', 'loginctl lock-session',
                                         'hyprctl dispatch hl.dsp.dpms("off")'])
        self.step('undim')
        self.step('undim')  # only once: nothing was dimmed the second time
        self.assertEqual(self.logged(), ['brightnessctl -r'])

    def test_plugged_in_uses_its_own_choice_and_never_dims(self):
        self.battery(False)
        self.assertEqual(self.step('set', 'ac', '900').returncode, 0)
        for seconds in (150, 300, 600, 900, 930):
            for name in ('dim', 'lock', 'screen-off'):
                self.step(name, str(seconds))
        self.assertEqual(self.logged(), ['loginctl lock-session', 'hyprctl dispatch hl.dsp.dpms("off")'])

    def test_never_and_bad_choices(self):
        self.assertEqual(self.step('set', 'battery', '0').returncode, 0)
        self.step('lock', '300')
        self.assertEqual(self.logged(), [])
        self.assertEqual(self.step('set', 'battery', '1800').returncode, 2)  # not offered on battery
        self.assertEqual(self.step('get', 'battery').stdout.strip(), '0')
        self.assertEqual(self.step('get', 'ac').stdout.strip(), '600')
        self.assertIn('On battery: never lock', self.step('summary').stdout)

    def test_summary_in_words(self):
        self.step('set', 'battery', '120')
        self.assertEqual(self.step('summary').stdout.strip(),
                         'On battery: dim 1 min, lock 2 min, screen off 2 min 30 s, sleep 15 min. '
                         'Plugged in: lock 10 min, screen off 10 min 30 s.')
        (self.supplies / 'BAT0').rmdir()
        self.assertEqual(self.step('summary').stdout.strip(), 'Lock 10 min, screen off 10 min 30 s.')


class HypridleConfigTests(unittest.TestCase):
    def test_every_choice_has_its_listeners(self):
        text = (ROOT / 'hypr/hypridle.conf').read_text()
        listeners = set(re.findall(r'timeout = (\d+)\n\s*on-timeout = \S+idle_step\.sh (\S+) (\d+)', text))
        script = SCRIPT.read_text()
        battery = [int(n) for n in re.search(r'BATTERY_CHOICES=\(([\d ]+)\)', script)[1].split() if n != '0']
        ac = [int(n) for n in re.search(r'AC_CHOICES=\(([\d ]+)\)', script)[1].split() if n != '0']
        for seconds in set(battery + ac):
            self.assertIn((str(seconds), 'lock', str(seconds)), listeners)
            self.assertIn((str(seconds + 30), 'screen-off', str(seconds + 30)), listeners)
        for seconds in battery:
            self.assertIn((str(seconds // 2), 'dim', str(seconds // 2)), listeners)


if __name__ == '__main__':
    unittest.main()
