#!/usr/bin/env python3
"""Fail when README/GUIDE shortcut tables and the shipped keybinds module disagree.

Every shortcut written in a docs table must exist as an hl.bind in
hypr/modules/keybinds.lua, and every Super/Alt/Print bind there must be
documented in docs/GUIDE.md. Rows describing ranges (arrows, number row, mouse,
gestures, H/J/K/L) are prose and skipped.
"""
from pathlib import Path
import re
import sys

REPO = Path(__file__).resolve().parents[2]
ROOT = REPO / 'dotfiles/.config'  # what is linked into ~/.config
NAMES = {'SUPER': 'SUPER', 'SHIFT': 'SHIFT', 'CTRL': 'CTRL', 'ALT': 'ALT', 'ENTER': 'RETURN',
         'RETURN': 'RETURN', 'ESC': 'ESCAPE', 'ESCAPE': 'ESCAPE', ',': 'COMMA', 'COMMA': 'COMMA',
         '/': 'SLASH', 'SLASH': 'SLASH', 'SPACE': 'SPACE', 'TAB': 'TAB', 'PRINT': 'PRINT',
         '=': 'EQUAL', 'EQUAL': 'EQUAL', '.': 'PERIOD', 'PERIOD': 'PERIOD'}
MODS = ('SUPER', 'CTRL', 'ALT', 'SHIFT')
PROSE = re.compile(r'arrows|number|mouse|swipe|H/J/K(/L)?|left|right|…|\.\.', re.I)


def combo(keys):
    keys = [NAMES.get(k.strip().upper(), k.strip().upper()) for k in keys if k.strip()]
    return ' + '.join([m for m in MODS if m in keys] + [k for k in keys if k not in MODS])


def config_binds():
    text = (ROOT / 'hypr/modules/keybinds.lua').read_text()
    binds = set()
    # key("id", "label", "COMBO", ...) are the shortcuts Settings › Keys can change.
    raws = re.findall(r'^key\("[^"]+",\s*"[^"]*",\s*("[^"]+")', text, re.M)
    for raw in raws + re.findall(r'^hl\.bind\((.+?),\s*hl\.dsp', text, re.M):
        raw = raw.replace('mainMod .. " + ', 'SUPER + ').replace('mainMod', 'SUPER').strip('" ')
        if raw.startswith(('XF86', 'switch:')) or 'mouse' in raw or 'code:' in raw:
            continue
        if re.search(r'\+ (left|right|up|down|[hjkl])$', raw):
            continue
        binds.add(combo(raw.split('+')))
    return binds


def shortcut_tables(text):
    """Yield the rows of tables whose header starts with "| Shortcut" or "| Keys"."""
    inside = False
    for line in text.splitlines():
        if not line.startswith('|'):
            inside = False
        elif re.match(r'\|\s*(Shortcut|Keys)\s*\|', line):
            inside = True
        elif inside and not line.startswith('|-') and not line.startswith('| -'):
            yield line


def documented(path, kbd):
    found = []
    for line in shortcut_tables(path.read_text()):
        cell = line.split('|')[1].strip()
        if kbd:
            if '<kbd>' not in cell:
                continue
            cell = re.sub(r'</?kbd>', '', cell)
            parts = [p for p in re.split(r'\s+/\s+', cell)]
            split = lambda p: p.split(' + ')
        else:
            parts = re.split(r'\s+/\s+|\s+or\s+', cell)
            split = lambda p: p.split('+') if p != '+' else [p]
        mods = []
        for part in parts:
            if PROSE.search(part):
                continue
            keys = split(part.strip())
            # "Super + E / B": a bare key after a slash shares the previous modifiers.
            if len(keys) == 1 and mods:
                keys = mods + keys
            mods = [k for k in keys if k.strip().upper() in MODS]
            found.append((combo(keys), f'{path.relative_to(REPO)}: {line.strip()}'))
    return found


def main():
    binds = config_binds()
    problems = [f'{where}\n    documents {key}, which hypr/modules/keybinds.lua does not bind'
                for doc, kbd in ((REPO / 'README.md', True), (REPO / 'docs/GUIDE.md', False))
                for key, where in documented(doc, kbd) if key not in binds]
    guide = {key for key, _ in documented(REPO / 'docs/GUIDE.md', False)}
    problems += [f'hypr/modules/keybinds.lua binds {key}, but docs/GUIDE.md does not document it'
                 for key in sorted(binds - guide)]
    for problem in problems:
        print(problem, file=sys.stderr)
    if not problems:
        print(f'docs ok: {len(binds)} shortcuts match')
    return int(bool(problems))


if __name__ == '__main__':
    sys.exit(main())
