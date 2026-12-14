import importlib.util
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

CONFIG = Path(__file__).resolve().parents[1] / 'dotfiles/.config'
sys.path.insert(0, str(CONFIG / 'hypr/launcher'))
import apps  # noqa: E402

sys.path.insert(0, str(CONFIG / 'desktop'))
import migrate  # noqa: E402


def app(name, categories='', **extra):
    return apps.App(id=name.lower().replace(' ', '-') + '.desktop', name=name,
                    categories=tuple(c for c in categories.split(';') if c), **extra)


class CategoryTests(unittest.TestCase):
    def test_main_categories(self):
        self.assertEqual(apps.category_of(('Network', 'WebBrowser')), 'internet')
        self.assertEqual(apps.category_of(('AudioVideo', 'Player')), 'media')
        self.assertEqual(apps.category_of(('Development', 'IDE')), 'development')
        self.assertEqual(apps.category_of(('System', 'TerminalEmulator')), 'system')
        self.assertEqual(apps.category_of(()), 'other')

    def test_games_and_settings_win_over_broader_categories(self):
        self.assertEqual(apps.category_of(('Graphics', 'Game')), 'games')
        self.assertEqual(apps.category_of(('System', 'Settings')), 'settings')
        self.assertEqual(apps.category_of(('AudioVideo', 'Settings')), 'settings')

    def test_sidebar_lists_only_groups_with_apps(self):
        listed = [app('Firefox', 'Network;'), app('Steam', 'Game;'), app('Thing')]
        with TemporaryDirectory() as temp:
            state = apps.State(Path(temp) / 'launcher.json')
            state.favorites = ['steam.desktop']
            rows = apps.sidebar(listed, state)
        self.assertEqual([r[0] for r in rows], ['all', 'favorites', 'internet', 'games', 'other'])
        self.assertEqual(rows[0][3], 3)


class SearchTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.state = apps.State(Path(self.temp.name) / 'launcher.json')
        self.apps = [app('Firefox', 'Network;'), app('Files', 'System;', keywords=('folder',)),
                     app('Visual Studio Code', 'Development;', executable='code'),
                     app('Chromium', 'Network;', generic='Web Browser')]

    def tearDown(self):
        self.temp.cleanup()

    def names(self, query):
        return [a.name for a in apps.search(self.apps, self.state, query)]

    def test_prefix_beats_word_and_keyword_matches(self):
        self.assertEqual(self.names('fi'), ['Files', 'Firefox'])
        self.assertEqual(self.names('code'), ['Visual Studio Code'])
        self.assertEqual(self.names('browser'), ['Chromium'])
        self.assertEqual(self.names('folder'), ['Files'])
        self.assertEqual(self.names('zzz'), [])

    def test_frequent_use_breaks_ties(self):
        self.state.counts = {'firefox.desktop': 20}
        self.assertEqual(self.names('fi'), ['Firefox', 'Files'])

    def test_hidden_apps_stay_out_of_search_and_all(self):
        self.state.hidden = ['firefox.desktop']
        self.assertNotIn('Firefox', self.names('fire'))
        self.assertEqual([a.name for a in apps.in_group(self.apps, self.state, 'hidden')], ['Firefox'])
        self.assertNotIn('Firefox', [a.name for a in apps.in_group(self.apps, self.state, 'all')])


class StateTests(unittest.TestCase):
    def test_launches_favorites_and_bad_files(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / 'floral/launcher.json'
            state = apps.State(path)
            state.launched('a.desktop')
            state.launched('b.desktop')
            state.launched('b.desktop')
            self.assertTrue(state.toggle('favorites', 'a.desktop'))
            again = apps.State(path)
            self.assertEqual([a.id for a in apps.frequent([app('A'), app('B')], again)], ['b.desktop', 'a.desktop'])
            self.assertEqual(again.favorites, ['a.desktop'])
            self.assertFalse(again.toggle('favorites', 'a.desktop'))
            path.write_text('{"counts": {"x": "many", "y": true}, "favorites": [1, "z.desktop"]}')
            broken = apps.State(path)
            self.assertEqual((broken.counts, broken.favorites), ({}, ['z.desktop']))
            path.write_text('not json')
            self.assertEqual(apps.State(path).counts, {})


@unittest.skipUnless(importlib.util.find_spec('gi'), 'needs PyGObject')
class LayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import gi
            gi.require_version('Gtk', '3.0')
        except (ImportError, ValueError):
            raise unittest.SkipTest('needs GTK 3')
        spec = importlib.util.spec_from_file_location('floral_launcher', CONFIG / 'hypr/launcher/launcher.py')
        cls.launcher = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.launcher)

    def test_sizes_follow_the_screen_and_tokens(self):
        tokens = self.launcher.tokens()
        shipped = json.loads((CONFIG / 'design/design.json').read_text())
        big = self.launcher.layout(1920, 1080, tokens)
        self.assertEqual((big['width'], big['height'], big['icon']), (1040, 700, shipped['launcher_icon_size']))
        self.assertTrue(big['sidebar'])
        self.assertLessEqual(big['columns'], shipped['launcher_columns'])
        small = self.launcher.layout(640, 480, tokens)
        self.assertFalse(small['sidebar'])
        self.assertGreaterEqual(small['columns'], 2)


