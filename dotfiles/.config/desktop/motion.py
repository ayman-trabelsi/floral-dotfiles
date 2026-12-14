#!/usr/bin/env python3
"""Floral's motion: four shared speeds and curves, and how workspaces and windows move.

design.json holds the speeds and curves (standard, emphasized, exit, overshoot). Every
GTK and Waybar template takes them from design/apply.py, and Hyprland gets the same
curves from the generated design/motion.lua, which hypr/modules/animations.lua loads.

Your choice of workspace and window movement is kept in hypr/settings/motion.json:

    motion.py                       show the current choice
    motion.py workspaces slide|vertical|fade
    motion.py windows pop|slide|fade
"""
import json
import re
import subprocess
import sys
from pathlib import Path

SETTINGS = 'hypr/settings/motion.json'
# What each choice is called in Hyprland's animation styles.
WORKSPACES = {'slide': 'slide', 'vertical': 'slidevert', 'fade': 'fade'}
WINDOWS = {'pop': 'popin 87%', 'slide': 'slide', 'fade': 'fade'}
DEFAULT = {'workspaces': 'slide', 'windows': 'pop'}
CHOICES = {'workspaces': WORKSPACES, 'windows': WINDOWS}
LABELS = {'workspaces': {'slide': 'Sideways', 'vertical': 'Up and down', 'fade': 'Fade'},
          'windows': {'pop': 'Pop in', 'slide': 'Slide', 'fade': 'Fade'}}
# The four roles: (duration token, curve token, fallback ms, fallback curve).
ROLES = {
    'standard': ('transition_ms', 'transition_easing', 150, 'cubic-bezier(0.4, 0, 0.2, 1)'),
    'emphasized': ('motion_emphasized_ms', 'motion_emphasized_easing', 320, 'cubic-bezier(0.2, 0, 0, 1)'),
    'exit': ('motion_exit_ms', 'motion_exit_easing', 140, 'cubic-bezier(0.3, 0, 1, 1)'),
    'overshoot': ('motion_overshoot_ms', 'motion_overshoot_easing', 380, 'cubic-bezier(0.34, 1.56, 0.64, 1)'),
}
CURVE = re.compile(r'cubic-bezier\(\s*([-\d.]+)\s*,\s*([-\d.]+)\s*,\s*([-\d.]+)\s*,\s*([-\d.]+)\s*\)')


def load(root):
    """The saved choice, with defaults for anything missing or unknown."""
    try:
        saved = json.loads((Path(root) / SETTINGS).read_text())
    except (OSError, ValueError):
        saved = {}
    if not isinstance(saved, dict):
        saved = {}
    return {key: saved.get(key) if saved.get(key) in CHOICES[key] else value for key, value in DEFAULT.items()}


def save(root, **changes):
    choice = load(root)
    for key, value in changes.items():
        if key not in CHOICES or value not in CHOICES[key]:
            raise ValueError(f'{key} must be one of: {", ".join(CHOICES.get(key, ()))}')
        choice[key] = value
    path = Path(root) / SETTINGS
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(choice, indent=2) + '\n')
    return choice


def curve(easing, fallback):
    """The four control points of a cubic-bezier() curve."""
    match = CURVE.fullmatch(str(easing).strip()) or CURVE.fullmatch(fallback)
    return [float(point) for point in match.groups()]


def roles(tokens):
    """Each role's duration in ms and curve points, from design tokens."""
    found = {}
    for role, (ms_key, curve_key, ms, easing) in ROLES.items():
        try:
            duration = max(0, int(float(tokens.get(ms_key, ms))))
        except (TypeError, ValueError):
            duration = ms
        found[role] = (duration, curve(tokens.get(curve_key, easing), easing))
    return found


def css(tokens):
    """Template values: motion_emphasized, motion_exit and motion_overshoot ("320ms cubic-bezier(…)")."""
    values = {}
    for role, (duration, points) in roles(tokens).items():
        if role != 'standard':
            values['motion_' + role] = f"{duration}ms cubic-bezier({', '.join(f'{p:g}' for p in points)})"
            values[f'motion_{role}_ms'] = duration
    return values


def speed(ms):
    """Hyprland counts animation speed in tenths of a second."""
    return max(0.1, round(ms / 100, 1))


def lua(tokens, choice):
    """design/motion.lua: the curves and speeds Hyprland's animations use."""
    lines = ['-- Generated from design.json by design/apply.py: Floral\'s motion curves and speeds.',
             '-- Change the movement in Settings › Windows & workspaces or with `floral motion`; your own',
             '-- animations go in hypr/custom/animations.lua, which loads after this.']
    speeds = []
    for role, (duration, points) in roles(tokens).items():
        name = 'floral' + role.capitalize()
        a, b, c, d = (f'{p:g}' for p in points)
        lines.append(f'hl.curve("{name}", {{ type = "bezier", points = {{ {{{a}, {b}}}, {{{c}, {d}}} }} }})')
        speeds.append(f'{role} = {speed(duration):g}')
    lines.append('floral = floral or {}')
    lines.append(f'floral.motion = {{ {", ".join(speeds)}, '
                 f'workspaces = "{WORKSPACES[choice["workspaces"]]}", windows = "{WINDOWS[choice["windows"]]}" }}')
    return '\n'.join(lines) + '\n'


def refresh(root):
    """Regenerate the design files and reload Hyprland so the new movement shows."""
    subprocess.run([sys.executable, str(Path(root) / 'design/apply.py'), '--no-reload'],
                   check=False, stdout=subprocess.DEVNULL)
    subprocess.run(['hyprctl', 'reload'], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def main(argv):
    root = Path(__file__).resolve().parents[1]
    if not argv:
        choice = load(root)
        for key, value in choice.items():
            print(f'{key}: {value}  ({" | ".join(CHOICES[key])})')
        return 0
    if len(argv) != 2 or argv[0] not in CHOICES:
        print(__doc__.strip().split('\n\n')[-1], file=sys.stderr)
        return 2
    try:
        save(root, **{argv[0]: argv[1]})
    except ValueError as error:
        print(error, file=sys.stderr)
        return 2
    refresh(root)
    print(f'{argv[0].capitalize()}: {LABELS[argv[0]][argv[1]]}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
