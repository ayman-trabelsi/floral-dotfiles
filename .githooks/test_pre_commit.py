"""The privacy hook must block leaks and pass clean content."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

HOOK = Path(__file__).with_name('pre-commit').resolve()


def run_hook(files, private_words=None, origin=None):
    with tempfile.TemporaryDirectory() as tmp:
        git = lambda *a: subprocess.run(['git', '-C', tmp, *a], check=True, capture_output=True)
        git('init', '-q')
        git('config', 'user.email', 'maintainer@example.invalid')
        git('config', 'user.name', 'Desktop Maintainer')
        for name, text in files.items():
            (Path(tmp) / name).parent.mkdir(parents=True, exist_ok=True)
            (Path(tmp) / name).write_text(text)
            git('add', name)
        if origin:
            git('remote', 'add', 'origin', origin)
        if private_words:
            (Path(tmp) / '.private-words').write_text(private_words)
        env = {**os.environ, 'USER': 'x'}  # keep the real login name out of the test
        env.pop('CI', None)
        return subprocess.run([str(HOOK)], cwd=tmp, env=env, capture_output=True, text=True).returncode


class PreCommit(unittest.TestCase):
    def test_clean_passes(self):
        self.assertEqual(run_hook({'a.conf': 'path = ~/x\nmail = git@github.com:o/r\n/home/user/demo\n'}), 0)

    def test_leaks_block(self):
        leaks = {
            'token': {'a': 'key=ghp_' + 'a' * 36},
            'home': {'a': 'wall=/home/alice/pic'},
            'email': {'a': 'me = alice@gmail.com'},
            'key': {'a': '-----BEGIN OPENSSH ' + 'PRIVATE KEY-----'},
            'image': {'themes/x/wallpaper.png': 'x'},
            'env file': {'llama.env': 'K=v'},
        }
        for label, files in leaks.items():
            with self.subTest(label):
                self.assertEqual(run_hook(files), 1)

    def test_private_words(self):
        self.assertEqual(run_hook({'a': 'hello Zorblat'}, 'zorblat\n'), 1)
        self.assertEqual(run_hook({'dotfiles/.config/wallpapers/a.png': 'x'}), 0)
        self.assertEqual(run_hook({'docs/screenshots/a.jpg': 'x'}), 0)
        self.assertEqual(run_hook({'screenshots/a.jpg': 'x'}), 1)
        url = 'https://github.com/zorblat-x/floral.git'
        self.assertEqual(run_hook({'a': 'clone ' + url}, 'zorblat\n', origin=url), 0)
        self.assertEqual(run_hook({'a': 'clone ' + url + ' by Zorblat'}, 'zorblat\n', origin=url), 1)


if __name__ == '__main__':
    unittest.main()
