"""Backup-first Arch updates; read-only planning is the default CLI action."""
from dataclasses import dataclass
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import threading
import time
import uuid

from floral_paths import source_of
import links
import packages as package_list
from recovery import (ARCHIVES, archive_config, checksum, recovery_instructions,
                      save_manifest, snapper_snapshots, snapshots, verify_bundle)


class MaintenanceError(RuntimeError):
    pass


class SnapshotError(MaintenanceError):
    """The snapshot step failed before anything changed; retrying is safe."""


def timeshift_holders(commands):
    """Running Timeshift processes as (pid, what it is, how to clear it)."""
    found = []
    for line in commands.read('pgrep', '-a', 'timeshift', check=False).splitlines():
        pid, _, command = line.strip().partition(' ')
        if not pid.isdigit() or int(pid) == os.getpid():
            continue
        if 'gtk' in command or 'launcher' in command:
            found.append((pid, 'the Timeshift window', 'Close the Timeshift window'))
        elif 'autosnap' in command:
            found.append((pid, 'timeshift-autosnap (a pacman hook)', 'Let the other pacman transaction finish'))
        elif '--check' in command:
            found.append((pid, 'a scheduled Timeshift snapshot', 'Wait for it to finish'))
        elif '--create' in command:
            found.append((pid, 'another Timeshift snapshot', 'Wait for it to finish'))
        else:
            found.append((pid, 'Timeshift (' + command[:60] + ')', 'Wait for it or close it'))
    return found


def _first_upper(text):
    return text[:1].upper() + text[1:]


def wait_for_timeshift(commands, sleep=None, limit=1800, say=None):
    """Timeshift allows one instance; wait for a snapshot in progress, stop for an open window."""
    sleep, say = sleep or time.sleep, say or print
    waited, told = 0, False
    while True:
        holders = timeshift_holders(commands)
        if not holders:
            if told:
                say('Timeshift is free again; continuing.')
            return
        pid, what, advice = holders[0]
        if 'window' in what:
            raise SnapshotError(f'{_first_upper(what)} is open (PID {pid}). Timeshift runs one instance at a time: '
                                'close the window, then run floral update --apply again.')
        if waited >= limit:
            raise SnapshotError(f'{_first_upper(what)} (PID {pid}) is still running after {limit // 60} minutes. '
                                f'See what it is doing with: ps -o pid,etime,cmd -p {pid}. If it is stuck, '
                                f'stop it with: sudo kill {pid}. Then run floral update --apply again.')
        if not told:
            say(f'Waiting for {what} (PID {pid}) to finish. Ctrl+C stops safely; nothing has changed yet.')
            told = True
        sleep(10)
        waited += 10


def keep_sudo_alive(commands, interval=60):
    """Refresh the sudo timestamp in the background so a long backup never re-prompts mid-update."""
    stop = threading.Event()
    def refresh():
        while not stop.wait(interval):
            try:
                commands.read('sudo', '-n', '-v', check=False)
            except MaintenanceError:
                pass
    threading.Thread(target=refresh, daemon=True).start()
    return stop


@dataclass(frozen=True)
class Paths:
    timeshift_config: Path = Path('/etc/timeshift/timeshift.json')
    boot: Path = Path('/boot')
    system_root: Path = Path('/')
    package_lock: Path = Path('/var/lib/pacman/db.lck')
    snapper_config: Path = Path('/etc/snapper/configs/root')
    mounts: Path = Path('/proc/self/mounts')
    # Recovery points for snapper and config-only updates (no separate backup disk).
    local_storage: Path = Path(os.environ.get('XDG_STATE_HOME') or Path.home() / '.local/state') / 'floral'

BACKENDS = ('timeshift', 'snapper', 'none')


def root_fstype(paths=Paths()):
    fstype = ''
    try:
        for line in paths.mounts.read_text().splitlines():
            parts = line.split()
            if len(parts) > 2 and parts[1] == str(paths.system_root):
                fstype = parts[2]  # the last mount on / is the visible one
    except OSError:
        pass
    return fstype


