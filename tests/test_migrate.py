import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import migrate


class MigrationTests(unittest.TestCase):
    def test_migrations_are_recorded_once_and_keep_personal_files(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'desktop/defaults/app').mkdir(parents=True)
            (root / 'desktop/defaults/app/prefs').write_text('shipped')
            (root / 'app').mkdir()
            (root / 'app/prefs').write_text('my choices')
            with patch.object(migrate, 'MIGRATIONS', migrate.MIGRATIONS[:1]):
                self.assertEqual(migrate.apply_migrations(root), [1])
                self.assertEqual(migrate.apply_migrations(root), [])
            self.assertEqual((root / 'app/prefs').read_text(), 'my choices')

    def test_failed_migration_is_not_recorded_as_completed(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with patch.object(migrate, 'MIGRATIONS', ((1, lambda root: (_ for _ in ()).throw(ValueError('failure'))),)):
                with self.assertRaises(ValueError): migrate.apply_migrations(root)
            self.assertFalse((root / 'dark-floral/migrations.json').exists())

    def test_newer_migration_state_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'dark-floral').mkdir()
            (root / 'dark-floral/migrations.json').write_text(json.dumps({'completed': [1, 999]}))
            with self.assertRaises(ValueError): migrate.apply_migrations(root)


class DesktopRefreshTests(unittest.TestCase):
    OLD = '''hl.bind(mainMod .. " + D", hl.dsp.exec_cmd(menu))
hl.bind(mainMod .. " + SHIFT + X", hl.dsp.exec_cmd("hyprshot -m region"))
-- Special workspace (Scratchpad)
hl.on("hyprland.start", function()
    hl.exec_cmd("pgrep -x wl-paste || { wl-paste --type text --watch cliphist store & wl-paste --type image --watch cliphist store & }")
    hl.exec_cmd("pgrep -x nm-applet || nm-applet --indicator")
    hl.exec_cmd("hyprctl setcursor " .. (os.getenv("XCURSOR_THEME") or "oreo-black-cursor") .. " 24")
end)
'''

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / 'hypr').mkdir()
        (self.root / 'hypr/hyprland.lua').write_text(self.OLD)
        shipped = (Path(__file__).resolve().parents[1] / 'dotfiles/.config') / 'desktop/defaults/hypr/hyprland.lua'
        (self.root / 'desktop/defaults/hypr').mkdir(parents=True)
        (self.root / 'desktop/defaults/hypr/hyprland.lua').write_text(shipped.read_text())
        (self.root / 'hypr/modules').mkdir()
        (self.root / 'hypr/modules/keybinds.lua').write_text(
            ((Path(__file__).resolve().parents[1] / 'dotfiles/.config') / 'hypr/modules/keybinds.lua').read_text())
        (self.root / 'systemd/user').mkdir(parents=True)
        for unit in ('cliphist-text', 'cliphist-image', 'nm-applet'):
            (self.root / f'systemd/user/{unit}.service').write_text('[Unit]\n')

    def test_updates_binds_cursor_and_autostart_when_units_enable(self):
        migrate.desktop_refresh_2026_12(self.root, systemctl=('true',))
        text = (self.root / 'hypr/hyprland.lua').read_text()
        self.assertNotIn('" + D"', text)
        self.assertNotIn('SHIFT + X', text)
        self.assertIn('follow = false', text)
        self.assertIn('hl.gesture(', text)
        self.assertIn('or "Adwaita")', text)
        self.assertNotIn('cliphist store', text)
        self.assertNotIn('nm-applet --indicator', text)
        once = text
        migrate.desktop_refresh_2026_12(self.root, systemctl=('true',))
        self.assertEqual((self.root / 'hypr/hyprland.lua').read_text(), once)

    def test_keeps_autostart_lines_when_units_cannot_be_enabled(self):
        migrate.desktop_refresh_2026_12(self.root, systemctl=('false',))
        text = (self.root / 'hypr/hyprland.lua').read_text()
        self.assertIn('cliphist store', text)
        self.assertIn('nm-applet --indicator', text)
        self.assertIn('follow = false', text)


class PolkitSwitchTests(unittest.TestCase):
    LINE = '    hl.exec_cmd("pgrep -x polkit-kde-auth || /usr/lib/polkit-kde-authentication-agent-1 &")\n'

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / 'hypr').mkdir()
        (self.root / 'hypr/hyprland.lua').write_text('start\n' + self.LINE + 'end\n')
        self.units = self.root / 'units'
        self.units.mkdir()

    def test_waits_for_the_package(self):
        migrate.switch_polkit(self.root, systemctl=('true',), units=self.units)
        self.assertIn('polkit-kde', (self.root / 'hypr/hyprland.lua').read_text())

    def test_switches_once_enabled(self):
        (self.units / 'hyprpolkitagent.service').write_text('[Unit]\n')
        migrate.switch_polkit(self.root, systemctl=('false',), units=self.units)
        self.assertIn('polkit-kde', (self.root / 'hypr/hyprland.lua').read_text())
        migrate.switch_polkit(self.root, systemctl=('true',), units=self.units)
        self.assertEqual((self.root / 'hypr/hyprland.lua').read_text(), 'start\nend\n')


