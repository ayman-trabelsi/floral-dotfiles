"""Remove Floral and put back what the installer replaced. Plans by default; --apply acts.

Nothing is deleted: Floral's files move to ~/floral-removed-<time>/ so you can
inspect or reinstall them. Packages, networking, audio and the display manager
are left as they are. Originals come from the restore record (originals.py) and the
bootstrap backup; a file you changed since installing is never overwritten: it stays,
and the plan names the saved original next to it.
"""
from datetime import datetime
import json
import os
from pathlib import Path
import shutil
import subprocess

from floral_paths import floral_link, source_of
import originals

HOME_ITEMS = ('.bashrc', '.bash_profile', '.local/bin/theme-switch', '.local/bin/floral')
EXTRA_UNITS = ('hyprpolkitagent.service', 'hypridle.service', 'hyprpaper.service', 'swaync.service',
               'floral-calendar.service', 'pipewire.socket', 'pipewire-pulse.socket', 'wireplumber.service')
KEEP_ENABLED = {'pipewire.socket', 'pipewire-pulse.socket', 'wireplumber.service'}  # audio stays working


def _run(args):
    return subprocess.run(args, capture_output=True, text=True)


def _has(path):
    return os.path.lexists(path)


def config_restore(backup, root, going):
    """What to put back from the bootstrap backup: a restore where nothing is in the way once
    Floral's entries in going are gone, and a conflict (the current file stays) everywhere else."""
    backup, root = Path(backup), Path(root)
    items = []

    def walk(rel):
        saved, current = backup / rel, root / rel
        if rel.parts[0] in going or not _has(current):
            items.append(dict(path=str(rel), action='restore', saved=str(saved)))
        elif saved.is_dir() and not saved.is_symlink() and current.is_dir() and not current.is_symlink():
            for child in sorted(saved.iterdir()):
                walk(rel / child.name)
        elif not (saved.is_file() and current.is_file() and not saved.is_symlink() and not current.is_symlink()
                  and saved.read_bytes() == current.read_bytes()):
            items.append(dict(path=str(rel), action='conflict', saved=str(saved)))

    for child in sorted(backup.iterdir()) if backup.is_dir() else ():
        if child.name != '.floral-moves':  # the move journal, not one of your folders
            walk(Path(child.name))
    return items


def home_restore(root, home, state, places):
    """One row per managed home path: remove Floral's link, restore the original, or keep yours."""
    names = list(originals.managed_home(root))
    for extra in HOME_ITEMS:  # older releases also linked these
        if extra not in names:
            names.append(extra)
    found = originals.recover(state, home, names, places)
    rows = []
    for name in names:
        current = Path(home) / name
        ours = current.is_symlink() and originals.points_into(current, places)
        entry = found.get(name)
        row = dict(path=name, remove=ours, restore=False, conflict=False, note='')
        kind = entry and entry.get('kind')
        if kind == 'symlink' and originals.target_into(current.parent, entry['target'], places):
            row['note'] = 'it was a link into Floral, which would point nowhere once Floral is gone'
        elif kind in ('file', 'symlink'):
            if ours or not _has(current):
                row['restore'] = True
            else:
                row['conflict'] = True
            row['saved'] = entry.get('saved', '')
            row['kind'], row['target'] = kind, entry.get('target', '')
        elif kind == 'unknown':
            row['note'] = 'what was there before Floral is unknown: ' + entry.get('why', '')
        elif kind == 'absent' and ours:
            row['note'] = 'nothing was there before Floral'
        if ours or row['restore'] or row['conflict']:
            rows.append(row)
    return rows


def plan(root, home, state_home, run=_run):
    """Every step of the uninstall, worked out before anything changes."""
    root, home = Path(root), Path(home)
    source = source_of(root)
    tracked = run(['git', '-C', str(source), 'ls-tree', '--name-only', 'HEAD'])
    if tracked.returncode:
        raise RuntimeError('No Floral clone found behind ~/.config; nothing to uninstall.')
    clone = ''
    if source != root.resolve():
        # Linked install: the links go, and the clone (with your personal files in it) moves aside.
        tops = [t for t in tracked.stdout.split() if floral_link(root / t, root)]
        clone = str(source.parent.parent)
    else:
        tops = [t for t in tracked.stdout.split() if (root / t).exists() or (root / t).is_symlink()] + ['.git']
    units = sorted({p.name for p in (root / 'systemd/user').glob('*.service')} |
                   {p.name for p in (root / 'systemd/user').glob('*.timer')} | set(EXTRA_UNITS))
    units = [u for u in units if u not in KEEP_ENABLED and not u.startswith('localsearch-')]
    state = Path(state_home) / 'dark-floral'
    # Bootstrap's backup comes first; reruns of install.sh that moved more add a line each.
    marker = home / '.floral-backup-path'
    backups = [Path(line) for line in (marker.read_text().splitlines() if marker.is_file() else [])
               if line.strip() and Path(line).is_dir()]
    bootstrap_backup = backups[0] if backups else None
    places = [str(p) for p in originals.floral_places(root)]
    if clone and clone not in places:
        places.append(clone)
    config, planned = [], set()
    for backup in backups:
        for item in config_restore(backup, root, set(tops)):
            if item['path'] in planned or any(item['path'].startswith(p + '/') for p in planned):
                item['action'] = 'conflict'  # an earlier backup already puts this back
            planned.add(item['path'])
            config.append(item)
    return dict(root=str(root), units=units, move=tops, clone=clone, bootstrap_backup=str(bootstrap_backup or ''),
                backups=[str(b) for b in backups],
                record=str(originals.folder(state)), config=config, places=places,
                home=home_restore(root, home, state, places))


