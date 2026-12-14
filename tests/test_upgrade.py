"""setup/upgrade.py moves an older install (~/.config as the repository) to the linked layout."""
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / 'setup/upgrade.py'
spec = importlib.util.spec_from_file_location('floral_upgrade', SCRIPT)
upgrade = importlib.util.module_from_spec(spec)
spec.loader.exec_module(upgrade)


def git(folder, *args):
    return subprocess.run(['git', '-C', str(folder), '-c', 'user.email=t@example.invalid', '-c', 'user.name=t',
                           *args], check=True, capture_output=True, text=True).stdout


class UpgradeTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.config = self.home / '.config'
        old = {'hypr/hyprland.lua': 'old stub\n', 'waybar/style.base.css': 'bar\n', 'desktop/floral': '# old\n',
               'README.md': 'readme\n', 'install.sh': 'old installer\n',
               '.gitignore': '/*\n!/hypr/\n!/waybar/\n!/desktop/\n!/README.md\n!/install.sh\n!/.gitignore\n'
                             '/hypr/monitors.lua\n/waybar/config\n'}
        for name, text in old.items():
            (self.config / name).parent.mkdir(parents=True, exist_ok=True)
            (self.config / name).write_text(text)
        git(self.config, 'init', '-q', '-b', 'main'); git(self.config, 'add', '.'); git(self.config, 'commit', '-qm', 'old')
        remote = self.home / 'remote.git'
        subprocess.run(['git', 'clone', '-q', '--bare', str(self.config), str(remote)], check=True)
        git(self.config, 'remote', 'add', 'origin', str(remote)); git(self.config, 'fetch', '-q', 'origin')
        git(self.config, 'branch', '-q', '--set-upstream-to=origin/main')
        # Personal files (ignored), a unit link, and another app's settings.
        (self.config / 'hypr/monitors.lua').write_text('-- my displays\n')
        (self.config / 'waybar/config').write_text('{"mine": true}\n')
        (self.config / 'hypr/custom').mkdir()
        (self.config / 'hypr/custom/look.lua').write_text('-- my look\n')
        (self.config / 'hypr/wants').symlink_to('/usr/lib/systemd/user/example.service')
        (self.config / 'otherapp').mkdir()
        (self.config / 'otherapp/settings').write_text('keep me\n')
        (self.config / 'dark-floral').mkdir()
        (self.config / 'dark-floral/design.json').write_text('{}\n')
        # The new clone.
        self.clone = self.home / '.local/share/floral-dotfiles'
        new = {'dotfiles/.config/hypr/hyprland.lua': 'new stub\n', 'dotfiles/.config/waybar/style.base.css': 'bar\n',
               'dotfiles/.config/desktop/floral': '# new\n', 'dotfiles/.config/osd/osd.py': '# new folder\n',
               'dotfiles/.config/.gitignore': '/*\n!/hypr/\n!/waybar/\n!/desktop/\n!/osd/\n!/.gitignore\n'
                                              '/hypr/monitors.lua\n/hypr/custom/\n/hypr/wants\n/waybar/config\n',
               'README.md': 'readme\n', 'setup/install.sh': 'installer\n'}
        for name, text in new.items():
            (self.clone / name).parent.mkdir(parents=True, exist_ok=True)
            (self.clone / name).write_text(text)
        git(self.clone, 'init', '-q', '-b', 'main'); git(self.clone, 'add', '.'); git(self.clone, 'commit', '-qm', 'new')
        self.source = self.clone / 'dotfiles/.config'
        self.home_patch = patch.object(Path, 'home', return_value=self.home)
        self.home_patch.start(); self.addCleanup(self.home_patch.stop)

    def run_upgrade(self, *extra):
        return upgrade.main(['--config', str(self.config), '--clone', str(self.clone), '--no-finish', *extra])

    def test_plan_changes_nothing(self):
        before = sorted(str(p) for p in self.home.rglob('*'))
        self.assertEqual(self.run_upgrade('--plan'), 0)
        self.assertEqual(before, sorted(str(p) for p in self.home.rglob('*')))

    def test_folders_become_links_and_personal_files_move_with_them(self):
        self.assertEqual(self.run_upgrade('--yes'), 0)
        for name in ('hypr', 'waybar', 'desktop', 'osd'):
            self.assertTrue((self.config / name).is_symlink(), name)
            self.assertEqual((self.config / name).resolve(), (self.source / name).resolve())
        self.assertEqual((self.config / 'hypr/hyprland.lua').read_text(), 'new stub\n')
        self.assertEqual((self.config / 'hypr/monitors.lua').read_text(), '-- my displays\n')
        self.assertEqual((self.config / 'hypr/custom/look.lua').read_text(), '-- my look\n')
        self.assertEqual(os.readlink(self.config / 'hypr/wants'), '/usr/lib/systemd/user/example.service')
        self.assertEqual((self.config / 'waybar/config').read_text(), '{"mine": true}\n')
        # Only Floral's folders changed; its private state and other apps stay in ~/.config.
        self.assertEqual((self.config / 'otherapp/settings').read_text(), 'keep me\n')
        self.assertFalse((self.config / 'dark-floral').is_symlink())
        for gone in ('.git', 'README.md', 'install.sh', '.gitignore'):
            self.assertFalse(os.path.lexists(self.config / gone), gone)
        backup = next(self.home.glob('floral-old-layout-*'))
        self.assertEqual((backup / 'hypr/monitors.lua').read_text(), '-- my displays\n')
        self.assertTrue((backup / '.git').is_dir())
        self.assertEqual(git(self.clone, 'status', '--porcelain'), '')  # personal files stay out of Git
        self.assertEqual(self.run_upgrade('--yes'), 1)  # no old install any more

    def test_a_failure_puts_everything_back(self):
        upgrade.check_old(self.config)
        p = upgrade.plan(self.config, self.clone)
        with self.assertRaises(upgrade.UpgradeError):
            upgrade.apply(p, self.home / 'backup', fail_after=2)
        for name in ('hypr', 'waybar', 'desktop'):
            self.assertFalse((self.config / name).is_symlink(), name)
        self.assertEqual((self.config / 'hypr/hyprland.lua').read_text(), 'old stub\n')
        self.assertEqual((self.config / 'hypr/monitors.lua').read_text(), '-- my displays\n')
        self.assertTrue((self.config / '.git').is_dir())

    def test_uncommitted_changes_stop_it(self):
        (self.config / 'hypr/hyprland.lua').write_text('edited\n')
        self.assertEqual(self.run_upgrade('--yes'), 1)
        self.assertFalse((self.config / 'hypr').is_symlink())


if __name__ == '__main__':
    unittest.main()