class LaunchTests(unittest.TestCase):
    WINE = ('env WINEPREFIX="/opt/prefix" wine C:\\\\ProgramData\\\\Microsoft\\\\Windows'
            '\\\\Start\\ Menu\\\\Programs\\\\Notepad++.lnk')

    def test_plain_entries_go_to_uwsm_by_id(self):
        firefox = app('Firefox', commandline='/usr/lib/firefox/firefox %u')
        self.assertEqual(apps.launch_command(firefox, True), (['uwsm', 'app', '--', 'firefox.desktop'], None))
        quoted = app('Thing', commandline='sh -c "echo hi"')
        self.assertTrue(apps.uwsm_accepts(quoted.commandline))

    def test_wine_shortcut_gets_its_own_argv(self):
        with TemporaryDirectory() as temp:
            notepad = app('Notepad', commandline=self.WINE, workdir=temp)
            self.assertFalse(apps.uwsm_accepts(self.WINE))
            command, cwd = apps.launch_command(notepad, True)
        self.assertEqual(command, ['uwsm', 'app', '-a', 'notepad', '--', 'env', 'WINEPREFIX=/opt/prefix', 'wine',
                                   'C:\\ProgramData\\Microsoft\\Windows\\Start Menu\\Programs\\Notepad++.lnk'])
        self.assertEqual(cwd, temp)

    def test_id_with_spaces_gets_its_own_argv(self):
        exam = apps.App(id='wine-Programs-Safe Exam Browser.desktop', name='Safe Exam Browser',
                        commandline='wine SafeExamBrowser.exe')
        command, _ = apps.launch_command(exam, True)
        self.assertEqual(command, ['uwsm', 'app', '-a', 'wine-Programs-Safe_Exam_Browser', '--',
                                   'wine', 'SafeExamBrowser.exe'])

    def test_field_codes_dropped_and_terminal_kept(self):
        top = app('Top', commandline="top 'x' %F --name=%c 100%%", terminal=True)
        command, cwd = apps.launch_command(top, True)
        self.assertEqual(command, ['uwsm', 'app', '-a', 'top', '-T', '--', 'top', 'x', '--name=Top', '100%'])
        self.assertIsNone(cwd)

    def test_without_uwsm_glib_launches(self):
        self.assertEqual(apps.launch_command(app('Notepad', commandline=self.WINE), False), (None, None))


class MigrationTests(unittest.TestCase):
    def run_migration(self, custom=None):
        calls = []
        with TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'systemd/user').mkdir(parents=True)
            (root / 'systemd/user/floral-launcher.service').write_text('')
            if custom:
                (root / 'hypr/custom').mkdir(parents=True)
                (root / 'hypr/custom/apps.lua').write_text(custom)
            with patch.object(migrate.subprocess, 'run', side_effect=lambda args, **_: calls.append(args)):
                migrate.floral_launcher(root, systemctl=('sc',))
        return calls

    def test_service_replaces_resident_drawer(self):
        calls = self.run_migration()
        self.assertIn(['sc', 'enable', '--now', 'floral-launcher.service'], calls)
        self.assertIn(['sc', 'disable', '--now', 'nwg-drawer.service'], calls)

    def test_a_chosen_drawer_keeps_running(self):
        calls = self.run_migration('floral.menu = "nwg-drawer"\n')
        self.assertNotIn(['sc', 'disable', '--now', 'nwg-drawer.service'], calls)



class RecentFileTests(unittest.TestCase):
    FILES = [('Budget 2026.ods', '~/Documents', 100, 'file:///b'),
             ('old budget.ods', '~/Archive', 300, 'file:///o'),
             ('notes.txt', '~', 200, 'file:///n'),
             ('Trip budget.pdf', '~/Downloads', 400, 'file:///t')]

    def test_names_starting_with_the_query_come_first_then_newest(self):
        found = apps.match_files(self.FILES, 'budget')
        self.assertEqual([f[0] for f in found], ['Budget 2026.ods', 'Trip budget.pdf', 'old budget.ods'])
        self.assertEqual(found[0], ('Budget 2026.ods', '~/Documents', 'file:///b'))

    def test_every_word_must_match_and_short_queries_find_nothing(self):
        self.assertEqual([f[0] for f in apps.match_files(self.FILES, 'trip pdf')], ['Trip budget.pdf'])
        self.assertEqual(apps.match_files(self.FILES, 'b'), [])
        many = [(f'budget {i}.ods', '~', i, f'file:///{i}') for i in range(10)]
        self.assertEqual(len(apps.match_files(many, 'budget', limit=4)), 4)

    def test_a_file_both_recent_and_in_home_shows_once(self):
        self.assertEqual(len(apps.match_files(self.FILES + self.FILES, 'budget')), 3)


class HomeFileTests(unittest.TestCase):
    def test_walks_folders_skipping_hidden_and_build_folders(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for rel in ('Documents/report.pdf', 'Documents/.secret.txt', 'Documents/.git/config',
                        'Documents/app/node_modules/x.js', 'Documents/a/b/c/d/e/deep.txt',
                        'Documents/a/b/shallow.txt'):
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_text('x')
            names = sorted(f[0] for f in apps.home_files([str(root / 'Documents'), str(root / 'Documents')]))
            self.assertEqual(names, ['report.pdf', 'shallow.txt'])
            found = apps.home_files([str(root / 'Documents')])
            self.assertTrue(all(uri.startswith('file://') for *_rest, uri in found))
            self.assertEqual(len(apps.home_files([str(root / 'Documents')], limit=1)), 1)
            self.assertEqual(apps.home_files([str(root / 'missing')]), [])


if __name__ == '__main__':
    unittest.main()
