#!/usr/bin/env python3
"""The Adaptive theme: a dark palette taken from the wallpaper.

Reads a small copy of the image, finds its strongest hue (and a second one for
accent3), and builds a dark Floral palette around it: a hue-tinted near-black
background, soft text, and accents lifted until they meet the same WCAG targets
CI checks for the shipped themes. Writes themes/adaptive/colors.conf and
themes/adaptive/kitty.conf; both are generated, so Git ignores them.

Usage: adaptive.py IMAGE          write the palette for IMAGE
       adaptive.py IMAGE --print  only print it
"""
import colorsys
import math
from pathlib import Path
import sys

import sys as _sys
_sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'desktop'))
from floral_paths import CONFIG as ROOT  # ~/.config, where apps read the generated files  # noqa: E402
THEME = 'adaptive'
BINS = 36            # 10 degrees of hue each
SAMPLE = 96          # the image is read at most this many pixels across
KEYS = ('bg', 'fg', 'surface', 'overlay', 'muted', 'accent1', 'accent2', 'accent3', 'accent4', 'warn', 'error')


# ── Color math ───────────────────────────────────────────────────────────────

def to_hex(rgb):
    return '#' + ''.join(f'{round(max(0.0, min(1.0, c)) * 255):02x}' for c in rgb)


def from_hex(value):
    return tuple(int(value[i:i + 2], 16) / 255 for i in (1, 3, 5))


def hls(h, l, s):
    """#rrggbb from hue in degrees, lightness and saturation 0-1."""
    return to_hex(colorsys.hls_to_rgb((h % 360) / 360, l, s))


def luminance(value):
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in from_hex(value)]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(a, b):
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def hue_of(value):
    return colorsys.rgb_to_hls(*from_hex(value))[0] * 360


def hue_gap(a, b):
    gap = abs(a - b) % 360
    return min(gap, 360 - gap)


def readable(h, s, l, backgrounds, minimum):
    """The color at hue h and saturation s, lightened from l until it reaches `minimum`
    contrast on every background (all of them are dark)."""
    while l < 0.97 and min(contrast(hls(h, l, s), bg) for bg in backgrounds) < minimum:
        l += 0.01
    return hls(h, l, s)


# ── Reading the wallpaper ────────────────────────────────────────────────────

def load_pixels(path):
    """(r, g, b) floats of a small copy of the image, or [] if it cannot be read."""
    try:
        import gi
        gi.require_version('GdkPixbuf', '2.0')
        from gi.repository import GdkPixbuf
        image = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(path), SAMPLE, SAMPLE, True)
    except Exception as error:  # no GTK, unknown format, unreadable file
        print(f'Adaptive theme: cannot read {path}: {error}', file=sys.stderr)
        return []
    data, stride, step = image.get_pixels(), image.get_rowstride(), image.get_n_channels()
    pixels = []
    for y in range(image.get_height()):
        row = y * stride
        for x in range(image.get_width()):
            i = row + x * step
            pixels.append((data[i] / 255, data[i + 1] / 255, data[i + 2] / 255))
    return pixels