class KeyringAndDrivesTests(unittest.TestCase):
    def test_enables_only_units_that_exist(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            log = root / 'log'
            (root / 'systemd/user').mkdir(parents=True)
            (root / 'systemd/user/udiskie.service').write_text('[Unit]\n')
            script = root / 'systemctl'
            script.write_text(f'#!/bin/sh\necho "$@" >> {log}\n')
            script.chmod(0o755)
            with patch('migrate._unit_available', lambda r, u: (Path(r) / 'systemd/user' / u).is_file()):
                migrate.keyring_and_drives(root, systemctl=(str(script),))
            self.assertEqual(log.read_text().splitlines(), ['daemon-reload', 'enable udiskie.service'])


class PlayerctldDbusTests(unittest.TestCase):
    def test_links_the_activation_file_and_keeps_a_users_own(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            root = home / '.config'
            (root / 'desktop/dbus').mkdir(parents=True)
            source = root / 'desktop/dbus/org.mpris.MediaPlayer2.playerctld.service'
            source.write_text('[D-BUS Service]\n')
            migrate.playerctld_through_systemd(root)
            target = home / '.local/share/dbus-1/services' / source.name
            self.assertEqual(target.resolve(), source.resolve())
            target.unlink(); target.write_text('mine\n')
            migrate.playerctld_through_systemd(root)
            self.assertEqual(target.read_text(), 'mine\n')


class DrawerPopinTests(unittest.TestCase):
    def test_shipped_config_has_the_rule(self):
        shipped = ((Path(__file__).resolve().parents[1] / 'dotfiles/.config') / 'hypr/modules/windowrules.lua').read_text()
        self.assertIn(migrate.DRAWER_POPIN, shipped)

    def test_adds_rule_after_blur_once_and_skips_symlinks(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            config = root / 'hypr/hyprland.lua'
            config.parent.mkdir(parents=True)
            blur = 'hl.layer_rule({ name = "nwg-drawer-blur", match = { namespace = "nwg-drawer" }, blur = true })\n'
            config.write_text('-- mine\n' + blur + '-- end\n')
            migrate.drawer_popin(root)
            once = config.read_text()
            self.assertEqual(once, '-- mine\n' + blur + migrate.DRAWER_POPIN + '\n-- end\n')
            migrate.drawer_popin(root)
            self.assertEqual(config.read_text(), once)
            config.unlink(); (root / 'other.lua').write_text('x\n'); config.symlink_to(root / 'other.lua')
            migrate.drawer_popin(root)
            self.assertEqual((root / 'other.lua').read_text(), 'x\n')

    def test_appends_rule_when_blur_line_is_missing(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            config = root / 'hypr/hyprland.lua'
            config.parent.mkdir(parents=True)
            config.write_text('-- mine\n')
            migrate.drawer_popin(root)
            self.assertTrue(config.read_text().endswith(migrate.DRAWER_POPIN + '\n'))


class FollowMainTests(unittest.TestCase):
    def test_fetches_main_only_and_drops_other_branches(self):
        import subprocess
        with tempfile.TemporaryDirectory() as folder:
            remote, root = Path(folder) / 'remote.git', Path(folder) / 'config'
            git = lambda *a, cwd=root: subprocess.run(['git', '-C', str(cwd), *a], check=True, capture_output=True, text=True).stdout
            subprocess.run(['git', 'init', '-q', '-b', 'main', str(root)], check=True)
            git('-c', 'user.name=t', '-c', 'user.email=t@example.invalid', 'commit', '-q', '--allow-empty', '-m', 'x')
            subprocess.run(['git', 'clone', '-q', '--bare', str(root), str(remote)], check=True)
            git('branch', 'claude/pr', cwd=remote)
            git('remote', 'add', 'origin', str(remote))
            git('fetch', '-q', 'origin')
            git('branch', '-q', '--set-upstream-to=origin/main')
            migrate.follow_main_only(root)
            # Newer git also records refs/remotes/origin/HEAD on fetch; that one is kept.
            remotes = lambda: [r for r in git('for-each-ref', '--format=%(refname)', 'refs/remotes/').split()
                               if r != 'refs/remotes/origin/HEAD']
            self.assertEqual(remotes(), ['refs/remotes/origin/main'])
            git('fetch', '-q', 'origin')
            self.assertEqual(remotes(), ['refs/remotes/origin/main'])


class SportcarRenameTests(unittest.TestCase):
    def test_moon_night_users_move_to_sportcar(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'themes/moon-night').mkdir(parents=True)
            (root / 'themes/moon-night/wallpaper.png').write_bytes(b'mine')
            (root / 'hypr/settings').mkdir(parents=True)
            (root / 'themes/.current').write_text('moon-night\n')
            prefs = root / 'hypr/settings/appearance.json'
            prefs.write_text(json.dumps({'wallpaper': '/pics/car.jpg', 'fit': 'cover', 'theme': 'moon-night'}))
            with patch.object(migrate.subprocess, 'run') as run:
                migrate.moon_night_is_sportcar(root)
            self.assertEqual((root / 'themes/.current').read_text(), 'sportcar')
            self.assertEqual(json.loads(prefs.read_text()),
                             {'wallpaper': '/pics/car.jpg', 'fit': 'cover', 'theme': 'sportcar'})
            self.assertEqual((root / 'themes/moon-night/wallpaper.png').read_bytes(), b'mine')
            self.assertEqual(run.call_count, 2)  # wallpaper sync and design regenerate

    def test_other_themes_and_bad_prefs_are_left_alone(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'themes').mkdir()
            (root / 'hypr/settings').mkdir(parents=True)
            (root / 'themes/.current').write_text('dark-floral')
            (root / 'hypr/settings/appearance.json').write_text('not json')
            with patch.object(migrate.subprocess, 'run') as run:
                migrate.moon_night_is_sportcar(root)
            self.assertEqual((root / 'themes/.current').read_text(), 'dark-floral')
            self.assertEqual((root / 'hypr/settings/appearance.json').read_text(), 'not json')
            run.assert_not_called()


class PopupTimeoutTests(unittest.TestCase):
    def test_old_defaults_become_four_seconds_and_choices_stay(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'swaync').mkdir()
            right = root / 'swaync/right.json'
            right.write_text(json.dumps({'timeout': 6, 'timeout-low': 3, 'timeout-critical': 0}))
            current = root / 'swaync/config.json'
            current.write_text(json.dumps({'timeout': 10, 'timeout-critical': 0}))
            with patch.object(migrate.subprocess, 'run') as run:
                migrate.popups_go_away(root)
                migrate.popups_go_away(root)
            self.assertEqual(json.loads(right.read_text()), {'timeout': 4, 'timeout-low': 3, 'timeout-critical': 4})
            self.assertEqual(json.loads(current.read_text()), {'timeout': 10, 'timeout-critical': 4})
            self.assertEqual(run.call_count, 1)  # reloads once; the second run changes nothing

    def test_missing_or_broken_files_are_left_alone(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'swaync').mkdir()
            (root / 'swaync/right.json').write_text('not json')
            with patch.object(migrate.subprocess, 'run') as run:
                migrate.popups_go_away(root)
            self.assertEqual((root / 'swaync/right.json').read_text(), 'not json')
            run.assert_not_called()


class ModularHyprlandTests(unittest.TestCase):
    REPO = (Path(__file__).resolve().parents[1] / 'dotfiles/.config')

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / 'desktop/defaults/hypr').mkdir(parents=True)
        self.stub = (self.REPO / 'desktop/defaults/hypr/hyprland.lua').read_text()
        (self.root / 'desktop/defaults/hypr/hyprland.lua').write_text(self.stub)
        self.config = self.root / 'hypr/hyprland.lua'
        self.config.parent.mkdir()

    def old_default(self):
        import subprocess
        return subprocess.run(['git', '-C', str(self.REPO), 'show', '710eceb:desktop/defaults/hypr/hyprland.lua'],
                              capture_output=True, text=True).stdout

    def test_unedited_single_file_moves_to_modules_and_is_kept(self):
        old = self.old_default()
        if 'hl.' not in old:
            self.skipTest('git history not available')
        # apply.py rewrites the tail after the design marker; that must still count as unedited.
        self.config.write_text(old.split('-- Shared desktop design')[0] + '-- Shared desktop design\ndofile("/x")\n')
        migrate.modular_hyprland(self.root)
        self.assertEqual(self.config.read_text(), self.stub)
        self.assertIn('kb_layout', (self.root / 'hypr/hyprland.lua.before-modules').read_text())
        migrate.modular_hyprland(self.root)
        self.assertEqual(self.config.read_text(), self.stub)

    def test_edited_single_file_is_left_alone(self):
        old = self.old_default()
        if 'hl.' not in old:
            self.skipTest('git history not available')
        edited = old.replace('kb_layout = "us"', 'kb_layout = "fr"')
        self.config.write_text(edited)
        migrate.modular_hyprland(self.root)
        self.assertEqual(self.config.read_text(), edited)
        self.assertFalse((self.root / 'hypr/hyprland.lua.before-modules').exists())

    def test_old_migrations_leave_the_modular_stub_alone(self):
        self.config.write_text(self.stub)
        (self.root / 'hypr/modules').mkdir()
        migrate.rename_menu_script(self.root)
        migrate.desktop_refresh_2026_12(self.root, systemctl=('true',))
        migrate.battery_saver(self.root, systemctl=('true',))
        migrate.drawer_popin(self.root)
        with patch('subprocess.run'):
            migrate.super_l_locks(self.root)
        self.assertEqual(self.config.read_text(), self.stub)

    def test_loader_lists_every_shipped_module(self):
        import re
        loader = (self.REPO / 'hypr/floral.lua').read_text()
        listed = set(re.findall(r'"(\w+)"', re.search(r'MODULES = \{([^}]*)\}', loader)[1]))
        shipped = {p.stem for p in (self.REPO / 'hypr/modules').glob('*.lua')}
        self.assertEqual(listed, shipped)
