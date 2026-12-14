import json
import subprocess
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

from doctor import probe, inspect_desktop


class DoctorTests(unittest.TestCase):
    def test_missing_command_and_timeout_are_reported(self):
        for error in (FileNotFoundError(), subprocess.TimeoutExpired('tool', 3)):
            with patch('doctor.subprocess.run', side_effect=error):
                result = probe(['tool'])
            self.assertNotEqual(result.returncode, 0)
            self.assertTrue(result.stderr)

    def test_offline_checks_skip_session_and_reject_unsafe_theme_name(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'themes').mkdir()
            (root / 'themes/.current').write_text('../private')
            with patch('doctor.shutil.which', return_value='/usr/bin/tool'):
                checks = inspect_desktop(root, env={}, run=lambda args: subprocess.CompletedProcess(args, 0, '', ''))
            by_name = {c['name']: c for c in checks}
            self.assertEqual(by_name['Hyprland configuration']['status'], 'skip')
            self.assertEqual(by_name['Theme']['status'], 'fail')

    def test_unreachable_session_is_not_reported_healthy(self):
        with tempfile.TemporaryDirectory() as folder:
            def denied(args):
                return subprocess.CompletedProcess(args, 1, '', 'unavailable')
            checks = inspect_desktop(Path(folder), env={'HYPRLAND_INSTANCE_SIGNATURE': 'test'}, run=denied)
            by_name = {c['name']: c for c in checks}
            self.assertEqual(by_name['Hyprland configuration']['status'], 'fail')
            self.assertEqual(by_name['Desktop services']['status'], 'warn')

    def test_probe_uses_timeout_and_never_shell(self):
        with patch('doctor.subprocess.run', return_value=subprocess.CompletedProcess([], 0, '', '')) as run:
            probe(['hyprctl', 'configerrors'])
        self.assertFalse(run.call_args.kwargs.get('shell', False))
        self.assertLessEqual(run.call_args.kwargs['timeout'], 5)

    def test_one_active_portal_does_not_hide_an_inactive_backend(self):
        with tempfile.TemporaryDirectory() as folder:
            def partial(args):
                return subprocess.CompletedProcess(args, 0, 'active\ninactive\n', '')
            checks = inspect_desktop(Path(folder), env={'HYPRLAND_INSTANCE_SIGNATURE': 'test'}, run=partial)
        portal = next(c for c in checks if c['name'] == 'Desktop portals')
        self.assertEqual(portal['status'], 'warn')


class OptionalAssetsTests(unittest.TestCase):
    def test_absent_local_only_assets_do_not_warn(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder); (root/'desktop').mkdir()
            (root/'desktop/runtime-files.json').write_text(json.dumps({'personal':[], 'generated':[], 'optional':['fastfetch/private.png']}))
            checks=inspect_desktop(root,env={},run=lambda args:subprocess.CompletedProcess(args,0,'',''))
            runtime=next(c for c in checks if c['name']=='Runtime files')
            self.assertEqual(runtime['status'],'pass')


