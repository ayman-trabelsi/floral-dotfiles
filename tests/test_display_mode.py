"""Display mode picker: tiles, keyboard steps, and the shell script reading its answer."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

CONFIG = Path(__file__).resolve().parents[1] / 'dotfiles/.config'
SCRIPT = CONFIG / 'waybar/scripts/display-mode.sh'

try:
    sys.path.insert(0, str(CONFIG / 'hypr/display'))
    import displaymode
except (ImportError, ValueError):  # no GTK here
    displaymode = None


@unittest.skipIf(displaymode is None, 'GTK 3 is not installed')
class PickerTests(unittest.TestCase):
    def test_five_modes_with_unique_keys(self):
        keys = [mode[0] for mode in displaymode.MODES]
        self.assertEqual(keys, ['mirror', 'right', 'left', 'external', 'laptop'])

    def test_current_mode_maps_to_a_tile(self):
        self.assertEqual(displaymode.current_key('extend'), 'right')
        self.assertEqual(displaymode.current_key('mirror'), 'mirror')
        self.assertEqual(displaymode.current_key('nonsense'), '')

    def test_step_stays_inside_the_row(self):
        self.assertEqual(displaymode.step(0, -1), 0)
        self.assertEqual(displaymode.step(4, 1), 4)
        self.assertEqual(displaymode.step(2, 1), 3)


class ScriptTests(unittest.TestCase):
    """menu applies whatever mode the picker prints, through hyprctl eval."""

    def run_menu(self, answer):
        with tempfile.TemporaryDirectory() as tmp:
            bin_dir, home = Path(tmp, 'bin'), Path(tmp, 'home')
            picker = home / '.config/hypr/display/displaymode.py'
            picker.parent.mkdir(parents=True)
            picker.write_text(f'print({answer!r})\n')
            bin_dir.mkdir()
            log = Path(tmp, 'log')
            (bin_dir / 'hyprctl').write_text(
                '#!/bin/sh\n'
                'if [ "$1" = monitors ]; then echo \'[{"name":"eDP-1","scale":1.25},{"name":"HDMI-A-1","scale":1}]\'; '
                f'else echo "$@" >> {log}; fi\n')
            (bin_dir / 'notify-send').write_text('#!/bin/sh\n')
            (bin_dir / 'pkill').write_text('#!/bin/sh\n')
            for tool in bin_dir.iterdir():
                tool.chmod(0o755)
            env = dict(os.environ, HOME=str(home), PATH=f'{bin_dir}:{os.environ["PATH"]}')
            env.pop('XDG_CONFIG_HOME', None)
            env.pop('FLORAL_DISPLAY_ROFI', None)
            subprocess.run(['bash', str(SCRIPT), 'menu'], env=env, check=True, timeout=20)
            return log.read_text() if log.exists() else ''

    def test_projector_only_turns_the_laptop_off(self):
        calls = self.run_menu('external')
        self.assertIn('output = "HDMI-A-1"', calls)
        self.assertIn('output = "eDP-1", disabled = true', calls)

    def test_mirror_mirrors_the_panel(self):
        self.assertIn('mirror = "eDP-1"', self.run_menu('mirror'))

    def test_dismissing_changes_nothing(self):
        self.assertEqual(self.run_menu(''), '')


if __name__ == '__main__':
    unittest.main()
