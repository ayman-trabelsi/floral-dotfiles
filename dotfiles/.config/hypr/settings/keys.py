#!/usr/bin/env python3
"""Keyboard shortcuts: Floral's shipped keys and the changes made in Settings › Keys.

Shipped keys are the key("id", "label", "COMBO", ...) lines of hypr/modules/keybinds.lua.
Your choices are kept in hypr/custom/keys.json and written for Hyprland as
hypr/custom/keys.lua, which hypr/floral.lua hands to the keybinds module as floral.keys.
Both files are in hypr/custom/, which Git ignores and `floral update` never touches.

    keys.py --list    every active shortcut, one per line
    keys.py --json    the same, grouped as keybinds.lua groups them, for the Super+/ overlay
"""
import json
import os
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'desktop'))
from floral_paths import CONFIG  # noqa: E402
MODULE = 'hypr/modules/keybinds.lua'
STATE = 'hypr/custom/keys.json'
LUA = 'hypr/custom/keys.lua'
MODS = ('SUPER', 'CTRL', 'ALT', 'SHIFT')
MOD_NAMES = {'SUPER': 'SUPER', 'WIN': 'SUPER', 'LOGO': 'SUPER', 'MOD4': 'SUPER', 'CTRL': 'CTRL',
             'CONTROL': 'CTRL', 'ALT': 'ALT', 'MOD1': 'ALT', 'SHIFT': 'SHIFT'}
KEY = re.compile(r'[A-Za-z0-9_]+(:[A-Za-z0-9_]+)?')
SHIPPED = re.compile(r'^key\("([a-z0-9-]+)",\s*"([^"]+)",\s*"([^"]+)"', re.M)
FIXED = re.compile(r'^hl\.bind\((mainMod \.\. " \+ [^"]+"|"[^"]+")', re.M)
# Fixed binds that are families of keys, described once for the cheat sheet.
FAMILIES = (
    ('Super + arrows / H J K', 'Move focus'),
    ('Super + Shift + arrows / H J K L', 'Move the window'),
    ('Super + Ctrl + arrows / H J K L', 'Resize the window'),
    ('Super + 1…0', 'Go to workspace 1–10'),
    ('Super + Shift + 1…0', 'Move the window to workspace 1–10'),
    ('Super + Ctrl + 1…0', 'Send the window to workspace 1–10 and stay'),
    ('Super + mouse drag', 'Move (left button) or resize (right button) a window'),
    ('Super + scroll', 'Next or previous workspace'),
    ('3-finger swipe', 'Switch workspace (touchpad)'),
)


class ShortcutError(ValueError):
    """A shortcut that cannot be saved; the message is shown to the person."""


# ── Combos ───────────────────────────────────────────────────────────────────

def normalize(combo):
    """"super+shift + t" -> "SUPER + SHIFT + T"; raises ShortcutError if it is not a key combo."""
    parts = [p.strip() for p in str(combo).split('+')]
    if any(not p for p in parts):
        raise ShortcutError('Write a shortcut like Super + T.')
    *mods, key = parts
    mods = [MOD_NAMES.get(m.upper()) for m in mods]
    if None in mods or len(set(mods)) != len(mods):
        raise ShortcutError('Modifiers can be Super, Ctrl, Alt and Shift, each once.')
    if key.upper() in MOD_NAMES or not KEY.fullmatch(key):
        raise ShortcutError('Choose one key besides the modifiers.')
    return ' + '.join([m for m in MODS if m in mods] + [key.upper()])


def pretty(combo):
    """"SUPER + SHIFT + RETURN" -> "Super + Shift + Return", for people."""
    names = {'SUPER': 'Super', 'CTRL': 'Ctrl', 'ALT': 'Alt', 'SHIFT': 'Shift', 'RETURN': 'Return',
             'ESCAPE': 'Esc', 'SPACE': 'Space', 'TAB': 'Tab', 'PRINT': 'Print', 'COMMA': ',',
             'SLASH': '/', 'PERIOD': '.', 'MINUS': '-', 'EQUAL': '=', 'LEFT': '←', 'RIGHT': '→',
             'UP': '↑', 'DOWN': '↓', 'BACKSPACE': 'Backspace', 'DELETE': 'Delete'}
    keypad = {'ADD': '+', 'SUBTRACT': '-', 'MULTIPLY': '*', 'DIVIDE': '/', 'DECIMAL': '.', 'ENTER': 'Enter'}

    def name(p):
        if p in names:
            return names[p]
        if p.startswith('KP_') and len(p) > 3:
            return 'Keypad ' + keypad.get(p[3:], p[3:].capitalize())
        return p.capitalize() if len(p) > 1 and not p[0].isdigit() and not p.startswith('F') else p
    return ' + '.join(name(p) for p in (s.strip().upper() for s in combo.split('+')))


