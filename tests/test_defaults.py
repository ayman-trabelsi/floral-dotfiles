import json
from pathlib import Path
import tempfile
import unittest

from defaults import seed_defaults
import os
import subprocess


class DefaultsTests(unittest.TestCase):
    def test_seed_preserves_customizations_and_is_repeatable(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / 'desktop/defaults/app'
            source.mkdir(parents=True)
            (source / 'prefs').write_text('shipped')
            (source / 'missing').write_text('new default')
            (root / 'app').mkdir()
            (root / 'app/prefs').write_text('my settings')
            self.assertEqual(seed_defaults(root), ['app/missing'])
            self.assertEqual((root / 'app/prefs').read_text(), 'my settings')
            self.assertEqual(seed_defaults(root), [])

    def test_seed_refuses_to_write_through_symlink_directory(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'desktop/defaults/app').mkdir(parents=True)
            (root / 'desktop/defaults/app/prefs').write_text('default')
            (root / 'outside').mkdir()
            (root / 'app').symlink_to(root / 'outside', target_is_directory=True)
            with self.assertRaises(ValueError):
                seed_defaults(root)
            self.assertFalse((root / 'outside/prefs').exists())


class PrivacyDefaultsTests(unittest.TestCase):
    def test_templates_expand_for_installing_home_without_overwriting_local_files(self):
        with tempfile.TemporaryDirectory(prefix='desktop home ') as folder:
            root = Path(folder)/'.config'
            template = root/'desktop/defaults/app'
            template.mkdir(parents=True)
            (template/'prefs').write_text('path=@HOME@/.config/app')
            seed_defaults(root)
            self.assertEqual((root/'app/prefs').read_text(), 'path='+str(root.parent)+'/.config/app')
            (root/'app/prefs').write_text('my original preferences')
            seed_defaults(root)
            self.assertEqual((root/'app/prefs').read_text(), 'my original preferences')

    def test_fresh_defaults_generate_neutral_wallpaper_and_keep_existing_art(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root/'desktop/defaults').mkdir(parents=True)
            seed_defaults(root)
            wallpaper = root/'themes/default/wallpaper.png'
            self.assertTrue(wallpaper.read_bytes().startswith(b'\x89PNG\r\n\x1a\n'))
            wallpaper.write_bytes(b'personal replacement')
            seed_defaults(root)
            self.assertEqual(wallpaper.read_bytes(), b'personal replacement')

    def test_fastfetch_falls_back_when_personal_art_is_absent(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            script=(Path(__file__).resolve().parents[1] / 'dotfiles/.config')/'fastfetch/adaptive.sh'
            (root/'adaptive.sh').write_bytes(script.read_bytes())
            binary=root/'bin'; binary.mkdir()
            (binary/'tput').write_text('#!/bin/sh\ncase "$1" in cols) echo 100;; *) echo 24;; esac\n')
            (binary/'fastfetch').write_text('#!/bin/sh\nprintf "%s\\n" "$@"\n')
            for p in binary.iterdir():p.chmod(0o755)
            result=subprocess.run(['bash',str(root/'adaptive.sh')], env=dict(os.environ,PATH=str(binary)+':'+os.environ['PATH'],FASTFETCH_MODE='text'),capture_output=True,text=True,check=True)
            self.assertNotIn('dark-floral.txt',result.stdout)
            # The fallback is Fastfetch's built-in Arch logo.
            self.assertIn('--logo-type\nbuiltin\n--logo\narch\n',result.stdout)
