from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import session

ROOT = Path(__file__).resolve().parents[1] / 'dotfiles/.config'


class PowerMenuTests(unittest.TestCase):
    def test_every_action_has_a_unique_key_and_a_command(self):
        keys = [spec[2] for spec in session.ACTIONS]
        self.assertEqual(len(keys), len(set(keys)))
        for action, *_ in session.ACTIONS:
            self.assertTrue(session.command(action))
        with self.assertRaises(ValueError):
            session.command('format-disk')

    def test_only_session_ending_actions_count_down(self):
        asks = {spec[0] for spec in session.ACTIONS if spec[4]}
        self.assertEqual(asks, {'logout', 'reboot', 'poweroff'})
        self.assertTrue(all(spec[5] for spec in session.ACTIONS if spec[4]))
        self.assertGreater(session.COUNTDOWN, 0)

    def test_shut_down_and_restart_run_systemctl_and_report_a_refusal(self):
        with tempfile.TemporaryDirectory() as folder:
            log = Path(folder, 'log')
            for name, body in (('systemctl', 'echo "Operation inhibited" >&2; exit 1'),
                               ('notify-send', f'echo "$@" >> {log}')):
                Path(folder, name).write_text(f'#!/bin/sh\n{body}\n')
                Path(folder, name).chmod(0o755)
            import os
            import subprocess
            env = dict(os.environ, PATH=f'{folder}:{os.environ["PATH"]}')
            subprocess.run(session.command('poweroff'), env=env, check=True)
            self.assertIn('Shut down failed', log.read_text())
            self.assertIn('Operation inhibited', log.read_text())

    def test_choosing_an_action_runs_it_before_the_menu_quits(self):
        # Destroying the last window ends a Gtk.Application, so act() must hold it.
        source = (ROOT / 'hypr/powermenu/powermenu.py').read_text()
        act = source[source.index('    def act('):source.index('    def close(')]
        self.assertLess(act.index('self.hold()'), act.index('self.close()'))
        self.assertIn('session.run(action)', act)
        self.assertIn('self.release()', act)

    def test_sleep_goes_through_the_floral_suspend_script(self):
        self.assertTrue(session.command('sleep')[0].endswith('hypr/scripts/suspend.sh'))
        self.assertTrue((ROOT / 'hypr/scripts/suspend.sh').is_file())

    def test_uptime_text(self):
        with tempfile.TemporaryDirectory() as temp:
            proc = Path(temp) / 'uptime'
            proc.write_text('11640.2 100.0\n')
            self.assertEqual(session.uptime(proc), 'Up 3 h 14 min')
            proc.write_text('300 1\n')
            self.assertEqual(session.uptime(proc), 'Up 5 min')
            proc.write_text('190000 1\n')
            self.assertEqual(session.uptime(proc), 'Up 2 d 4 h')
            proc.write_text('garbage')
            self.assertEqual(session.uptime(proc), '')

    def test_battery_text_reads_the_first_battery(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'AC').mkdir(); (root / 'AC/type').write_text('Mains\n')
            (root / 'BAT0').mkdir(); (root / 'BAT0/type').write_text('Battery\n')
            (root / 'BAT0/capacity').write_text('82\n')
            self.assertEqual(session.battery(root), 'Battery 82%')
            self.assertEqual(session.battery(root / 'missing'), '')

    def test_summary_skips_empty_parts(self):
        self.assertEqual(session.summary(['Up 5 min', '', '2 apps open']), 'Up 5 min · 2 apps open')

    def test_super_escape_opens_it_through_the_session_script(self):
        script = (ROOT / 'hypr/scripts/wlogout.sh').read_text()
        self.assertIn('hypr/powermenu/powermenu.py', script)
        self.assertIn('rofi -dmenu', script)  # fallback stays
        self.assertIn('SUPER + ESCAPE', (ROOT / 'hypr/modules/keybinds.lua').read_text())

    def test_style_comes_from_the_design_templates(self):
        template = (ROOT / 'design/templates/powermenu.css').read_text()
        self.assertIn('${power_rise}', template)
        apply = (ROOT / 'design/apply.py').read_text()
        self.assertIn("write('design/powermenu.css'", apply)
        self.assertIn('floral-power-menu', apply)


if __name__ == '__main__':
    unittest.main()
