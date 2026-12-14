"""Window list, previews and Hyprland calls for the Alt+Tab switcher (no GTK, testable)."""
import json
import os
from pathlib import Path
import shutil
import subprocess


def runtime():
    folder = Path(os.environ.get('XDG_RUNTIME_DIR', f'/run/user/{os.getuid()}')) / 'floral-switcher'
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    return folder


def hyprctl(*args, timeout=2):
    return subprocess.run(['hyprctl', *args], capture_output=True, text=True, timeout=timeout).stdout


def ordered(clients):
    """Switchable windows, most recently used first (focusHistoryID 0 is the focused one)."""
    # Scratchpads (special workspaces, negative ids) stay out, like on other desktops.
    usable = [c for c in clients if c.get('mapped', True) and not c.get('hidden')
              and c.get('address') and c.get('workspace', {}).get('id', 1) > 0]
    return sorted(usable, key=lambda c: (c.get('focusHistoryID', 1 << 30) < 0, c.get('focusHistoryID', 1 << 30)))


def windows():
    try:
        return ordered(json.loads(hyprctl('clients', '-j')))
    except (OSError, ValueError, subprocess.SubprocessError):
        return []


def visible_workspaces():
    try:
        return {m['activeWorkspace']['id'] for m in json.loads(hyprctl('monitors', '-j'))}
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        return set()


def start_index(count, backwards=False):
    """Alt+Tab selects the previous window; Alt+Shift+Tab the least recent."""
    if count < 2:
        return 0
    return count - 1 if backwards else 1


def step(index, count, delta):
    return (index + delta) % count if count else 0


def toplevel_id(client):
    for key in ('stableId', 'stable_id', 'identifier'):
        value = client.get(key)
        if value not in (None, ''):
            return str(value)
    return ''


def preview_commands(client, visible, target, scale=0.3):
    """grim commands to try, best first: a toplevel capture, then the window's screen area."""
    commands = []
    if not shutil.which('grim'):
        return commands
    ident = toplevel_id(client)
    if ident:
        commands.append(['grim', '-s', str(scale), '-l', '1', '-T', ident, str(target)])
    workspace = client.get('workspace', {}).get('id')
    (x, y), (w, h) = client.get('at', (0, 0)), client.get('size', (0, 0))
    if workspace in visible and w > 0 and h > 0:
        commands.append(['grim', '-s', str(scale), '-l', '1', '-g', f'{x},{y} {w}x{h}', str(target)])
    return commands


def selector(client):
    return f"address:{client['address']}"


def lua_string(text):
    return '"' + text.replace('\\', '\\\\').replace('"', '\\"') + '"'


def focus(client):
    hyprctl('dispatch', f'hl.dsp.focus({{ window = {lua_string(selector(client))} }})')


def close(client):
    hyprctl('dispatch', f'hl.dsp.window.close({{ window = {lua_string(selector(client))} }})')


def label(client):
    title = (client.get('title') or '').strip()
    name = client.get('class') or client.get('initialClass') or 'Window'
    name = name.rsplit('.', 1)[-1].replace('-', ' ')
    name = name[:1].upper() + name[1:]
    return name, title
