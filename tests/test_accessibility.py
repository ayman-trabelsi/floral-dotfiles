"""Theme contrast targets and the desktop-wide text size."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = (Path(__file__).resolve().parents[1] / 'dotfiles/.config')
sys.path.insert(0, str(ROOT.parents[1] / '.github/scripts'))
contrast = __import__('check-contrast')


class ContrastTests(unittest.TestCase):
    def test_every_theme_meets_its_targets(self):
        self.assertEqual(contrast.problems(), [])

    def test_known_ratios(self):
        self.assertAlmostEqual(contrast.ratio('#000000', '#ffffff'), 21.0, places=2)
        self.assertAlmostEqual(contrast.ratio('#777777', '#ffffff'), 4.48, places=2)


class TextScaleTests(unittest.TestCase):
    def test_scale_reaches_gtk_rofi_and_terminal(self):
        with tempfile.TemporaryDirectory() as folder:
            subprocess.run(['git', 'clone', '-q', str(ROOT.parents[1]), str(Path(folder) / 'repo')], check=True)
            root = Path(folder) / 'repo/dotfiles/.config'
            for path in ('design', 'themes', 'desktop'):
                shutil.copytree(ROOT / path, root / path, dirs_exist_ok=True)
            env = {'HOME': folder, 'PATH': '/usr/bin:/bin', 'PYTHONDONTWRITEBYTECODE': '1'}
            subprocess.run([sys.executable, '-c', 'import sys; sys.path.insert(0, "desktop"); '
                            'from defaults import seed_defaults; seed_defaults(".")'], cwd=root, check=True, env=env)
            (root / 'themes/.current').write_text('dark-floral\n')
            (root / 'dark-floral').mkdir()
            (root / 'dark-floral/design.json').write_text(json.dumps({'text_scale': 1.25}))
            subprocess.run([sys.executable, 'design/apply.py', '--no-reload'], cwd=root, check=True, env=env,
                           capture_output=True)
            self.assertIn('Noto Sans 12.5', (root / 'design/rofi.rasi').read_text())
            self.assertIn('font_size 15', (root / 'design/kitty.conf').read_text())
            (root / 'dark-floral/design.json').write_text(json.dumps({'text_scale': 5}))
            failed = subprocess.run([sys.executable, 'design/apply.py', '--no-reload'], cwd=root, env=env,
                                    capture_output=True, text=True)
            self.assertNotEqual(failed.returncode, 0)
