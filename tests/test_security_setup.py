"""Exercise the installer with a fake sudo; never change host security."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


class SecuritySetupTests(unittest.TestCase):
    def install(self, config):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'sshd-output').write_bytes(config)
            sudo = root / 'sudo'
            sudo.write_text('''#!/usr/bin/env bash
case "$1" in
    /usr/bin/sshd) cat "$FIXTURE/sshd-output" ;;
    test) exit 1 ;;
    install) cp "$4" "$FIXTURE/jail" ;;
    *) exit 0 ;;
esac
''')
            sudo.chmod(0o755)
            result = subprocess.run(['bash', str((Path(__file__).resolve().parents[1] / 'dotfiles/.config')/'hypr/settings/setup-security.sh')],
                                    input='\n', text=True, capture_output=True,
                                    env=dict(os.environ, PATH=folder + ':' + os.environ['PATH'], FIXTURE=folder))
            jail = root / 'jail'
            return result, jail.read_text() if jail.exists() else ''

    def test_standard_and_terminal_line_endings(self):
        for ending in (b'\n', b'\r\n'):
            with self.subTest(ending=ending):
                result, jail = self.install(ending.join([b'port 22', b'port 2222', b'addressfamily any', b'']))
                self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
                self.assertIn('port = 22,2222\n', jail)

    def test_missing_ports_does_not_write_a_jail(self):
        result, jail = self.install(b'addressfamily any\n')
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(jail, '')

    def test_current_openssh_capitalized_directives(self):
        result, jail = self.install(b'Port 22\nAddressFamily any\n')
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertIn('port = 22\n', jail)


if __name__ == '__main__':
    unittest.main()