def snapshot_backend(root, paths=Paths(), choice=None):
    """timeshift, snapper or none.

    choice (floral update --snapshot) wins, then dark-floral/update.json {"snapshot": ...},
    then detection ("auto"): a Btrfs root with Snapper set up uses Snapper, since its
    copy-on-write snapshots take seconds and almost no space; otherwise Timeshift, then Snapper.
    """
    if choice is None:
        saved = Path(root) / 'dark-floral/update.json'
        if saved.is_file():
            choice = json.loads(saved.read_text()).get('snapshot')
            if choice not in BACKENDS + ('auto',):
                raise MaintenanceError(f'dark-floral/update.json: "snapshot" must be one of auto, {", ".join(BACKENDS)}.')
    if choice and choice != 'auto':
        if choice not in BACKENDS:
            raise MaintenanceError(f'Snapshot must be one of auto, {", ".join(BACKENDS)}.')
        return choice
    if root_fstype(paths) == 'btrfs' and paths.snapper_config.is_file():
        return 'snapper'
    if paths.timeshift_config.is_file():
        return 'timeshift'
    if paths.snapper_config.is_file():
        return 'snapper'
    return 'none'


def local_info(backend, paths=Paths()):
    """Storage facts for snapper/config-only recovery points kept on this disk."""
    storage = paths.local_storage
    storage.mkdir(parents=True, exist_ok=True, mode=0o700)
    return dict(backend=backend, storage=str(storage), free_bytes=shutil.disk_usage(storage).free,
                required_bytes=shutil.disk_usage(paths.boot).used + 512 * 1024**2)


class Commands:
    def read(self, *args, check=True):
        try:
            result = subprocess.run(args, capture_output=True, text=True, timeout=120,
                                    env={**os.environ, 'GIT_OPTIONAL_LOCKS': '0', 'GIT_TERMINAL_PROMPT': '0', 'LC_ALL': 'C'})
        except (OSError, subprocess.TimeoutExpired) as error:
            raise MaintenanceError(f'{args[0]}: {error}') from error
        if check and result.returncode:
            raise MaintenanceError(f'{args[0]} failed: {(result.stderr or result.stdout).strip()[:500]}')
        return result.stdout

    def run(self, *args, stdout=None):
        # Privileged tools retain their normal password prompts and confirmations.
        try:
            subprocess.run(args, check=True, stdout=stdout)
        except (OSError, subprocess.CalledProcessError) as error:
            raise MaintenanceError(f'{args[0]} failed: {error}') from error


def system_info(commands, paths=Paths()):
    config = json.loads(paths.timeshift_config.read_text())
    if str(config.get('btrfs_mode', 'false')).lower() != 'false':
        raise MaintenanceError('This workflow requires the existing Timeshift RSYNC setup.')
    backup_uuid = config.get('backup_device_uuid', '')
    if not re.fullmatch(r'[a-fA-F0-9-]{4,64}', backup_uuid):
        raise MaintenanceError('Timeshift backup device UUID is not configured.')
    tree = json.loads(commands.read('findmnt', '--json', '--output', 'TARGET,SOURCE,FSTYPE,UUID'))
    mounts = []

    def flatten(rows):
        for row in rows:
            mounts.append(row)
            flatten(row.get('children', []))
    flatten(tree['filesystems'])
    choices = [m for m in mounts if m.get('uuid') == backup_uuid]
    if not choices:
        raise MaintenanceError('The configured Timeshift backup SSD is not mounted.')
    backup = min(choices, key=lambda m: len(m['target']))
    root = next((m for m in mounts if m['target'] == str(paths.system_root)), None)
    boot = next((m for m in mounts if m['target'] == str(paths.boot)), None)
    if not root or not root.get('uuid') or not boot or not boot.get('uuid'):
        raise MaintenanceError('Cannot identify root and the separate mounted boot partition.')
    if root['uuid'] == backup_uuid or boot['uuid'] == backup_uuid:
        raise MaintenanceError('Recovery archives must use the separate Timeshift backup device.')
    if root['fstype'] != 'ext4' or backup['fstype'] != 'ext4':
        raise MaintenanceError('This workflow is configured for the current ext4 root and backup SSD.')
    storage = Path(backup['target'])
    return dict(backend='timeshift', storage=str(storage), backup_uuid=backup_uuid, root_uuid=root['uuid'],
                boot_uuid=boot['uuid'], free_bytes=shutil.disk_usage(storage).free,
                required_bytes=max(int(config.get('snapshot_size') or 0),
                                   shutil.disk_usage(paths.system_root).used)
                               + shutil.disk_usage(paths.boot).used + 2 * 1024**3)