def hue_peaks(pixels):
    """[(hue in degrees, weight, saturation)] of the image's colorful areas, strongest first.

    Each pixel votes for its hue bin, weighted by how saturated it is and how far it is
    from black or white, so a small vivid area beats a large grey one."""
    weights, sums, sats = [0.0] * BINS, [[0.0, 0.0] for _ in range(BINS)], [0.0] * BINS
    for r, g, b in pixels:
        h, l, s = colorsys.rgb_to_hls(r, g, b)
        if s < 0.15 or l < 0.08 or l > 0.94:
            continue
        weight = s * (1 - abs(l - 0.5) * 1.4)
        if weight <= 0:
            continue
        index = int(h * BINS) % BINS
        weights[index] += weight
        sums[index][0] += weight * math.cos(h * 2 * math.pi)
        sums[index][1] += weight * math.sin(h * 2 * math.pi)
        sats[index] += weight * s
    total = len(pixels) or 1
    # A bin and its two neighbours, so a hue split across a bin edge still counts once.
    smooth = [weights[i - 1] + weights[i] + weights[(i + 1) % BINS] for i in range(BINS)]
    peaks = []
    for i in sorted(range(BINS), key=lambda i: -smooth[i]):
        if smooth[i] / total < 0.01:
            break
        if any(hue_gap(i * 10 + 5, p[3] * 10 + 5) < 40 for p in peaks):
            continue
        near = [(i + d) % BINS for d in (-1, 0, 1)]
        x = sum(sums[j][0] for j in near)
        y = sum(sums[j][1] for j in near)
        hue = math.degrees(math.atan2(y, x)) % 360
        saturation = sum(sats[j] for j in near) / max(sum(weights[j] for j in near), 1e-9)
        peaks.append((hue, smooth[i] / total, saturation, i))
    return [p[:3] for p in peaks]


# ── The palette ──────────────────────────────────────────────────────────────

NEUTRAL_HUE = 210  # a cool grey for black-and-white wallpapers


def palette(pixels):
    """A dark palette (the KEYS of colors.conf) built around the image's main hue."""
    return palette_from_peaks(hue_peaks(pixels))


def palette_from_peaks(peaks):
    """The palette for hue peaks [(hue, weight, chroma), ...], strongest first; the theme
    maker passes a single peak to build a palette around an accent you picked."""
    if peaks:
        hue, _, picked = peaks[0]
        chroma = max(0.32, min(0.62, picked))
        tint = min(0.22, chroma * 0.4)
    else:
        hue, chroma, tint = NEUTRAL_HUE, 0.06, 0.06

    bg = hls(hue, 0.055, tint)
    surface = hls(hue, 0.085, tint)
    overlay = hls(hue, 0.16, tint * 0.9)
    colors = dict(bg=bg, surface=surface, overlay=overlay)
    panels = (bg, surface)
    colors['fg'] = readable(hue, min(tint, 0.12), 0.88, (bg, surface, overlay), 7.5)
    colors['muted'] = readable(hue, min(tint, 0.10), 0.58, panels, 4.8)

    colors['accent1'] = readable(hue, chroma, 0.62, panels, 5.0)
    colors['accent2'] = readable(hue, min(chroma + 0.08, 0.7), 0.70, panels, 6.0)
    colors['accent4'] = readable(hue, chroma, 0.48, panels, 3.4)
    # accent3: the wallpaper's second color, or a quiet counterpoint when it has none.
    second = next((p for p in peaks[1:] if p[1] >= 0.15 * peaks[0][1]), None)
    if second:
        colors['accent3'] = readable(second[0], max(0.25, min(0.5, second[2])), 0.58, panels, 3.6)
    else:
        colors['accent3'] = readable(hue + 150, min(chroma, 0.22), 0.55, panels, 3.6)

    # Status colors keep their usual meaning but never pass for the accent or each other.
    accent = hue_of(colors['accent1']) if peaks else None
    def free(candidates, *taken):
        for h in candidates:
            if all(t is None or hue_gap(h, t) >= 22 for t in taken):
                return h
        return candidates[0]
    error_hue = free((0, 352, 8, 344, 332, 16), accent)
    warn_hue = free((32, 44, 24, 54), accent, error_hue)
    colors['error'] = readable(error_hue, 0.58, 0.58, panels, 3.6)
    colors['warn'] = readable(warn_hue, 0.68, 0.60, panels, 3.6)
    return {key: colors[key] for key in KEYS}


ANSI = (('red', 0), ('green', 120), ('yellow', 45), ('blue', 215), ('magenta', 300), ('cyan', 180))


