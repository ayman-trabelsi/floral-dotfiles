import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

spec=importlib.util.spec_from_file_location('dock_launch',(Path(__file__).resolve().parents[1] / 'dotfiles/.config')/'nwg-dock-hyprland/launch.py')
launch=importlib.util.module_from_spec(spec);spec.loader.exec_module(launch)

class LaunchTests(unittest.TestCase):
    def command(self, local):
        with TemporaryDirectory() as temp:
            root=Path(temp)/'nwg-dock-hyprland';root.mkdir()
            if local:
                binary=root/'.local/bin/nwg-dock-hyprland'
                binary.parent.mkdir(parents=True);binary.write_text('');binary.chmod(0o755)
            with patch.object(launch,'ROOT',root):
                return launch.command(),root

    def test_packaged_binary_is_fallback(self):
        args,_=self.command(False)
        self.assertEqual(args[0],'/usr/bin/nwg-dock-hyprland')

    def test_local_binary_preserves_auto_hide_and_white_launcher(self):
        args,root=self.command(True)
        self.assertEqual(args[0],str(root/'.local/bin/nwg-dock-hyprland'))
        self.assertIn('-d',args)
        self.assertEqual(args[args.index('-hd')+1],'100')
        self.assertEqual(args[args.index('-ico')+1],str(root/'menu-white.svg'))

    def test_dock_restart_spares_launched_apps(self):
        unit=((Path(__file__).resolve().parents[1] / 'dotfiles/.config')/'systemd/user/nwg-dock.service').read_text()
        self.assertIn('\nKillMode=process\n',unit)

drawer_spec=importlib.util.spec_from_file_location('drawer_launch',(Path(__file__).resolve().parents[1] / 'dotfiles/.config')/'hypr/scripts/launch-drawer.py')
drawer=importlib.util.module_from_spec(drawer_spec);drawer_spec.loader.exec_module(drawer)

class DrawerLaunchTests(unittest.TestCase):
    def flag(self,args,name):return args[args.index(name)+1]

    def test_sizes_come_from_design_tokens(self):
        args=drawer.command(1920,1080,drawer.tokens())
        shipped=__import__('json').loads(((Path(__file__).resolve().parents[1] / 'dotfiles/.config')/'design/design.json').read_text())
        self.assertEqual(self.flag(args,'-is'),str(shipped['launcher_icon_size']))
        self.assertEqual(self.flag(args,'-spacing'),str(shipped['launcher_spacing']))
        self.assertEqual(self.flag(args,'-c'),str(shipped['launcher_columns']))
        self.assertEqual(self.flag(args,'-ml'),str((1920-1040)//2))

    def test_personal_tokens_override_and_small_screens_keep_two_columns(self):
        with TemporaryDirectory() as temp:
            root=Path(temp)
            (root/'design').mkdir();(root/'design/design.json').write_text('{"launcher_icon_size": 40}')
            (root/'dark-floral').mkdir();(root/'dark-floral/design.json').write_text('{"launcher_icon_size": 64, "launcher_columns": true}')
            tokens=drawer.tokens(root)
        self.assertEqual(tokens['launcher_icon_size'],64)
        self.assertEqual(tokens['launcher_columns'],drawer.DEFAULTS['launcher_columns'])
        args=drawer.command(360,640,tokens)
        self.assertEqual(self.flag(args,'-c'),'2')
        self.assertEqual(self.flag(args,'-is'),'64')

    def test_icon_size_is_clamped(self):
        args=drawer.command(1920,1080,{**drawer.DEFAULTS,'launcher_icon_size':500})
        self.assertEqual(self.flag(args,'-is'),'96')

if __name__=='__main__':unittest.main()
