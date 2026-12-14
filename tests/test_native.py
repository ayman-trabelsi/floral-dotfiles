import unittest
import json
import os
from unittest.mock import patch
import native
from pathlib import Path
from tempfile import TemporaryDirectory
from native import monitor_lua, validate_displays, update_env, wallpaper_config

class NativeTests(unittest.TestCase):
    def test_monitor_strings_are_escaped(self):
        text=monitor_lua([{'output':'test"name','mode':'1920x1080@60','scale':1,'position':'-1920x0','transform':0,'disabled':False,'mirror':''}])
        self.assertIn('test\\"name',text)
        self.assertIn('position = "-1920x0"',text)
    def test_cannot_turn_off_every_display(self):
        with self.assertRaises(ValueError):validate_displays([{'output':'one','disabled':True}])
    def test_invalid_scale_and_mirror_are_rejected(self):
        base={'output':'one','disabled':False,'mode':'1920x1080@60','scale':0,'position':'0x0','transform':0,'mirror':''}
        with self.assertRaises(ValueError):validate_displays([base])
        base['scale']=1;base['mirror']='one'
        with self.assertRaises(ValueError):validate_displays([base])
    def test_env_update_preserves_other_preferences_and_quotes(self):
        with TemporaryDirectory() as d:
            p=Path(d)/'env';p.write_text('export OTHER=keep\nexport GTK_THEME=old\n')
            update_env({'GTK_THEME':'new dark','XCURSOR_SIZE':'28'},p)
            self.assertIn('export OTHER=keep',p.read_text())
            self.assertEqual(p.read_text().count('export GTK_THEME='),1)
            self.assertIn("GTK_THEME='new dark'",p.read_text())
    def test_wallpaper_rejects_config_delimiters(self):
        with self.assertRaises(ValueError):wallpaper_config('/tmp/a\nfile.png','cover')
        self.assertIn('fit_mode = contain',wallpaper_config('/tmp/a file.png','contain'))

class DisplayGuardTests(unittest.TestCase):
    def transaction(self, keep=False):
        d=TemporaryDirectory();self.addCleanup(d.cleanup);folder=Path(d.name)
        before=[{'output':'eDP-1','disabled':False,'mode':'2560x1600@60','scale':1.25,'position':'0x0','transform':0,'mirror':''}]
        after=[dict(before[0],mode='1920x1080@60')]
        (folder/'request.json').write_text(json.dumps({'before':before,'after':after,'parent':os.getpid()}))
        target=folder/'monitors.lua';target.write_text('original')
        if keep:(folder/'keep').touch()
        return folder,target,before,after
    def test_timeout_restores_without_saving(self):
        folder,target,before,after=self.transaction()
        with patch.object(native,'apply_monitors') as apply, patch.object(native,'MONITORS',target):
            native.display_guard(folder,timeout=0)
        self.assertEqual([c.args[0] for c in apply.call_args_list],[after,before])
        self.assertEqual(target.read_text(),'original')
        self.assertEqual(json.loads((folder/'result.json').read_text())['status'],'reverted')
    def test_confirmation_saves_only_after_apply(self):
        folder,target,before,after=self.transaction(keep=True)
        with patch.object(native,'apply_monitors') as apply, patch.object(native,'MONITORS',target):
            native.display_guard(folder,timeout=1)
        self.assertEqual(apply.call_count,1)
        self.assertIn('1920x1080@60',target.read_text())
        self.assertEqual(json.loads((folder/'result.json').read_text())['status'],'kept')
    def test_apply_error_restores_and_reports(self):
        folder,target,before,after=self.transaction()
        with patch.object(native,'apply_monitors',side_effect=[RuntimeError('unsupported mode'),None]) as apply, patch.object(native,'MONITORS',target):
            native.display_guard(folder,timeout=0)
        self.assertEqual(apply.call_args.args[0],before)
        self.assertEqual(target.read_text(),'original')
        self.assertIn('unsupported mode',json.loads((folder/'result.json').read_text())['error'])

if __name__=='__main__':unittest.main()
