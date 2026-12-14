"""The Adaptive theme's palette meets the same contrast rules CI holds the shipped themes to."""
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch

import adaptive

ROOT = (Path(__file__).resolve().parents[1] / 'dotfiles/.config')
CONTRAST = runpy.run_path(str(ROOT.parents[1] / '.github/scripts/check-contrast.py'))


def image(*areas):
    """Pixels: (rgb 0-255, count) areas."""
    return [tuple(c / 255 for c in rgb) for rgb, count in areas for _ in range(count)]


SAMPLES = {
    'blue sky': image(((40, 90, 210), 600), ((230, 230, 240), 400)),
    'red poster': image(((200, 25, 25), 500), ((12, 12, 12), 2000)),
    'orange sunset': image(((235, 130, 30), 500), ((60, 20, 80), 300)),
    'yellow field': image(((230, 215, 30), 500), ((40, 120, 40), 200)),
    'forest': image(((30, 110, 50), 700), ((90, 60, 30), 300)),
    'pink blossom': image(((230, 150, 170), 400), ((20, 20, 24), 1500)),
    'black and white': image(((0, 0, 0), 500), ((128, 128, 128), 500), ((255, 255, 255), 500)),
    'unreadable': [],
}


class AdaptivePaletteTests(unittest.TestCase):
    def check(self, colors):
        problems = []
        for fg, backgrounds, minimum in CONTRAST['RULES']:
            for bg in backgrounds:
                if CONTRAST['ratio'](colors[fg], colors[bg]) < minimum:
                    problems.append(f'{fg} on {bg}')
        for a, b in CONTRAST['DISTINCT']:
            if CONTRAST['hue_gap'](colors[a], colors[b]) < CONTRAST['MIN_HUE'] \
                    and CONTRAST['distance'](colors[a], colors[b]) < CONTRAST['MIN_DISTANCE']:
                problems.append(f'{a} looks like {b}')
        return problems

    def test_every_sample_meets_the_contrast_rules_and_stays_dark(self):
        for name, pixels in SAMPLES.items():
            with self.subTest(name):
                colors = adaptive.palette(pixels)
                self.assertEqual(set(colors), set(adaptive.KEYS))
                self.assertEqual(self.check(colors), [])
                self.assertLess(adaptive.luminance(colors['bg']), 0.01)  # dark themes only

    def test_accent_follows_the_main_color(self):
        for name, hue in (('blue sky', 220), ('forest', 135), ('orange sunset', 30)):
            with self.subTest(name):
                accent = adaptive.hue_of(adaptive.palette(SAMPLES[name])['accent1'])
                self.assertLess(adaptive.hue_gap(accent, hue), 20)

    def test_grey_wallpaper_gives_a_quiet_accent(self):
        import colorsys
        accent = adaptive.from_hex(adaptive.palette(SAMPLES['black and white'])['accent1'])
        self.assertLess(colorsys.rgb_to_hls(*accent)[2], 0.15)

    def test_kitty_colors_are_readable(self):
        colors = adaptive.palette(SAMPLES['pink blossom'])
        conf = dict(line.split(None, 1) for line in adaptive.kitty(colors).splitlines()
                    if line and not line.startswith('#'))
        for number in range(1, 16):
            if number != 8:
                self.assertGreaterEqual(adaptive.contrast(conf[f'color{number}'].strip(), colors['bg']), 4.5, number)

    def test_write_and_ensure(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with patch.object(adaptive, 'load_pixels', return_value=SAMPLES['blue sky']):
                (root / 'hypr').mkdir()
                (root / 'hypr/hyprpaper.conf').write_text(f'wallpaper {{\n    path = {root}/sky.png\n}}\n')
                (root / 'sky.png').write_bytes(b'')
                self.assertEqual(adaptive.current_wallpaper(root), f'{root}/sky.png')
                adaptive.ensure(root)
                written = (root / 'themes/adaptive/colors.conf').read_text()
                self.assertIn('# Wallpaper: sky.png', written)
                self.assertTrue((root / 'themes/adaptive/kitty.conf').is_file())
            # ensure() never replaces an existing palette; write() does.
            with patch.object(adaptive, 'load_pixels', return_value=SAMPLES['forest']):
                adaptive.ensure(root)
                self.assertEqual((root / 'themes/adaptive/colors.conf').read_text(), written)
                adaptive.write(root, str(root / 'sky.png'))
                self.assertNotEqual((root / 'themes/adaptive/colors.conf').read_text(), written)

    def test_reads_a_real_wallpaper(self):
        try:
            import gi
            gi.require_version('GdkPixbuf', '2.0')
            from gi.repository import GdkPixbuf  # noqa: F401
        except Exception:
            self.skipTest('GdkPixbuf is not available')
        pixels = adaptive.load_pixels(ROOT / 'wallpapers/sportcar.jpg')
        self.assertGreater(len(pixels), 1000)
        accent = adaptive.hue_of(adaptive.palette(pixels)['accent1'])
        self.assertLess(adaptive.hue_gap(accent, 35), 30)  # the light trails' honey amber

    def test_shipped_theme_folder_is_dark_and_adaptive(self):
        import json
        meta = json.loads((ROOT / 'themes/adaptive/theme.json').read_text())
        self.assertEqual((meta['slug'], meta['mode'], meta['adaptive']), ('adaptive', 'dark', True))


if __name__ == '__main__':
    unittest.main()