class ServiceCheckTests(unittest.TestCase):
    def fake(self, states):
        import subprocess as sp
        blocks = '\n\n'.join(f'Id={u}.service\nLoadState={l}\nActiveState={a}\nUnitFileState={e}'
                             for u, (l, a, e) in states.items())
        def run(args):
            if args[0] == 'journalctl':
                return sp.CompletedProcess(args, 0, self.journal, '')
            if args[0] == 'pgrep':
                return sp.CompletedProcess(args, 0, self.rivals, '')
            return sp.CompletedProcess(args, 0, blocks + '\n', '')
        return run

    journal, rivals = '', ''

    def test_states_are_told_apart_with_fix_commands(self):
        import doctor
        units = ('waybar', 'nwg-drawer', 'hyprpolkitagent', 'cliphist-text', 'cliphist-image', 'nm-applet')
        run = self.fake({'waybar': ('loaded', 'active', 'enabled'),
                         'nwg-drawer': ('loaded', 'failed', 'enabled'),
                         'hyprpolkitagent': ('not-found', 'inactive', ''),
                         'cliphist-text': ('loaded', 'inactive', 'enabled'),
                         'cliphist-image': ('loaded', 'inactive', 'disabled'),
                         'nm-applet': ('loaded', 'inactive', 'disabled')})
        checks = {c['name']: c for c in doctor.service_checks(run, units)}
        self.assertEqual(checks['Failed service: nwg-drawer']['fix'],
                         'systemctl --user reset-failed nwg-drawer.service; systemctl --user restart nwg-drawer.service')
        self.assertIn('sudo pacman -S --needed hyprpolkitagent', checks['Missing services']['fix'])
        self.assertEqual(checks['Services waiting for next login']['status'], 'pass')
        self.assertIn('cliphist-text', checks['Services waiting for next login']['detail'])
        # nm-applet is optional since 1.17.0 (one network icon), so only cliphist-image is reported.
        self.assertEqual(checks['Disabled services']['fix'], 'systemctl --user enable --now cliphist-image.service')

    def test_all_active_is_one_pass(self):
        import doctor
        run = self.fake({'waybar': ('loaded', 'active', 'enabled')})
        self.assertEqual([c['status'] for c in doctor.service_checks(run, ('waybar',))], ['pass'])


class SocketUnitTests(unittest.TestCase):
    def test_socket_units_keep_their_type(self):
        import doctor
        blocks = 'Id=gcr-ssh-agent.socket\nLoadState=not-found\nActiveState=inactive\nUnitFileState=\n'
        run = lambda args: subprocess.CompletedProcess(args, 0, blocks, '')
        [check] = doctor.service_checks(run, ('gcr-ssh-agent.socket',))
        self.assertIn('gcr-ssh-agent.socket', check['fix'])
        self.assertNotIn('.socket.service', check['fix'])
        self.assertIn('sudo pacman -S --needed gcr-4', check['fix'])


class OptionalToolTests(unittest.TestCase):
    def test_lists_features_without_an_automatic_install(self):
        import doctor
        [check] = doctor.optional_checks(which=lambda name: name in ('powerprofilesctl', 'wl-screenrec', 'seahorse', 'fwupdmgr'))
        self.assertEqual(check['status'], 'warn')
        self.assertEqual(check['fix'], '')
        self.assertIn('libqalculate (units, currencies and dates in the calculator)', check['detail'])
        self.assertIn('sudo pacman -S --needed libqalculate satty', check['suggestion'])
        self.assertNotIn('wf-recorder', check['detail'])
        self.assertNotIn('waypaper', check['detail'])  # the Floral gallery picks wallpapers now

    def test_all_installed_passes(self):
        import doctor
        self.assertEqual(doctor.optional_checks(which=lambda name: True)[0]['status'], 'pass')


class UpkeepTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.cache = Path(folder.name) / 'pkg'
        self.pam = Path(folder.name) / 'pam.d'
        self.cache.mkdir(); self.pam.mkdir()
        (self.cache / 'old.pkg.tar.zst').write_bytes(b'x' * 10)

    def checks(self, timer='enabled', manager='sddm.service', dry=('-k2',)):
        import doctor
        def run(args):
            if args[0] == 'paccache':
                found = any(flag in args for flag in dry) and ('-u' in args) == ('-k0' in dry)
                return subprocess.CompletedProcess(args, 0, '==> finished dry run: 3 candidates\n' if found
                                                   else '==> no candidate packages found for pruning\n', '')
            out = timer if 'is-enabled' in args else manager if 'display-manager.service' in args else ''
            return subprocess.CompletedProcess(args, 0, out + '\n', '')
        with patch('doctor.shutil.which', lambda name: '/usr/bin/' + name):
            return {c['name']: c for c in doctor.upkeep_checks(run, cache=self.cache, pam=self.pam)}

    def test_disabled_cleanup_timer_has_a_fix(self):
        check = self.checks(timer='disabled')['Package cache']
        self.assertEqual(check['status'], 'warn')
        self.assertEqual(check['fix'], 'sudo systemctl enable --now paccache.timer')

    def test_large_cache_is_trimmed(self):
        import doctor
        with patch('doctor.CACHE_LIMIT', 5):
            check = self.checks()['Package cache']
            self.assertEqual(check['fix'], 'sudo paccache -rk2')
            self.assertEqual(self.checks(dry=('-k0',))['Package cache']['fix'], 'sudo paccache -ruk0')
            cleaned = self.checks(dry=())['Package cache']
        self.assertEqual((cleaned['status'], cleaned['fix']), ('pass', ''))

    def test_keyring_unlock_follows_the_display_manager(self):
        self.assertEqual(self.checks()['Keyring unlock']['status'], 'warn')
        (self.pam / 'sddm').write_text('-auth optional pam_gnome_keyring.so\n')
        self.assertEqual(self.checks()['Keyring unlock']['status'], 'pass')
        self.assertIn('/etc/pam.d/login', self.checks(manager='')['Keyring unlock']['detail'])


