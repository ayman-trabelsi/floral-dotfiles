"""Volume and brightness popups: osd-ctl sends the device name as valid JSON."""
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import unittest

CTL = Path(__file__).resolve().parents[1] / 'dotfiles/.config/osd/osd-ctl'
WPCTL = '''#!/bin/sh
case "$*" in
  inspect*) echo '  * node.description = "Desk \\"Loud\\" & Co"' ;;
  get-volume*) echo 'Volume: 0.40' ;;
esac
'''


class OsdCtlTests(unittest.TestCase):
    def test_volume_sends_level_and_device_name(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            (folder / 'wpctl').write_text(WPCTL)
            (folder / 'wpctl').chmod(0o755)
            server = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
            server.bind(str(folder / 'osd-tester.sock'))
            server.settimeout(5)
            env = dict(os.environ, PATH=f'{folder}:{os.environ["PATH"]}', USER='tester')
            script = CTL.read_text().replace('/tmp/osd-${USER}.sock', str(folder / 'osd-${USER}.sock'))
            subprocess.run(['bash', '-c', script, 'osd-ctl', 'volume-mute'], env=env, check=True, timeout=20)
            message = json.loads(server.recv(1024))
            server.close()
        self.assertEqual(message['type'], 'volume')
        self.assertEqual(message['value'], 40)
        self.assertEqual(message['label'], 'Desk \\"Loud\\" & Co')


if __name__ == '__main__':
    unittest.main()
