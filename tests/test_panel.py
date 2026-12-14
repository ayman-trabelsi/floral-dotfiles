import calendar
from datetime import date
import importlib.util
import json
from pathlib import Path
import shlex
import sys
import unittest
import tempfile
from unittest.mock import patch

# Settings has its own panel.py, and cheatsheet.py puts hypr/settings first on sys.path,
# so a bare `import panel` can pick the wrong one depending on test order. Load the
# notification panel by path and register it as `panel` for the patches below.
_PANEL = (Path(__file__).resolve().parents[1] / 'dotfiles/.config') / 'swaync/panel.py'
_spec = importlib.util.spec_from_file_location('panel', _PANEL)
panel = importlib.util.module_from_spec(_spec)
sys.modules['panel'] = panel
_spec.loader.exec_module(panel)

build_view, shift_month = panel.build_view, panel.shift_month

BASE = json.loads(((Path(__file__).resolve().parents[1] / 'dotfiles/.config')/'desktop/defaults/swaync/right.json').read_text())

class PanelTests(unittest.TestCase):
    def test_month_navigation_crosses_years(self):
        self.assertEqual(shift_month(date(2026, 12, 31), 1), date(2027, 1, 1))
        self.assertEqual(shift_month(date(2026, 1, 31), -1), date(2025, 12, 1))

    def test_two_column_dropdown_keeps_only_live_notifications_in_swaync(self):
        c=build_view(BASE,'calendar',date(2026,11,1),date(2026,11,27))
        self.assertEqual(c['control-center-width'],434)
        self.assertEqual(c['control-center-height'],580)
        self.assertEqual(c['widgets'],['title','mpris','notifications'])
        self.assertTrue(c['widget-config']['notifications']['vexpand'])
        self.assertNotIn('buttons-grid#calendar',c['widget-config'])

    def test_center_view_shares_the_native_notification_widget(self):
        c=build_view(BASE,'calendar',date(2026,11,1),date(2026,11,27))
        self.assertEqual(c['control-center-positionX'],'center')
        self.assertEqual(c['widgets'].count('notifications'),1)
        # The Silent toggle replaces the separate Do Not Disturb row.
        self.assertNotIn('dnd',c['widgets'])
        self.assertNotIn('volume',c['widgets'])
        # Popups sit at the top right under the bell since 1.17.0; the panel stays centered.
        self.assertEqual(c['positionX'],'right')

    def test_quick_settings_hold_all_toggles_backed_by_quick_sh(self):
        actions=panel.quick_settings_toggles(BASE)
        names=[]
        for action in actions:
            self.assertEqual(action['type'],'toggle')
            command=shlex.split(action['command'])
            self.assertTrue(command[0].endswith('swaync/quick.sh'))
            self.assertEqual(shlex.split(action['update-command']),command+['status'])
            names.append(command[1])
        self.assertEqual(names,['wifi','bt','night','awake','dnd'])
        script=(Path(panel.__file__).with_name('quick.sh')).read_text()
        for name in names:self.assertIn(f'\n  {name})',script)

    def test_dropdown_has_no_toggles(self):
        c=build_view(BASE,'calendar',date(2026,11,1),date(2026,11,27))
        self.assertFalse(any(w.startswith('buttons-grid') for w in c['widgets']))

    def test_personal_silent_toggle_is_not_added_twice(self):
        base=json.loads(json.dumps(BASE))
        base['widget-config']['buttons-grid']['actions'].append({'command':'~/.config/swaync/quick.sh dnd'})
        names=[panel.toggle_name(a) for a in panel.quick_settings_toggles(base)]
        self.assertEqual(names.count('dnd'),1)

    def test_media_card_hides_when_nothing_plays_and_groups_stay_on(self):
        c=build_view(BASE,'calendar',date(2026,11,1),date(2026,11,27))
        self.assertTrue(c['widget-config']['mpris']['autohide'])
        self.assertTrue(c['notification-grouping'])

    def test_personal_motion_is_kept(self):
        mine=json.loads(json.dumps(BASE))
        mine['transition-time']=90
        c=build_view(mine,'calendar',date(2026,11,1),date(2026,11,27))
        self.assertEqual(c['transition-time'],90)

    def test_shipped_motion_follows_the_design_token(self):
        with patch.object(panel,'motion_ms',return_value=300):
            c=build_view(BASE,'calendar',date(2026,11,1),date(2026,11,27))
        self.assertEqual(c['transition-time'],300)
        self.assertEqual(panel.motion_ms()%2,0)

    def test_notification_view_rejects_right_quick_settings(self):
        with self.assertRaises(ValueError):
            build_view(BASE,'right',date.today(),date.today())

    def test_building_views_does_not_mutate_base_configuration(self):
        before=json.dumps(BASE,sort_keys=True)
        for mode in ('calendar',):build_view(BASE,mode,date(2026,11,1),date(2026,11,27))
        self.assertEqual(json.dumps(BASE,sort_keys=True),before)

    def test_startup_rebuilds_calendar_without_contacting_dbus(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            (root/'right.json').write_text(json.dumps(BASE))
            runtime=root/'runtime';runtime.mkdir()
            (runtime/'state.json').write_text('invalid state')
            with patch.object(panel,'ROOT',root), patch.object(panel,'runtime_directory',return_value=runtime), patch.object(panel,'call') as calls:
                panel.run('prepare')
            self.assertFalse(calls.called)
            self.assertEqual(json.loads((root/'config.json').read_text())['control-center-positionX'],'center')
            self.assertEqual(json.loads((runtime/'state.json').read_text())['mode'],'calendar')
            self.assertEqual((root/'config.json').stat().st_mode & 0o777,0o600)

    def test_failed_reload_restores_previous_active_configuration(self):
        from gi.repository import Gio
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);runtime=root/'runtime';runtime.mkdir()
            (root/'right.json').write_text(json.dumps(BASE))
            (root/'config.json').write_text(json.dumps(BASE))
            calls=[]
            def fake_call(proxy,method,value=None):
                calls.append(method)
                if method=='GetVisibility':return (False,)
                if method=='ReloadConfig' and calls.count(method)==1:raise RuntimeError('test reload failure')
                return ()
            with patch.object(panel,'ROOT',root), patch.object(panel,'runtime_directory',return_value=runtime), patch.object(Gio.DBusProxy,'new_for_bus_sync',return_value=object()), patch.object(panel,'call',side_effect=fake_call):
                with self.assertRaisesRegex(RuntimeError,'test reload failure'):panel.run('calendar')
            self.assertEqual(json.loads((root/'config.json').read_text()),BASE)
            self.assertFalse((runtime/'state.json').exists())

    def test_broken_options_never_stop_swaync_from_starting(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            (root/'right.json').write_text('{broken')
            runtime=root/'runtime';runtime.mkdir()
            with patch.object(panel,'ROOT',root), patch.object(panel,'runtime_directory',return_value=runtime):
                panel.run('prepare')
                with self.assertRaises(ValueError):
                    panel.notification_options('calendar')
            self.assertEqual(json.loads((root/'config.json').read_text())['control-center-positionX'],'center')

    def test_unknown_mode_is_rejected(self):
        with self.assertRaises(ValueError):build_view(BASE,'invalid',date.today(),date.today())

if __name__=='__main__':unittest.main()