class FailedServiceTests(ServiceCheckTests):
    def failed(self, unit, root=None):
        import doctor
        run = self.fake({unit: ('loaded', 'failed', 'enabled')})
        [check] = doctor.service_checks(run, (unit,), root)
        return check

    def test_last_error_is_shown_and_no_blind_restart(self):
        self.journal = 'Starting x...\nsegfault at 0x0\nnwg-drawer.service: Main process exited, code=dumped\n'
        check = self.failed('nwg-drawer')
        self.assertIn('"segfault at 0x0"', check['detail'])
        self.assertEqual(check['fix'], '')

    def test_stray_playerctld_is_stopped_before_restart(self):
        self.journal = 'could not acquire bus name: playerctld is already running\n'
        self.rivals = '4242\n'
        check = self.failed('playerctld')
        self.assertIn('PID 4242', check['detail'])
        self.assertEqual(check['fix'], 'kill 4242; systemctl --user reset-failed playerctld.service; '
                                       'systemctl --user restart playerctld.service')

    def test_old_polkit_autostart_line_is_removed(self):
        self.rivals = '99\n'
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'hypr').mkdir()
            (root / 'hypr/hyprland.lua').write_text('hl.exec_cmd("/usr/lib/polkit-kde-authentication-agent-1")\n')
            check = self.failed('hyprpolkitagent', root)
        self.assertIn('still starts it', check['detail'])
        self.assertTrue(check['fix'].startswith("sed -i '/exec.*polkit-kde-authentication-agent-1/d'"))
        self.assertIn('systemctl --user restart hyprpolkitagent.service', check['fix'])


class StrayCopyTests(ServiceCheckTests):
    def test_inactive_unit_with_a_stray_copy_gets_the_stop_and_restart_fix(self):
        import doctor
        self.rivals = '555\n'
        run = self.fake({'playerctld': ('loaded', 'inactive', 'enabled')})
        [check] = doctor.service_checks(run, ('playerctld',))
        self.assertEqual(check['fix'], 'kill 555; systemctl --user reset-failed playerctld.service; '
                                       'systemctl --user restart playerctld.service')

    def test_inactive_unit_without_a_stray_copy_waits_for_login(self):
        import doctor
        run = self.fake({'playerctld': ('loaded', 'inactive', 'enabled')})
        [check] = doctor.service_checks(run, ('playerctld',))
        self.assertEqual(check['name'], 'Services waiting for next login')


