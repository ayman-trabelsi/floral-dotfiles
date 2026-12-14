"""Screen recorder: start, the Waybar timer, stop and the saved notification."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'dotfiles/.config/hypr/scripts/screen_record.sh'


class ScreenRecordTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.bin, self.runtime, self.videos = root / 'bin', root / 'run', root / 'videos'
        for folder in (self.bin, self.runtime):
            folder.mkdir()
        self.log = root / 'log'
        tools = {
            # writes a file and waits for Ctrl+C like the real encoder (a bash trap can't
            # catch SIGINT in a background job, so the fake is Python)
            'wf-recorder': '#!/usr/bin/env python3\nimport signal, sys, time\nout = sys.argv[sys.argv.index("-f") + 1]\n'
                           'def done(*_):\n    open(out, "w").write("data\\n"); sys.exit(0)\n'
                           'signal.signal(signal.SIGINT, done)\nwhile True: time.sleep(0.1)\n',
            'slurp': '#!/bin/sh\necho "10,10 200x100"\n',
            'notify-send': f'#!/bin/sh\necho "notify $*" >> {self.log}\n',
            'xdg-open': f'#!/bin/sh\necho "open $*" >> {self.log}\n',
        }
        for name, body in tools.items():
            (self.bin / name).write_text(body)
            (self.bin / name).chmod(0o755)
        self.env = dict(os.environ, PATH=f'{self.bin}:{os.environ["PATH"]}', XDG_RUNTIME_DIR=str(self.runtime),
                        FLORAL_RECORD_DIR=str(self.videos))

    def tearDown(self):
        self.run_script('stop')
        self.tmp.cleanup()

    def run_script(self, *args):
        return subprocess.run(['bash', str(SCRIPT), *args], env=self.env, capture_output=True, text=True, timeout=20)

    def status(self):
        return json.loads(self.run_script('status').stdout)

    def test_idle_status_is_hidden(self):
        self.assertEqual(self.status()['text'], '')
        self.assertEqual(self.status()['class'], 'idle')

    def test_toggle_starts_then_stops_and_saves(self):
        self.run_script('toggle')
        status = self.status()
        self.assertEqual(status['class'], 'recording')
        self.assertRegex(status['text'], r'0:0\d$')
        time.sleep(0.5)  # let the fake encoder set up its Ctrl+C handler
        self.run_script('toggle')
        self.assertEqual(self.status()['class'], 'idle')
        saved = list(self.videos.glob('recording_*.mp4'))
        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0].read_text(), 'data\n')
        for _ in range(50):  # the saved notification runs in the background
            if 'Recording saved' in (self.log.read_text() if self.log.exists() else ''):
                break
            time.sleep(0.1)
        self.assertIn('-A play=Play', self.log.read_text())

    def test_escape_in_the_region_picker_records_nothing(self):
        (self.bin / 'slurp').write_text('#!/bin/sh\nexit 1\n')
        self.run_script('toggle')
        self.assertEqual(self.status()['class'], 'idle')
        self.assertFalse(self.videos.exists())

    def test_a_stale_state_file_is_ignored(self):
        (self.runtime / 'floral-recording').write_text('999999 0 /nowhere.mp4\n')
        self.assertEqual(self.status()['class'], 'idle')
        self.assertFalse((self.runtime / 'floral-recording').exists())

    def test_unknown_command(self):
        self.assertEqual(self.run_script('bogus').returncode, 2)


if __name__ == '__main__':
    unittest.main()
