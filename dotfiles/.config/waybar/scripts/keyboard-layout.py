#!/usr/bin/env python3
"""Waybar: the active keyboard layout, shown only when more than one is configured.

Prints one JSON line now and another on every layout switch or config reload,
read from Hyprland's event socket, so it costs nothing while idle.
"""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys


def hyprctl(*args):
    try:
        return json.loads(subprocess.run(['hyprctl', *args, '-j'], capture_output=True, text=True, timeout=3).stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def side_bar():
    """True when the bar sits on the left or right edge (narrow column)."""
    try:
        edge = json.loads((Path.home() / '.config/hypr/settings/bar.json').read_text()).get('edge')
    except (OSError, ValueError, AttributeError):
        return False
    return edge in ('left', 'right')


def state():
    option = hyprctl('getoption', 'input:kb_layout') or {}
    layouts = [name for name in str(option.get('str', '')).split(',') if name.strip()]
    if len(layouts) < 2:
        return {'text': ''}  # one layout: Waybar hides the module
    keyboards = (hyprctl('devices') or {}).get('keyboards', [])
    main = next((k for k in keyboards if k.get('main')), keyboards[0] if keyboards else {})
    index = main.get('active_layout_index', 0)
    code = layouts[index].strip() if 0 <= index < len(layouts) else layouts[0]
    return {'text': code.upper() if side_bar() else '󰌌 ' + code.upper(), 'tooltip': f"Keyboard: {main.get('active_keymap', code)}\n\nClick: next layout",
            'class': code}


def show():
    print(json.dumps(state()), flush=True)


def main():
    show()
    signature = os.environ.get('HYPRLAND_INSTANCE_SIGNATURE')
    runtime = os.environ.get('XDG_RUNTIME_DIR', f'/run/user/{os.getuid()}')
    if not signature:
        return 0
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as events:
        events.connect(f'{runtime}/hypr/{signature}/.socket2.sock')
        buffer = b''
        while chunk := events.recv(4096):
            buffer += chunk
            *lines, buffer = buffer.split(b'\n')
            if any(line.startswith((b'activelayout>>', b'configreloaded>>')) for line in lines):
                show()
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (OSError, KeyboardInterrupt):
        sys.exit(0)  # Waybar restarts nothing; the module just keeps its last text
