import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / 'dotfiles/.config'
sys.path.insert(0, str(ROOT / 'desktop'))
sys.path.insert(0, str(ROOT / 'design'))
import theme_maker as maker  # noqa: E402

SHIPPED = maker.read_colors((ROOT / 'themes/dark-floral/colors.conf').read_text())


def fresh():
    folder = tempfile.TemporaryDirectory()
    (Path(folder.name) / 'themes').mkdir()
    return folder


class PaletteTests(unittest.TestCase):
    def test_shipped_palette_passes(self):
        self.assertEqual(maker.problems(SHIPPED), [])

    def test_accent_palette_passes_and_follows_the_accent(self):
        colors = maker.from_accent('#4fa3a5')
        self.assertEqual(maker.problems(colors), [])
        import adaptive
        self.assertLess(adaptive.hue_gap(adaptive.hue_of(colors['accent1']), adaptive.hue_of('#4fa3a5')), 12)

    def test_problems_and_fix(self):
        faint = dict(SHIPPED, fg='#333333', accent1='#3a2020')
        issues = maker.problems(faint)
        self.assertTrue(any('Text' in issue for issue in issues))
        self.assertTrue(any('Accent' in issue for issue in issues))
        self.assertEqual(maker.problems(maker.fix(faint)), [])
        self.assertEqual(maker.fix(SHIPPED), SHIPPED)  # a passing palette is left alone

    def test_light_background_is_refused(self):
        light = dict(SHIPPED, bg='#f4f4f4')
        self.assertIn('Floral themes are dark: pick a darker background.', maker.problems(light))

    def test_bad_accent(self):
        with self.assertRaises(maker.ThemeError):
            maker.from_accent('red')


class FolderTests(unittest.TestCase):
    def test_create_writes_a_theme(self):
        with fresh() as root:
            slug = maker.create(root, 'Rose Night', SHIPPED, description='Late roses', layout='pill', corners='round')
            folder = Path(root) / 'themes' / slug
            meta = json.loads((folder / 'theme.json').read_text())
            colors = maker.read_colors((folder / 'colors.conf').read_text())
            kitty = (folder / 'kitty.conf').read_text()
        self.assertEqual(slug, 'rose-night')
        self.assertEqual(meta['bar_layout'], 'pill')
        self.assertEqual(meta['design'], {'panel_radius': 18, 'control_radius': 14, 'tile_radius': 22})
        self.assertEqual(meta['mode'], 'dark')
        self.assertEqual(colors, SHIPPED)
        self.assertIn('## name: Rose Night', kitty)

    def test_names_never_clash(self):
        with fresh() as root:
            first = maker.create(root, 'Moss', SHIPPED)
            second = maker.create(root, 'Moss', SHIPPED)
            with self.assertRaises(maker.ThemeError):
                maker.create(root, 'Dark Floral', SHIPPED)
            with self.assertRaises(maker.ThemeError):
                maker.create(root, '***', SHIPPED)
            with self.assertRaises(maker.ThemeError):
                maker.create(root, 'Ugly', dict(SHIPPED, fg='#222222'))
        self.assertEqual((first, second), ('moss', 'moss-2'))

    def test_wallpaper_is_copied(self):
        with fresh() as root:
            picture = Path(root) / 'pic.PNG'
            picture.write_bytes(b'\x89PNG fake')
            slug = maker.create(root, 'Pic', SHIPPED, wallpaper=picture)
            self.assertTrue((Path(root) / 'themes' / slug / 'wallpaper.png').is_file())
            with self.assertRaises(maker.ThemeError):
                maker.create(root, 'Doc', SHIPPED, wallpaper=Path(root) / 'notes.txt')

    def test_delete_only_your_own(self):
        with fresh() as root:
            slug = maker.create(root, 'Gone', SHIPPED)
            (Path(root) / 'themes/dark-floral').mkdir()
            (Path(root) / 'themes/dark-floral/theme.json').write_text('{}')
            self.assertEqual(maker.personal(root), ['gone'])
            with self.assertRaises(maker.ThemeError):
                maker.delete(root, 'dark-floral')
            (Path(root) / 'themes/.current').write_text('gone')
            with self.assertRaises(maker.ThemeError):
                maker.delete(root, 'gone')
            (Path(root) / 'themes/.current').write_text('dark-floral')
            maker.delete(root, slug)
            self.assertFalse((Path(root) / 'themes/gone').exists())