def git_dir_hint(root):
    return str(source_of(root)).replace(str(Path.home()), '~', 1)


def update_plan(root, commands=None, paths=Paths(), snapshot=None):
    commands = commands or Commands()
    root = Path(root).resolve()
    src = source_of(root)
    plan = dict(blockers=[], steps=[
        'Fetch the configured Git remote and require a compatible fast-forward.',
        'Archive desktop configuration, private overrides, package versions and /boot.',
        'Create and identify a paired Timeshift on-demand snapshot; verify backups.',
        'Fast-forward desktop sources, then upgrade all repository and AUR packages.',
        'Run versioned migrations, regenerate styles and reload Hyprland configuration.',
        'Save doctor results with the recovery point; keep all backups on failure.'])
    try:
        top = Path(commands.read('git', '-C', str(src), 'rev-parse', '--show-toplevel').strip()).resolve()
        if src not in (top, top / 'dotfiles/.config'):
            raise MaintenanceError('Floral must be the root of its Git clone (or its dotfiles/.config folder).')
        status = commands.read('git', '-C', str(src), 'status', '--porcelain=v1', '--untracked-files=normal')
        lines = [line for line in status.splitlines() if line.strip()]
        untracked = [line[3:] for line in lines if line.startswith('?? ')]
        if len(untracked) < len(lines):
            plan['blockers'].append('Git has staged or modified tracked files. Preserve/review them before updating; '
                                    'no automatic stash or reset is used. See them with: git -C ' + git_dir_hint(root) + ' status')
        if untracked:
            # Extra files of your own (a custom theme's files, notes) are kept as they are. The
            # update still stops before any backup if an incoming file would land on one of them.
            plan.setdefault('warnings', []).append(
                f'{len(untracked)} untracked file(s) of yours are kept as they are, for example {untracked[0]}.')
        plan['head'] = commands.read('git', '-C', str(src), 'rev-parse', 'HEAD').strip()
        plan['upstream'] = commands.read('git', '-C', str(src), 'rev-parse', '--symbolic-full-name', '@{upstream}').strip()
        if not plan['upstream'].endswith('/' + RELEASE_BRANCH):
            plan['blockers'].append(f'floral update follows the {RELEASE_BRANCH} branch, but this checkout tracks '
                                    f'{plan["upstream"]}. Switch with: git -C {git_dir_hint(root)} switch {RELEASE_BRANCH}')
    except MaintenanceError as error:
        plan['blockers'].append('Git: ' + str(error))
    try:
        backend = snapshot_backend(root, paths, snapshot)
        if backend != 'snapper' and root_fstype(paths) == 'btrfs':
            plan.setdefault('warnings', []).append(
                'Your root is Btrfs: Snapper snapshots take seconds and almost no space. Set it up once with '
                'sudo pacman -S snapper && sudo snapper -c root create-config /, and floral update uses it.')
        plan['system'] = system_info(commands, paths) if backend == 'timeshift' else local_info(backend, paths)
        if backend == 'snapper':
            plan['steps'][2] = 'Create and identify a paired Snapper snapshot of root; verify backups.'
        elif backend == 'none':
            plan['steps'][2] = 'No system snapshot tool found: keep config, package list and /boot archives only.'
            plan.setdefault('warnings', []).append('No Timeshift or Snapper setup was found, so a broken package update cannot be rolled back automatically. Set "snapshot" in dark-floral/update.json to choose explicitly.')
        if plan['system']['free_bytes'] < plan['system']['required_bytes']:
            plan['blockers'].append('Insufficient backup space for a conservative full snapshot plus boot archive and margin.')
    except (OSError, ValueError, KeyError, MaintenanceError) as error:
        plan['blockers'].append('Recovery: ' + str(error))
    tools = ['git', 'sudo', 'tar', 'pacman']
    backend = plan.get('system', {}).get('backend')
    tools += ['timeshift', 'findmnt'] if backend == 'timeshift' else ['snapper'] if backend == 'snapper' else []
    for tool in tools:
        if not shutil.which(tool):
            plan['blockers'].append('Missing required tool: ' + tool)
    if backend == 'timeshift' and shutil.which('pgrep'):
        for pid, what, advice in timeshift_holders(commands):
            plan.setdefault('warnings', []).append(f'{_first_upper(what)} is running (PID {pid}). {advice}; '
                                                   'the update waits for a snapshot in progress.')
    if paths.package_lock.exists():
        plan['blockers'].append('Pacman database is locked; finish the other transaction first. Do not remove its lock automatically.')
    plan['package_command'] = ['yay', '-Syu'] if shutil.which('yay') else ['sudo', 'pacman', '-Syu']
    try:
        plan['missing_packages'] = package_list.missing_core(root, commands.read)
    except MaintenanceError:
        plan['missing_packages'] = []
    if plan['missing_packages']:
        plan['steps'][3] += ' Install missing core packages: ' + ', '.join(plan['missing_packages']) + '.'
    return plan