def describe(p):
    lines = ['Uninstall plan (nothing has changed yet):',
             f"1. Disable {len(p['units'])} Floral user units: {', '.join(p['units'])}",
             (f"2. Remove Floral's {len(p['move'])} links from {p['root']} and move {p['clone']} "
              "(with your personal files) to ~/floral-removed-<time>/" if p.get('clone') else
              f"2. Move Floral's {len(p['move'])} top-level entries out of {p['root']} to ~/floral-removed-<time>/")]
    config = p.get('config', [])
    if p['bootstrap_backup']:
        restore = [c for c in config if c['action'] == 'restore']
        lines.append(f"3. Put back {len(restore)} entries Floral moved aside, from "
                     + ', '.join(p.get('backups') or [p['bootstrap_backup']])
                     + (': ' + ', '.join(c['path'] for c in restore) if restore else ''))
    else:
        lines.append('3. No bootstrap backup found: ~/.config keeps only your other apps.')
    conflicts = [c for c in config if c['action'] == 'conflict']
    lines.append('4. Files in your home folder:')
    for item in p['home']:
        where = f"~/{item['path']}"
        if item['conflict']:
            conflicts.append(dict(path=where, saved=item.get('saved') or item.get('target', ''), home=True))
            continue
        if item['restore']:
            action = ('put back the link to ' + item['target']) if item.get('kind') == 'symlink' else 'put back the original'
        else:
            action = 'remove the Floral link'
        lines.append(f"   {where}: {action}" + (f" ({item['note']})" if item['note'] else ''))
    if not p['home']:
        lines.append('   Nothing to change.')
    if conflicts:
        lines.append(f'Conflicts: {len(conflicts)} file(s) changed after Floral was installed. Your current '
                     'version stays in place; the saved original is not copied over it and stays here:')
        for c in conflicts:
            where = c['path'] if c.get('home') else f"{p['root']}/{c['path']}"
            lines.append(f"   {where}  (saved original: {c['saved']})")
    lines.append('Packages, networking, audio and the display manager stay as they are.')
    return '\n'.join(lines)


def _copy(saved, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    if saved.is_symlink():
        target.symlink_to(os.readlink(saved))
    elif saved.is_dir():
        shutil.copytree(saved, target, symlinks=True)
    else:
        shutil.copy2(saved, target)


def apply(p, home, run=_run, now=None):
    """Carry out a plan. Nothing that exists is overwritten: a path that appeared since the
    plan was made is kept and listed in conflicts.txt next to the moved Floral files."""
    home, root = Path(home), Path(p['root'])
    removed = home / ('floral-removed-' + (now or datetime.now()).strftime('%Y%m%d-%H%M%S'))
    removed.mkdir()
    (removed / 'uninstall-plan.json').write_text(json.dumps(p, indent=2) + '\n')
    conflicts = []
    if p['units']:
        run(['systemctl', '--user', 'disable', '--now', *p['units']])
    for top in p['move']:
        source = root / top
        if p.get('clone') and source.is_symlink():
            source.unlink()
        elif source.exists() or source.is_symlink():
            shutil.move(str(source), str(removed / top))
    if p.get('clone') and Path(p['clone']).is_dir():
        shutil.move(p['clone'], str(removed / Path(p['clone']).name))
    for item in p.get('config', []):
        target, saved = root / item['path'], Path(item['saved'])
        if item['action'] == 'restore' and not _has(target) and _has(saved):
            _copy(saved, target)
        else:
            conflicts.append(f"{target}  (saved original: {saved})")
    for item in p['home']:
        target = home / item['path']
        if item['remove'] and target.is_symlink():
            target.unlink()
        if not (item['restore'] or item['conflict']):
            continue
        if item['restore'] and not _has(target):
            target.parent.mkdir(parents=True, exist_ok=True)
            if item.get('kind') == 'symlink':
                target.symlink_to(item['target'])
            elif _has(item.get('saved', '')):
                shutil.copy2(item['saved'], target)
        else:
            conflicts.append(f"{target}  (saved original: {item.get('saved') or item.get('target', '')})")
    if conflicts:
        (removed / 'conflicts.txt').write_text('Kept your current version; the saved original is listed '
                                               'next to each:\n' + '\n'.join(conflicts) + '\n')
    run(['systemctl', '--user', 'daemon-reload'])
    if shutil.which('update-desktop-database'):
        run(['update-desktop-database', str(home / '.local/share/applications')])
    return removed
