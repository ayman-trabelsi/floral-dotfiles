"""Floral's package list (desktop/packages.txt) and which core packages are missing."""
from pathlib import Path
import re


def read(root):
    groups, current = {'core': [], 'extras': []}, None
    for line in (Path(root) / 'desktop/packages.txt').read_text().splitlines():
        line = line.split('#', 1)[0].strip()
        if re.fullmatch(r'\[([\w-]+)\]', line):
            current = groups.setdefault(line[1:-1], [])
        elif line and current is not None:
            current.extend(line.split())
    return groups


def missing_core(root, read_command):
    """Core packages pacman does not have installed. `pacman -T` prints unmet names."""
    try:
        core = read(root)['core']
    except OSError:
        return []
    if not core:
        return []
    output = read_command('pacman', '-T', *core, check=False)
    return [name for name in output.split() if name in core]
