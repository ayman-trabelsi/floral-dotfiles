"""Floral menu: the overlay's list comes from `floral menu --json` and runs by label."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

FLORAL = Path(__file__).resolve().parents[1] / 'dotfiles/.config/desktop/floral'


class FloralMenuTests(unittest.TestCase):
    def test_json_lists_unique_labels_grouped_with_settings_last(self):
        result = subprocess.run([sys.executable, str(FLORAL), 'menu', '--json'], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        actions = json.loads(result.stdout)
        labels = [a['label'] for a in actions]
        self.assertEqual(len(labels), len(set(labels)))
        self.assertEqual(actions[0]['group'], 'Modes')
        self.assertEqual(actions[-1]['group'], 'Settings')
        self.assertIn('Gaming mode: on or off', labels)
        self.assertIn('Night light: on or off', labels)
        self.assertIn('Screenshot of an area', labels)
        self.assertTrue(all(a['icon'] for a in actions))

    def test_help_groups_every_command(self):
        result = subprocess.run([sys.executable, str(FLORAL), '--help'], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        for heading in ('Desktop', 'Modes', 'System', 'Updates and backups', 'Setup'):
            self.assertIn(f'\n{heading}\n', result.stdout)
        self.assertNotIn('\nMore\n', result.stdout)  # every command has a heading
        self.assertIn('night-light', result.stdout)
        plain = subprocess.run([sys.executable, str(FLORAL)], capture_output=True, text=True)
        self.assertEqual((plain.returncode, plain.stdout), (0, result.stdout))

    def test_an_unknown_label_does_nothing(self):
        result = subprocess.run([sys.executable, str(FLORAL), 'menu', '--run', 'No such thing'],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)



class PickerTests(unittest.TestCase):
    def setUp(self):
        import importlib.util
        try:
            import gi
            gi.require_version('Gtk', '3.0')
        except (ImportError, ValueError):
            self.skipTest('GTK 3 is not available')
        spec = importlib.util.spec_from_file_location('floral_menu', FLORAL.parents[1] / 'hypr/menu/menu.py')
        self.menu = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.menu)

    def test_choices_with_and_without_icons(self):
        choices = self.menu.read_choices('media-playback-stop-symbolic\tStop server\n\nView logs\n')
        self.assertEqual([c['label'] for c in choices], ['Stop server', 'View logs'])
        self.assertEqual(choices[0]['icon'], 'media-playback-stop-symbolic')
        self.assertEqual(choices[1]['icon'], 'go-next-symbolic')
        self.assertEqual({c['group'] for c in choices}, {''})

    def test_nothing_to_choose_exits_1(self):
        import io
        self.assertEqual(self.menu.pick(['--pick'], io.StringIO('\n')), 1)

    def test_llama_menus_use_the_picker(self):
        script = (FLORAL.parents[1] / 'waybar/scripts/llama-ctl.sh').read_text()
        self.assertIn('"$picker" --pick', script)
        self.assertEqual(script.count('pick "'), 2)

if __name__ == '__main__':
    unittest.main()
