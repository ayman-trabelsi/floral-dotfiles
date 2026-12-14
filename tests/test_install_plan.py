"""install_plan.py must describe install.sh's changes from the machine's real state."""
from argparse import Namespace
from pathlib import Path
import subprocess
import tempfile
import unittest

import install_plan


def fake(installed=(), enabled=(), running=(), upgradable=None):
    def run(args):
        if args == ['checkupdates']:
            if upgradable is None:
                return None  # not installed
            return subprocess.CompletedProcess(args, 0 if upgradable else 2,
                                               ''.join(f'{p} 1-1 -> 2-1\n' for p in upgradable), '')
        if args[:2] == ['pacman', '-T']:
            missing = [p for p in args[2:] if p not in installed]
            return subprocess.CompletedProcess(args, 127 if missing else 0, '\n'.join(missing) + '\n', '')
        if 'is-enabled' in args:
            return subprocess.CompletedProcess(args, 0, 'enabled\n' if args[-1] in enabled else 'disabled\n', '')
        if 'is-active' in args:
            return subprocess.CompletedProcess(args, 0 if args[-1] in running else 3, '', '')
        raise AssertionError(args)
    return run


def args(**extra):
    values = dict(aur=False, firewall=False, login='sddm', display_manager='', keyboard=None, packages=['git', 'kitty'],
                  aur_packages=['waypaper'], units=['waybar.service', 'swaync.service'])
    values.update(extra)
    return Namespace(**values)


class InstallPlanTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root, self.home = Path(temp.name) / 'cfg', Path(temp.name) / 'home'
        (self.root / 'desktop/defaults/waybar').mkdir(parents=True)
        (self.root / 'desktop/defaults/waybar/config').write_text('{}')
        (self.root / 'desktop/defaults/hypr').mkdir(parents=True)
        (self.root / 'desktop/defaults/hypr/monitors.lua').write_text('')
        (self.root / 'hypr').mkdir(parents=True)
        (self.root / 'hypr/monitors.lua').write_text('mine')
        (self.root / 'bash').mkdir()
        (self.root / 'bash/bashrc').write_text('')
        (self.root / 'bash/bash_profile').write_text('')
        self.home.mkdir()

    def sections(self, run, **extra):
        return dict(install_plan.plan(self.root, self.home, args(**extra), run))

    def test_lists_only_missing_packages_and_disabled_units(self):
        plan = self.sections(fake(installed={'git'}, enabled={'waybar.service'}))
        self.assertEqual(plan['Packages (sudo pacman -Syu --needed)'][0], '1 to install: kitty')
        units = plan['User services enabled for your next login (none are started now)']
        self.assertEqual(units, ['swaync.service'])
        self.assertIn('Skipped', plan['AUR packages'][0])

    def test_upgrades_are_listed_when_checkupdates_is_there(self):
        plan = self.sections(fake(upgradable=['linux', 'mesa']))
        self.assertIn('2 installed packages are upgraded in the same step: linux mesa',
                      plan['Packages (sudo pacman -Syu --needed)'])
        plan = self.sections(fake(upgradable=[]))
        self.assertIn('No installed package has an upgrade waiting.', plan['Packages (sudo pacman -Syu --needed)'])

    def test_a_fresh_home_plans_the_folders_moved_and_the_revision(self):
        source = self.root
        subprocess.run(['git', 'init', '-q', str(source)], check=True)
        subprocess.run(['git', '-C', str(source), 'add', '.'], check=True)
        subprocess.run(['git', '-C', str(source), '-c', 'user.name=t', '-c', 'user.email=t@example.invalid',
                        'commit', '-qm', 'x'], check=True)
        config = self.home / '.config'
        (config / 'hypr').mkdir(parents=True)
        (config / 'hypr/mine.conf').write_text('old')
        (config / 'Code').mkdir()
        plan = dict(install_plan.plan(source, self.home, args(source=source, config=config, revision='abc (main)',
                                                              clone='/x'), fake()))
        self.assertEqual(plan['Source'], ['Revision: abc (main)', 'Downloaded to /x (only this commit).'])
        self.assertEqual(plan['Folders in ~/.config moved to ~/floral-backup-<date>/ and replaced by links into Floral'],
                         ['hypr'])
        # hypr/monitors.lua already exists in the clone, so only waybar/config is new.
        self.assertEqual(plan['Settings files created from desktop/defaults/'], ['waybar/config'])

    def test_pacman_missing_does_not_crash(self):
        run = fake()
        plan = install_plan.plan(self.root, self.home, args(),
                                 lambda a: None if a[0] == 'pacman' else run(a))
        self.assertIn('cannot be listed', dict(plan)['Packages (sudo pacman -Syu --needed)'][0])

    def test_seeds_only_new_settings_and_names_replaced_home_files(self):
        (self.home / '.bashrc').write_text('mine')
        (self.home / '.bash_profile').symlink_to(self.root / 'bash/bash_profile')
        plan = self.sections(fake())
        self.assertEqual(plan['Settings files created from desktop/defaults/'], ['waybar/config'])
        replaced = plan['Files in your home folder replaced by links into ~/.config']
        self.assertEqual(len(replaced), 1)
        self.assertTrue(replaced[0].startswith('~/.bashrc'))

    def test_system_services_respect_other_network_and_firewall(self):
        plan = self.sections(fake(running={'dhcpcd.service', 'nftables.service'}), firewall=True)
        system = plan['System services (sudo)']
        self.assertIn('NetworkManager: not enabled, because dhcpcd.service is active.', system)
        self.assertIn('Firewall: left alone, because nftables.service is active.', system)
        self.assertTrue(any(line.startswith('Login: SDDM enabled') for line in system))
        ssh = self.sections(fake(running={'sshd.service'}), firewall=True)['System services (sudo)']
        self.assertTrue(any('SSH stays reachable' in line for line in ssh))

    def test_the_firewall_is_left_alone_unless_asked(self):
        system = self.sections(fake())['System services (sudo)']
        self.assertIn('Firewall: left as it is (add --firewall to turn on ufw).', system)

    def test_login_follows_the_choice_and_an_existing_display_manager(self):
        console = self.sections(fake(), login='console')['System services (sudo)']
        self.assertTrue(any('tty1' in line for line in console))
        kept = self.sections(fake(), login='keep', display_manager='gdm.service')['System services (sudo)']
        self.assertIn('Login: gdm.service stays your login screen; pick Hyprland (uwsm-managed) there.', kept)

    def test_aur_and_keyboard(self):
        plan = self.sections(fake(), aur=True, keyboard='fr')
        self.assertEqual(plan['AUR packages (yay)'], ['waypaper'])
        self.assertIn('fr', plan['Settings adapted to this machine'][0])

    def test_describe_says_nothing_changed(self):
        text = install_plan.describe(install_plan.plan(self.root, self.home, args(), fake()))
        self.assertTrue(text.startswith('Dry run: nothing was changed.'))
        self.assertIn('  - waybar.service swaync.service', text)


if __name__ == '__main__':
    unittest.main()
