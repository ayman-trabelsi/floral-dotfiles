import importlib.machinery
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import apply


class DesignTests(unittest.TestCase):
    def test_personal_tokens_override_defaults_without_modifying_them(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            shutil.copytree(apply.ROOT / 'design/templates', root / 'design/templates')
            shutil.copy2(apply.ROOT / 'design/design.json', root / 'design/design.json')
            before = (root / 'design/design.json').read_bytes()
            (root / 'dark-floral').mkdir()
            (root / 'dark-floral/design.json').write_text(json.dumps({'colors': {'accent1': '#123456'}}))
            apply.apply(root)
            self.assertEqual((root / 'design/design.json').read_bytes(), before)
            self.assertIn('#123456', (root / 'waybar/style.css').read_text())

    def test_active_theme_palette_recolors_shared_design(self):
        for theme in ('matte-black', '../escape'):
            with tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                shutil.copytree(apply.ROOT / 'design/templates', root / 'design/templates')
                shutil.copy2(apply.ROOT / 'design/design.json', root / 'design/design.json')
                (root / 'themes/matte-black').mkdir(parents=True)
                (root / 'themes/matte-black/colors.conf').write_text('# c\naccent1=#abcdef\nborder_active=#000000\n')
                (root / 'themes/.current').write_text(theme + '\n')
                apply.apply(root)
                waybar = (root / 'waybar/style.css').read_text()
                self.assertEqual('#abcdef' in waybar, theme == 'matte-black', theme)

    def test_saved_appearance_survives_regeneration(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            shutil.copytree(apply.ROOT / 'design/templates', root / 'design/templates')
            shutil.copy2(apply.ROOT / 'design/design.json', root / 'design/design.json')
            (root / 'hypr/settings').mkdir(parents=True)
            (root / 'themes').mkdir()
            (root / 'themes/.current').write_text('dark-floral\n')
            (root / 'hypr/settings/appearance.json').write_text(json.dumps({
                'theme': 'dark-floral', 'icon_theme': 'MyIcons', 'gtk_theme': 'MyTheme', 'font': 'My Font 11'}))
            apply.apply(root)
            for name in ('gtk-3.0/settings.ini', 'qt6ct/qt6ct.conf'):
                self.assertIn('MyIcons', (root / name).read_text())
            self.assertIn('MyTheme', (root / 'gtk-3.0/settings.ini').read_text())
            self.assertIn('My Font 11', (root / 'gtk-3.0/settings.ini').read_text())

    @unittest.skipUnless(shutil.which('rofi'), 'Rofi is not installed')
    def test_rofi_themes_parse_without_warnings(self):
        import sys
        sys.path.insert(0, str(apply.ROOT / 'desktop'))
        from defaults import seed_defaults
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / '.config'
            shutil.copytree(apply.ROOT / 'desktop/defaults', root / 'desktop/defaults')
            shutil.copytree(apply.ROOT / 'design/templates', root / 'design/templates')
            shutil.copy2(apply.ROOT / 'design/design.json', root / 'design/design.json')
            seed_defaults(root)
            apply.apply(root)
            for name in ('config.rasi', 'powermenu.rasi'):
                result = subprocess.run(['rofi', '-no-config', '-theme', str(root / 'rofi' / name), '-dump-theme'], capture_output=True, text=True, timeout=5)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertNotIn('Failed to parse', result.stderr, name)

    def test_apply_is_repeatable_and_preserves_lock_and_login(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            shutil.copytree(apply.ROOT / 'design/templates', root / 'design/templates')
            shutil.copy2(apply.ROOT / 'design/design.json', root / 'design/design.json')
            for name in ('hypr/hyprlock.conf', 'sddm/theme.conf'):
                path = root / name; path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('keep my original appearance')
            apply.apply(root)
            first = {p.relative_to(root): p.read_bytes() for p in root.rglob('*') if p.is_file()}
            apply.apply(root)
            second = {p.relative_to(root): p.read_bytes() for p in root.rglob('*') if p.is_file()}
            self.assertEqual(first, second)
            self.assertEqual((root / 'hypr/hyprlock.conf').read_text(), 'keep my original appearance')
            self.assertEqual((root / 'sddm/theme.conf').read_text(), 'keep my original appearance')
            data = json.loads((root / 'design/design.json').read_text())
            data['colors']['accent1'] = '#123456'
            (root / 'design/design.json').write_text(json.dumps(data))
            apply.apply(root)
            for name in ('waybar/style.css', 'nwg-drawer/drawer.css', 'nwg-dock-hyprland/style.css', 'design/swaync.css', 'design/settings.css', 'design/osd.css', 'rofi/colors.rasi', 'qt6ct/colors/dark-floral.conf'):
                self.assertIn('#123456', (root / name).read_text(), name)

    def load_theme_switch(self):
        loader = importlib.machinery.SourceFileLoader('theme_switch', str(apply.ROOT / 'themes/theme-switch'))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        module = importlib.util.module_from_spec(spec)
        loader.exec_module(module)
        return module

    def run_theme_switch(self, module, transition):
        from contextlib import ExitStack
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with ExitStack() as stack:
                stack.enter_context(patch.multiple(module, THEMES_DIR=root, CURRENT_FILE=root / '.current'))
                stack.enter_context(patch.object(module, 'get_available_themes', return_value=['test']))
                stack.enter_context(patch.object(module, 'get_theme_meta', return_value={'name': 'Test'}))
                # The fade wraps the whole switch; what each step does is tested on its own.
                stack.enter_context(patch.object(module, 'apply_theme_parts'))
                start = stack.enter_context(patch.object(module, 'start_transition', return_value='veil'))
                finish = stack.enter_context(patch.object(module, 'finish_transition'))
                module.apply_theme('test', transition)
                return start, finish

    def test_theme_switch_fades_under_a_veil_and_always_lifts_it(self):
        module = self.load_theme_switch()
        start, finish = self.run_theme_switch(module, True)
        start.assert_called_once_with('test')
        finish.assert_called_once_with('veil')
        # Login restore and --no-transition switch instantly.
        start, finish = self.run_theme_switch(module, False)
        start.assert_not_called()
        finish.assert_called_once_with(None)

    def test_transition_is_skipped_outside_hyprland(self):
        module = self.load_theme_switch()
        with patch.dict('os.environ', {'WAYLAND_DISPLAY': '', 'HYPRLAND_INSTANCE_SIGNATURE': ''}), \
             patch.object(module.subprocess, 'Popen') as popen:
            self.assertIsNone(module.start_transition('test'))
            popen.assert_not_called()

    def test_lock_screen_follows_theme_only_while_unedited(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            root = home / '.config'
            shutil.copytree(apply.ROOT / 'design/templates', root / 'design/templates')
            shutil.copy2(apply.ROOT / 'design/design.json', root / 'design/design.json')
            stub = root / 'desktop/defaults/hypr/hyprlock.conf'
            stub.parent.mkdir(parents=True)
            shutil.copy2(apply.ROOT / 'desktop/defaults/hypr/hyprlock.conf', stub)
            # Only the shipped files: a personal wallpaper in the theme folder would win.
            shutil.copytree(apply.ROOT / 'themes/sportcar', root / 'themes/sportcar',
                            ignore=shutil.ignore_patterns('*.png', '*.jpg', '*.jpeg', '*.webp'))
            (root / 'themes/.current').write_text('sportcar')
            (root / 'wallpapers').mkdir()
            (root / 'wallpapers/sportcar.png').write_bytes(b'png')
            lock = root / 'hypr/hyprlock.conf'
            lock.parent.mkdir()
            # An old shipped lock screen, as seeded on an existing machine (home paths expanded).
            old = 'background {\n    path = ~/.config/themes/sportcar/wallpaper.png\n}\n'
            lock.write_text(old.replace('~/', f'{home}/'))
            digest = apply.hashlib.sha256(old.strip().encode()).hexdigest()[:16]
            with patch.object(apply, 'SHIPPED_HYPRLOCK', apply.SHIPPED_HYPRLOCK | {digest}):
                apply.apply(root)
            self.assertEqual(lock.read_text(), stub.read_text())
            generated = (root / 'design/hyprlock.conf').read_text()
            self.assertIn('color = rgba(202, 164, 102, 1.0)', generated)
            self.assertIn(f'path = {root / "wallpapers/sportcar.png"}', generated)
            self.assertIn('$USER', generated)
            self.assertIn('foreground="##', generated)
            self.assertNotIn('$rgb', generated)
            # An edited lock screen is the user's own and stays untouched.
            lock.write_text(old + 'label { text = mine }\n')
            with patch.object(apply, 'SHIPPED_HYPRLOCK', apply.SHIPPED_HYPRLOCK | {digest}):
                apply.apply(root)
            self.assertIn('mine', lock.read_text())

if __name__ == '__main__':
    unittest.main()