# ── Shipped keys ─────────────────────────────────────────────────────────────

def shipped(root=CONFIG):
    """[{id, label, combo, group}] in the order of hypr/modules/keybinds.lua."""
    text = (Path(root) / MODULE).read_text()
    found, group, blank = [], 'Shortcuts', True
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            blank = True
            continue
        if stripped.startswith('--') and blank:
            group = stripped.lstrip('- ').strip() or group
        blank = False
        match = SHIPPED.match(stripped)
        if match:
            found.append(dict(id=match[1], label=match[2], combo=normalize(match[3]), group=group))
    return found


def fixed(root=CONFIG):
    """Combos of the plain hl.bind lines (keys Settings cannot change), normalized when possible."""
    combos = set()
    for raw in FIXED.findall((Path(root) / MODULE).read_text()):
        raw = raw.replace('mainMod .. " + ', 'SUPER + ').strip('"')
        try:
            combos.add(normalize(raw))
        except ShortcutError:
            pass  # switches, mouse buttons and the like
    for i in range(10):  # the number-row loops
        for mods in ('SUPER', 'SUPER + SHIFT', 'SUPER + CTRL'):
            combos.add(f'{mods} + CODE:{10 + i}')
    return combos


# ── Your choices ─────────────────────────────────────────────────────────────

def empty():
    return {'change': {}, 'off': [], 'add': []}


def load(root=CONFIG):
    try:
        data = json.loads((Path(root) / STATE).read_text())
    except (OSError, ValueError):
        return empty()
    state = empty()
    if isinstance(data, dict):
        state['change'] = {k: v for k, v in (data.get('change') or {}).items() if isinstance(v, str)}
        state['off'] = [k for k in (data.get('off') or []) if isinstance(k, str)]
        state['add'] = [a for a in (data.get('add') or []) if isinstance(a, dict)]
    return state


def rows(root=CONFIG, state=None):
    """Every shipped key with its default and its current combo (None when turned off)."""
    state = state or load(root)
    result = []
    for item in shipped(root):
        current = None if item['id'] in state['off'] else state['change'].get(item['id'], item['combo'])
        result.append(dict(item, default=item['combo'], combo=current,
                           changed=current != item['combo']))
    return result


def owner(root, state, combo, skip=None):
    """The label of the shortcut that already uses `combo`, or None. `skip` is the id (or
    add:<index>) being edited, so a key never conflicts with itself."""
    combo = normalize(combo)
    for row in rows(root, state):
        if row['id'] != skip and row['combo'] == combo:
            return row['label']
    for index, extra in enumerate(state['add']):
        if f'add:{index}' != skip and _safe(extra.get('keys')) == combo:
            return extra.get('label') or extra.get('command')
    if combo in fixed(root):
        return 'a built-in Floral key'
    return None


def _safe(combo):
    try:
        return normalize(combo)
    except ShortcutError:
        return None


def check(root, state):
    """Raise ShortcutError unless every choice is valid and no two shortcuts share a combo."""
    known = {item['id'] for item in shipped(root)}
    for ident, combo in state['change'].items():
        if ident not in known:
            raise ShortcutError(f'Unknown shortcut: {ident}')
        normalize(combo)
    for extra in state['add']:
        normalize(extra.get('keys', ''))
        command = extra.get('command', '')
        if not isinstance(command, str) or not command.strip():
            raise ShortcutError('A new shortcut needs a command to run.')
        for text in (command, extra.get('label', '')):
            if not isinstance(text, str) or any(ord(c) < 32 for c in text):
                raise ShortcutError('Commands and names must be on one line.')
    seen = {}
    active = [(r['label'], r['combo']) for r in rows(root, state) if r['combo']]
    active += [(e.get('label') or e['command'], normalize(e['keys'])) for e in state['add']]
    for label, combo in active:
        if combo in seen:
            raise ShortcutError(f'{pretty(combo)} is used by both “{seen[combo]}” and “{label}”.')
        seen[combo] = label


