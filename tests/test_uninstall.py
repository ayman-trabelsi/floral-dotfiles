"""floral uninstall: plan is read-only; apply moves Floral aside and restores backups."""
from datetime import datetime
import json
import os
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

    def linked_home(self, folder):
        home = Path(folder)
        clone = home / '.local/share/floral-dotfiles'
        source = clone / 'dotfiles/.config'
        for name in ('hypr/hyprland.lua', 'desktop/floral', 'systemd/user/waybar.service', 'bash/bashrc',
                     'bash/bash_profile', 'themes/theme-switch'):
            (source / name).parent.mkdir(parents=True, exist_ok=True)
            (source / name).write_text('floral\n')
        git = lambda *a: subprocess.run(['git', '-C', str(clone), *a], check=True, capture_output=True)
        git('init', '-q'); git('add', '.')
        git('-c', 'user.email=t@example.invalid', '-c', 'user.name=t', 'commit', '-qm', 'x')
        root = home / '.config'
        root.mkdir(parents=True)
        for name in ('hypr', 'desktop', 'systemd', 'bash', 'themes'):
            (root / name).symlink_to(source / name)
        return home, root, source

    def test_a_newer_file_in_a_replaced_folder_is_kept_and_both_versions_stay(self):
        with tempfile.TemporaryDirectory() as folder:
            home, root, source = self.linked_home(folder)
            backup = home / 'floral-backup-1'
            (backup / 'hypr').mkdir(parents=True)
            (backup / 'hypr/monitors.lua').write_text('-- old displays\n')
            (backup / 'hypr/old.conf').write_text('old\n')
            (backup / 'waybar').mkdir()
            (backup / 'waybar/config').write_text('old bar\n')
            (home / '.floral-backup-path').write_text(str(backup) + '\n')
            # You replaced Floral's hypr link with a real folder holding a newer layout.
            (root / 'hypr').unlink()
            (root / 'hypr').mkdir()
            (root / 'hypr/monitors.lua').write_text('-- new displays\n')
            steps = uninstall.plan(root, home, home / 'state')
            text = uninstall.describe(steps)
            self.assertIn('Conflicts: 1', text)
            self.assertIn(f'{root}/hypr/monitors.lua', text)
            self.assertIn(str(backup / 'hypr/monitors.lua'), text)
            removed = uninstall.apply(steps, home, run=lambda a: subprocess.CompletedProcess(a, 0, '', ''),
                                      now=datetime(2026, 12, 14))
            self.assertEqual((root / 'hypr/monitors.lua').read_text(), '-- new displays\n')
            self.assertEqual((backup / 'hypr/monitors.lua').read_text(), '-- old displays\n')
            self.assertEqual((root / 'hypr/old.conf').read_text(), 'old\n')
            self.assertEqual((root / 'waybar/config').read_text(), 'old bar\n')
            self.assertIn('monitors.lua', (removed / 'conflicts.txt').read_text())

    def test_a_home_file_you_replaced_after_installing_is_kept(self):
        with tempfile.TemporaryDirectory() as folder:
            home, root, source = self.linked_home(folder)
            state = home / 'state/dark-floral'
            (state / 'originals/home').mkdir(parents=True)
            (state / 'originals/home/.bashrc').write_text('original shell\n')
            (state / 'originals/record.json').write_text(json.dumps(
                {'version': 1, 'entries': {'.bashrc': {'kind': 'file'}}}))
            (home / '.bashrc').write_text('my newer shell\n')
            steps = uninstall.plan(root, home, home / 'state')
            self.assertIn('~/.bashrc  (saved original: ' + str(state / 'originals/home/.bashrc'),
                          uninstall.describe(steps))
            uninstall.apply(steps, home, run=lambda a: subprocess.CompletedProcess(a, 0, '', ''),
                            now=datetime(2026, 12, 14))
            self.assertEqual((home / '.bashrc').read_text(), 'my newer shell\n')
            self.assertEqual((state / 'originals/home/.bashrc').read_text(), 'original shell\n')

    def test_old_backups_are_recovered_but_never_into_a_dangling_link(self):
        with tempfile.TemporaryDirectory() as folder:
            home, root, source = self.linked_home(folder)
            state = home / 'state/dark-floral'
            # An install from before the restore record: two snapshots, the oldest first.
            first, second = state / 'install-aaa', state / 'install-bbb'
            (first / 'home/.local/bin').mkdir(parents=True)
            (first / 'home/.bashrc').symlink_to(root / 'bash/bashrc')  # already Floral's: unknown
            (first / 'home/.bash_profile').write_text('original profile\n')
            (first / 'absent.json').write_text(json.dumps(['home/.local/bin/floral']))
            (second / 'home').mkdir(parents=True)
            (second / 'home/.bash_profile').symlink_to(root / 'bash/bash_profile')
            (second / 'absent.json').write_text('[]')
            os.utime(first / 'absent.json', (1, 1))
            (home / '.local/bin').mkdir(parents=True)
            for name, target in (('.bashrc', 'bash/bashrc'), ('.bash_profile', 'bash/bash_profile'),
                                 ('.local/bin/floral', 'desktop/floral')):
                (home / name).symlink_to(root / target)
            steps = uninstall.plan(root, home, home / 'state')
            self.assertIn('unknown', uninstall.describe(steps))
            uninstall.apply(steps, home, run=lambda a: subprocess.CompletedProcess(a, 0, '', ''),
                            now=datetime(2026, 12, 14))
            self.assertFalse(os.path.lexists(home / '.bashrc'))
            self.assertEqual((home / '.bash_profile').read_text(), 'original profile\n')
            self.assertFalse(os.path.lexists(home / '.local/bin/floral'))
            self.assertFalse([p for p in home.rglob('*') if p.is_symlink() and not p.exists() and state not in p.parents])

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