RELEASE_BRANCH = 'main'
# Where Floral lives now, and where it lived before. GitHub redirects the old
# addresses, so clones keep working either way; updates just switch to the new one.
REPOSITORY = 'ayman-trabelsi/floral-dotfiles'
OLD_REPOSITORIES = ('ayman-trabelsi/floral',)
# Shipped by a release whose layout `floral update` cannot fast-forward into.
UPGRADE_SCRIPT = 'setup/upgrade.sh'
_GITHUB_URL = re.compile(r'^(?P<head>(?:https://|ssh://git@|git@)github\.com[:/])(?P<slug>[^/]+/[^/]+?)(?:\.git)?/?$')


def moved_url(url):
    """The new address for a clone of an old Floral repository, keeping https or SSH."""
    match = _GITHUB_URL.match(url.strip())
    if not match or match['slug'].lower() not in OLD_REPOSITORIES:
        return None
    return f"{match['head']}{REPOSITORY}.git"


def follow_repository_move(root, commands, remote):
    """Point the remote at the new address once it answers; until then, keep the old one."""
    prefix = ('git', '-C', str(root))  # any folder inside the clone
    new = moved_url(commands.read(*prefix, 'remote', 'get-url', '--', remote, check=False))
    if not new:
        return None
    probe = commands.read(*prefix, 'ls-remote', '--exit-code', '--heads', '--', new, RELEASE_BRANCH, check=False)
    if not probe.strip():
        return None
    commands.run(*prefix, 'remote', 'set-url', '--', remote, new)
    return new


