#!/usr/bin/env python3
"""Check every theme's palette against WCAG 2.1 contrast ratios.

Text colors (fg, muted) must reach 4.5:1 (AA, normal text) on the panel
backgrounds they are drawn on; fg must reach 7:1 (AAA). Accent, warning and error
colors are used for icons, borders and short labels, so they need 3:1 (AA for
UI components and large text). Hover/selection overlays are only checked for fg.
Status colors (warn, error) must also look different from the accent and from
each other, or a warning would read as an active or selected state.
"""
from pathlib import Path
import sys

REPO = Path(__file__).resolve().parents[2]
ROOT = REPO / 'dotfiles/.config'  # what is linked into ~/.config
RULES = [  # (foreground, backgrounds, minimum ratio)
    ('fg', ('bg', 'surface', 'overlay'), 7.0),
    ('muted', ('bg', 'surface'), 4.5),
    *((name, ('bg', 'surface'), 3.0) for name in ('accent1', 'accent2', 'accent3', 'accent4', 'warn', 'error')),
]
DISTINCT = (('warn', 'accent1'), ('error', 'accent1'), ('warn', 'error'))
MIN_HUE = 12       # degrees apart on the color wheel, or
MIN_DISTANCE = 48  # Euclidean RGB distance, 0-441


def distance(a, b):
    return sum((int(a[i:i + 2], 16) - int(b[i:i + 2], 16)) ** 2 for i in (1, 3, 5)) ** 0.5


def hue_gap(a, b):
    import colorsys
    hues = [colorsys.rgb_to_hsv(*(int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)))[0] * 360 for c in (a, b)]
    gap = abs(hues[0] - hues[1])
    return min(gap, 360 - gap)


def luminance(color):
    channels = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def ratio(a, b):
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def palette(path):
    colors = {}
    for line in path.read_text().splitlines():
        key, sep, value = line.partition('=')
        if sep and not key.lstrip().startswith('#'):
            colors[key.strip()] = value.strip()
    return colors


def shipped_palettes(root):
    """colors.conf of the themes Git tracks; personal theme folders are ignored by Git and not
    checked. Outside a Git checkout every theme folder counts."""
    import subprocess
    try:
        listed = subprocess.run(['git', '-C', str(root), 'ls-files', '-z', '--', 'themes/*/colors.conf'],
                                capture_output=True, text=True, check=True).stdout
        return sorted(root / name for name in listed.split('\0') if name)
    except (OSError, subprocess.CalledProcessError):
        return sorted((root / 'themes').glob('*/colors.conf'))


def problems(root=ROOT):
    found = []
    for path in shipped_palettes(root):
        colors = palette(path)
        for fg, backgrounds, minimum in RULES:
            for bg in backgrounds:
                if fg in colors and bg in colors and (value := ratio(colors[fg], colors[bg])) < minimum:
                    found.append(f'{path.parent.name}: {fg} {colors[fg]} on {bg} {colors[bg]} '
                                 f'is {value:.2f}:1, needs {minimum}:1')
        for a, b in DISTINCT:
            if a in colors and b in colors and hue_gap(colors[a], colors[b]) < MIN_HUE \
                    and distance(colors[a], colors[b]) < MIN_DISTANCE:
                found.append(f'{path.parent.name}: {a} {colors[a]} looks too much like {b} {colors[b]}')
    return found


if __name__ == '__main__':
    issues = problems()
    for issue in issues:
        print(issue, file=sys.stderr)
    if not issues:
        print('contrast ok: every theme meets its WCAG targets')
    sys.exit(int(bool(issues)))