class ExtrasTests(unittest.TestCase):
    def test_extras_are_saved_and_read_back(self):
        with fresh() as root:
            picture = Path(root) / 'pic.webp'
            picture.write_bytes(b'webp')
            slug = maker.create(root, 'Full', SHIPPED, wallpaper=picture, corners='sharp', font='Inter',
                                lock_song=False, terminal='wallpaper', widgets={'clock': True, 'music': False},
                                layout='minimal')
            meta = json.loads((Path(root) / 'themes' / slug / 'theme.json').read_text())
            loaded = maker.load(root, slug)
        self.assertEqual(meta['terminal_image'], 'wallpaper.webp')
        self.assertEqual(meta['design']['font'], 'Inter')
        self.assertEqual(meta['widgets'], {'clock': True, 'weather': False, 'music': False, 'system': False, 'note': False})
        self.assertEqual((loaded['corners'], loaded['font'], loaded['lock_song'], loaded['terminal'], loaded['layout']),
                         ('sharp', 'Inter', False, 'wallpaper', 'minimal'))
        self.assertTrue(loaded['wallpaper'].endswith('wallpaper.webp'))

    def test_terminal_logo_choices(self):
        with fresh() as root:
            small = json.loads((Path(root) / 'themes' / maker.create(root, 'S', SHIPPED, terminal='small')
                                / 'theme.json').read_text())
            plain = json.loads((Path(root) / 'themes' / maker.create(root, 'P', SHIPPED, terminal='logo')
                                / 'theme.json').read_text())
            bare = json.loads((Path(root) / 'themes' / maker.create(root, 'W', SHIPPED, terminal='wallpaper')
                               / 'theme.json').read_text())
            with self.assertRaises(maker.ThemeError):
                maker.create(root, 'F', SHIPPED, font='Bad;Font')
        self.assertEqual(small['terminal_image'], 'arch_small')
        self.assertNotIn('terminal_image', plain)
        self.assertNotIn('terminal_image', bare)  # no wallpaper to show

    def test_edit_keeps_the_folder(self):
        with fresh() as root:
            slug = maker.create(root, 'Edit me', SHIPPED)
            again = maker.create(root, 'Edited name', maker.fix(maker.from_accent('#7aa2f7')), slug=slug)
            loaded = maker.load(root, slug)
            self.assertEqual(again, slug)
            self.assertEqual(loaded['name'], 'Edited name')
            self.assertEqual(maker.personal(root), [slug])
            with self.assertRaises(maker.ThemeError):
                maker.create(root, 'X', SHIPPED, slug='dark-floral')


class ShareTests(unittest.TestCase):
    def test_export_then_import(self):
        with fresh() as root:
            picture = Path(root) / 'pic.jpg'
            picture.write_bytes(b'jpeg')
            slug = maker.create(root, 'Shared', SHIPPED, wallpaper=picture, corners='sharp')
            packed = maker.export(root, slug, Path(root) / 'out.floraltheme')
            self.assertEqual(sorted(zipfile.ZipFile(packed).namelist()),
                             ['colors.conf', 'kitty.conf', 'theme.json', 'wallpaper.jpg'])
            again = maker.import_theme(root, packed)
            meta = json.loads((Path(root) / 'themes' / again / 'theme.json').read_text())
            self.assertEqual(again, 'shared-2')
            self.assertTrue((Path(root) / 'themes' / again / 'wallpaper.jpg').is_file())
            self.assertEqual(meta['design']['panel_radius'], 4)

    def test_import_reads_only_known_files(self):
        with fresh() as root:
            packed = Path(root) / 'evil.floraltheme'
            with zipfile.ZipFile(packed, 'w') as archive:
                archive.writestr('theme.json', json.dumps({'name': 'Evil', 'bar_layout': 'nope'}))
                archive.writestr('colors.conf', ''.join(f'{k}={v}\n' for k, v in SHIPPED.items()))
                archive.writestr('../../escape.sh', 'rm -rf ~')
                archive.writestr('install.sh', 'echo hi')
            slug = maker.import_theme(root, packed)
            folder = Path(root) / 'themes' / slug
            self.assertEqual(sorted(p.name for p in folder.iterdir()), ['colors.conf', 'kitty.conf', 'theme.json'])
            self.assertNotIn('bar_layout', json.loads((folder / 'theme.json').read_text()))
            self.assertFalse((Path(root).parent / 'escape.sh').exists())

    def test_import_refuses_broken_files(self):
        with fresh() as root:
            bad = Path(root) / 'bad.floraltheme'
            bad.write_text('not a zip')
            with self.assertRaises(maker.ThemeError):
                maker.import_theme(root, bad)
            light = Path(root) / 'light.floraltheme'
            with zipfile.ZipFile(light, 'w') as archive:
                archive.writestr('theme.json', json.dumps({'name': 'Day', 'mode': 'light'}))
                archive.writestr('colors.conf', 'bg=#ffffff\n')
            with self.assertRaises(maker.ThemeError):
                maker.import_theme(root, light)


class ApplyTests(unittest.TestCase):
    def test_theme_design_takes_only_known_keys(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('apply_for_test', ROOT / 'design/apply.py')
        apply = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(apply)
        with fresh() as root:
            folder = Path(root) / 'themes/mine'
            folder.mkdir()
            (folder / 'theme.json').write_text(json.dumps({'design': {
                'panel_radius': 18, 'font': 'Inter', 'control_radius': 99, 'tile_radius': True,
                'lock_now_playing': False, 'font_size': 40}}))
            self.assertEqual(apply.theme_design(Path(root), 'mine'),
                             {'panel_radius': 18, 'font': 'Inter', 'lock_now_playing': False})
            (folder / 'theme.json').write_text(json.dumps({'design': {'font': '"; rm -rf ~', 'lock_now_playing': 'no'}}))
            self.assertEqual(apply.theme_design(Path(root), 'mine'), {})
            self.assertEqual(apply.theme_design(Path(root), '../etc'), {})
            self.assertEqual(apply.theme_design(Path(root), 'missing'), {})


if __name__ == '__main__':
    unittest.main()
