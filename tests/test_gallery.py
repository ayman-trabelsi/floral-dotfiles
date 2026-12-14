"""Theme and wallpaper gallery: what it lists and how it caches previews."""
from pathlib import Path
import tempfile
import unittest

try:
    import gallery
except (ImportError, ValueError):  # GTK 3 bindings are missing on this machine
    gallery = None


@unittest.skipIf(gallery is None, 'needs GTK 3')
class GalleryTests(unittest.TestCase):
    def test_switching_theme_hides_the_gallery_before_theme_switch_photographs_the_screen(self):
        # theme-switch snapshots the screen for its cross-fade; the gallery must be gone by then,
        # and the app held so the delayed start still runs after the window is hidden.
        source = Path(gallery.__file__).read_text()
        apply = source[source.index('    def apply_theme('):source.index('    def start_switch(')]
        self.assertLess(apply.index('self.hold()'), apply.index('self.window.hide()'))
        self.assertIn('SWITCH_DELAY_MS', apply)
        self.assertGreaterEqual(gallery.SWITCH_DELAY_MS, 200)
        start = source[source.index('    def start_switch('):]
        self.assertIn('self.release()', start[:start.index('return False')])

    def test_lists_every_shipped_dark_theme_with_its_wallpaper(self):
        themes = {t['slug']: t for t in gallery.list_themes()}
        for slug in ('dark-floral', 'hearth', 'matte-black', 'sportcar'):
            self.assertIn(slug, themes)
            self.assertIsNotNone(themes[slug]['wallpaper'], slug)
            self.assertIn('accent1', themes[slug]['colors'])

    def test_personal_wallpaper_folders_are_added_once(self):
        with tempfile.TemporaryDirectory() as home:
            home = Path(home)
            (home / 'Pictures/Wallpapers').mkdir(parents=True)
            (home / 'Pictures/Wallpapers/b.png').write_bytes(b'')
            (home / 'Pictures/Wallpapers/A.jpg').write_bytes(b'')
            (home / 'Pictures/Wallpapers/notes.txt').write_text('x')
            folders = gallery.wallpaper_folders(home)
            self.assertEqual(folders[-1], home / 'Pictures/Wallpapers')
            names = [p.name for p in gallery.list_wallpapers(folders[-1:])]
            self.assertEqual(names, ['A.jpg', 'b.png'])

    def test_thumbnails_are_cover_cropped_and_cached(self):
        with tempfile.TemporaryDirectory() as cache:
            gallery.CACHE = Path(cache)
            source = gallery.CONFIG / 'wallpapers/dark-floral.jpg'
            picture = gallery.thumbnail(source, 100, 50)
            self.assertEqual((picture.get_width(), picture.get_height()), (200, 100))
            self.assertEqual(len(list(Path(cache).iterdir())), 1)
            self.assertIsNotNone(gallery.thumbnail(source, 100, 50))



class ThemeMenuTests(unittest.TestCase):
    def test_theme_switch_menu_opens_the_gallery_on_the_desktop(self):
        script = (Path(__file__).resolve().parent.parent / 'dotfiles/.config/themes/theme-switch').read_text()
        menu = script[script.index('def menu_picker'):script.index('def restore_theme')]
        self.assertIn('gallery.py', menu)
        self.assertIn('"themes"', menu)
        self.assertLess(menu.index('os.execv'), menu.index('for launcher in'))
        self.assertNotIn('[{mode}]', menu)

if __name__ == '__main__':
    unittest.main()
