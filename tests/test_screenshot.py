"""Screenshots: named files, a notification with actions, and quiet cancels."""
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1] / 'dotfiles/.config'
SCRIPT = ROOT / 'hypr/scripts/screenshot.sh'
# A stand-in hyprshot: writes a picture unless CANCEL is set, like Esc in slurp.
HYPRSHOT = '''#!/bin/sh
echo "hyprshot $*" >> "$LOG"
[ -n "$CANCEL" ] && exit 0
out= name=
while [ $# -gt 0 ]; do
  case $1 in -o) out=$2; shift ;; -f) name=$2; shift ;; --raw) printf PNG; exit 0 ;; esac
  shift
done
printf PNG > "$out/$name"
'''


class ScreenshotTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.bin = root / 'bin'
        self.bin.mkdir()
        self.log = root / 'log'
        self.shots = root / 'Shots'
        tools = {'hyprshot': HYPRSHOT, 'notify-send': 'echo "notify $*" >> "$LOG"',
                 'wl-copy': 'cat > /dev/null; echo "wl-copy $*" >> "$LOG"', 'satty': 'exit 0'}
        for name, body in tools.items():
            path = self.bin / name
            path.write_text(body if body.startswith('#!') else f'#!/bin/sh\n{body}\n')
            path.chmod(0o755)
        self.env = dict(os.environ, PATH=f'{self.bin}:/usr/bin:/bin', LOG=str(self.log),
                        HYPRSHOT_DIR=str(self.shots), XDG_RUNTIME_DIR=str(root))

    def tearDown(self):
        self.temp.cleanup()

    def run_script(self, *args, **extra):
        env = dict(self.env, **extra)
        return subprocess.run(['bash', str(SCRIPT), *args], env=env, capture_output=True, text=True, timeout=20)

    def lines(self, word):
        for _ in range(40):
            text = self.log.read_text() if self.log.exists() else ''
            if word in text:
                break
            time.sleep(0.05)
        return [line for line in text.splitlines() if line.startswith(word)]

    def test_saved_shot_is_named_and_notified_with_actions(self):
        self.assertEqual(self.run_script('window').returncode, 0)
        files = list(self.shots.glob('screenshot-*.png'))
        self.assertEqual(len(files), 1)
        self.assertIn('-m window', self.lines('hyprshot')[0])
        notify = self.lines('notify')[0]
        self.assertIn(str(files[0]), notify)
        self.assertIn('edit=Annotate', notify)

    def test_copy_only_puts_the_picture_on_the_clipboard(self):
        self.run_script('area', 'copy')
        self.assertEqual(self.lines('wl-copy'), ['wl-copy --type image/png'])
        self.assertIn('Copied', self.lines('notify')[0])
        self.assertFalse(self.shots.exists())

    def test_cancel_stays_quiet(self):
        self.run_script('area', CANCEL='1')
        self.run_script('area', 'copy', CANCEL='1')
        time.sleep(0.3)
        self.assertEqual(self.lines('notify'), [])
        self.assertEqual(self.lines('wl-copy'), [])
        self.assertEqual(self.run_script('sideways').returncode, 2)

    def test_print_keys_use_the_script(self):
        keys = (ROOT / 'hypr/modules/keybinds.lua').read_text()
        self.assertIn('screenshot.sh', keys)
        self.assertNotIn('hyprshot -m', keys)


if __name__ == '__main__':
    unittest.main()
