"""Run the real installer with disposable HOME and fake package/service commands."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class InstallTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='floral-install-')
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name) / 'new user'
        self.root = self.home / '.config'
        self.root.mkdir(parents=True)
        # The clone, as setup/bootstrap.sh leaves it: repository in ~/.local/share, folders linked.
        self.repo = self.home / '.local/share/floral-dotfiles'
        names = subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT).decode().split('\0')
        names += ['dotfiles/.config/hypr/scripts/setup_desktop.py']
        for name in filter(None, names):
            src = ROOT / name
            if not src.exists() and not src.is_symlink():
                continue
            dest = self.repo / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            if src.is_symlink():
                dest.symlink_to(os.readlink(src))
            else:
                shutil.copy2(src, dest)
        subprocess.run(['git', 'init', '-q', str(self.repo)], check=True)
        subprocess.run(['git', '-C', str(self.repo), 'add', '-f', '.'], check=True)
        subprocess.run(['git', '-C', str(self.repo), '-c', 'user.name=Test', '-c', 'user.email=test@example.com',
                        'commit', '-qm', 'fixture'], check=True)
        source = self.repo / 'dotfiles/.config'
        for entry in source.iterdir():
            if entry.name != '.gitignore':
                (self.root / entry.name).symlink_to(entry)
        self.bin = self.home / 'bin'
        self.bin.mkdir()
        self.log = self.home / 'commands.jsonl'
        dispatcher = '''#!/usr/bin/env python3
import json, os, pathlib, sys
name = pathlib.Path(sys.argv[0]).name
args = sys.argv[1:]
with open(os.environ['INSTALL_TEST_LOG'], 'a') as stream:
    stream.write(json.dumps([name, *args]) + '\\n')
if name == 'id': print(os.environ.get('INSTALL_TEST_UID', '1000'))
elif name == 'sudo':
    if args[:1] == ['-n']: args = args[1:]
    if args[:1] == ['sshd']:
        if os.environ.get('INSTALL_TEST_SSHD_PORT'): print('port ' + os.environ['INSTALL_TEST_SSHD_PORT'])
        sys.exit(0)
    if args[0] == 'pacman' and os.environ.get('INSTALL_TEST_FAIL_PACKAGES'): sys.exit(9)
    if args[0] == 'test': sys.exit(0 if os.environ.get('INSTALL_TEST_SDDM_STATE') else 1)
    if args[0] == 'tee': open(os.environ['INSTALL_TEST_LOG'] + '.tee', 'w').write(sys.stdin.read())
elif name == 'pacman': sys.exit(0 if os.environ.get('INSTALL_TEST_LUMINOUS') else 1)
elif name == 'ss':
    if os.environ.get('INSTALL_TEST_SSHD_PORT'): print('LISTEN 0 128 0.0.0.0:' + os.environ['INSTALL_TEST_SSHD_PORT'] + ' 0.0.0.0:*')
elif name == 'systemctl':
    if args[-1] == 'sshd.service' and ('is-active' in args or 'is-enabled' in args):
        ssh = 'INSTALL_TEST_SSHD_PORT' in os.environ
        print('active' if ssh and 'is-active' in args else 'enabled' if ssh else 'inactive'); sys.exit(0 if ssh else 3)
    if 'is-active' in args or 'is-enabled' in args: sys.exit(0 if os.environ.get('INSTALL_TEST_NETWORK_MANAGER') else 1)
    if 'show' in args: print(os.environ.get('INSTALL_TEST_DM', 'display-manager.service'))
'''
        for name in ('sudo', 'systemctl', 'pacman', 'id', 'xdg-user-dirs-update', 'ss',
                     'update-desktop-database', 'firefox', 'yay'):
            path = self.bin / name
            path.write_text(dispatcher)
            path.chmod(0o755)
        self.env = dict(os.environ, HOME=str(self.home), PATH=str(self.bin)+':'+os.environ['PATH'],
                        XDG_STATE_HOME=str(self.home/'.local/state'), INSTALL_TEST_LOG=str(self.log))
        for name in ('WAYLAND_DISPLAY', 'HYPRLAND_INSTANCE_SIGNATURE', 'XDG_CONFIG_HOME'):
            self.env.pop(name, None)
        (self.home / '.bashrc').write_text('original shell\n')

    def install(self, *args):
        return subprocess.run(['bash', str(self.repo/'setup/install.sh'), *args], cwd=self.home,
                              env=self.env, text=True, capture_output=True, timeout=30)

    def commands(self):
        return [json.loads(line) for line in self.log.read_text().splitlines()] if self.log.exists() else []

    def test_fresh_install_adapts_paths_and_enables_complete_desktop(self):
        result = self.install('--keyboard', 'us')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        commands = self.commands()
        packages = next(c for c in commands if c[:2] == ['sudo', 'pacman'])
        for package in ('python-gobject', 'python-cairo', 'gtk-layer-shell', 'networkmanager',
                        'pipewire', 'pipewire-pulse', 'noto-fonts', 'qt5-wayland', 'firefox'):
            self.assertIn(package, packages)
        self.assertIn('-Syu', packages)
        enables = [c for c in commands if c[:3] == ['systemctl', '--user', 'enable']]
        for service in ('nwg-dock.service', 'hypridle.service', 'osd-server.service',
                        'battery-watch.timer', 'pipewire.socket', 'wireplumber.service',
                        'udiskie.service', 'gnome-keyring-daemon.socket', 'gcr-ssh-agent.socket'):
            self.assertTrue(any(service in c for c in enables), service)
        self.assertIn(['sudo', 'systemctl', 'enable', 'paccache.timer'], commands)
        # The firewall is opt-in: a default install never touches its policy.
        self.assertFalse(any(c[:2] == ['sudo', 'ufw'] or 'ufw.service' in c for c in commands))
        for package in ('gnome-keyring', 'udisks2', 'gvfs', 'tumbler', 'pacman-contrib'):
            self.assertIn(package, packages)
        self.assertFalse(any('--now' in c for c in enables))
        # A fresh PC boots to the SDDM login screen with Hyprland via uwsm preselected.
        self.assertIn(['sudo', 'systemctl', 'enable', 'sddm.service'], commands)
        # ...in Floral's own login theme.
        self.assertIn(['sudo', 'ln', '-sfn', 'user/theme.conf.user', '/usr/share/sddm/themes/floral/theme.conf.user'], commands)
        state = Path(str(self.log) + '.tee').read_text()
        self.assertIn('Session=/usr/share/wayland-sessions/hyprland-uwsm.desktop', state)
        self.assertIn('User=', state)
        self.assertFalse((self.root/'bash/profile.local.sh').exists())
        self.assertFalse(any(c[0]=='yay' for c in commands))
        for name in ('hypr/hyprland.lua', 'waybar/config', 'hypr/hyprlock.conf',
                     'systemd/user/floral-calendar.service', 'systemd/user/swaync.service.d/views.conf'):
            self.assertNotIn('@HOME@', (self.root/name).read_text(), name)
        self.assertIn('hypr/floral.lua', (self.root/'hypr/hyprland.lua').read_text())
        self.assertIn('kb_layout = "us"', (self.root/'hypr/custom/input.lua').read_text())
        self.assertIn('output = ""', (self.root/'hypr/monitors.lua').read_text())
        appearance = json.loads((self.root/'hypr/settings/appearance.json').read_text())
        self.assertTrue(Path(appearance['wallpaper']).is_file())
        self.assertNotIn('luminous', (self.root/'xdg-desktop-portal/hyprland-portals.conf').read_text())
        self.assertTrue((self.home/'.bashrc').is_symlink())
        # local-ai is opt-in: without llama.cpp there is no key file and no bar button.
        self.assertFalse((self.root/'llama.env').exists())
        self.assertNotIn('custom/llama', json.loads((self.root/'waybar/config').read_text())['group/hardware']['modules'])

    def test_dry_run_lists_the_plan_and_changes_nothing(self):
        before = sorted(str(p.relative_to(self.home)) for p in self.home.rglob('*'))
        hooks = subprocess.run(['git', '-C', str(self.repo), 'config', 'core.hooksPath'],
                               capture_output=True, text=True).stdout
        result = self.install('--dry-run', '--keyboard', 'fr')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('Dry run: nothing was changed', result.stdout)
        self.assertIn('~/.bashrc', result.stdout)
        self.assertIn('Keyboard layout fr', result.stdout)
        self.assertIn('wireplumber.service', result.stdout)
        self.assertIn('Login: SDDM enabled', result.stdout)
        commands = self.commands()
        self.assertFalse(any(c[0] in ('sudo', 'yay') for c in commands), commands)
        self.assertFalse(any(c[:2] == ['systemctl', '--user'] and 'enable' in c for c in commands))
        self.assertEqual((self.home/'.bashrc').read_text(), 'original shell\n')
        self.assertFalse((self.home/'.local/state').exists())
        after = sorted(str(p.relative_to(self.home)) for p in self.home.rglob('*')
                       if p != self.log and '__pycache__' not in p.parts)
        self.assertEqual(after, before)
        self.assertEqual(subprocess.run(['git', '-C', str(self.repo), 'config', 'core.hooksPath'],
                                        capture_output=True, text=True).stdout, hooks)

    def test_first_install_preserves_existing_display_layout(self):
        layout = self.root / 'hypr/monitors.lua'
        layout.parent.mkdir(parents=True, exist_ok=True)
        layout.write_text('-- my existing display layout\n')
        result = self.install()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(layout.read_text(), '-- my existing display layout\n')

    def test_rerun_preserves_preferences_secrets_and_original_backups(self):
        server = self.home/'llama.cpp/llama-server'; server.parent.mkdir(parents=True); server.write_text('')
        result = self.install()
        self.assertEqual((self.root/'llama.env').stat().st_mode & 0o777, 0o600)
        self.assertIn('custom/llama', json.loads((self.root/'waybar/config').read_text())['group/hardware']['modules'])
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
        state = self.home/'.local/state/dark-floral'
        backup = Path((state/'last-install-backup').read_text().strip())
        self.assertEqual((backup/'home/.bashrc').read_text(), 'original shell\n')
        (self.root/'hypr/monitors.lua').write_text('-- my displays\n')
        (self.root/'themes/.current').write_text('my-theme\n')
        image = self.home/'my wallpaper.png'; image.write_bytes(b'image')
        settings = self.root/'hypr/settings/appearance.json'
        (self.home/'.local/share/icons/Custom').mkdir(parents=True)
        settings.write_text(json.dumps({'wallpaper':str(image), 'icon_theme':'Custom'}))
        secret = (self.root/'llama.env').read_bytes()
        result = self.install()
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
        self.assertEqual((self.root/'hypr/monitors.lua').read_text(), '-- my displays\n')
        self.assertEqual(json.loads(settings.read_text())['icon_theme'], 'Custom')
        self.assertEqual((self.root/'themes/.current').read_text(), 'my-theme\n')
        self.assertEqual((self.root/'llama.env').read_bytes(), secret)
        self.assertEqual((backup/'home/.bashrc').read_text(), 'original shell\n')
        env = (self.root/'uwsm/env-hyprland').read_text()
        self.assertEqual(env.count('export PATH="$HOME/.local/bin:$PATH"'), 1)

    def test_reinstall_then_uninstall_puts_back_what_was_there_before_the_first_install(self):
        mine = self.home / 'my-dotfiles/profile'
        mine.parent.mkdir(parents=True)
        mine.write_text('my profile\n')
        (self.home / '.bash_profile').symlink_to(mine)
        launcher = next((self.repo / 'dotfiles/.config/desktop-overrides').glob('*.desktop'), None)
        if launcher:
            own = self.home / '.local/share/applications' / launcher.name
            own.parent.mkdir(parents=True)
            own.write_text('[Desktop Entry]\nName=Mine\n')
        for _ in range(2):
            result = self.install()
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue((self.home / '.bashrc').is_symlink())
        import sys
        sys.path.insert(0, str(ROOT / 'dotfiles/.config/desktop'))
        import uninstall
        steps = uninstall.plan(self.root, self.home, self.home / '.local/state')
        uninstall.apply(steps, self.home, run=lambda a: subprocess.CompletedProcess(a, 0, '', ''))
        self.assertEqual((self.home / '.bashrc').read_text(), 'original shell\n')
        self.assertTrue((self.home / '.bash_profile').is_symlink())
        self.assertEqual((self.home / '.bash_profile').read_text(), 'my profile\n')
        if launcher:
            self.assertEqual(own.read_text(), '[Desktop Entry]\nName=Mine\n')
        self.assertFalse(os.path.lexists(self.home / '.local/bin/floral'))
        self.assertFalse(os.path.lexists(self.home / '.local/bin/theme-switch'))
        self.assertFalse([p for p in self.home.rglob('*') if p.is_symlink() and not p.exists()
                          and 'floral-removed-' not in str(p) and '.local/state' not in str(p)])

    def test_firewall_option_goes_through_floral_firewall_and_keeps_a_custom_ssh_port(self):
        (self.bin / 'ufw').write_text('#!/bin/sh\n')
        (self.bin / 'ufw').chmod(0o755)
        self.env['INSTALL_TEST_SSHD_PORT'] = '2222'
        result = self.install('--firewall')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        commands = [' '.join(c) for c in self.commands()]
        self.assertIn('sudo ufw limit 2222/tcp', commands)
        self.assertNotIn('sudo ufw limit ssh', commands)
        self.assertIn('sudo ufw --force enable', commands)

    def test_firewall_option_changes_nothing_when_the_ssh_port_is_unknown(self):
        (self.bin / 'ufw').write_text('#!/bin/sh\n')
        (self.bin / 'ufw').chmod(0o755)
        self.env['INSTALL_TEST_SSHD_PORT'] = ''
        result = self.install('--firewall')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('Firewall not changed', result.stderr)
        self.assertFalse(any(c[:2] == ['sudo', 'ufw'] for c in self.commands()))

    def test_existing_personal_configs_survive_default_seeding_byte_for_byte(self):
        result=self.install()
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        paths=['hypr/hyprland.lua','hypr/hyprlock.conf','swaync/config.json','swaync/right.json',
               'waybar/config','systemd/user/floral-calendar.service','systemd/user/swaync.service.d/views.conf']
        import sys
        sys.path.insert(0,str(ROOT/'dotfiles/.config/desktop'))
        from defaults import seed_defaults
        originals={name:(self.root/name).read_bytes()+b'\n# private preference\n' for name in paths}
        for name,data in originals.items():(self.root/name).write_bytes(data)
        seed_defaults(self.root)
        for name,data in originals.items():self.assertEqual((self.root/name).read_bytes(),data,name)

    def test_package_failure_stops_before_config_changes(self):
        self.env['INSTALL_TEST_FAIL_PACKAGES'] = '1'
        before = (self.root/'desktop/defaults/hypr/hyprland.lua').read_bytes()
        result = self.install()
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual((self.root/'desktop/defaults/hypr/hyprland.lua').read_bytes(), before)
        self.assertFalse((self.root/'hypr/hyprland.lua').exists())
        self.assertFalse((self.home/'.bashrc').is_symlink())

    def test_root_and_unknown_options_are_rejected_before_installing(self):
        self.env['INSTALL_TEST_UID'] = '0'
        self.assertNotEqual(self.install().returncode, 0)
        self.assertFalse(any(c[0]=='sudo' for c in self.commands()))
        self.env['INSTALL_TEST_UID'] = '1000'
        self.assertNotEqual(self.install('--unknown').returncode, 0)
        self.assertFalse(any(c[0]=='sudo' for c in self.commands()))

    def test_an_existing_display_manager_is_kept(self):
        self.env['INSTALL_TEST_DM'] = 'gdm.service'
        self.assertNotEqual(self.install('--enable-sddm').returncode, 0)
        self.assertFalse(any(c[0]=='sudo' for c in self.commands()))
        result = self.install()
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
        self.assertFalse(any('sddm.service' in c for c in self.commands()))
        self.assertIn('pick Hyprland (uwsm-managed) on your login screen (gdm.service)', result.stdout)

    def test_an_earlier_sddm_choice_is_not_overwritten(self):
        self.env['INSTALL_TEST_SDDM_STATE'] = '1'
        result = self.install()
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
        self.assertIn(['sudo', 'systemctl', 'enable', 'sddm.service'], self.commands())
        self.assertFalse(any(c[:2] == ['sudo', 'tee'] for c in self.commands()))

    def test_no_sddm_starts_hyprland_after_a_tty1_login_once(self):
        for _ in range(2):
            result = self.install('--no-sddm')
            self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
        self.assertFalse(any('sddm.service' in c for c in self.commands()))
        profile = (self.root/'bash/profile.local.sh').read_text()
        self.assertEqual(profile.count('exec uwsm start hyprland.desktop'), 1)
        self.assertIn('uwsm check may-start', profile)
        subprocess.run(['bash', '-n', str(self.root/'bash/profile.local.sh')], check=True)

    def test_help_and_wrong_xdg_directory_do_not_change_the_machine(self):
        self.assertEqual(self.install('--help').returncode, 0)
        self.assertEqual(self.commands(), [])
        self.env['XDG_CONFIG_HOME'] = str(self.home/'elsewhere')
        self.assertNotEqual(self.install().returncode, 0)
        self.assertFalse(any(c[0]=='sudo' for c in self.commands()))

    def test_aur_portal_and_existing_network_manager(self):
        self.env['INSTALL_TEST_LUMINOUS'] = '1'
        self.env['INSTALL_TEST_NETWORK_MANAGER'] = '1'
        result = self.install('--aur')
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
        commands = self.commands()
        self.assertTrue(any(c[:3] == ['yay', '-S', '--needed'] for c in commands))
        self.assertFalse(any(c[:3] == ['sudo', 'systemctl', 'enable'] and 'NetworkManager.service' in c for c in commands))
        self.assertIn('RemoteDesktop=luminous', (self.root/'xdg-desktop-portal/hyprland-portals.conf').read_text())


if __name__ == '__main__':
    unittest.main()
