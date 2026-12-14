#!/usr/bin/env python3
"""Move an older Floral install (~/.config as one Git repository) to the linked layout.

1. Checks: the old checkout has no uncommitted changes or unpushed commits.
2. For each folder Floral ships, your untracked files in it (personal settings,
   generated styles, enabled units) are copied into the same place in the new clone.
3. The old folder moves to ~/floral-old-layout-<time>/ and a link takes its place.
4. Old repository files (.git, README.md, install.sh, docs/ ...) move there too.
5. Migrations and styles run from the new clone, and floral doctor checks the result.

If a step fails, everything already moved is put back. Nothing is deleted.
"""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


class UpgradeError(RuntimeError):
    pass


def git(folder, *args, check=True):
    result = subprocess.run(['git', '-C', str(folder), *args], capture_output=True, text=True, timeout=120)
    if check and result.returncode:
        raise UpgradeError(f'git {args[0]} failed: {(result.stderr or result.stdout).strip()[:300]}')
    return result.stdout


def check_old(config):
    if not (config / '.git').is_dir():
        raise UpgradeError(f'{config} is not an older Floral install (no .git there).')
    changed = git(config, 'status', '--porcelain=v1', '--untracked-files=no').strip()
    if changed:
        raise UpgradeError('Your old checkout has changed tracked files. Commit or undo them first:\n'
                           f'  git -C {config} status')
    ahead = git(config, 'rev-list', '--count', '@{upstream}..HEAD', check=False).strip()
    if ahead not in ('', '0'):
        raise UpgradeError(f'Your old checkout has {ahead} commit(s) that are not on GitHub. Push them first, '
                           'or they would only be kept in the backup folder.')


def plan(config, clone):
    source = clone / 'dotfiles/.config'
    if not (source / 'desktop/floral').is_file():
        raise UpgradeError(f'{clone} is not a Floral clone with the new layout.')
    names = [n for n in git(source, 'ls-tree', '--name-only', 'HEAD').split('\n') if n and n != '.gitignore']
    old_tops = [n for n in git(config, 'ls-tree', '--name-only', 'HEAD').split('\n') if n]
    # Repository files of the old layout (README.md, install.sh, docs/ ...) that no longer live in ~/.config.
    leftovers = [n for n in old_tops if n not in names and n != '.gitignore'] + ['.gitignore', '.git']
    carry = {}
    for name in names:
        if (config / name).is_symlink() or not (config / name).exists():
            continue
        # Every untracked file under it (ignored ones too): personal settings, generated styles, unit links.
        files = [f for f in git(config, 'ls-files', '-z', '--others', '--', name).split('\0') if f]
        carry[name] = files
    return dict(config=str(config), clone=str(clone), source=str(source), names=names,
                carry=carry, leftovers=[n for n in leftovers if os.path.lexists(config / n)])


def describe(p):
    count = sum(len(f) for f in p['carry'].values())
    return '\n'.join([
        'Floral upgrade plan (nothing has changed yet):',
        f"1. Copy {count} personal and generated file(s) from {p['config']} into {p['source']}",
        f"2. Move {len(p['carry'])} old folder(s) aside and link {len(p['names'])} Floral folder(s) into {p['config']}",
        f"3. Move the old repository files aside: {', '.join(p['leftovers'])}",
        '4. Run migrations and rebuild styles from the new clone, then floral doctor',
        'Old folders go to ~/floral-old-layout-<time>/; nothing is deleted.'])


def copy_untracked(config, source, files):
    """Copy files into the clone; a file the new release tracks keeps the shipped version."""
    kept = []
    for name in files:
        src, dest = config / name, source / name
        if os.path.lexists(dest):
            kept.append(name)
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        if src.is_symlink():
            dest.symlink_to(os.readlink(src))
        else:
            shutil.copy2(src, dest)
    return kept


def apply(p, backup, fail_after=None):
    config, source = Path(p['config']), Path(p['source'])
    backup.mkdir(parents=True)
    (backup / 'upgrade-plan.json').write_text(json.dumps(p, indent=2) + '\n')
    moved, linked, kept = [], [], []
    try:
        for name, files in p['carry'].items():
            kept += copy_untracked(config, source, files)
        for name in p['names']:
            target = config / name
            if target.is_symlink() and target.resolve() == (source / name).resolve():
                continue
            if os.path.lexists(target):
                shutil.move(str(target), str(backup / name))
                moved.append(name)
            target.symlink_to(source / name)
            linked.append(name)
            if fail_after is not None and len(linked) >= fail_after:
                raise UpgradeError('stopped for a test')
        for name in p['leftovers']:
            shutil.move(str(config / name), str(backup / name))
            moved.append(name)
    except BaseException:
        for name in linked:
            if (config / name).is_symlink():
                (config / name).unlink()
        for name in reversed(moved):
            if not os.path.lexists(config / name):
                shutil.move(str(backup / name), str(config / name))
        raise
    if kept:
        (backup / 'kept-shipped-version.txt').write_text('\n'.join(kept) + '\n')
    return kept


def finish(config, source):
    """Migrations, styles and a health check, all through ~/.config."""
    python = shutil.which('python') or sys.executable
    steps = [[python, str(config / 'desktop/migrate.py')],
             [python, str(config / 'design/apply.py'), '--no-reload'],
             ['systemctl', '--user', 'daemon-reload']]
    for step in steps:
        if shutil.which(step[0]) or Path(step[0]).is_file():
            subprocess.run(step, check=False)
    if os.environ.get('HYPRLAND_INSTANCE_SIGNATURE') and shutil.which('hyprctl'):
        subprocess.run(['hyprctl', 'reload'], check=False, capture_output=True)
    subprocess.run([python, str(config / 'desktop/floral'), 'doctor'], check=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--config', default=os.environ.get('XDG_CONFIG_HOME') or str(Path.home() / '.config'))
    parser.add_argument('--clone', default=str(Path.home() / '.local/share/floral-dotfiles'))
    parser.add_argument('--plan', action='store_true', help='Show what would change, change nothing')
    parser.add_argument('--yes', action='store_true', help='Do not ask before changing anything')
    parser.add_argument('--no-finish', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    config, clone = Path(args.config), Path(args.clone)
    try:
        check_old(config)
        p = plan(config, clone)
    except UpgradeError as error:
        print(error, file=sys.stderr)
        return 1
    print(describe(p))
    if args.plan:
        return 0
    if not args.yes and input('Upgrade now? [y/N] ').strip().lower() not in ('y', 'yes'):
        print('Nothing was changed.')
        return 0
    backup = Path.home() / ('floral-old-layout-' + datetime.now().strftime('%Y%m%d-%H%M%S'))
    try:
        kept = apply(p, backup)
    except (OSError, UpgradeError) as error:
        print(f'Upgrade stopped and everything was put back: {error}', file=sys.stderr)
        return 1
    print(f'Floral now lives in {clone}, linked into {config}. Old folders: {backup}')
    if kept:
        print(f'{len(kept)} file(s) of yours are now tracked by Floral; the shipped version is used. '
              f'Yours are in {backup} (list: kept-shipped-version.txt).')
    if not args.no_finish:
        finish(config, Path(p['source']))
    print('Done. From now on, update with: floral update')
    return 0


if __name__ == '__main__':
    sys.exit(main())
