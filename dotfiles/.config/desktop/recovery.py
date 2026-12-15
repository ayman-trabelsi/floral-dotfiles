"""Private configuration archives and read-only Timeshift/Snapper recovery inspection."""
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import tarfile

from floral_paths import floral_link

SNAPSHOT_NAME = re.compile(r'\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}')
ARCHIVES = ('config.tar', 'boot.tar', 'packages.txt')


def checksum(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def save_manifest(folder, manifest):
    temporary = folder / '.manifest.tmp'
    with open(temporary, 'w', opener=lambda p, flags: os.open(p, flags, 0o600)) as stream:
        json.dump(manifest, stream, indent=2)
        stream.write('\n')
        stream.flush()
        os.fsync(stream.fileno())
    temporary.replace(folder / 'manifest.json')


def archive_config(root, destination, files):
    root = Path(root).resolve()
    extras = ('hypr/local.lua', 'dark-floral/design.json', 'dark-floral/migrations.json',
              'themes/.current', 'kitty/current-theme.conf', 'llama.env')
    private = []
    for pattern in ('themes/**/*.png', 'themes/**/*.jpg', 'themes/**/*.jpeg', 'themes/**/*.webp', 'themes/**/*.gif',
                    'fastfetch/*.png', 'fastfetch/*.gif', 'fastfetch/dark-floral.txt',
                    'fastfetch/artwork-prompt.txt', 'hypr/custom/*.lua', 'xpad/content-*', 'xpad/info-*',
                    'systemd/user/workmanager-*', 'nwg-displays/profiles/*.json'):
        private.extend(str(p.relative_to(root)) for p in root.glob(pattern) if p.is_file() or p.is_symlink())
    # Your own themes are ignored by Git, so the file list from Git misses them.
    from theme_maker import theme_files
    private += theme_files(root)
    names = sorted(set(files) | set(extras) | set(private))
    for name in names:
        path = Path(name)
        if path.is_absolute() or '..' in path.parts or not path.parts:
            raise ValueError('Configuration archive paths must stay inside the checkout.')
        if any(p.is_symlink() and not floral_link(p, root) for p in (root / path).parents if p != root and root in p.parents):
            raise ValueError(f'Refusing to traverse a configuration symlink: {name}')
    with open(destination, 'xb', opener=lambda p, flags: os.open(p, flags, 0o600)) as stream:
        with tarfile.open(fileobj=stream, mode='w', dereference=False) as archive:
            for name in names:
                path = root / name
                if path.is_symlink() or path.is_file():
                    archive.add(path, arcname='config/' + name, recursive=False)
            # These files live outside .config and are managed by the installer.
            external = ['.bashrc', '.bash_profile', '.local/bin/floral', '.local/bin/theme-switch']
            external += ['.local/share/applications/' + p.name
                         for p in (root / 'desktop-overrides').glob('*.desktop')]
            for name in external:
                path = root.parent / name
                if path.is_symlink() or path.is_file():
                    archive.add(path, arcname='home/' + name, recursive=False)
        stream.flush()
        os.fsync(stream.fileno())


def snapshots(mount):
    rows = []
    folder = Path(mount) / 'timeshift/snapshots'
    if not folder.is_dir():
        return rows
    for path in sorted(folder.iterdir(), reverse=True):
        if not SNAPSHOT_NAME.fullmatch(path.name) or path.is_symlink():
            continue
        try:
            info = json.loads((path / 'info.json').read_text())
            rows.append(dict(name=path.name, comments=info.get('comments', ''),
                             root_uuid=info.get('sys-uuid', ''), tags=info.get('tags', '')))
        except (OSError, ValueError, AttributeError):
            rows.append(dict(name=path.name, error='Snapshot metadata unavailable.'))
    return rows


def verify_bundle(folder, mount, commands=None):
    folder = Path(folder)
    errors = []
    try:
        manifest = json.loads((folder / 'manifest.json').read_text())
        if not manifest.get('backups_ready'):
            return ['Recovery point is incomplete; backups were not verified.']
        for name in ARCHIVES:
            path = folder / name
            if path.is_symlink() or checksum(path) != manifest.get('sha256', {}).get(name):
                errors.append(f'{name}: missing or checksum mismatch.')
        if errors:
            return errors
        for name in ('config.tar', 'boot.tar'):
            with tarfile.open(folder / name) as archive:
                if not archive.getmembers():
                    errors.append(f'{name}: empty archive.')
        backend = manifest.get('backend', 'timeshift')
        if backend == 'none':
            return errors
        if backend == 'snapper':
            rows = [s for s in snapper_snapshots(commands) if str(s.get('number')) == str(manifest.get('snapshot'))]
            if len(rows) != 1 or rows[0].get('description') != manifest.get('comment'):
                errors.append('Paired Snapper snapshot is missing or does not match this recovery point.')
            return errors
        snapshot = next((s for s in snapshots(mount) if s['name'] == manifest.get('snapshot')), None)
        if not snapshot or snapshot.get('error'):
            errors.append('Paired Timeshift snapshot is missing or unreadable.')
        elif snapshot['comments'] != manifest.get('comment') or snapshot['root_uuid'] != manifest.get('root_uuid'):
            errors.append('Timeshift snapshot identity does not match this recovery point.')
    except (OSError, ValueError, tarfile.TarError, AttributeError) as error:
        errors.append(str(error))
    return errors


def snapper_snapshots(commands=None):
    """Rows of `snapper -c root list` ({number, description, ...}); empty when unavailable."""
    args = ('snapper', '--jsonout', '-c', 'root', 'list')
    try:
        if commands is not None:
            text = commands.read(*args)
        else:
            text = subprocess.run(args, capture_output=True, text=True, timeout=30, check=True).stdout
        return json.loads(text).get('root', [])
    except Exception:  # noqa: BLE001 - any failure means "cannot confirm the snapshot"
        return []


def recovery_instructions(folder, manifest):
    backend = manifest.get('backend', 'timeshift')
    if backend != 'timeshift':
        return local_recovery_instructions(folder, manifest, backend)
    for name in ('backup_uuid', 'root_uuid', 'boot_uuid'):
        if not re.fullmatch(r'[a-fA-F0-9-]{4,64}', manifest.get(name, '')):
            raise ValueError(f'Invalid {name} in recovery point.')
    if not SNAPSHOT_NAME.fullmatch(manifest.get('snapshot', '')):
        raise ValueError('Invalid snapshot name in recovery point.')
    quote = shlex.quote
    return f'''Recovery point: {folder}
These are instructions only. No restore has been started.

For a broken system, boot a live USB with Timeshift available. Mount the backup
SSD and keep this recovery directory accessible. Run the interactive restore:

  sudo timeshift --restore --snapshot {quote(manifest['snapshot'])} --snapshot-device {quote(manifest['backup_uuid'])} --target-device {quote(manifest['root_uuid'])} --skip-grub

Review Timeshift's partition mappings carefully. Your /home is separate and is
excluded from these system snapshots. Keep it mapped to its existing partition.
This installation uses systemd-boot; do not install GRUB.

After the system restore, mount the restored root and its separate EFI partition
(if the live environment has not already mounted them):

  sudo mount UUID={manifest['root_uuid']} /mnt
  sudo mount UUID={manifest['boot_uuid']} /mnt/boot

Use the matching boot archive from this recovery point. Substitute its actual
live-USB path for BUNDLE below; verify /mnt/boot is the intended EFI partition:

  sudo tar --extract --file "$BUNDLE/boot.tar" --directory /mnt/boot --same-permissions

The archive overwrites matching boot files but does not delete newer files.
Check the saved loader entries before selecting a kernel. If firmware boot
registration or the bootloader itself needs repair, use systemd-boot recovery
documentation; the file archive does not back up firmware variables.

For desktop configuration recovery, inspect config.tar and extract it to an
empty staging directory first (this archive can contain private credentials):

  tar --list --file "$BUNDLE/config.tar"
  tar --extract --file "$BUNDLE/config.tar" --directory "$STAGING"

The config/ tree holds managed .config files and personal overrides; home/
holds managed shell and launcher files. Compare and restore only the files you
need, from a TTY with the desktop logged out. Keep current files backed up.
packages.txt records the installed package versions at backup time.
'''


def local_recovery_instructions(folder, manifest, backend):
    shared = f'''For desktop configuration recovery, inspect config.tar and extract it to an
empty staging directory first (this archive can contain private credentials):

  tar --list --file "{folder}/config.tar"
  tar --extract --file "{folder}/config.tar" --directory "$STAGING"

The config/ tree holds managed .config files and personal overrides; home/
holds managed shell and launcher files. Compare and restore only the files you
need, from a TTY with the desktop logged out. boot.tar holds /boot as it was
before the update, and packages.txt the package versions at backup time
(downgrade with `sudo pacman -U /var/cache/pacman/pkg/NAME-VERSION-*.pkg.tar.zst`).
'''
    if backend == 'snapper':
        number = str(manifest.get('snapshot', ''))
        if not number.isdigit():
            raise ValueError('Invalid Snapper snapshot number in recovery point.')
        return f'''Recovery point: {folder}
These are instructions only. No restore has been started.

Root was snapshotted by Snapper as snapshot {number} before the package update.
If the system still boots, revert the files the update changed:

  sudo snapper -c root undochange {number}..0

If it does not boot, pick snapshot {number} from your bootloader's snapshot menu
(grub-btrfs, limine-snapper-sync or similar) and run `sudo snapper rollback`
from there, or follow your distribution's Snapper rollback guide.

{shared}'''
    return f'''Recovery point: {folder}
These are instructions only. No restore has been started.

No system snapshot was taken (no Timeshift or Snapper setup was found).

{shared}'''
