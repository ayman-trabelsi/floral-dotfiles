#!/usr/bin/env python3
"""Run Floral's unit tests: python3 tests/run.py [-v]. Standard library only."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parent.parent
# Modules are scripts in their own folders, not a package; expose those folders.
for folder in ('desktop', 'design', 'hypr/scripts', 'hypr/settings', 'hypr/powermenu', 'hypr/switcher', 'hypr/clipboard', 'hypr/emoji', 'hypr/calculator', 'hypr/welcome', 'hypr/cheatsheet', 'hypr/display', 'hypr/gallery', 'swaync', 'nwg-dock-hyprland', 'llama'):
    sys.path.insert(0, str(ROOT / 'dotfiles/.config' / folder))
sys.dont_write_bytecode = True

if __name__ == '__main__':
    loader = unittest.defaultTestLoader
    suite = loader.discover(str(ROOT / 'tests'), pattern='test_*.py', top_level_dir=str(ROOT / 'tests'))
    # The privacy hook's own test holds sample leaks, so it lives in .githooks/ (which the hook skips).
    suite.addTests(loader.discover(str(ROOT / '.githooks'), pattern='test_*.py', top_level_dir=str(ROOT / '.githooks')))
    result = unittest.TextTestRunner(verbosity=2 if '-v' in sys.argv else 1).run(suite)
    sys.exit(not result.wasSuccessful())
