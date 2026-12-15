#!/usr/bin/env python3
"""Compress files and folders into a .zip next to them (Thunar's right-click Compress).

One item becomes "<name>.zip"; several become "Archive.zip". An existing archive is
never replaced: the new one is named "<name> (2).zip" and so on. The archive is
written to a hidden temporary file first, so a failure leaves nothing half-made.
"""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile


def archive_path(items):
    items = [Path(item) for item in items]
    folder = items[0].parent
    stem = items[0].name if len(items) == 1 else 'Archive'
    if len(items) == 1 and items[0].is_file() and items[0].suffix and items[0].stem:
        stem = items[0].stem  # report.pdf -> report.zip
    target = folder / f'{stem}.zip'
    number = 2
    while target.exists() or target.is_symlink():
        target = folder / f'{stem} ({number}).zip'
        number += 1
    return target


def _entries(item):
    """(path on disk, name in the archive) for a file or everything inside a folder.
    Links are stored as the file they point to, but linked folders are not followed."""
    item = Path(item)
    if not item.is_dir() or item.is_symlink():
        yield item, item.name
        return
    yield item, item.name + '/'
    for folder, folders, files in os.walk(item):
        folder = Path(folder)
        folders.sort()
        for name in folders:
            path = folder / name
            if path.is_symlink():
                continue
            yield path, str(path.relative_to(item.parent)) + '/'
        for name in sorted(files):
            path = folder / name
            if path.exists():  # skip broken links
                yield path, str(path.relative_to(item.parent))


def compress(items):
    items = [Path(item).absolute() for item in items]
    if not items:
        raise ValueError('Nothing to compress')
    missing = [str(item) for item in items if not item.exists()]
    if missing:
        raise FileNotFoundError(f'Not found: {", ".join(missing)}')
    target = archive_path(items)
    handle, temporary = tempfile.mkstemp(prefix='.', suffix='.zip.part', dir=target.parent)
    os.close(handle)
    try:
        with zipfile.ZipFile(temporary, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
            for item in items:
                for path, name in _entries(item):
                    archive.write(path, name)
        os.chmod(temporary, 0o666 & ~_umask())
        # link() fails if the name was taken meanwhile, so nothing is ever replaced.
        while True:
            try:
                os.link(temporary, target)
                break
            except FileExistsError:
                target = archive_path(items)
            except OSError:  # no hard links here (a FAT USB stick): rename instead
                os.replace(temporary, target)
                break
    finally:
        Path(temporary).unlink(missing_ok=True)
    return target


def _umask():
    mask = os.umask(0)
    os.umask(mask)
    return mask


def notify(title, body, ok=True):
    if not shutil.which('notify-send'):
        print(f'{title}: {body}', file=sys.stdout if ok else sys.stderr)
        return
    subprocess.run(['notify-send', '-a', 'Files', '-u', 'normal' if ok else 'critical',
                    '-i', 'package-x-generic' if ok else 'dialog-error', title, body],
                   capture_output=True, timeout=10)


def main(argv):
    try:
        target = compress(argv)
    except (OSError, ValueError) as error:
        notify('Could not compress', str(error), ok=False)
        return 1
    notify('Compressed', target.name)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
