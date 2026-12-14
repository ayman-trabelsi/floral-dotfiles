#!/usr/bin/env python3
"""Fail when a personal, generated or optional file in desktop/runtime-files.json
is tracked by Git or not covered by .gitignore, so the two lists cannot drift."""
from pathlib import Path
import json
import subprocess
import sys

REPO = Path(__file__).resolve().parents[2]
ROOT = REPO / 'dotfiles/.config'  # what is linked into ~/.config
manifest = json.loads((ROOT / 'desktop/runtime-files.json').read_text())
names = [name for group in manifest.values() for name in group]
tracked = set(subprocess.run(['git', '-C', str(ROOT), 'ls-files'], capture_output=True, text=True,
                             check=True).stdout.splitlines())
ignored = set(subprocess.run(['git', '-C', str(ROOT), 'check-ignore', '--no-index', '--stdin'],
                             input='\n'.join(names) + '\n', capture_output=True, text=True).stdout.splitlines())
problems = [f'tracked: {n}' for n in names if n in tracked]
problems += [f'not in .gitignore: {n}' for n in names if n not in ignored]
if problems:
    print('desktop/runtime-files.json and .gitignore disagree:', *problems, sep='\n  ', file=sys.stderr)
    sys.exit(1)
print(f'runtime files ignored: {len(names)} ok')
