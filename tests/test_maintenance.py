import json
import fcntl
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace

from maintenance import Commands, MaintenanceError, Paths, SnapshotError, update_plan, run_update
from recovery import verify_bundle


class FixtureCommands(Commands):
    """Only Git touches a real subprocess, and only inside the disposable repo."""
    def __init__(self, root, paths, mount):
        self.root, self.paths, self.mount = root, paths, mount
        self.events = []
        self.fail = None
        self.health = 'pass'
        self.uninstalled = set()
        self.snapper = []
        self.busy = []  # pgrep -a timeshift lines

    def read(self, *args, check=True):
        self.events.append(('read', args))
        if args[0] == 'git':
            assert str(self.root) in args
            return super().read(*args, check=check)
        if args[0] == 'findmnt':
            rows = [{'target': str(self.paths.system_root), 'uuid': 'aaaa-1111', 'fstype': 'ext4'},
                    {'target': str(self.paths.boot), 'uuid': 'bbbb-2222', 'fstype': 'vfat'},
                    {'target': str(self.mount), 'uuid': 'cccc-3333', 'fstype': 'ext4'}]
            return json.dumps({'filesystems': rows})
        if args[:3] == ('pgrep', '-a', 'timeshift'):
            return ''.join(line + '\n' for line in (self.busy.pop(0) if self.busy else []))
        if args[:3] == ('sudo', '-n', '-v'):
            return ''
        if args[:2] == ('pacman', '-T'):
            return '\n'.join(name for name in args[2:] if name in self.uninstalled)
        if args == ('pacman', '-Q'):
            return 'linux 1.0\nkitty 1.0\n'
        if args[:3] == ('sudo', 'snapper', '-c'):
            if self.fail == 'snapshot':
                raise MaintenanceError('Fixture Snapper failure')
            self.snapper.append({'number': len(self.snapper) + 1,
                                 'description': args[args.index('--description') + 1]})
            return f"{len(self.snapper)}\n"
        if args == ('snapper', '--jsonout', '-c', 'root', 'list'):
            return json.dumps({'root': [{'number': 0, 'description': 'current'}] + self.snapper})
        if args[-2:] == ('doctor', '--json'):
            return json.dumps([{'name': 'Fixture health', 'status': self.health}])
        raise AssertionError(f'Unexpected read command: {args}')

    def run(self, *args, stdout=None):
        self.events.append(('run', args))
        if args[0] == 'git':
            assert str(self.root) in args
            return super().run(*args, stdout=stdout)
        if args[:2] == ('sudo', 'tar'):
            if self.fail == 'boot':
                raise MaintenanceError('Fixture boot archive failure')
            with tarfile.open(fileobj=stdout, mode='w') as archive:
                archive.add(self.paths.boot / 'vmlinuz-test', arcname='./vmlinuz-test')
        elif args[:2] == ('sudo', 'timeshift'):
            if self.fail == 'snapshot':
                raise MaintenanceError('Fixture Timeshift failure')
            if self.fail == 'timeshift-busy':
                self.busy = [['703834 /usr/bin/timeshift --check --scripted']]
                raise MaintenanceError('Another instance of this application is running')
            if self.fail == 'snapshot-missing':
                return
            folder = self.mount / 'timeshift/snapshots/2026-12-02_10-00-00'
            folder.mkdir(parents=True)
            comment = args[args.index('--comments') + 1]
            (folder / 'info.json').write_text(json.dumps({'comments': comment, 'sys-uuid': 'aaaa-1111'}))
            if self.fail == 'corrupt-archive':
                # Earlier subtests leave failed bundles; corrupt the one being written now.
                bundle = next(b for b in (self.mount / 'floral-recovery' / str(os.getuid())).iterdir()
                              if json.loads((b / 'manifest.json').read_text())['stage'] == 'snapshot')
                (bundle / 'config.tar').write_bytes(b'corrupted archive')
            if self.fail == 'concurrent-commit':
                (self.root / 'desktop/floral').write_text('concurrently committed customization')
                subprocess.run(['git', '-C', str(self.root), 'add', 'desktop/floral'], check=True)
                subprocess.run(['git', '-C', str(self.root), 'commit', '-qm', 'concurrent customization'], check=True)
        elif args == ('sudo', '-v'):
            if self.fail == 'password':
                raise MaintenanceError('Fixture sudo failure')
        elif args[:2] == ('yay', '-Syu') or args[:3] == ('sudo', 'pacman', '-Syu'):
            if self.fail == 'packages':
                raise MaintenanceError('Fixture package failure')
        elif args[0] == '/usr/bin/python' and args[1] in (str(self.root / 'desktop/migrate.py'), str(self.root / 'design/apply.py')):
            if self.fail == 'migration':
                raise MaintenanceError('Fixture migration failure')
        elif args[:3] == ('systemctl', '--user', 'daemon-reload'):
            pass
        elif args == ('hyprctl', 'reload'):
            pass
        else:
            raise AssertionError(f'Unexpected modifying command: {args}')


class MaintenanceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='floral-maintenance-test-')
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.root = self.base / 'home/.config'
        self.root.mkdir(parents=True)
        self.mount = self.base / 'data'; self.mount.mkdir()
        boot = self.base / 'boot'; boot.mkdir()
        (boot / 'vmlinuz-test').write_text('saved kernel')
        system = self.base / 'system'; system.mkdir()
        conf = self.base / 'timeshift.json'
        conf.write_text(json.dumps({'backup_device_uuid': 'cccc-3333', 'btrfs_mode': 'false', 'snapshot_size': '1000'}))
        self.paths = Paths(timeshift_config=conf, boot=boot, system_root=system, package_lock=self.base / 'db.lck')
        for name, text in {'desktop/runtime-files.json': '{"personal": ["hypr/monitors.lua"], "generated": []}',
                           'desktop/floral': '# fixture', 'desktop/migrate.py': '# fixture',
                           'design/apply.py': '# fixture', '.gitignore': '/dark-floral/\n/hypr/monitors.lua\n/extra-local.txt\n'}.items():
            path = self.root / name; path.parent.mkdir(parents=True, exist_ok=True); path.write_text(text)
        (self.root / 'hypr').mkdir()
        (self.root / 'hypr/monitors.lua').write_text('-- my monitors\n')
        self.git('init', '-q', '-b', 'main')
        self.git('config', 'user.email', 'fixture@example.invalid')
        self.git('config', 'user.name', 'Fixture')
        self.git('add', '.')
        self.git('commit', '-qm', 'fixture')
        remote = self.base / 'remote.git'
        subprocess.run(['git', 'clone', '--bare', '-q', str(self.root), str(remote)], check=True)
        self.git('remote', 'add', 'origin', str(remote))
        self.git('fetch', '-q', 'origin')
        self.git('branch', '--set-upstream-to=origin/' + self.git('branch', '--show-current').strip())
        self.commands = FixtureCommands(self.root, self.paths, self.mount)
        self.space = patch('maintenance.shutil.disk_usage', return_value=SimpleNamespace(
            total=100 * 1024**3, used=1024**3, free=99 * 1024**3))
        self.space.start(); self.addCleanup(self.space.stop)
        self.which = patch('maintenance.shutil.which', side_effect=lambda name: '/fixture/' + name)
        self.which.start(); self.addCleanup(self.which.stop)

    def git(self, *args):
        return subprocess.check_output(['git', '-C', str(self.root), *args], text=True, stderr=subprocess.DEVNULL)

    def apply(self):
        return run_update(self.root, self.commands, self.paths, env={})

    def advance_remote(self, name='desktop/release.txt'):
        producer = self.base / 'producer'
        subprocess.run(['git', 'clone', '-q', str(self.base / 'remote.git'), str(producer)], check=True)
        for key, value in (('user.name', 'Fixture'), ('user.email', 'fixture@example.invalid')):
            subprocess.run(['git', '-C', str(producer), 'config', key, value], check=True)
        path = producer / name; path.parent.mkdir(parents=True, exist_ok=True); path.write_text('upstream change')
        subprocess.run(['git', '-C', str(producer), 'add', '-f', name], check=True)
        subprocess.run(['git', '-C', str(producer), 'commit', '-qm', 'upstream change'], check=True)
        subprocess.run(['git', '-C', str(producer), 'push', '-q'], check=True)

    def test_plan_is_read_only_and_reports_dirty_git(self):
        (self.root / 'desktop/floral').write_text('my customization')
        before = sorted(str(p) for p in self.mount.rglob('*'))
        plan = update_plan(self.root, self.commands, self.paths)
        self.assertTrue(any('Git' in message for message in plan['blockers']))
        self.assertFalse(any(mode == 'run' for mode, _ in self.commands.events))
        self.assertEqual(before, sorted(str(p) for p in self.mount.rglob('*')))

    def test_dirty_apply_stops_before_fetch_or_backups(self):
        (self.root / 'desktop/floral').write_text('my customization')
        with self.assertRaises(MaintenanceError): self.apply()
        self.assertFalse(any(mode == 'run' for mode, _ in self.commands.events))
        self.assertEqual((self.root / 'desktop/floral').read_text(), 'my customization')

    def test_untracked_files_of_your_own_do_not_block_the_update(self):
        (self.root / 'themes/my-theme').mkdir(parents=True)
        (self.root / 'themes/my-theme/waybar.css').write_text('mine')
        plan = update_plan(self.root, self.commands, self.paths)
        self.assertFalse(any('Git' in message for message in plan['blockers']))
        self.assertTrue(any('untracked' in message for message in plan.get('warnings', [])))
        self.advance_remote()
        self.apply()
        self.assertEqual((self.root / 'desktop/release.txt').read_text(), 'upstream change')
        self.assertEqual((self.root / 'themes/my-theme/waybar.css').read_text(), 'mine')

    def test_backup_failure_never_starts_package_update(self):
        for failure in ('boot', 'snapshot', 'snapshot-missing', 'corrupt-archive'):
            with self.subTest(failure=failure):
                self.commands.fail = failure
                self.commands.events.clear()
                with self.assertRaises(MaintenanceError): self.apply()
                self.assertFalse(any('-Syu' in args for _, args in self.commands.events))

    def test_fast_forward_applies_real_local_git_update_after_backups(self):
        self.advance_remote()
        folder = self.apply()
        self.assertEqual((self.root / 'desktop/release.txt').read_text(), 'upstream change')
        self.assertEqual(verify_bundle(folder, self.mount), [])

    def test_incoming_ignored_file_never_overwrites_local_customization(self):
        (self.root / 'extra-local.txt').write_text('my private customization')
        self.advance_remote('extra-local.txt')
        with self.assertRaises(MaintenanceError): self.apply()
        self.assertEqual((self.root / 'extra-local.txt').read_text(), 'my private customization')
        self.assertFalse(any(args[:1] == ('sudo',) for _, args in self.commands.events))

    def test_diverged_history_stops_before_privileged_commands(self):
        self.advance_remote()
        (self.root / 'desktop/local.txt').write_text('my source changes')
        self.git('add', 'desktop/local.txt'); self.git('commit', '-qm', 'local changes')
        with self.assertRaises(MaintenanceError): self.apply()
        self.assertFalse(any(args[:1] == ('sudo',) for _, args in self.commands.events))

    def test_local_commits_ahead_of_upstream_are_kept(self):
        (self.root / 'desktop/floral').write_text('my committed customization')
        self.git('add', 'desktop/floral'); self.git('commit', '-qm', 'personal changes')
        self.apply()
        self.assertEqual((self.root / 'desktop/floral').read_text(), 'my committed customization')

    def test_missing_backup_disk_and_low_space_block_before_commands(self):
        with patch('maintenance.shutil.disk_usage') as usage:
            usage.return_value.free = 1
            usage.return_value.used = 1000
            with self.assertRaises(MaintenanceError): self.apply()
        config = json.loads(self.paths.timeshift_config.read_text())
        config['backup_device_uuid'] = 'dddd-4444'
        self.paths.timeshift_config.write_text(json.dumps(config))
        with self.assertRaises(MaintenanceError): self.apply()
        self.assertFalse(any(mode == 'run' for mode, _ in self.commands.events))

    def test_migration_failure_keeps_verified_backups(self):
        self.commands.fail = 'migration'
        with self.assertRaises(MaintenanceError): self.apply()
        folder = next((self.mount / 'floral-recovery' / str(os.getuid())).iterdir())
        self.assertEqual(verify_bundle(folder, self.mount), [])
        self.assertEqual(json.loads((folder / 'manifest.json').read_text())['failed_at'], 'migrations')

    def test_success_has_verified_backups_before_packages_and_keeps_preferences(self):
        folder = self.apply()
        self.assertEqual(verify_bundle(folder, self.mount), [])
        stages = [args for mode, args in self.commands.events if mode == 'run']
        snapshot = next(i for i, args in enumerate(stages) if args[:2] == ('sudo', 'timeshift'))
        packages = next(i for i, args in enumerate(stages) if '-Syu' in args)
        self.assertLess(snapshot, packages)
        self.assertEqual((self.root / 'hypr/monitors.lua').read_text(), '-- my monitors\n')
        self.assertEqual(json.loads((folder / 'manifest.json').read_text())['stage'], 'complete')
        with tarfile.open(folder / 'boot.tar') as archive:
            self.assertEqual(archive.extractfile('./vmlinuz-test').read(), b'saved kernel')

    def test_wrong_password_stops_before_any_record(self):
        self.commands.fail = 'password'
        with self.assertRaises(MaintenanceError) as caught: self.apply()
        self.assertIn('Nothing was changed', str(caught.exception))
        self.assertFalse((self.mount / 'floral-recovery').exists())
        self.assertFalse(any(args[:2] == ('sudo', 'tar') for _, args in self.commands.events))

    def test_sudo_is_asked_before_backups(self):
        self.advance_remote()
        self.apply()
        runs = [args for mode, args in self.commands.events if mode == 'run' and args[0] == 'sudo']
        self.assertEqual(runs[0], ('sudo', '-v'))

    def test_busy_timeshift_snapshot_is_explained_and_retryable(self):
        self.advance_remote()
        self.commands.fail = 'timeshift-busy'
        with patch('maintenance.time.sleep'):
            with self.assertRaises(SnapshotError) as caught: self.apply()
        message = str(caught.exception)
        self.assertIn('A scheduled Timeshift snapshot (PID 703834) was running', message)
        self.assertIn('safe to run floral update --apply again', message)
        self.assertFalse(any('-Syu' in args for _, args in self.commands.events))
        self.commands.fail = None
        self.apply()

    def test_waits_for_a_running_snapshot_then_continues(self):
        self.advance_remote()
        self.commands.busy = [['42 timeshift --check --scripted']] * 4  # the plan reads one
        said = []
        with patch('maintenance.time.sleep') as sleep, patch('builtins.print', side_effect=said.append):
            self.apply()
        # time.sleep is shared: subprocess timeouts poll with it too, so count only our 10 s waits.
        self.assertEqual(sum(1 for call in sleep.call_args_list if call.args == (10,)), 3)
        self.assertTrue(any('Waiting for a scheduled Timeshift snapshot (PID 42)' in s for s in said))

    def test_open_timeshift_window_stops_with_advice(self):
        self.commands.busy = [['77 timeshift-gtk']] * 2
        with self.assertRaises(SnapshotError) as caught: self.apply()
        self.assertIn('The Timeshift window is open (PID 77)', str(caught.exception))
        self.assertFalse((self.mount / 'floral-recovery').exists())

    def test_stuck_snapshot_gives_up_with_kill_command(self):
        from maintenance import wait_for_timeshift
        self.commands.busy = [['9 timeshift --create']] * 400
        with self.assertRaises(SnapshotError) as caught:
            wait_for_timeshift(self.commands, sleep=lambda s: None, limit=30, say=lambda s: None)
        self.assertIn('sudo kill 9', str(caught.exception))

    def test_only_the_main_branch_is_fetched(self):
        subprocess.run(['git', '-C', str(self.base / 'remote.git'), 'branch', 'claude/work', 'main'], check=True)
        self.advance_remote()
        self.apply()
        remotes = self.git('branch', '-r', '--format=%(refname:short)').split()
        self.assertIn('origin/main', remotes)
        self.assertNotIn('origin/claude/work', remotes)

    def test_new_layout_release_stops_with_the_upgrade_command(self):
        producer = self.base / 'producer'
        subprocess.run(['git', 'clone', '-q', str(self.base / 'remote.git'), str(producer)], check=True)
        for key, value in (('user.name', 'Fixture'), ('user.email', 'fixture@example.invalid')):
            subprocess.run(['git', '-C', str(producer), 'config', key, value], check=True)
        subprocess.run(['git', '-C', str(producer), 'rm', '-q', 'desktop/floral'], check=True)
        (producer / 'setup').mkdir(); (producer / 'setup/upgrade.sh').write_text('echo upgrade\n')
        subprocess.run(['git', '-C', str(producer), 'add', '-f', 'setup/upgrade.sh'], check=True)
        subprocess.run(['git', '-C', str(producer), 'commit', '-qm', 'new layout'], check=True)
        subprocess.run(['git', '-C', str(producer), 'push', '-q'], check=True)
        head = self.git('rev-parse', 'HEAD')
        with self.assertRaises(MaintenanceError) as caught:
            self.apply()
        self.assertIn('show origin/main:setup/upgrade.sh', str(caught.exception))
        self.assertEqual(self.git('rev-parse', 'HEAD'), head)

    def test_other_branch_is_refused_before_fetch(self):
        subprocess.run(['git', '-C', str(self.base / 'remote.git'), 'branch', 'feature', 'main'], check=True)
        self.git('fetch', '-q', 'origin')
        self.git('switch', '-q', '-c', 'feature', '--track', 'origin/feature')
        self.commands.events.clear()
        plan = update_plan(self.root, self.commands, self.paths)
        self.assertTrue(any('follows the main branch' in b for b in plan['blockers']))
        with self.assertRaises(MaintenanceError): self.apply()
        self.assertFalse(any(args[3:4] == ('fetch',) for _, args in self.commands.events))

    def test_second_update_lock_blocks_before_fetch(self):
        private = self.root / 'dark-floral'; private.mkdir()
        with (private / 'update.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.assertRaises(MaintenanceError): self.apply()
        self.assertFalse(any(mode == 'run' for mode, _ in self.commands.events))

    def test_incoming_versioned_runtime_file_is_refused(self):
        self.advance_remote('hypr/monitors.lua')
        with self.assertRaises(MaintenanceError): self.apply()
        self.assertEqual((self.root / 'hypr/monitors.lua').read_text(), '-- my monitors\n')
        self.assertFalse(any(args[:1] == ('sudo',) for _, args in self.commands.events))

    def test_live_session_commands_are_intercepted_and_warnings_are_recorded(self):
        self.commands.health = 'warn'
        folder = run_update(self.root, self.commands, self.paths, env={'HYPRLAND_INSTANCE_SIGNATURE': 'fixture'})
        self.assertIn(('run', ('hyprctl', 'reload')), self.commands.events)
        self.assertEqual(json.loads((folder / 'manifest.json').read_text())['stage'], 'complete_with_warnings')

    def test_failed_package_transaction_keeps_recovery_and_skips_migrations(self):
        self.commands.fail = 'packages'
        with self.assertRaises(MaintenanceError): self.apply()
        folders = list((self.mount / 'floral-recovery' / str(os.getuid())).iterdir())
        self.assertEqual(verify_bundle(folders[0], self.mount), [])
        manifest = json.loads((folders[0] / 'manifest.json').read_text())
        self.assertEqual(manifest['failed_at'], 'packages')
        self.assertFalse(any('migrate.py' in ' '.join(args) for _, args in self.commands.events))

    def test_health_failure_is_recorded_with_recovery_point(self):
        self.commands.health = 'fail'
        with self.assertRaises(MaintenanceError): self.apply()
        folders = list((self.mount / 'floral-recovery' / str(os.getuid())).iterdir())
        self.assertEqual(json.loads((folders[0] / 'manifest.json').read_text())['failed_at'], 'health')
        self.assertEqual(verify_bundle(folders[0], self.mount), [])

    def test_recovery_verification_catches_real_archive_tampering(self):
        folder = self.apply()
        self.assertEqual(verify_bundle(folder, self.mount), [])
        with (folder / 'config.tar').open('r+b') as stream:
            stream.seek(700)
            value = stream.read(1)
            stream.seek(700); stream.write(bytes([value[0] ^ 1]))
        self.assertTrue(any('checksum' in message for message in verify_bundle(folder, self.mount)))

    def test_recovery_verification_catches_missing_paired_snapshot(self):
        folder = self.apply()
        metadata = self.mount / 'timeshift/snapshots/2026-12-02_10-00-00/info.json'
        metadata.unlink()
        self.assertTrue(any('snapshot' in message for message in verify_bundle(folder, self.mount)))

    def test_package_lock_blocks_before_any_backup(self):
        self.paths.package_lock.touch()
        with self.assertRaises(MaintenanceError): self.apply()
        self.assertFalse(any(mode == 'run' for mode, _ in self.commands.events))

    def test_concurrent_commit_is_preserved_and_stops_packages(self):
        self.commands.fail = 'concurrent-commit'
        with self.assertRaises(MaintenanceError): self.apply()
        self.assertEqual((self.root / 'desktop/floral').read_text(), 'concurrently committed customization')
        self.assertFalse(any('-Syu' in args for _, args in self.commands.events))


    def test_missing_core_packages_are_installed_with_the_upgrade(self):
        (self.root / 'desktop/packages.txt').write_text('[core]\nhyprland hyprpolkitagent\n[extras]\nfirefox\n')
        self.git('add', 'desktop/packages.txt')
        self.git('commit', '-qm', 'package list')
        self.commands.uninstalled = {'hyprpolkitagent', 'firefox'}
        plan = update_plan(self.root, self.commands, self.paths)
        self.assertEqual(plan['missing_packages'], ['hyprpolkitagent'])
        folder = self.apply()
        upgrades = [args for _, args in self.commands.events if '-Syu' in args]
        self.assertEqual(upgrades[-1][-2:], ('--needed', 'hyprpolkitagent'))
        self.assertNotIn('firefox', upgrades[-1])
        self.assertEqual(json.loads((folder / 'manifest.json').read_text())['installed_packages'], ['hyprpolkitagent'])

class LocalBackendTests(MaintenanceTests.__base__):
    """Snapper and config-only updates keep recovery points on this disk."""
    setUp = MaintenanceTests.setUp
    git = MaintenanceTests.git
    apply = MaintenanceTests.apply

    def use(self, backend):
        from dataclasses import replace
        snapper = self.base / 'snapper-root'
        if backend == 'snapper':
            snapper.write_text('SUBVOLUME="/"\n')
        self.paths = replace(self.paths, timeshift_config=self.base / 'absent.json', snapper_config=snapper,
                             local_storage=self.base / 'state/floral')
        self.commands.paths = self.paths

    def test_snapper_update_pairs_snapshot_and_verifies(self):
        self.use('snapper')
        folder = self.apply()
        manifest = json.loads((folder / 'manifest.json').read_text())
        self.assertEqual((manifest['backend'], manifest['snapshot']), ('snapper', '1'))
        self.assertEqual(verify_bundle(folder, self.base, self.commands), [])
        self.assertIn('undochange 1..0', (folder / 'RECOVERY.txt').read_text())
        self.assertTrue(str(folder).startswith(str(self.base / 'state/floral')))

    def test_snapper_failure_never_updates_packages(self):
        self.use('snapper')
        self.commands.fail = 'snapshot'
        with self.assertRaises(MaintenanceError): self.apply()
        self.assertFalse(any('-Syu' in args for _, args in self.commands.events))

    def test_no_snapshot_tool_warns_and_still_keeps_archives(self):
        self.use('none')
        plan = update_plan(self.root, self.commands, self.paths)
        self.assertTrue(plan['warnings'])
        self.assertEqual(plan['blockers'], [])
        folder = self.apply()
        self.assertFalse(any(args[:2] in (('sudo', 'timeshift'), ('sudo', 'snapper')) for _, args in self.commands.events))
        self.assertTrue((folder / 'config.tar').is_file())
        self.assertIn('No system snapshot', (folder / 'RECOVERY.txt').read_text())

    def test_explicit_choice_overrides_detection(self):
        self.use('snapper')
        (self.root / 'dark-floral').mkdir(exist_ok=True)
        (self.root / 'dark-floral/update.json').write_text('{"snapshot": "none"}')
        from maintenance import snapshot_backend
        self.assertEqual(snapshot_backend(self.root, self.paths), 'none')
        (self.root / 'dark-floral/update.json').write_text('{"snapshot": "zfs"}')
        with self.assertRaises(MaintenanceError): snapshot_backend(self.root, self.paths)


class SnapshotChoiceTests(MaintenanceTests.__base__):
    setUp = MaintenanceTests.setUp
    git = MaintenanceTests.git
    use = LocalBackendTests.use
    def test_no_snapshot_run_skips_timeshift_but_keeps_archives(self):
        # Timeshift is configured (MaintenanceTests fixture), but this run asks for none.
        from dataclasses import replace
        self.paths = replace(self.paths, local_storage=self.base / 'state/floral')
        folder = run_update(self.root, self.commands, self.paths, env={}, snapshot='none')
        self.assertFalse(any(args[:2] == ('sudo', 'timeshift') for _, args in self.commands.events))
        self.assertTrue((folder / 'config.tar').is_file() and (folder / 'boot.tar').is_file())

    def test_auto_prefers_snapper_on_a_btrfs_root(self):
        from dataclasses import replace
        from maintenance import snapshot_backend
        self.use('snapper')
        mounts = self.base / 'mounts'
        mounts.write_text(f'/dev/sda2 {self.paths.system_root} btrfs rw 0 0\n')
        timeshift = self.base / 'timeshift-present.json'
        timeshift.write_text('{}')
        self.paths = replace(self.paths, mounts=mounts, timeshift_config=timeshift)
        self.assertEqual(snapshot_backend(self.root, self.paths), 'snapper')
        self.assertEqual(snapshot_backend(self.root, self.paths, 'timeshift'), 'timeshift')
        mounts.write_text(f'/dev/sda2 {self.paths.system_root} ext4 rw 0 0\n')
        self.assertEqual(snapshot_backend(self.root, self.paths, 'auto'), 'timeshift')

    def test_btrfs_root_without_snapper_gets_a_tip(self):
        from dataclasses import replace
        self.use('none')
        mounts = self.base / 'mounts'
        mounts.write_text(f'/dev/sda2 {self.paths.system_root} btrfs rw 0 0\n')
        self.paths = replace(self.paths, mounts=mounts)
        plan = update_plan(self.root, self.commands, self.paths)
        self.assertTrue(any('snapper -c root create-config' in w for w in plan['warnings']))


class RepositoryMoveTests(unittest.TestCase):
    """Clones of ayman-trabelsi/floral switch to ayman-trabelsi/floral-dotfiles once it answers."""

    class Remote:
        def __init__(self, url, answers):
            self.url, self.answers, self.ran = url, answers, []

        def read(self, *args, check=True):
            if 'get-url' in args:
                return self.url + '\n'
            if 'ls-remote' in args:
                return 'abc123\trefs/heads/main\n' if self.answers else ''
            raise AssertionError(args)

        def run(self, *args, stdout=None):
            self.ran.append(args)

    def test_old_addresses_map_to_the_new_one(self):
        from maintenance import moved_url
        cases = {
            'https://github.com/ayman-trabelsi/floral.git': 'https://github.com/ayman-trabelsi/floral-dotfiles.git',
            'https://github.com/ayman-trabelsi/floral': 'https://github.com/ayman-trabelsi/floral-dotfiles.git',
            'git@github.com:ayman-trabelsi/floral.git': 'git@github.com:ayman-trabelsi/floral-dotfiles.git',
            'ssh://git@github.com/Ayman-Trabelsi/floral.git': 'ssh://git@github.com/ayman-trabelsi/floral-dotfiles.git',
        }
        for old, new in cases.items():
            self.assertEqual(moved_url(old), new, old)
        for other in ('https://github.com/ayman-trabelsi/floral-dotfiles.git', 'https://github.com/someone/floral.git',
                      'https://github.com/ayman-trabelsi/floral-old.git', '/srv/floral.git', ''):
            self.assertIsNone(moved_url(other), other)

    def test_remote_switches_only_when_the_new_address_answers(self):
        from maintenance import follow_repository_move
        waiting = self.Remote('git@github.com:ayman-trabelsi/floral.git', answers=False)
        self.assertIsNone(follow_repository_move('/x', waiting, 'origin'))
        self.assertEqual(waiting.ran, [])
        moved = self.Remote('git@github.com:ayman-trabelsi/floral.git', answers=True)
        self.assertEqual(follow_repository_move('/x', moved, 'origin'), 'git@github.com:ayman-trabelsi/floral-dotfiles.git')
        self.assertEqual(moved.ran, [('git', '-C', '/x', 'remote', 'set-url', '--', 'origin',
                                      'git@github.com:ayman-trabelsi/floral-dotfiles.git')])


class LinkedLayoutUpdateTests(unittest.TestCase):
    """floral update on the 2.0 layout: Git runs in the clone, ~/.config holds links."""

    def test_fast_forward_through_links_and_new_folder_gets_linked(self):
        from maintenance import fetched_target, link_new_folders, update_plan
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            producer = base / 'producer'
            files = {'dotfiles/.config/desktop/floral': '# fixture', 'dotfiles/.config/desktop/migrate.py': '#',
                     'dotfiles/.config/desktop/runtime-files.json': '{"personal": ["hypr/monitors.lua"]}',
                     'dotfiles/.config/design/apply.py': '#', 'dotfiles/.config/hypr/hyprland.lua': '-- stub',
                     'dotfiles/.config/.gitignore': '/*\n!/desktop/\n!/design/\n!/hypr/\n!/osd/\n!/.gitignore\n'
                                                    '/hypr/monitors.lua\n', 'VERSION': '2.0.0\n'}
            for name, text in files.items():
                (producer / name).parent.mkdir(parents=True, exist_ok=True)
                (producer / name).write_text(text)
            git = lambda where, *a: subprocess.run(['git', '-C', str(where), '-c', 'user.email=f@example.invalid',
                                                    '-c', 'user.name=F', *a], check=True, capture_output=True)
            git(producer, 'init', '-q', '-b', 'main'); git(producer, 'add', '.'); git(producer, 'commit', '-qm', 'one')
            remote = base / 'remote.git'
            subprocess.run(['git', 'clone', '-q', '--bare', str(producer), str(remote)], check=True)
            git(producer, 'remote', 'add', 'origin', str(remote)); git(producer, 'fetch', '-q', 'origin')
            clone = base / 'home/.local/share/floral-dotfiles'
            subprocess.run(['git', 'clone', '-q', str(remote), str(clone)], check=True)
            source = clone / 'dotfiles/.config'
            config = base / 'home/.config'
            config.mkdir(parents=True)
            for name in ('desktop', 'design', 'hypr'):
                (config / name).symlink_to(source / name)
            (config / 'hypr/monitors.lua').write_text('-- mine\n')
            plan = update_plan(config, Commands(), Paths(timeshift_config=base / 'none.json'))
            self.assertFalse([b for b in plan['blockers'] if b.startswith('Git')], plan['blockers'])
            (producer / 'dotfiles/.config/osd').mkdir()
            (producer / 'dotfiles/.config/osd/osd.py').write_text('# new folder\n')
            git(producer, 'add', '.'); git(producer, 'commit', '-qm', 'two'); git(producer, 'push', '-q', 'origin', 'main')
            target = fetched_target(config, Commands())
            git(source, 'merge', '-q', '--ff-only', target)
            link_new_folders(config)
            self.assertTrue((config / 'osd').is_symlink())
            self.assertEqual((config / 'osd/osd.py').read_text(), '# new folder\n')
            self.assertEqual((config / 'hypr/monitors.lua').read_text(), '-- mine\n')
            self.assertFalse((config / '.gitignore').exists())

class FreshHistoryTests(unittest.TestCase):
    """The release branch published again with a new history (a fresh start)."""

    FILES = {'dotfiles/.config/desktop/floral': '# fixture', 'dotfiles/.config/desktop/migrate.py': '#',
             'dotfiles/.config/desktop/runtime-files.json': '{"personal": ["hypr/monitors.lua"]}',
             'dotfiles/.config/design/apply.py': '#', 'dotfiles/.config/hypr/hyprland.lua': '-- stub',
             'dotfiles/.config/.gitignore': '/*\n!/desktop/\n!/design/\n!/hypr/\n!/.gitignore\n/hypr/monitors.lua\n',
             'VERSION': '2.2.0\n'}

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        base = Path(self.folder.name)
        self.producer, self.remote = base / 'producer', base / 'remote.git'
        for name, text in self.FILES.items():
            (self.producer / name).parent.mkdir(parents=True, exist_ok=True)
            (self.producer / name).write_text(text)
        self.git(self.producer, 'init', '-q', '-b', 'main'); self.git(self.producer, 'add', '.')
        self.git(self.producer, 'commit', '-qm', 'old history')
        subprocess.run(['git', 'clone', '-q', '--bare', str(self.producer), str(self.remote)], check=True)
        self.git(self.producer, 'remote', 'add', 'origin', str(self.remote))
        self.clone = base / 'home/.local/share/floral-dotfiles'
        subprocess.run(['git', 'clone', '-q', str(self.remote), str(self.clone)], check=True)
        self.source = self.clone / 'dotfiles/.config'
        self.config = base / 'home/.config'
        self.config.mkdir(parents=True)
        for name in ('desktop', 'design', 'hypr'):
            (self.config / name).symlink_to(self.source / name)
        (self.config / 'hypr/monitors.lua').write_text('-- mine\n')

    def tearDown(self):
        self.folder.cleanup()

    @staticmethod
    def git(where, *args):
        return subprocess.run(['git', '-C', str(where), '-c', 'user.email=f@example.invalid', '-c', 'user.name=F', *args],
                              check=True, capture_output=True, text=True).stdout

    def publish_fresh_history(self):
        self.git(self.producer, 'checkout', '-q', '--orphan', 'fresh')
        (self.producer / 'VERSION').write_text('1.0.0\n')
        self.git(self.producer, 'add', '.'); self.git(self.producer, 'commit', '-qm', 'Floral 1.0.0')
        self.git(self.producer, 'push', '-q', '--force', 'origin', 'fresh:main')

    def test_a_clone_without_commits_of_its_own_moves_to_the_fresh_history(self):
        from maintenance import fetched_target, move_to
        self.publish_fresh_history()
        target = fetched_target(self.config, Commands())
        move_to(self.config, Commands(), target)
        self.assertEqual(self.git(self.clone, 'rev-parse', 'HEAD').strip(), target)
        self.assertEqual((self.clone / 'VERSION').read_text(), '1.0.0\n')
        self.assertEqual((self.config / 'hypr/monitors.lua').read_text(), '-- mine\n')
        self.assertEqual(self.git(self.clone, 'status', '--porcelain', '--untracked-files=no'), '')

    def test_a_clone_that_fetched_the_fresh_history_by_hand_still_moves(self):
        from maintenance import fetched_target
        self.publish_fresh_history()
        self.git(self.clone, 'fetch', '-q', 'origin')
        self.assertTrue(fetched_target(self.config, Commands()))

    def test_commits_of_its_own_stop_the_update(self):
        from maintenance import fetched_target
        (self.clone / 'notes.txt').write_text('mine\n')
        self.git(self.clone, 'add', 'notes.txt'); self.git(self.clone, 'commit', '-qm', 'my own commit')
        self.publish_fresh_history()
        with self.assertRaisesRegex(MaintenanceError, 'commits of its own'):
            fetched_target(self.config, Commands())

