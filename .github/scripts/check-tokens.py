#!/usr/bin/env python3
"""Templates take text sizes, line/hover strengths, shadows, rounding, focus and motion from design.json.

Fails on a hardcoded `font-size: Npx`, a `$muted` alpha below 0.5 (text tints at 0.5 and
above are allowed), a literal shadow, a literal corner radius, a literal transition time
or a hand-made focus outline in design/templates/*.css. Icon glyphs keep their own sizes
and are listed in GLYPHS. The lock screen template (hyprlock.conf) must take its
`rounding` from a token too (-1 for a circle and 0 are fine), and the shipped rofi
layouts leave corners to the generated design/rofi.rasi.
"""
from pathlib import Path
import re
import sys

REPO = Path(__file__).resolve().parents[2]
ROOT = REPO / 'dotfiles/.config'  # what is linked into ~/.config
GLYPHS = ('#osd-icon', '.quick-utility', '.power-icon {', '.clip-glyph {', '.clip-empty-glyph {', '.emoji-cell {', '.emoji-big {', '.emoji-tab {', '.calc-answer {', '.welcome-flower {', 'font-size: 16px')
RULES = (
    (re.compile(r'font-size: \d+px'), 'hardcoded text size, use text_caption/text_small/font_size/text_title/text_heading'),
    (re.compile(r'(alpha\(\$\{?muted\}?|rgba\(\$\{rgb_muted\}), 0?\.[0-4]\d*\)'),
     'hardcoded neutral alpha, use divider/border/border_strong/hover_opacity'),
    (re.compile(r'box-shadow: [^;]*\d+px \d+px (rgba|alpha)'), 'hardcoded shadow, use shadow_low/mid/high'),
    (re.compile(r'border-radius: *[1-9]\d*px'),
     'hardcoded corner, use small/control/tile/capsule/panel/round_radius'),
    (re.compile(r'transition: [^;]*\d(ms|s)\b'), 'hardcoded speed, use ${transition}'),
    (re.compile(r'outline: *\d+px'), 'hand-made focus outline, use ${focus_ring} and ${focus_offset}'),
)
LOCK_ROUNDING = re.compile(r'^\s*rounding = (?!-1$|0$|\$)')
ROFI_RADIUS = re.compile(r'border-radius:\s*[1-9]')


def problems(root=ROOT):
    found = []
    for template in sorted((root / 'design/templates').glob('*.css')):
        for number, line in enumerate(template.read_text().splitlines(), 1):
            for pattern, message in RULES:
                if pattern is RULES[0][0] and any(glyph in line for glyph in GLYPHS):
                    continue
                if pattern.search(line):
                    found.append(f'{template.name}:{number}: {message}')
    lock = root / 'design/templates/hyprlock.conf'
    for number, line in enumerate(lock.read_text().splitlines(), 1):
        if LOCK_ROUNDING.match(line):
            found.append(f'{lock.name}:{number}: hardcoded rounding, use $panel_radius or $control_radius')
    for layout in sorted((root / 'desktop/defaults/rofi').glob('*.rasi')):
        for number, line in enumerate(layout.read_text().splitlines(), 1):
            if ROFI_RADIUS.search(line):
                found.append(f'{layout.name}:{number}: corner set in the layout, design/rofi.rasi sets it from the tokens')
    return found


if __name__ == '__main__':
    issues = problems()
    for issue in issues:
        print(issue, file=sys.stderr)
    if not issues:
        print('tokens ok: templates use the shared scales, rounding, focus ring and motion')
    sys.exit(int(bool(issues)))
