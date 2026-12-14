import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / 'dotfiles/.config'
sys.path.insert(0, str(ROOT / 'desktop'))
import icons  # noqa: E402
import motion  # noqa: E402

TOKENS = json.loads((ROOT / 'design/design.json').read_text())


class MotionTests(unittest.TestCase):
    def test_default_choice_and_saving(self):
        with tempfile.TemporaryDirectory() as root:
            self.assertEqual(motion.load(root), {'workspaces': 'slide', 'windows': 'pop'})
            motion.save(root, workspaces='vertical')
            self.assertEqual(motion.load(root)['workspaces'], 'vertical')
            with self.assertRaises(ValueError):
                motion.save(root, windows='spin')

    def test_broken_file_falls_back(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / motion.SETTINGS
            path.parent.mkdir(parents=True)
            path.write_text('{"workspaces": "warp"')
            self.assertEqual(motion.load(root), motion.DEFAULT)
            path.write_text('{"workspaces": "warp", "windows": "fade"}')
            self.assertEqual(motion.load(root), {'workspaces': 'slide', 'windows': 'fade'})

    def test_lua_has_curves_speeds_and_styles(self):
        text = motion.lua(TOKENS, {'workspaces': 'vertical', 'windows': 'pop'})
        for name in ('floralStandard', 'floralEmphasized', 'floralExit', 'floralOvershoot'):
            self.assertIn(f'hl.curve("{name}"', text)
        self.assertIn('emphasized = 3.2', text)
        self.assertIn('overshoot = 3.8', text)
        self.assertIn('workspaces = "slidevert"', text)
        self.assertIn('windows = "popin 87%"', text)
        self.assertIn('{0.34, 1.56}, {0.64, 1}', text)

    def test_css_values(self):
        values = motion.css(TOKENS)
        self.assertEqual(values['motion_emphasized'], '320ms cubic-bezier(0.2, 0, 0, 1)')
        self.assertEqual(values['motion_exit_ms'], 140)
        self.assertNotIn('motion_standard', values)

    def test_bad_tokens_fall_back(self):
        values = motion.css({'motion_emphasized_ms': 'soon', 'motion_emphasized_easing': 'ease'})
        self.assertEqual(values['motion_emphasized'], '320ms cubic-bezier(0.2, 0, 0, 1)')

    def test_zero_durations_keep_a_valid_speed(self):
        tokens = {key: 0 for key in ('transition_ms', 'motion_emphasized_ms', 'motion_exit_ms', 'motion_overshoot_ms')}
        self.assertIn('standard = 0.1', motion.lua(tokens, motion.DEFAULT))
        self.assertEqual(motion.css(tokens)['motion_overshoot_ms'], 0)

    def test_animations_module_loads_the_generated_file(self):
        text = (ROOT / 'hypr/modules/animations.lua').read_text()
        self.assertIn('/.config/design/motion.lua', text)
        self.assertIn('style = m.workspaces', text)


class IconTests(unittest.TestCase):
    def test_wifi_levels(self):
        self.assertEqual(icons.wifi(0), icons.WIFI[0])
        self.assertEqual(icons.wifi(100), icons.WIFI[-1])
        self.assertEqual(icons.wifi(55), icons.WIFI[2])
        self.assertEqual(icons.wifi(-5), icons.WIFI[0])

    def test_volume_and_headphones(self):
        self.assertEqual(icons.volume(80), icons.VOLUME['high'])
        self.assertEqual(icons.volume(10, muted=True), icons.VOLUME['muted'])
        self.assertEqual(icons.volume(50, device='Sony WH-1000XM4 Headphones'), icons.HEADPHONES['on'])
        self.assertEqual(icons.volume(50, True, 'USB Headset'), icons.HEADPHONES['muted'])

    def test_bar_defaults_use_the_shared_glyphs(self):
        config = json.loads((ROOT / 'desktop/defaults/waybar/config').read_text())
        self.assertEqual(config['network']['format-icons'], icons.WIFI)
        self.assertEqual(config['battery']['format-icons'], icons.BATTERY)

    def test_old_wifi_glyph_is_upgraded(self):
        import waybar_config
        config = {'network': {'format-wifi': icons.WIFI[-1]}}
        self.assertTrue(waybar_config.update(config, Path('/tmp')))
        self.assertEqual(config['network']['format-wifi'], '{icon}')
        mine = {'network': {'format-wifi': '{essid}'}}
        waybar_config.update(mine, Path('/tmp'))
        self.assertEqual(mine['network']['format-wifi'], '{essid}')


if __name__ == '__main__':
    unittest.main()