def lua_string(text):
    return '"' + text.replace('\\', '\\\\').replace('"', '\\"') + '"'


def render(state):
    """hypr/custom/keys.lua for these choices."""
    lines = ['-- Written by Floral Settings › Keys (from keys.json next to it). Change keys there;',
             '-- delete both files to go back to every shipped key.', 'return {', '    change = {']
    lines += [f'        [{lua_string(k)}] = {lua_string(normalize(v))},' for k, v in sorted(state['change'].items())]
    lines += ['    },', '    off = {']
    lines += [f'        [{lua_string(k)}] = true,' for k in sorted(set(state['off']))]
    lines += ['    },', '    add = {']
    lines += [f'        {{ keys = {lua_string(normalize(e["keys"]))}, command = {lua_string(e["command"].strip())}, '
              f'label = {lua_string(e.get("label", "").strip())} }},' for e in state['add']]
    lines += ['    },', '}', '']
    return '\n'.join(lines)


def tidy(root, state):
    """Drop changes that only restate a default, and turned-off keys that are unknown."""
    defaults = {item['id']: item['combo'] for item in shipped(root)}
    state = dict(state)
    state['change'] = {k: normalize(v) for k, v in state['change'].items() if normalize(v) != defaults.get(k)}
    state['off'] = sorted({k for k in state['off'] if k in defaults})
    state['add'] = [dict(keys=normalize(e['keys']), command=e['command'].strip(), label=e.get('label', '').strip())
                    for e in state['add']]
    return state


def save(root, state, reload=True):
    """Check, write keys.json and keys.lua, and reload Hyprland so they apply now."""
    state = tidy(root, state)
    check(root, state)
    folder = Path(root) / 'hypr/custom'
    folder.mkdir(parents=True, exist_ok=True)
    for name, text in ((STATE, json.dumps(state, indent=2, ensure_ascii=False) + '\n'), (LUA, render(state))):
        path = Path(root) / name
        temporary = path.with_name(path.name + '.new')
        temporary.write_text(text)
        temporary.replace(path)
    if reload:
        try:
            subprocess.run(['hyprctl', 'reload'], capture_output=True, timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            pass  # not in a Hyprland session; the next login reads the file
    return state


def snapshot(root=CONFIG):
    """Everything the Keys page shows."""
    state = load(root)
    return dict(state=state, rows=rows(root, state))


def cheat_sheet(root=CONFIG):
    """'combo | label' lines of every active shortcut, then the families of fixed keys."""
    state = load(root)
    lines = [(pretty(r['combo']), r['label']) for r in rows(root, state) if r['combo']]
    lines += [(pretty(e['keys']), e.get('label') or e['command']) for e in state['add'] if _safe(e.get('keys'))]
    lines += list(FAMILIES)
    width = max(len(c) for c, _ in lines) + 2
    return '\n'.join(f'{c:<{width}}│ {label}' for c, label in lines)


def cheat_groups(root=CONFIG):
    """[(group, [(combo, label)])] in keybinds.lua order, for the Super+/ overlay."""
    state = load(root)
    groups = {}
    for row in rows(root, state):
        if row['combo']:
            groups.setdefault(row['group'], []).append((pretty(row['combo']), row['label']))
    added = [(pretty(e['keys']), e.get('label') or e['command']) for e in state['add'] if _safe(e.get('keys'))]
    if added:
        groups['Your shortcuts'] = added
    groups.setdefault('Windows and workspaces', []).extend(FAMILIES)
    return list(groups.items())


if __name__ == '__main__':
    if sys.argv[1:] == ['--list']:
        print(cheat_sheet())
    elif sys.argv[1:] == ['--json']:
        print(json.dumps(cheat_groups(), ensure_ascii=False))
    else:
        sys.exit(__doc__.strip().splitlines()[-1].strip())
