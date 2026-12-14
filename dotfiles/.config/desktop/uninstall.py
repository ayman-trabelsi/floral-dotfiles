"""Remove Floral and put back what the installer replaced. Plans by default; --apply acts.

Nothing is deleted: Floral's files move to ~/floral-removed-<time>/ so you can
inspect or reinstall them. Packages, networking, audio and the display manager
are left as they are.
"""
from datetime import datetime
import json
import os
from pathlib import Path
import shutil
import subprocess

from floral_paths import floral_link, source_of

HOME_ITEMS = ('.bashrc', '.bash_profile', '.local/bin/theme-switch', '.local/bin/floral')
EXTRA_UNITS = ('hyprpolkitagent.service', 'hypridle.service', 'hyprpaper.service', 'swaync.service',
               'floral-calendar.service', 'pipewire.socket', 'pipewire-pulse.socket', 'wireplumber.service')
KEEP_ENABLED = {'pipewire.socket', 'pipewire-pulse.socket', 'wireplumber.service'}  # audio stays working


def _run(args):
    return subprocess.run(args, capture_output=True, text=True)


def plan(root, home, state_home, run=_run):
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
    install_backup = None
    pointer = Path(state_home) / 'dark-floral/last-install-backup'
    if pointer.is_file():
        candidate = Path(pointer.read_text().strip())
        install_backup = candidate if candidate.is_dir() else None
    bootstrap_backup = None
    marker = home / '.floral-backup-path'
    if marker.is_file():
        candidate = Path(marker.read_text().strip())
        bootstrap_backup = candidate if candidate.is_dir() else None
    overrides = [f'.local/share/applications/{p.name}' for p in (root / 'desktop-overrides').glob('*.desktop')]
    overrides += [f'.local/share/dbus-1/services/{p.name}' for p in (root / 'desktop/dbus').glob('*.service')]
    home_items = []
    for item in (*HOME_ITEMS, *overrides):
        target = home / item
        ours = target.is_symlink() and str(root) in os.readlink(target)
        saved = install_backup and ((install_backup / 'home' / item).exists() or (install_backup / 'home' / item).is_symlink())
        if ours or saved:
            home_items.append(dict(path=item, remove=ours, restore=bool(saved)))
    return dict(root=str(root), units=units, move=tops, clone=clone, bootstrap_backup=str(bootstrap_backup or ''),
                install_backup=str(install_backup or ''), home=home_items)


def describe(p):
    lines = ['Uninstall plan (nothing has changed yet):',
             f"1. Disable {len(p['units'])} Floral user units: {', '.join(p['units'])}",
             (f"2. Remove Floral's {len(p['move'])} links from {p['root']} and move {p['clone']} "
              "(with your personal files) to ~/floral-removed-<time>/" if p.get('clone') else
              f"2. Move Floral's {len(p['move'])} top-level entries out of {p['root']} to ~/floral-removed-<time>/")]
    lines.append(f"3. Restore the folders bootstrap replaced from {p['bootstrap_backup']}" if p['bootstrap_backup']
                 else '3. No bootstrap backup found: ~/.config keeps only your other apps.')
    for item in p['home']:
        action = 'restore the original' if item['restore'] else 'remove the Floral link'
        lines.append(f"   ~/{item['path']}: {action}")
    lines.append('Packages, networking, audio and the display manager stay as they are.')
    return '\n'.join(lines)


def apply(p, home, run=_run, now=None):
    home, root = Path(home), Path(p['root'])
    removed = home / ('floral-removed-' + (now or datetime.now()).strftime('%Y%m%d-%H%M%S'))
    removed.mkdir()
    (removed / 'uninstall-plan.json').write_text(json.dumps(p, indent=2) + '\n')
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
    if p['bootstrap_backup']:
        shutil.copytree(p['bootstrap_backup'], root, symlinks=True, dirs_exist_ok=True)
    for item in p['home']:
        target = home / item['path']
        if item['remove'] and target.is_symlink():
            target.unlink()
        if item['restore'] and not (target.exists() or target.is_symlink()):
            source = Path(p['install_backup']) / 'home' / item['path']
            target.parent.mkdir(parents=True, exist_ok=True)
            if source.is_symlink():
                target.symlink_to(os.readlink(source))
            else:
                shutil.copy2(source, target)
    run(['systemctl', '--user', 'daemon-reload'])
    if shutil.which('update-desktop-database'):
        run(['update-desktop-database', str(home / '.local/share/applications')])
    return removed
