"""Machine profile, GPU detection, battery saver script and migration 5."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import machine
import migrate

ROOT = (Path(__file__).resolve().parents[1] / 'dotfiles/.config')


def fake_sys(root, supplies=(), cards=()):
    for name, kind, scope, status in supplies:
        folder = root / 'class/power_supply' / name
        folder.mkdir(parents=True)
        (folder / 'type').write_text(kind + '\n')
        (folder / 'status').write_text(status + '\n')
        if scope:
            (folder / 'scope').write_text(scope + '\n')
    for name, vendor in cards:
        (root / 'class/drm' / name / 'device').mkdir(parents=True)
        (root / 'class/drm' / name / 'device/vendor').write_text(vendor + '\n')


class MachineTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def test_laptop_needs_a_system_battery(self):
        fake_sys(self.root, supplies=[('hidpp_battery_0', 'Battery', 'Device', 'Discharging'),
                                      ('AC', 'Mains', '', '')])
        self.assertEqual(machine.detected_profile(self.root), 'desktop')
        fake_sys(self.root, supplies=[('BAT0', 'Battery', '', 'Discharging')])
        self.assertEqual(machine.detected_profile(self.root), 'laptop')

    def test_gpu_vendors_skip_connectors(self):
        fake_sys(self.root, cards=[('card0', '0x8086'), ('card1', '0x10de'), ('card1-HDMI-A-1', '0x0')])
        self.assertEqual(machine.gpus(self.root), {'intel', 'nvidia'})

    def test_nvidia_env_only_for_nvidia_only_machines_and_never_twice(self):
        self.assertEqual(machine.gpu_env('export A=1\n', {'intel', 'nvidia'}), 'export A=1\n')
        added = machine.gpu_env('export A=1\n', {'nvidia'})
        self.assertIn('LIBVA_DRIVER_NAME=nvidia', added)
        self.assertEqual(machine.gpu_env(added, {'nvidia'}), added)

    def test_profile_round_trip(self):
        env = {'XDG_STATE_HOME': str(self.root)}
        self.assertIsNone(machine.chosen_profile(env))
        machine.set_profile('desktop', env)
        self.assertEqual(machine.chosen_profile(env), 'desktop')
        machine.set_profile('auto', env)
        self.assertIsNone(machine.chosen_profile(env))
        with self.assertRaises(ValueError):
            machine.set_profile('server', env)


class PowerModeTests(unittest.TestCase):
    def run_script(self, *args):
        env = dict(os.environ, XDG_STATE_HOME=self.state, XDG_RUNTIME_DIR=self.state, PATH='/usr/bin:/bin')
        env.pop('HYPRLAND_INSTANCE_SIGNATURE', None)
        return subprocess.run(['bash', str(ROOT / 'hypr/scripts/power_mode.sh'), *args],
                              capture_output=True, text=True, env=env)

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.state = folder.name

    def test_modes(self):
        self.assertIn('mode=auto', self.run_script('status').stdout)
        self.run_script('on')
        self.assertEqual(self.run_script('status').stdout.strip(), 'mode=on active=yes')
        self.run_script('off')
        self.assertEqual(self.run_script('status').stdout.strip(), 'mode=off active=no')
        self.assertEqual(self.run_script('bogus').returncode, 2)

    def test_desktop_profile_is_never_on_battery(self):
        Path(self.state, 'floral').mkdir(exist_ok=True)
        Path(self.state, 'floral/profile').write_text('desktop\n')
        result = subprocess.run([str(ROOT / 'hypr/scripts/on_battery.sh')],
                                env=dict(os.environ, XDG_STATE_HOME=self.state))
        self.assertEqual(result.returncode, 1)


class GamingModeTests(unittest.TestCase):
    PROFILES = """#!/bin/sh
state="$(dirname "$0")/profile"
case "$1" in
  get) cat "$state" ;;
  set) echo "$2" > "$state" ;;
  list) printf '  performance:\n  balanced:\n  power-saver:\n' ;;
