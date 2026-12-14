import copy
import json
from pathlib import Path
import tempfile
import unittest

import waybar_config
import migrate

ROOT = Path(__file__).resolve().parents[1] / 'dotfiles/.config'
SHIPPED = json.loads((ROOT / 'desktop/defaults/waybar/config').read_text())


def old_config():
    config = copy.deepcopy(SHIPPED)
    del config['group/status'], config['group/tray-area'], config['custom/recording'], config['custom/night-light']
    config['group/actions'] = {'orientation': 'horizontal', 'modules': list(waybar_config.OLD_ACTIONS)}
    config['modules-right'] = list(waybar_config.OLD_RIGHT)
    for group, children in waybar_config.DRAWERS.items():
        config[group]['drawer'] = {'transition-duration': 200, 'children-class': children,
                                   'transition-left-to-right': False}
    for (module, key), (old, _new) in waybar_config.TOOLTIPS.items():
        config[module][key] = old
    del config['temperature']['tooltip-format']
    return config


class TopBarTests(unittest.TestCase):
    def test_old_shipped_bar_becomes_the_new_islands(self):
        config = old_config()
        self.assertTrue(waybar_config.regroup(config))
        shipped = copy.deepcopy(SHIPPED)  # the recording dot and moon are added by update(), not regroup()
        del shipped['custom/recording'], shipped['custom/night-light']
        shipped['group/status']['modules'].remove('custom/recording')
        shipped['group/status']['modules'].remove('custom/night-light')
        shipped['modules-right'].remove('custom/ai')  # so is the AI assistants island
        self.assertEqual(config, shipped)
        self.assertFalse(waybar_config.regroup(config))  # idempotent

    def test_personal_changes_are_kept(self):
        config = old_config()
        config['group/actions']['modules'].remove('tray')
        config['battery']['tooltip-format'] = 'mine'
        config['group/hardware']['drawer']['transition-duration'] = 500
        waybar_config.regroup(config)
        self.assertIn('group/actions', config)
        self.assertNotIn('group/status', config)
        self.assertEqual(config['modules-right'], waybar_config.OLD_RIGHT)
        self.assertEqual(config['battery']['tooltip-format'], 'mine')
        self.assertEqual(config['group/hardware']['drawer']['transition-duration'], 500)
        self.assertNotIn('drawer', config['group/controls'])

    def test_every_module_is_still_on_the_bar(self):
        modules = set()
        for key in ('modules-left', 'modules-center', 'modules-right'):
            for name in SHIPPED[key]:
                modules.update(SHIPPED[name]['modules'] if name.startswith('group/') else [name])
        old = set(waybar_config.OLD_ACTIONS) | {'cpu', 'memory', 'temperature', 'custom/llama', 'pulseaudio',
                                                'backlight', 'bluetooth', 'custom/awake'}
        self.assertLessEqual(old, modules)

    def test_islands_show_everything_and_the_floating_clock_goes_back(self):
        config = copy.deepcopy(SHIPPED)
        config['clock']['format'] = waybar_config.FLOATING_CLOCK
        self.assertTrue(waybar_config.regroup(config))
        self.assertEqual(config, SHIPPED)
        for group in waybar_config.DRAWERS:
            self.assertNotIn('drawer', SHIPPED[group])

    def test_tooltips_are_valid_pango_markup(self):
        import re
        for (module, key), (_old, new) in waybar_config.TOOLTIPS.items():
            self.assertNotRegex(re.sub(r'&amp;', '', new), '&', (module, key))
            self.assertEqual(new.count('<b>'), new.count('</b>'))

    def test_migration_23_refreshes_the_bar_file(self):
        numbers = [number for number, _ in migrate.MIGRATIONS]
        self.assertIn(23, numbers)
        self.assertIs(dict(migrate.MIGRATIONS)[23], migrate.waybar_refresh)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / '.config'
            (root / 'waybar').mkdir(parents=True)
            (root / 'waybar/config').write_text(json.dumps(old_config()))
            self.assertTrue(waybar_config.update_file(root, sys_root=Path(temp)))
            self.assertIn('group/status', json.loads((root / 'waybar/config').read_text()))
            self.assertFalse(waybar_config.update_file(root, sys_root=Path(temp)))

    def test_new_groups_have_island_styles(self):
        css = (ROOT / 'design/templates/waybar.css').read_text()
        for name in ('#status', '#tray-area', '@keyframes bell-glow'):
            self.assertIn(name, css)



class NightLightIconTests(unittest.TestCase):
    def test_update_adds_the_moon_next_to_the_gamepad_once(self):
        config = copy.deepcopy(SHIPPED)
        del config['custom/night-light']
        config['group/status']['modules'].remove('custom/night-light')
        with tempfile.TemporaryDirectory() as home:
            waybar_config.update(config, Path(home), Path(home))
            waybar_config.update(config, Path(home), Path(home))
        modules = config['group/status']['modules']
        self.assertEqual(modules.count('custom/night-light'), 1)
        self.assertEqual(modules[modules.index('custom/gaming') + 1], 'custom/night-light')
        self.assertEqual(config['custom/night-light']['signal'], 11)
        self.assertIn((27, migrate.waybar_refresh), migrate.MIGRATIONS)

if __name__ == '__main__':
    unittest.main()