class PolkitRivalTests(ServiceCheckTests):
    def test_any_agent_is_found_its_autostart_hidden_and_ours_ignored(self):
        import doctor
        self.journal = 'Failed to start Hyprland Polkit Authentication Agent.\n'
        self.rivals = ('1963 /usr/lib/polkit-gnome/polkit-gnome-authentication-agent-1\n'
                       '1990 /usr/lib/hyprpolkitagent/hyprpolkitagent\n')
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / 'polkit-gnome-authentication-agent-1.desktop').write_text(
                '[Desktop Entry]\nExec=/usr/lib/polkit-gnome/polkit-gnome-authentication-agent-1\n')
            run = self.fake({'hyprpolkitagent': ('loaded', 'failed', 'enabled')})
            check = doctor.failed_check(run, 'hyprpolkitagent', autostart=(Path(folder),))
        self.assertIn('PID 1963: /usr/lib/polkit-gnome', check['detail'])
        self.assertNotIn('1990', check['fix'])
        self.assertIn('Hidden=true', check['fix'])
        self.assertIn('~/.config/autostart/polkit-gnome-authentication-agent-1.desktop', check['fix'])
        self.assertTrue(check['fix'].endswith('kill 1963; systemctl --user reset-failed hyprpolkitagent.service; '
                                              'systemctl --user restart hyprpolkitagent.service'))
        self.assertNotIn('Failed to start', check['detail'])

    def test_start_limit_is_named_and_reset(self):
        import doctor
        self.journal = 'hyprpolkitagent.service: Start request repeated too quickly.\n'
        run = self.fake({'hyprpolkitagent': ('loaded', 'failed', 'enabled')})
        check = doctor.failed_check(run, 'hyprpolkitagent', autostart=())
        self.assertIn('start limit', check['detail'])
        self.assertIn('reset-failed', check['fix'])


class NotificationOwnerTests(unittest.TestCase):
    def check(self, code, out):
        import doctor
        return doctor.notification_check(lambda args: subprocess.CompletedProcess(args, code, out, ''))

    def test_swaync_passes(self):
        self.assertEqual(self.check(0, 'PID=42\nComm=swaync\n')['status'], 'pass')

    def test_rival_daemon_is_named_and_stopped(self):
        check = self.check(0, 'PID=77\nComm=mako\n')
        self.assertIn('mako (PID 77)', check['detail'])
        self.assertTrue(check['fix'].startswith('kill 77; '))

    def test_nobody_listening_restarts_swaync(self):
        check = self.check(1, '')
        self.assertIn('Nothing is receiving', check['detail'])
        self.assertIn('restart swaync.service', check['fix'])


class GpuPowerTests(unittest.TestCase):
    def sysfs(self, control, status='suspended'):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        device = Path(folder.name) / 'bus/pci/devices/0000:01:00.0'
        (device / 'power').mkdir(parents=True)
        (device / 'vendor').write_text('0x10de\n')
        (device / 'class').write_text('0x030200\n')
        (device / 'power/control').write_text(control + '\n')
        (device / 'power/runtime_status').write_text(status + '\n')
        return Path(folder.name)

    def test_always_on_gpu_gets_the_runtime_pm_fix(self):
        import doctor
        check = doctor.gpu_power_check({'intel', 'nvidia'}, self.sysfs('on', 'active'))
        self.assertEqual(check['status'], 'warn')
        self.assertIn(doctor.NVIDIA_RULES, check['fix'])
        self.assertIn('NVreg_DynamicPowerManagement=0x02', check['fix'])
        self.assertIn('/sys/bus/pci/devices/0000:01:00.0/power/control', check['fix'])

    def test_sleeping_gpu_passes_and_single_gpu_is_skipped(self):
        import doctor
        self.assertEqual(doctor.gpu_power_check({'intel', 'nvidia'}, self.sysfs('auto'))['status'], 'pass')
        self.assertIsNone(doctor.gpu_power_check({'nvidia'}, self.sysfs('on')))

    def test_prime_run_is_offered_only_on_hybrid_machines(self):
        import doctor
        none_installed = lambda name: False
        hybrid = doctor.optional_checks(which=none_installed, gpus={'intel', 'nvidia'})[0]['detail']
        single = doctor.optional_checks(which=none_installed, gpus={'intel'})[0]['detail']
        self.assertIn('nvidia-prime', hybrid)
        self.assertNotIn('nvidia-prime', single)