esac
"""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.runtime = Path(folder.name)
        self.bin = self.runtime / 'bin'
        self.bin.mkdir()
        for name, body in (('powerprofilesctl', self.PROFILES), ('systemd-inhibit', '#!/bin/sh\nexit 0\n'),
                           ('notify-send', '#!/bin/sh\nexit 0\n')):
            (self.bin / name).write_text(body)
            (self.bin / name).chmod(0o755)
        (self.bin / 'profile').write_text('balanced\n')

    def run_script(self, *args):
        env = dict(os.environ, XDG_RUNTIME_DIR=str(self.runtime), PATH=f'{self.bin}:/usr/bin:/bin')
        env.pop('HYPRLAND_INSTANCE_SIGNATURE', None)
        return subprocess.run(['bash', str(ROOT / 'hypr/scripts/gaming_mode.sh'), *args],
                              capture_output=True, text=True, env=env)

    def profile(self):
        return (self.bin / 'profile').read_text().strip()

    def test_toggle_sets_and_gives_back_the_profile(self):
        self.assertEqual(self.run_script('status').stdout.strip(), 'off')
        self.assertEqual(json.loads(self.run_script('json').stdout)['text'], '')
        self.run_script()
        self.assertEqual(self.run_script('status').stdout.strip(), 'on')
        self.assertEqual(json.loads(self.run_script('json').stdout)['class'], 'on')
        self.assertEqual(self.profile(), 'performance')
        self.run_script('on')  # already on: keeps the profile it remembered
        self.run_script()
        self.assertEqual(self.run_script('status').stdout.strip(), 'off')
        self.assertEqual(self.profile(), 'balanced')
        self.assertEqual(self.run_script('bogus').returncode, 2)

    def test_a_profile_picked_meanwhile_stays(self):
        self.run_script('on')
        (self.bin / 'profile').write_text('power-saver\n')
        self.run_script('off')
        self.assertEqual(self.profile(), 'power-saver')

    def test_waybar_gets_the_indicator_once(self):
        import waybar_config
        config = json.loads((ROOT / 'desktop/defaults/waybar/config').read_text())
        # A config from before the gaming indicator (and before the 2026-12 islands).
        del config['group/status'], config['group/tray-area'], config['custom/gaming'], config['custom/recording']
        config['group/actions'] = {'orientation': 'horizontal',
                                   'modules': [m for m in waybar_config.OLD_ACTIONS if m != 'custom/gaming']}
        config['modules-right'] = list(waybar_config.OLD_RIGHT)
        self.assertTrue(waybar_config.update(config, self.runtime / 'home', sys_root=self.runtime))
        self.assertEqual(config['group/status']['modules'][:2], ['custom/recording', 'custom/gaming'])
        self.assertEqual(config['custom/gaming'], waybar_config.GAMING)
        self.assertEqual(config['custom/recording'], waybar_config.RECORDING)
        self.assertFalse(waybar_config.update(config, self.runtime / 'home', sys_root=self.runtime))


class BatterySaverMigrationTests(unittest.TestCase):
    def test_appends_power_block_once(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'hypr').mkdir()
            (root / 'hypr/hyprland.lua').write_text('-- mine\n')
            (root / 'desktop/defaults/hypr').mkdir(parents=True)
            (root / 'desktop/defaults/hypr/hyprland.lua').write_text(
                (ROOT / 'desktop/defaults/hypr/hyprland.lua').read_text())
            migrate.battery_saver(root, systemctl=('true',))
            migrate.battery_saver(root, systemctl=('true',))
            text = (root / 'hypr/hyprland.lua').read_text()
            self.assertTrue(text.startswith('-- mine\n'))
            self.assertEqual(text.count('hypr/power.lua")'), 1)


class ModuleTests(unittest.TestCase):
    def setUp(self):
        import modules
        self.modules = modules
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.root = self.home / '.config'
        (self.root / 'waybar').mkdir(parents=True)
        (self.root / 'waybar/config').write_text('{"group/hardware": {"modules": ["cpu", "custom/llama"]}}')
        self.env = {'XDG_STATE_HOME': str(self.home / 'state')}

    def bar(self):
        import json
        return json.loads((self.root / 'waybar/config').read_text())['group/hardware']['modules']

    def test_detection_then_choice(self):
        self.assertFalse(self.modules.is_enabled('local-ai', self.home, self.env))
        self.assertEqual(self.modules.apply(self.root, self.home, self.env), ['waybar/config'])
        self.assertEqual(self.bar(), ['cpu'])
        self.modules.choose('local-ai', True, self.env)
        self.modules.apply(self.root, self.home, self.env)
        self.assertEqual(self.bar(), ['cpu', 'custom/llama'])
        self.assertEqual((self.root / 'llama.env').stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.modules.apply(self.root, self.home, self.env), [])
        self.modules.choose('local-ai', None, self.env)
        self.assertFalse(self.modules.is_enabled('local-ai', self.home, self.env))
        with self.assertRaises(ValueError):
            self.modules.choose('nope', True, self.env)
