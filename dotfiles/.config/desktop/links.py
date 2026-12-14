"""Link each top-level entry of Floral's tracked folder into ~/.config.

~/.config/hypr -> ~/.local/share/floral-dotfiles/dotfiles/.config/hypr, and so on.
Other apps' folders in ~/.config are never touched. Something of yours that is in
the way is moved to a backup folder first, or left alone and reported.
"""
import os
from pathlib import Path
import shutil
import subprocess
import sys

SKIP = {'.gitignore'}


def entries(source):
    """Top-level names Git tracks in the source folder (all entries when Git can't say)."""
    source = Path(source)
    try:
        out = subprocess.run(['git', '-C', str(source), 'ls-tree', '--name-only', 'HEAD'],
                             capture_output=True, text=True, timeout=30, check=True).stdout
        names = [n for n in out.splitlines() if n]
    except (OSError, subprocess.SubprocessError):
        names = [p.name for p in source.iterdir()]
    return sorted(n for n in names if n not in SKIP and (source / n).exists())


def points_to(link, target):
    return link.is_symlink() and link.resolve() == Path(target).resolve()


def link(source, config, backup=None):
    """Make the links. Returns (linked, moved, in_the_way, removed) lists of names."""
    source, config = Path(source).resolve(), Path(config)
    config.mkdir(parents=True, exist_ok=True)
    linked, moved, in_the_way, removed = [], [], [], []
    for name in entries(source):
        dest, target = config / name, source / name
        if points_to(dest, target):
            continue
        if os.path.lexists(dest):
            if backup is None:
                in_the_way.append(name)
                continue
            Path(backup).mkdir(parents=True, exist_ok=True)
            shutil.move(str(dest), str(Path(backup) / name))
            moved.append(name)
        dest.symlink_to(target)
        linked.append(name)
    # A folder a release removed leaves a dangling link behind; only Floral's own are cleared.
    for dest in config.iterdir():
        if dest.is_symlink() and not dest.exists():
            if Path(os.readlink(dest)).parent == source:
                dest.unlink()
                removed.append(dest.name)
    return linked, moved, in_the_way, removed


def unlink(source, config):
    """Remove the links that point into source. Returns their names."""
    source, config = Path(source).resolve(), Path(config)
    gone = []
    for dest in config.iterdir() if config.is_dir() else ():
        if dest.is_symlink() and Path(os.readlink(dest)).parent == source:
            dest.unlink()
            gone.append(dest.name)
    return gone


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('source', help='<clone>/dotfiles/.config')
    parser.add_argument('config', nargs='?', default=os.environ.get('XDG_CONFIG_HOME') or str(Path.home() / '.config'))
    parser.add_argument('--backup', help='Move anything in the way here (default: leave it and report it)')
    args = parser.parse_args()
    linked, moved, in_the_way, removed = link(args.source, args.config, args.backup)
    for name in moved:
        print(f'Moved your old {name} to {args.backup}/{name}')
    print(f'Linked {len(linked)} folder(s) into {args.config}' if linked else 'All Floral folders were already linked.')
    for name in in_the_way:
        print(f'Not linked, something is in the way: {args.config}/{name}', file=sys.stderr)
    sys.exit(1 if in_the_way else 0)
