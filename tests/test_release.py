"""VERSION, CHANGELOG and documented shortcuts stay consistent."""
import importlib.machinery
import importlib.util
from pathlib import Path
import re
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]


def load_floral():
    loader = importlib.machinery.SourceFileLoader('floral_cli', str(ROOT / 'dotfiles/.config/desktop/floral'))
    spec = importlib.util.spec_from_loader('floral_cli', loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


class ReleaseTests(unittest.TestCase):
    def test_version_matches_newest_changelog_entry(self):
        version = (ROOT / 'VERSION').read_text().strip()
        self.assertRegex(version, r'^\d+\.\d+\.\d+$')
        newest = re.search(r'^## (\d+\.\d+\.\d+)', (ROOT / 'CHANGELOG.md').read_text(), re.M)[1]
        self.assertEqual(version, newest)

    def test_changelog_since_returns_only_newer_sections(self):
        floral = load_floral()
        self.assertIn('## 1.0.0', floral.changelog('0.9.0'))
        self.assertNotIn('## 1.0.0', floral.changelog('1.0.0'))
        self.assertEqual(floral.changelog('999.0.0'), '')

    def test_docs_shortcuts_match_config(self):
        result = subprocess.run([sys.executable, str(ROOT / '.github/scripts/check-docs.py')],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)


class PinnedInstallCommandTests(unittest.TestCase):
    def test_release_command_pins_one_commit_for_download_and_checkout(self):
        import subprocess
        import tempfile
        script = Path(__file__).resolve().parents[1] / '.github/scripts/release-command.sh'
        with tempfile.TemporaryDirectory() as folder:
            git = lambda *a: subprocess.run(['git', '-C', folder, *a], check=True, capture_output=True, text=True)
            git('init', '-q')
            git('-c', 'user.name=t', '-c', 'user.email=t@example.invalid', 'commit', '-q', '--allow-empty', '-m', 'r')
            git('tag', '-a', 'v9.9.9', '-m', 'v9.9.9')
            commit = git('rev-parse', 'HEAD').stdout.strip()
            out = subprocess.run(['bash', str(script), 'v9.9.9'], cwd=folder, capture_output=True, text=True,
                                 check=True).stdout.strip()
            self.assertEqual(out, 'bash <(curl -fsSL https://raw.githubusercontent.com/ayman-trabelsi/floral-dotfiles/'
                                  f'{commit}/setup/bootstrap.sh) --commit {commit}')
            self.assertNotEqual(subprocess.run(['bash', str(script), 'v0.0.0'], cwd=folder,
                                               capture_output=True).returncode, 0)