def fetched_target(root, commands):
    """Fetch only the release branch; work-in-progress and pull-request branches are never downloaded.

    Git runs in the tracked folder, so the paths it lists are relative to ~/.config.
    """
    src = source_of(root)
    prefix = ('git', '-C', str(src))
    branch = commands.read(*prefix, 'branch', '--show-current').strip()
    remote = commands.read(*prefix, 'config', '--get', f'branch.{branch}.remote').strip()
    merge = commands.read(*prefix, 'config', '--get', f'branch.{branch}.merge').strip()
    if merge != 'refs/heads/' + RELEASE_BRANCH:
        raise MaintenanceError(f'floral update follows {RELEASE_BRANCH}; this branch tracks {merge or "nothing"}.')
    follow_repository_move(src, commands, remote)
    tracking = f'refs/remotes/{remote}/{RELEASE_BRANCH}'
    published = commands.read(*prefix, 'rev-parse', '--verify', '--quiet', tracking, check=False).split()
    commands.run(*prefix, 'fetch', '--no-tags', '--', remote, f'+refs/heads/{RELEASE_BRANCH}:{tracking}')
    head = commands.read(*prefix, 'rev-parse', 'HEAD').strip()
    target = commands.read(*prefix, 'rev-parse', '@{upstream}^{commit}').strip()
    # Local commits ahead of upstream are retained, including this configuration migration.
    ancestors = commands.read(*prefix, 'merge-base', head, target, check=False).strip()
    if not ancestors:
        # The release branch was published again with a new history (a fresh start).
        # Every release this clone ever fetched: the old and new commit of each reflog line.
        log = Path(src, commands.read(*prefix, 'rev-parse', '--git-path', 'logs/' + tracking).strip())
        try:
            published += [word for line in log.read_text().splitlines() for word in line.split()[:2]]
        except OSError:
            pass
        if not any(commands.read(*prefix, 'merge-base', head, old, check=False).strip() == head
                   for old in dict.fromkeys(published) if old != target):
            raise MaintenanceError('Git histories diverged and this clone has commits of its own. '
                                   'Reconcile them before a package update.')
    elif ancestors == target:
        return head
    elif ancestors != head:
        raise MaintenanceError('Git histories diverged. Reconcile them before a package update.')
    tree = set(commands.read(*prefix, 'ls-tree', '-r', '--name-only', target).splitlines())
    current = set(commands.read(*prefix, 'ls-tree', '-r', '--name-only', head).splitlines())
    manifest = json.loads((root / 'desktop/runtime-files.json').read_text())
    personal = {p for group in manifest.values() for p in group}
    if tree & personal or any(p.startswith(('dark-floral/', 'hypr/custom/')) or p == 'hypr/local.lua' for p in tree):
        raise MaintenanceError('Incoming Git revision tracks personal/generated files; it needs the defaults migration first.')
    if any(os.path.lexists(root / p) for p in tree - current):
        raise MaintenanceError('Incoming Git files would replace existing local files. Review them manually.')
    required = {'desktop/floral', 'desktop/migrate.py', 'desktop/runtime-files.json', 'design/apply.py'}
    if not required <= tree:
        if UPGRADE_SCRIPT in tree:
            # A major release with a new layout: it brings its own one-time upgrade.
            raise MaintenanceError(
                'This Floral release changes how it is installed and needs a one-time upgrade. Nothing was changed.\n'
                f'Run: bash <(git -C {src} show {remote}/{RELEASE_BRANCH}:{UPGRADE_SCRIPT})')
        raise MaintenanceError('Incoming revision lacks the maintenance workflow; refusing an incompatible update.')
    return target


def move_to(root, commands, target):
    """Fast-forward to the release. A release published with a fresh history shares no commit
    with this clone, so the checkout moves to it with reset --keep, which never touches
    untracked files and stops if a tracked file has local changes (fetched_target already
    made sure no commits of this clone are lost)."""
    prefix = ('git', '-C', str(source_of(root)))
    if commands.read(*prefix, 'merge-base', 'HEAD', target, check=False).strip():
        commands.run(*prefix, 'merge', '--ff-only', '--no-edit', target)
    else:
        commands.run(*prefix, 'reset', '--keep', target)


def link_new_folders(root):
    """After a fast-forward, link a folder a release added (and drop links to removed ones)."""
    src = source_of(root)
    if src != Path(root).resolve():
        links.link(src, root)


def unchanged_checkout(root, commands, head):
    prefix = ('git', '-C', str(source_of(root)))
    if (commands.read(*prefix, 'status', '--porcelain=v1', '--untracked-files=no').strip()
            or commands.read(*prefix, 'rev-parse', 'HEAD').strip() != head):
        raise MaintenanceError('Git changed during the update; stopped without discarding those changes.')


