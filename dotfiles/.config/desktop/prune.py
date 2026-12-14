"""floral prune: keep the newest Floral recovery points and their snapshots, delete the rest.

Only what floral update made is touched: recovery folders under floral-recovery/<uid>/
and Timeshift or Snapper snapshots whose comment starts with "floral-update-".
Snapshots you made yourself, and scheduled ones, are never listed.
"""
import json
import os
from pathlib import Path
import shutil

PREFIX = 'floral-update-'


def folder_size(path):
    total = 0
    for folder, _, files in os.walk(path):
        for name in files:
            try:
                total += os.lstat(os.path.join(folder, name)).st_size
            except OSError:
                pass
    return total


def recovery_points(parent):
    """Newest first: {id, path, ready, backend, snapshot, comment, size}."""
    points = []
    parent = Path(parent)
    if not parent.is_dir() or parent.is_symlink():
        return points
    for folder in sorted(parent.iterdir(), reverse=True):
        if folder.is_symlink() or not folder.is_dir():
            continue
        try:
            manifest = json.loads((folder / 'manifest.json').read_text())
        except (OSError, ValueError):
            manifest = {}
        points.append(dict(id=folder.name, path=folder, ready=bool(manifest.get('backups_ready')),
                           backend=manifest.get('backend', ''), snapshot=manifest.get('snapshot'),
                           comment=manifest.get('comment', ''), size=folder_size(folder)))
    return points


def plan(points, floral_snapshots, keep):
    """What to delete. Keep the newest `keep` points with verified backups and their snapshots.

    Points whose backups were never verified (a stopped update) hold no usable snapshot and
    always go. floral_snapshots are (backend, id, comment) for snapshots named floral-update-*;
    any not belonging to a kept point (orphans of deleted folders) go too.
    """
    ready = [p for p in points if p['ready']]
    kept = ready[:keep]
    kept_comments = {p['comment'] for p in kept}
    folders = [p for p in points if p not in kept]
    snaps = [s for s in floral_snapshots if s[2] not in kept_comments]
    return dict(keep=kept, folders=folders, snapshots=snaps,
                freed=sum(p['size'] for p in folders))


def floral_snapshots(backend, mount=None, snapper_rows=()):
    from recovery import snapshots
    if backend == 'timeshift' and mount:
        return [('timeshift', s['name'], s.get('comments', '')) for s in snapshots(mount)
                if str(s.get('comments', '')).startswith(PREFIX)]
    if backend == 'snapper':
        return [('snapper', str(s.get('number')), s.get('description', '')) for s in snapper_rows
                if str(s.get('description', '')).startswith(PREFIX)]
    return []


def apply(result, commands):
    """Delete snapshots first (so a folder never outlives proof of what it pairs with), then folders."""
    done = []
    for backend, ident, _ in result['snapshots']:
        if backend == 'timeshift':
            commands.run('sudo', 'timeshift', '--delete', '--snapshot', ident, '--scripted')
        else:
            commands.run('sudo', 'snapper', '-c', 'root', 'delete', ident)
        done.append(f'{backend} snapshot {ident}')
    for point in result['folders']:
        shutil.rmtree(point['path'])
        done.append('recovery point ' + point['id'])
    return done


def human(size):
    for unit in ('B', 'KiB', 'MiB', 'GiB'):
        if size < 1024 or unit == 'GiB':
            return f'{size:.0f} {unit}' if unit == 'B' else f'{size:.1f} {unit}'
        size /= 1024