def kitty(colors):
    """kitty.conf for the palette, with 16 ANSI colors readable on its background."""
    bg = colors['bg']
    lines = ['# vim:ft=kitty', '## name: Adaptive', '## blurb: Generated from the wallpaper by design/adaptive.py', '',
             f"foreground            {colors['fg']}", f'background            {bg}',
             f"selection_foreground  {colors['fg']}", f"selection_background  {colors['overlay']}",
             f"cursor                {colors['accent1']}", f'cursor_text_color     {bg}',
             f"url_color             {colors['accent1']}",
             f"active_border_color   {colors['accent1']}", f"inactive_border_color {colors['overlay']}",
             f"bell_border_color     {colors['accent1']}",
             f'active_tab_foreground   {bg}', f"active_tab_background   {colors['accent1']}",
             f"inactive_tab_foreground {colors['muted']}", f"inactive_tab_background {colors['surface']}",
             f'tab_bar_background      {bg}', '',
             f"color0  {colors['surface']}", f"color8  {colors['muted']}"]
    # Normal and bright ANSI colors lean a little toward the accent so they sit in the palette.
    lean = hue_of(colors['accent1'])
    for number, (name, h) in enumerate(ANSI, start=1):
        shift = max(-12, min(12, ((lean - h + 180) % 360 - 180) * 0.12))
        lines.append(f'color{number}  {readable(h + shift, 0.45, 0.58, (bg,), 4.5)}')
        lines.append(f'color{number + 8} {readable(h + shift, 0.52, 0.68, (bg,), 6.0)}')
    lines += [f"color7  {readable(hue_of(bg), 0.08, 0.72, (bg,), 7.0)}", f"color15 {colors['fg']}", '']
    return '\n'.join(lines)


def colors_conf(colors, source=''):
    head = ['# Adaptive: generated from the wallpaper by design/adaptive.py. Do not edit;',
            '# switch wallpapers or run: python3 ~/.config/design/adaptive.py IMAGE']
    if source:
        head.append(f'# Wallpaper: {Path(source).name}')
    return '\n'.join(head + [''] + [f'{key}={colors[key]}' for key in KEYS]) + '\n'


def write(root, image):
    """Write themes/adaptive/{colors,kitty}.conf for this image; returns the palette."""
    colors = palette(load_pixels(image) if image else [])
    folder = Path(root) / 'themes' / THEME
    folder.mkdir(parents=True, exist_ok=True)
    for name, text in (('colors.conf', colors_conf(colors, image)), ('kitty.conf', kitty(colors))):
        path = folder / name
        if not path.is_file() or path.read_text() != text:
            temporary = path.with_name(name + '.new')
            temporary.write_text(text)
            temporary.replace(path)
    return colors


def current_wallpaper(root):
    """The picture on screen now, from hypr/hyprpaper.conf, else the default one."""
    import re
    try:
        found = re.search(r'^\s*path\s*=\s*(.+)$', (Path(root) / 'hypr/hyprpaper.conf').read_text(), re.M)
    except OSError:
        found = None
    candidates = [Path(found[1].strip()).expanduser()] if found else []
    candidates += [Path(root) / 'themes/default/wallpaper.png', Path(root) / 'wallpapers/dark-floral.png']
    return next((str(p) for p in candidates if p.is_file()), '')


def ensure(root):
    """Give the Adaptive theme a palette (so pickers can show it) if it has none yet."""
    if not (Path(root) / 'themes' / THEME / 'colors.conf').is_file():
        write(root, current_wallpaper(root))


if __name__ == '__main__':
    if len(sys.argv) not in (2, 3) or sys.argv[1].startswith('-') or sys.argv[2:] not in ([], ['--print']):
        sys.exit(__doc__.strip().split('\n\n')[-1])
    if sys.argv[2:] == ['--print']:
        print(colors_conf(palette(load_pixels(sys.argv[1])), sys.argv[1]), end='')
    else:
        write(ROOT, sys.argv[1])
        print(f'Adaptive palette written from {sys.argv[1]}')
