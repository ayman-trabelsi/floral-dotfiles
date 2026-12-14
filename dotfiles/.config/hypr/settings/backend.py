"""System adapters for the Floral desktop settings panel."""
import json
import os
import re
from pathlib import Path
import subprocess
import tempfile
import threading

DESKTOP_LOCK = threading.Lock()

ROOT = Path(__file__).resolve().parent
OPTIONS = {
    'general.gaps_in': (0, 30), 'general.gaps_out': (0, 60),
    'general.border_size': (0, 8), 'decoration.rounding': (0, 30),
    'animations.enabled': bool, 'decoration.blur.enabled': bool,
    'input.touchpad.natural_scroll': bool, 'input.sensitivity': (-1, 1),
    'decoration.shadow.enabled': bool, 'decoration.inactive_opacity': (0.3, 1),
    'general.layout': {'dwindle', 'master'}, 'input.follow_mouse': (0, 3),
    'input.kb_layout': re.compile(r'[a-z]{2,12}(,[a-z]{2,12}){0,3}'),
    'input.repeat_delay': (150, 1500), 'input.repeat_rate': (5, 100),
    'input.accel_profile': {'', 'flat', 'adaptive'},
    'input.touchpad.tap-to-click': bool, 'input.touchpad.disable_while_typing': bool,
}
# Keys whose Lua names are not identifiers are written as ["name"].
IDENTIFIER = re.compile(r'[A-Za-z_][A-Za-z0-9_]*')

def run(*args, input=None):
    p = subprocess.run(args, input=input, text=True, capture_output=True, timeout=35)
    if p.returncode:
        raise RuntimeError((p.stderr or p.stdout or f'{args[0]} failed').strip()[:350])
    return p.stdout.strip()

def split_nm(line):
    fields, current, escaped = [], '', False
    for char in line:
        if escaped:
            current += char
            escaped = False
        elif char == '\\': escaped = True
        elif char == ':':
            fields.append(current)
            current = ''
        else: current += char
    fields.append(current)
    return fields

def desktop_lua(values):
    tree = {}
    for key, value in values.items():
        limit = OPTIONS.get(key)
        if limit is None: raise ValueError('Unknown desktop option')
        if limit is bool:
            if type(value) is not bool: raise ValueError('Expected boolean')
        elif isinstance(limit, set):
            if value not in limit: raise ValueError('Unsupported desktop value')
        elif isinstance(limit, re.Pattern):
            if type(value) is not str or not limit.fullmatch(value): raise ValueError('Invalid desktop value')
        elif type(value) not in (float, int) or not limit[0] <= value <= limit[1]:
            raise ValueError('Desktop value out of range')
        node = tree
        parts = key.split('.')
        for part in parts[:-1]: node = node.setdefault(part, {})
        node[parts[-1]] = value
    def lua(value):
        if isinstance(value, dict):
            return '{ ' + ', '.join(f'{k if IDENTIFIER.fullmatch(k) else "[" + json.dumps(k) + "]"} = {lua(v)}'
                                    for k,v in value.items()) + ' }'
        if type(value) is bool: return str(value).lower()
        if type(value) is str: return json.dumps(value)
        return str(value)
    return '-- Managed by Floral Settings\nhl.config(' + lua(tree) + ')\n'

def atomic(path, text):
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix='.settings-')
    try:
        with os.fdopen(fd, 'w') as f: f.write(text)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def save_desktop(changes, root=ROOT):
    path = root / 'desktop.json'
    values = json.loads(path.read_text()) if path.exists() else {}
    values.update(changes)
    lua = desktop_lua(values)
    atomic(root / 'desktop.lua', lua)
    atomic(path, json.dumps(values, indent=2) + '\n')

def apply_desktop(changes):
    # Apply first: a rejected compositor command must not overwrite saved preferences.
    result = run('hyprctl', 'eval', desktop_lua(changes).split('\n', 1)[1])
    if 'error' in result.lower(): raise RuntimeError(result)
    with DESKTOP_LOCK:
        save_desktop(changes)

def option(key):
    d=json.loads(run('hyprctl','getoption',key.replace('.',':'),'-j'))
    for name in ('bool','int','float','str','css'):
        if name in d:
            if name=='css': return float(d[name].split()[0])
            if name=='str': return d[name].strip()
            return d[name]
    raise RuntimeError('Desktop option unavailable: '+key)

def options(keys):
    """Read compositor options; ones this Hyprland build lacks come back as None."""
    values = {}
    for key in keys:
        try: values[key] = option(key)
        except Exception: values[key] = None
    return values

def networks():
    rows=[];seen=set()
    for line in run('nmcli','-t','-f','IN-USE,SSID,SIGNAL,SECURITY','device','wifi','list').splitlines():
        fields=split_nm(line)
        if len(fields)!=4: continue
        active,ssid,signal,security=fields
        if not ssid or ssid in seen: continue
        seen.add(ssid)
        rows.append((active=='*',ssid,signal,security))
    return sorted(rows,key=lambda r:(not r[0],-int(r[2])))