def run_update(root, commands=None, paths=Paths(), env=None, snapshot=None):
    commands = commands or Commands()
    root = Path(root).resolve()
    env = os.environ if env is None else env
    plan = update_plan(root, commands, paths, snapshot)
    if plan['blockers']:
        raise MaintenanceError('\n'.join(plan['blockers']))
    private = root / 'dark-floral'
    private.mkdir(exist_ok=True, mode=0o700)
    with (private / 'update.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise MaintenanceError('Another Floral update is already running.') from error
        target = fetched_target(root, commands)
        unchanged_checkout(root, commands, plan['head'])
        system = plan['system']
        backend = system['backend']
        # Ask for the password once, before any backup work, and keep it fresh until the end.
        try:
            commands.run('sudo', '-v')
        except MaintenanceError as error:
            raise MaintenanceError('sudo did not accept the password. Nothing was changed and no recovery '
                                   'record was made; run floral update --apply again.') from error
        stop_sudo = keep_sudo_alive(commands)
        try:
            return _backup_and_update(root, commands, paths, env, plan, target, system, backend)
        finally:
            stop_sudo.set()


def _backup_and_update(root, commands, paths, env, plan, target, system, backend):
    if backend == 'timeshift':
        wait_for_timeshift(commands)
    refresh = (lambda: system_info(commands, paths)) if backend == 'timeshift' else (lambda: local_info(backend, paths))
    current_system = refresh()
    if any(current_system.get(key) != system.get(key) for key in ('storage', 'backup_uuid', 'root_uuid', 'boot_uuid')):
        raise MaintenanceError('Storage mounts changed during preflight; update stopped.')
    if current_system['free_bytes'] < current_system['required_bytes']:
        raise MaintenanceError('Available backup space changed; update stopped.')
    mount = Path(system['storage'])
    parent = mount / 'floral-recovery' / str(os.getuid())
    if any(p.is_symlink() for p in (parent, parent.parent)):
        raise MaintenanceError('Refusing a symlinked recovery directory.')
    parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    # The per-user directory must not expose archives containing credentials.
    if parent.stat().st_uid != os.getuid() or parent.stat().st_mode & 0o077:
        raise MaintenanceError('Recovery directory must be owned by you and have mode 700.')
    identifier = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ-') + uuid.uuid4().hex[:8]
    folder = parent / identifier
    folder.mkdir(mode=0o700)
    manifest = dict(system, id=identifier, config_root=str(root), stage='configuration_backup',
                    before_commit=plan['head'], target_commit=target, comment='floral-update-' + identifier,
                    backups_ready=False)
    save_manifest(folder, manifest)
    try:
        files = commands.read('git', '-C', str(source_of(root)), 'ls-files', '--cached', '--others', '--exclude-standard', '-z').split('\0')
        runtime = json.loads((root / 'desktop/runtime-files.json').read_text())
        files = list(filter(None, files)) + [p for group in runtime.values() for p in group]
        archive_config(root, folder / 'config.tar', files)
        packages = commands.read('pacman', '-Q')
        (folder / 'packages.txt').write_text(packages)
        manifest['stage'] = 'boot_backup'; save_manifest(folder, manifest)
        with open(folder / 'boot.tar', 'xb', opener=lambda p, flags: os.open(p, flags, 0o600)) as stream:
            commands.run('sudo', 'tar', '--create', '--numeric-owner', '--acls', '--xattrs',
                         '--file=-', '--directory=' + str(paths.boot), '.', stdout=stream)
            stream.flush(); os.fsync(stream.fileno())
        manifest['stage'] = 'snapshot'; save_manifest(folder, manifest)
        if backend == 'timeshift':
            wait_for_timeshift(commands)
            try:
                commands.run('sudo', 'timeshift', '--create', '--comments', manifest['comment'],
                             '--tags', 'O', '--scripted', '--rsync', '--snapshot-device', system['backup_uuid'])
            except MaintenanceError as error:
                busy = timeshift_holders(commands)
                reason = (f'{_first_upper(busy[0][1])} (PID {busy[0][0]}) was running. {busy[0][2]}.' if busy
                          else 'Timeshift printed the reason above; sudo timeshift --list shows its state.')
                raise SnapshotError('The Timeshift snapshot could not be created. ' + reason) from error
            paired = [s for s in snapshots(mount) if s.get('comments') == manifest['comment']
                      and s.get('root_uuid') == system['root_uuid']]
            if len(paired) != 1:
                raise MaintenanceError('Could not identify exactly one completed Timeshift snapshot; packages were not updated.')
            manifest['snapshot'] = paired[0]['name']
        elif backend == 'snapper':
            number = commands.read('sudo', 'snapper', '-c', 'root', 'create', '--type', 'single',
                                   '--cleanup-algorithm', 'number', '--description', manifest['comment'],
                                   '--print-number').strip()
            paired = [s for s in snapper_snapshots(commands) if s.get('description') == manifest['comment']]
            if not number.isdigit() or len(paired) != 1 or str(paired[0].get('number')) != number:
                raise MaintenanceError('Could not identify exactly one completed Snapper snapshot; packages were not updated.')
            manifest['snapshot'] = number
        if paths.package_lock.exists() or commands.read('pacman', '-Q') != packages:
            raise MaintenanceError('Packages changed during backup; no update was started.')
        current_system = refresh()
        if any(current_system.get(key) != system.get(key) for key in ('storage', 'backup_uuid', 'root_uuid', 'boot_uuid')):
            raise MaintenanceError('Storage mounts changed during backup; no update was started.')
        manifest.update(sha256={name: checksum(folder / name) for name in ARCHIVES}, backups_ready=True)
        save_manifest(folder, manifest)
        errors = verify_bundle(folder, mount, commands)
        if errors:
            manifest['backups_ready'] = False
            raise MaintenanceError('Backup verification failed: ' + '; '.join(errors))
        (folder / 'RECOVERY.txt').write_text(recovery_instructions(folder, manifest))
        manifest['stage'] = 'source_update'; save_manifest(folder, manifest)
        unchanged_checkout(root, commands, plan['head'])
        move_to(root, commands, target)
        link_new_folders(root)
        manifest['stage'] = 'packages'; save_manifest(folder, manifest)
        # The new revision may need packages this machine never got.
        missing = package_list.missing_core(root, commands.read)
        manifest['installed_packages'] = missing
        commands.run(*plan['package_command'], *(['--needed', *missing] if missing else []))
        manifest['stage'] = 'migrations'; save_manifest(folder, manifest)
        commands.run('/usr/bin/python', str(root / 'desktop/migrate.py'))
        commands.run('/usr/bin/python', str(root / 'design/apply.py'), '--no-reload')
        manifest['stage'] = 'health'; save_manifest(folder, manifest)
        if env.get('HYPRLAND_INSTANCE_SIGNATURE'):
            commands.run('systemctl', '--user', 'daemon-reload')
            commands.run('hyprctl', 'reload')
        health = json.loads(commands.read('/usr/bin/python', str(root / 'desktop/floral'), 'doctor', '--json', check=False))
        (folder / 'health.json').write_text(json.dumps(health, indent=2) + '\n')
        if (not isinstance(health, list) or not health
                or any(not isinstance(c, dict) or c.get('status') not in ('pass', 'warn', 'skip') for c in health)):
            raise MaintenanceError('Post-update doctor failed; inspect health.json and the saved recovery point.')
        manifest['stage'] = 'complete' if all(c['status'] == 'pass' for c in health) else 'complete_with_warnings'
        save_manifest(folder, manifest)
        return folder
    except (Exception, KeyboardInterrupt) as error:
        untouched = manifest['stage'] in ('configuration_backup', 'boot_backup', 'snapshot')
        manifest.update(failed_at=manifest['stage'], stage='failed', error=str(error)[:1000])
        save_manifest(folder, manifest)
        note = ('\nNothing on your system was changed yet, so it is safe to run floral update --apply again.'
                if untouched else '')
        kind = SnapshotError if isinstance(error, SnapshotError) else MaintenanceError
        raise kind(f'Update stopped. Recovery record: {folder}\n{error}{note}') from error
