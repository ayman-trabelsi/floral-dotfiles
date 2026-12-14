"""floral uninstall: plan is read-only; apply moves Floral aside and restores backups."""
from datetime import datetime
from pathlib import Path
import subprocess
import tempfile
import unittest

import uninstall


class UninstallTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.root = self.home / '.config'
        for name in ('hypr/hyprland.lua', 'waybar/config', 'systemd/user/waybar.service', 'desktop/floral'):
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / name).write_text('floral\n')
        (self.root / 'otherapp').mkdir()
        (self.root / 'otherapp/settings').write_text('keep me\n')
        git = lambda *a: subprocess.run(['git', '-C', str(self.root), *a], check=True, capture_output=True)
        git('init', '-q'); git('add', 'hypr', 'waybar', 'systemd', 'desktop')
        git('-c', 'user.email=t@example.invalid', '-c', 'user.name=t', 'commit', '-qm', 'x')
        # Installer backup holds the original .bashrc; bootstrap backup holds an old hypr folder.
        backup = self.home / 'state/dark-floral/install-1'
        (backup / 'home').mkdir(parents=True)
        (backup / 'home/.bashrc').write_text('original shell\n')
        (self.home / 'state/dark-floral/last-install-backup').write_text(str(backup) + '\n')
        boot = self.home / 'old-config'
        (boot / 'hypr').mkdir(parents=True)
        (boot / 'hypr/hyprland.conf').write_text('old hyprland\n')
        (self.home / '.floral-backup-path').write_text(str(boot) + '\n')
        (self.home / '.bashrc').symlink_to(self.root / 'bash/bashrc')
        self.calls = []

    def run_fake(self, args):
        self.calls.append(args)
        return subprocess.CompletedProcess(args, 0, '', '')

    def test_plan_changes_nothing(self):
        before = sorted(str(p) for p in self.home.rglob('*'))
        steps = uninstall.plan(self.root, self.home, self.home / 'state')
        self.assertIn('waybar.service', steps['units'])
        self.assertNotIn('pipewire.socket', steps['units'])
        self.assertIn('Disable', uninstall.describe(steps))
        self.assertEqual(before, sorted(str(p) for p in self.home.rglob('*')))

    def test_apply_moves_floral_aside_and_restores(self):
        steps = uninstall.plan(self.root, self.home, self.home / 'state')
        removed = uninstall.apply(steps, self.home, run=self.run_fake, now=datetime(2026, 12, 2))
        self.assertEqual((self.root / 'otherapp/settings').read_text(), 'keep me\n')
        self.assertFalse((self.root / '.git').exists())
        self.assertFalse((self.root / 'waybar').exists())
        self.assertEqual((self.root / 'hypr/hyprland.conf').read_text(), 'old hyprland\n')
        self.assertFalse((self.root / 'hypr/hyprland.lua').exists())
        self.assertEqual((removed / 'hypr/hyprland.lua').read_text(), 'floral\n')
        self.assertEqual((self.home / '.bashrc').read_text(), 'original shell\n')
        self.assertTrue(any(c[:4] == ['systemctl', '--user', 'disable', '--now'] for c in self.calls))


class LinkedUninstallTests(unittest.TestCase):
    """The linked install: a clone in ~/.local/share with its folders linked into ~/.config."""

    def test_links_go_and_the_clone_moves_aside(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            clone = home / '.local/share/floral-dotfiles'
            source = clone / 'dotfiles/.config'
            for name in ('hypr/hyprland.lua', 'desktop/floral', 'systemd/user/waybar.service'):
                (source / name).parent.mkdir(parents=True, exist_ok=True)
                (source / name).write_text('floral\n')
            git = lambda *a: subprocess.run(['git', '-C', str(clone), *a], check=True, capture_output=True)
            git('init', '-q'); git('add', '.')
            git('-c', 'user.email=t@example.invalid', '-c', 'user.name=t', 'commit', '-qm', 'x')
            (source / 'hypr/monitors.lua').write_text('-- my displays\n')  # personal, untracked
            root = home / '.config'
            (root / 'otherapp').mkdir(parents=True)
            for name in ('hypr', 'desktop', 'systemd'):
                (root / name).symlink_to(source / name)
            steps = uninstall.plan(root, home, home / 'state')
            self.assertEqual(sorted(steps['move']), ['desktop', 'hypr', 'systemd'])
            self.assertIn('links', uninstall.describe(steps))
            removed = uninstall.apply(steps, home, run=lambda a: subprocess.CompletedProcess(a, 0, '', ''),
                                      now=datetime(2026, 12, 5))
            self.assertFalse(any(p.is_symlink() for p in root.iterdir()))
            self.assertTrue((root / 'otherapp').is_dir())
            self.assertFalse(clone.exists())
            self.assertEqual((removed / 'floral-dotfiles/dotfiles/.config/hypr/monitors.lua').read_text(),
                             '-- my displays\n')
