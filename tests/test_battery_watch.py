"""Low-battery popups: one at a time, time left, and the battery saver offered when off."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1] / 'dotfiles/.config'
SCRIPT = ROOT / 'hypr/scripts/battery_watch.sh'


class BatteryWatchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.bat = root / 'BAT0'
        self.bat.mkdir()
        self.log = root / 'log'
        self.bin = root / 'bin'
        self.bin.mkdir()
        # notify-send answers "saver" as if the button was pressed.
        (self.bin / 'notify-send').write_text(f'#!/bin/sh\necho "notify $*" >> {self.log}\necho saver\n')
        (self.bin / 'notify-send').chmod(0o755)
        self.scripts = root / 'scripts'
        self.scripts.mkdir()
        (self.scripts / 'battery_watch.sh').write_text(SCRIPT.read_text())
        self.saver = self.scripts / 'power_mode.sh'
        self.env = dict(os.environ, PATH=f'{self.bin}:/usr/bin:/bin', BATTERY_PATH=str(self.bat),
                        XDG_RUNTIME_DIR=str(root))

    def tearDown(self):
        self.temp.cleanup()

    def battery(self, capacity, status='Discharging', energy=None, power=None):
        (self.bat / 'capacity').write_text(f'{capacity}\n')
        (self.bat / 'status').write_text(f'{status}\n')
        if energy is not None:
            (self.bat / 'energy_now').write_text(f'{energy}\n')
            (self.bat / 'power_now').write_text(f'{power}\n')

    def saver_status(self, active):
        self.saver.write_text(f'#!/bin/sh\n[ "$1" = status ] && echo "mode=auto active={active}" && exit 0\n'
                              f'echo "saver $*" >> {self.log}\n')
        self.saver.chmod(0o755)

    def run_watch(self):
        subprocess.run(['bash', str(self.scripts / 'battery_watch.sh')], env=self.env, check=True, timeout=30)
        return self.log.read_text().splitlines() if self.log.exists() else []

    def test_low_battery_says_how_long_is_left_and_offers_the_saver(self):
        self.saver_status('no')
        self.battery(14, energy=20_000_000, power=16_000_000)
        lines = self.run_watch()
        self.assertIn('Battery low: 14%', lines[0])
        self.assertIn('About 1 h 15 min left', lines[0])
        self.assertIn('saver=Turn on battery saver', lines[0])
        self.assertIn('floral-battery', lines[0])
        self.assertEqual(lines[1], 'saver on')
        self.assertEqual(self.run_watch(), lines)  # warned once per level

    def test_no_saver_button_when_it_is_already_on_and_quiet_on_charger(self):
        self.saver_status('yes')
        self.battery(7)
        lines = self.run_watch()
        self.assertIn('Battery critical: 7%', lines[0])
        self.assertNotIn('Turn on battery saver', lines[0])
        self.battery(7, status='Charging')
        self.assertEqual(self.run_watch(), lines)


if __name__ == '__main__':
    unittest.main()
