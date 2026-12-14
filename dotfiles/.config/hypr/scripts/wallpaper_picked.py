#!/usr/bin/env python3
"""Waypaper's post_command: keep a wallpaper picked there like one picked in Settings.

It is saved for the active theme (so login and theme-switch keep it), written to
hypr/hyprpaper.conf, and the lock screen is regenerated to show it.
Usage: wallpaper_picked.py IMAGE
"""
from pathlib import Path
import runpy
import sys

if len(sys.argv) != 2:
    sys.exit(__doc__.strip().splitlines()[-1])
native = Path.home() / '.config/hypr/settings/native.py'
sys.path.insert(0, str(native.parent))
runpy.run_path(str(native))['set_appearance']({'wallpaper': sys.argv[1]})
