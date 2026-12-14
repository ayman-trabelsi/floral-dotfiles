#!/usr/bin/env python3
"""Size the application drawer for the focused monitor, using the shared design tokens."""
import json
import os
from pathlib import Path
import subprocess

import sys as _sys
_sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'desktop'))
from floral_paths import CONFIG as ROOT  # ~/.config, where apps read the generated files  # noqa: E402
DEFAULTS = {'launcher_icon_size': 48, 'launcher_columns': 6, 'launcher_spacing': 12}


def tokens(root=ROOT):
    """Shipped launcher tokens, with personal overrides from dark-floral/design.json."""
    values = dict(DEFAULTS)
    for path in (root / 'design/design.json', root / 'dark-floral/design.json'):
        try:
            data = json.loads(path.read_text())
        except (OSError, ValueError):
            continue
        for key in DEFAULTS:
            if isinstance(data.get(key), int) and not isinstance(data.get(key), bool):
                values[key] = data[key]
    return values


def monitor_size():
    width, height = 1280, 720
    try:
        monitors = json.loads(subprocess.check_output(["hyprctl", "monitors", "-j"], timeout=3))
        monitor = next((m for m in monitors if m.get("focused")), monitors[0])
        width = int(monitor["width"] / monitor.get("scale", 1))
        height = int(monitor["height"] / monitor.get("scale", 1))
        if monitor.get("transform", 0) in (1, 3, 5, 7):
            width, height = height, width
    except (OSError, ValueError, KeyError, IndexError, subprocess.SubprocessError):
        pass
    return width, height


def command(width, height, design):
    icon = max(24, min(96, design['launcher_icon_size']))
    spacing = max(0, min(40, design['launcher_spacing']))
    # Each tile needs room for its icon plus a two-line label; keep the grid centred.
    tile = max(150, icon * 3)
    panel = min(1040, width - 32)
    columns = max(2, min(design['launcher_columns'], (panel - 48) // tile))
    side = max(16, (width - panel) // 2)
    vertical = max(16, min(96, height // 10))
    return ["nwg-drawer", "-r", "-wm", "uwsm", "-nofs", "-nocats",
            "-term", "kitty", "-c", str(columns), "-is", str(icon), "-spacing", str(spacing),
            "-mt", str(vertical), "-mb", str(vertical), "-ml", str(side), "-mr", str(side)]


if __name__ == "__main__":
    args = command(*monitor_size(), tokens())
    os.execvp(args[0], args)
