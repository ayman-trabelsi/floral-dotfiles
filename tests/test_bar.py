"""Top bar position: edge, gap and screens (desktop/bar.py)."""
import copy
import json
from pathlib import Path
import tempfile
import unittest

import bar
import region

SHIPPED = Path(__file__).resolve().parents[1] / 'dotfiles/.config/desktop/defaults/waybar/config'


class BarTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / 'waybar').mkdir()
        self.config_path = self.root / 'waybar/config'
        self.shipped = json.loads(SHIPPED.read_text())
        self.config_path.write_text(json.dumps(self.shipped, indent=2))

    def config(self):
        return json.loads(self.config_path.read_text())

    def test_default_choice_keeps_the_shipped_bar(self):
        self.assertEqual(bar.load(self.root), bar.DEFAULT)
        config = copy.deepcopy(self.shipped)
        self.assertFalse(bar.shape(config, dict(bar.DEFAULT)))

    def test_bottom_moves_the_gap_and_popovers(self):
        self.assertTrue(bar.set_choice(self.root, edge='bottom'))
        config = self.config()
        self.assertEqual((config['position'], config['margin-bottom'], config['height']), ('bottom', 10, 40))
        self.assertNotIn('margin-top', config)
        self.assertEqual(bar.anchor(self.root), dict(edge='bottom', vertical='bottom', horizontal='right', offset=58))

    def test_side_bar_stacks_and_comes_back_unchanged(self):
        bar.set_choice(self.root, edge='left')
        config = self.config()
        self.assertEqual((config['position'], config['width'], config['margin-left']), ('left', 54, 10))
        self.assertNotIn('height', config)
        self.assertEqual(config['group/hardware']['orientation'], 'vertical')
        self.assertIn('\n', config['clock']['format'])
        self.assertEqual(config['cpu']['format'], '\U000f035b\n<span size="85%">{usage}%</span>')
        self.assertEqual(config['hyprland/workspaces']['format'], '{name}')
        self.assertEqual(config['custom/playerctl']['rotate'], 90)
        self.assertEqual(bar.anchor(self.root)['horizontal'], 'left')
        bar.set_choice(self.root, edge='right')  # side to side keeps the saved formats
        bar.set_choice(self.root, edge='top')
        self.assertEqual(self.config(), self.shipped)

    def test_side_bar_keeps_every_module_narrow(self):
        config = copy.deepcopy(self.shipped)
        config['pulseaudio']['format-muted'] = '\U000f075f Muted'
        config['hyprland/workspaces']['workspace-taskbar'] = dict(enable=True, orientation='horizontal')
        horizontal = copy.deepcopy(config)
        choice = dict(bar.DEFAULT, edge='left')
        bar.shape(config, choice)
        self.assertEqual(config['pulseaudio']['format-muted'], '\U000f075f')  # words go to the tooltip
        self.assertEqual(config['hyprland/workspaces']['workspace-taskbar']['orientation'], 'vertical')
        bar.shape(config, dict(choice, edge='top'))
        self.assertEqual(config, horizontal)

    def test_stack(self):
        self.assertEqual(bar.stack('\U000f0e7b'), '\U000f0e7b')
        self.assertEqual(bar.stack('X Off'), 'X')
        self.assertEqual(bar.stack('X {volume}%'), 'X\n<span size="85%">{volume}%</span>')

    def test_twelve_hour_clock_survives_a_trip_to_the_side(self):
        region.bar_clock(self.root, '12')
        bar.set_choice(self.root, edge='right')
        self.assertIn('{0:%I}', self.config()['clock']['format'])
        region.bar_clock(self.root, '24')
        self.assertIn('{0:%H}', self.config()['clock']['format'])
        bar.set_choice(self.root, edge='top')
        self.assertIn('{0:%H:%M}', self.config()['clock']['format'])

    def test_gap_and_screen(self):
        bar.set_choice(self.root, gap='none', output='eDP-1')
        config = self.config()
        self.assertEqual((config['margin-top'], config['margin-left'], config['output']), (0, 0, 'eDP-1'))
        bar.set_choice(self.root, output='all')
        self.assertNotIn('output', self.config())
        for bad in (dict(edge='middle'), dict(gap='huge'), dict(output='HDMI;rm')):
            with self.assertRaises(ValueError):
                bar.set_choice(self.root, **bad)

    def test_broken_or_missing_config_is_left_alone(self):
        self.config_path.write_text('{broken')
        self.assertFalse(bar.set_choice(self.root, edge='left'))
        self.assertEqual(self.config_path.read_text(), '{broken')
        self.assertEqual(bar.load(self.root)['edge'], 'left')  # the choice is still saved


if __name__ == '__main__':
    unittest.main()


class LayoutTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / 'waybar').mkdir()
        self.path = self.root / 'waybar/config'
        self.shipped = json.loads(SHIPPED.read_text())
        self.shipped['custom/mine'] = {'exec': 'echo hi'}
        self.shipped['modules-right'] = self.shipped['modules-right'] + ['custom/mine']
        self.path.write_text(json.dumps(self.shipped))

    def config(self):
        return json.loads(self.path.read_text())

    def test_every_layout_round_trips_to_your_own_bar(self):
        for name in bar.LAYOUTS:
            with self.subTest(layout=name):
                bar.set_choice(self.root, layout=name)
                config = self.config()
                if name != 'islands':
                    self.assertEqual(config['name'], 'floral-' + name)
                self.assertEqual(config['custom/mine'], {'exec': 'echo hi'})  # module settings stay
                bar.set_choice(self.root, layout='islands')
                self.assertEqual(self.config(), self.shipped)
                self.assertEqual(bar.load(self.root)['edge'], 'top')

    def test_layouts_that_pick_modules_and_places(self):
        bar.set_choice(self.root, layout='minimal')
        self.assertEqual(self.config()['modules-left'], ['hyprland/workspaces'])
        bar.set_choice(self.root, layout='workstation')  # one picked layout to another keeps your own saved
        self.assertIn('hyprland/window', self.config())
        bar.set_choice(self.root, layout='solid')
        self.assertEqual(self.config()['modules-right'], self.shipped['modules-right'])
        self.assertEqual(bar.load(self.root)['gap'], 'none')
        bar.set_choice(self.root, layout='sidebar')
        self.assertEqual((bar.load(self.root)['edge'], self.config()['position']), ('left', 'left'))
        bar.set_choice(self.root, layout='pill')
        self.assertEqual((bar.load(self.root)['edge'], bar.load(self.root)['gap']), ('top', 'small'))
        with self.assertRaises(ValueError):
            bar.set_choice(self.root, layout='fancy')
