import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / 'dotfiles/.config'
sys.path.insert(0, str(ROOT / 'hypr/widgets'))
import widget_state as state  # noqa: E402


class ChoiceTests(unittest.TestCase):
    def test_defaults(self):
        with tempfile.TemporaryDirectory() as root:
            config = state.load(root)
        self.assertTrue(config['enabled'])
        self.assertTrue(config['clock']['on'])
        self.assertTrue(config['note']['on'])
        self.assertEqual(config['note']['mode'], 'quote')
        self.assertTrue(config['weather']['on'])
        self.assertEqual(config['music']['corner'], 'bottom-left')

    def test_broken_values_fall_back(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / state.SETTINGS
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps({'clock': {'corner': 'middle', 'x': -4, 'y': 'far'},
                                        'note': {'text': 'x' * 500}, 'music': 'yes'}))
            config = state.load(root)
        self.assertEqual(config['clock']['corner'], 'top-left')
        self.assertEqual((config['clock']['x'], config['clock']['y']), (72, 64))
        self.assertEqual(len(config['note']['text']), state.NOTE_LENGTH)
        self.assertTrue(config['music']['on'])

    def test_change_and_save(self):
        with tempfile.TemporaryDirectory() as root:
            state.change(root, 'system', on=False)
            state.change(root, 'note', text='Hello', on=True)
            state.change(root, enabled=False)
            config = state.load(root)
            with self.assertRaises(ValueError):
                state.change(root, 'radar', on=True)
            with self.assertRaises(ValueError):
                state.change(root, 'weather', units='kelvin')
            with self.assertRaises(ValueError):
                state.change(root, 'clock', corner='centre')
        self.assertFalse(config['system']['on'])
        self.assertEqual(config['note'], {'on': True, 'corner': 'bottom-right', 'x': 72, 'y': 96, 'text': 'Hello',
                                          'mode': 'note'})
        self.assertFalse(config['enabled'])

    def test_desktop_menu_switch(self):
        with tempfile.TemporaryDirectory() as root:
            self.assertTrue(state.load(root)['menu'])
            state.change(root, menu=False)
            config = state.load(root)
        self.assertFalse(config['menu'])
        self.assertTrue(config['enabled'])

    def test_nearest_corner(self):
        self.assertEqual(state.nearest_corner(1500, 800, 100, 50, 1600, 900), ('bottom-right', 0, 50))
        self.assertEqual(state.nearest_corner(40, 30, 200, 100, 1600, 900), ('top-left', 40, 30))
        self.assertEqual(state.nearest_corner(1200, 30, 200, 100, 1600, 900), ('top-right', 200, 30))

    def test_cli_lists_and_rejects(self):
        with tempfile.TemporaryDirectory() as root:
            self.assertEqual(state.main(['clock', 'sideways'], root), 2)
            self.assertEqual(state.main([], root), 0)


class QuoteAndWeatherTests(unittest.TestCase):
    def test_older_note_keeps_its_text(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / state.SETTINGS
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps({'note': {'on': True, 'text': 'Mine'}}))
            self.assertEqual(state.load(root)['note']['mode'], 'note')
            state.change(root, 'note', mode='quote')
            self.assertEqual(state.load(root)['note']['mode'], 'quote')
            with self.assertRaises(ValueError):
                state.change(root, 'note', mode='poem')

    def test_quote_changes_daily_and_note_text(self):
        import datetime
        day = datetime.date(2026, 12, 12)
        self.assertEqual(state.quote(day), state.quote(day))
        self.assertNotEqual(state.quote(day), state.quote(day + datetime.timedelta(days=1)))
        self.assertEqual(state.note_text({'mode': 'note', 'text': 'Hi'}), ('Hi', ''))
        self.assertEqual(state.note_text({'mode': 'quote'}, day), state.quote(day))
        for text, author in state.QUOTES:
            self.assertLessEqual(len(text), state.NOTE_LENGTH)
            self.assertTrue(author)

    def test_greeting(self):
        self.assertEqual([state.greeting(h) for h in (6, 13, 19, 23, 2)],
                         ['Good morning', 'Good afternoon', 'Good evening', 'Good night', 'Good night'])

    def test_city_and_units(self):
        self.assertEqual(state.city_from_timezone('Africa/Tunis'), 'Tunis')
        self.assertEqual(state.city_from_timezone('America/New_York'), 'New York')
        self.assertEqual(state.city_from_timezone('UTC'), '')
        self.assertEqual(state.weather_city({'city': 'Sousse'}, 'Africa/Tunis'), 'Sousse')
        self.assertEqual(state.weather_city({'city': ''}, 'Africa/Tunis'), 'Tunis')
        self.assertEqual(state.units({}, 'America/Chicago'), 'fahrenheit')
        self.assertEqual(state.units({}, 'Europe/Paris'), 'celsius')
        self.assertEqual(state.units({'units': 'celsius'}, 'America/Chicago'), 'celsius')

    FORECAST = {'current': {'temperature_2m': 17.6, 'apparent_temperature': 15.2, 'weather_code': 2, 'is_day': 0},
                'daily': {'temperature_2m_max': [19.4], 'temperature_2m_min': [9.5]}}

    def fake_get(self, calls, fail=False):
        def get(url):
            calls.append(url)
            if fail:
                raise OSError('offline')
            if 'geocoding' in url:
                return {'results': [{'name': 'Tunis', 'latitude': 36.8, 'longitude': 10.18}]}
            return self.FORECAST
        return get

    def test_weather_fetches_caches_and_survives_offline(self):
        with tempfile.TemporaryDirectory() as folder:
            cache = Path(folder) / 'weather.json'
            calls = []
            found = state.weather({'city': ''}, now=1000, get=self.fake_get(calls), cache=cache, zone='Africa/Tunis')
            self.assertEqual((found['temperature'], found['feels'], found['high'], found['low']), (18, 15, 19, 10))
            self.assertEqual((found['kind'], found['words'], found['day'], found['city']),
                             ('partly', 'Partly cloudy', False, 'Tunis'))
            self.assertIn('temperature_unit=celsius', calls[1])
            self.assertIn('latitude=36.8', calls[1])
            calls.clear()
            again = state.weather({}, now=1000 + 60, get=self.fake_get(calls), cache=cache, zone='Africa/Tunis')
            self.assertEqual((again['temperature'], calls), (18, []))  # cached, nothing fetched
            later = state.weather({}, now=1000 + state.WEATHER_EVERY + 1, get=self.fake_get(calls), cache=cache,
                                  zone='Africa/Tunis')
            self.assertEqual(len(calls), 1)  # the place is remembered: only the forecast
            self.assertEqual(later['temperature'], 18)
            offline = state.weather({}, now=1000 + 2 * state.WEATHER_EVERY + 2, get=self.fake_get([], fail=True),
                                    cache=cache, zone='Africa/Tunis')
            self.assertEqual(offline['temperature'], 18)
            too_old = state.weather({}, now=1000 + state.WEATHER_STALE + state.WEATHER_EVERY * 3,
                                    get=self.fake_get([], fail=True), cache=cache, zone='Africa/Tunis')
            self.assertIsNone(too_old)
            self.assertIsNone(state.weather({}, now=1, get=self.fake_get([]), cache=Path(folder) / 'x', zone='UTC'))

    def test_unknown_city_shows_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            found = state.weather({'city': 'Nowhere'}, now=1, get=lambda url: {'results': []},
                                  cache=Path(folder) / 'w.json', zone='')
        self.assertIsNone(found)

    def test_cli_weather_and_quote(self):
        import unittest.mock
        with tempfile.TemporaryDirectory() as root, unittest.mock.patch.object(state, 'tell'):
            self.assertEqual(state.main(['city', 'Sfax'], root), 0)
            self.assertEqual(state.main(['units', 'f'], root), 0)
            self.assertEqual(state.main(['units', 'k'], root), 2)
            self.assertEqual(state.main(['note', 'Hello'], root), 0)
            self.assertEqual(state.load(root)['note']['mode'], 'note')
            self.assertEqual(state.main(['quote'], root), 0)
            config = state.load(root)
        self.assertEqual((config['weather']['city'], config['weather']['units']), ('Sfax', 'fahrenheit'))
        self.assertEqual(config['note']['mode'], 'quote')


class ReadingTests(unittest.TestCase):
    def test_cpu_share(self):
        with tempfile.TemporaryDirectory() as folder:
            stat = Path(folder) / 'stat'
            stat.write_text('cpu  100 0 100 800 0 0 0 0 0 0\n')
            before = state.cpu_times(stat)
            stat.write_text('cpu  150 0 150 900 0 0 0 0 0 0\n')
            after = state.cpu_times(stat)
        self.assertAlmostEqual(state.cpu_share(before, after), 0.5)
        self.assertEqual(state.cpu_share(after, after), 0.0)

    def test_memory_share(self):
        with tempfile.TemporaryDirectory() as folder:
            meminfo = Path(folder) / 'meminfo'
            meminfo.write_text('MemTotal: 1000 kB\nMemFree: 100 kB\nMemAvailable: 250 kB\n')
            self.assertAlmostEqual(state.memory_share(meminfo), 0.75)
            self.assertEqual(state.memory_share(Path(folder) / 'none'), 0.0)

    def test_battery(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertIsNone(state.battery(Path(folder)))
            bat = Path(folder) / 'BAT0'
            bat.mkdir()
            (bat / 'capacity').write_text('64\n')
            (bat / 'status').write_text('Charging\n')
            self.assertEqual(state.battery(Path(folder)), (0.64, True))

    def test_quiet(self):
        with tempfile.TemporaryDirectory() as runtime, tempfile.TemporaryDirectory() as home:
            self.assertFalse(state.quiet(runtime, home))
            (Path(home) / 'floral').mkdir()
            (Path(home) / 'floral/power-mode').write_text('on\n')
            self.assertTrue(state.quiet(runtime, home))
            (Path(home) / 'floral/power-mode').write_text('auto\n')
            (Path(runtime) / 'floral-gaming').touch()
            self.assertTrue(state.quiet(runtime, home))

    def test_player_line(self):
        song = state.player_line('Playing\tChopin\tNocturne\tfile:///tmp/a.png\tspotify\n')
        self.assertEqual(song, {'playing': True, 'artist': 'Chopin', 'title': 'Nocturne',
                                'art': '/tmp/a.png', 'player': 'spotify'})
        self.assertFalse(state.player_line('Paused\t\t\thttps://x/a.jpg\tfirefox')['playing'])
        self.assertEqual(state.player_line('Paused\t\t\thttps://x/a.jpg\tfirefox')['art'], '')
        self.assertIsNone(state.player_line('\n'))
        self.assertIsNone(state.player_line('Stopped\ta\tb\t\tmpv'))

    def test_cava(self):
        with tempfile.TemporaryDirectory() as folder:
            text = Path(state.cava_config(Path(folder) / 'c')).read_text()
        self.assertIn(f'bars = {state.BARS}', text)
        self.assertIn('data_format = ascii', text)
        self.assertEqual(state.cava_frame('0;50;100;\n'), [0.0, 0.5, 1.0])
        self.assertEqual(state.cava_frame('a;b'), [])


class WiringTests(unittest.TestCase):
    def test_service_keybind_and_design(self):
        unit = (ROOT / 'systemd/user/floral-widgets.service').read_text()
        self.assertIn('hypr/widgets/desktop_widgets.py', unit)
        self.assertIn('"SUPER + D"', (ROOT / 'hypr/modules/keybinds.lua').read_text())
        self.assertIn("render('widgets.css')", (ROOT / 'design/apply.py').read_text())
        self.assertTrue((ROOT / 'hypr/scripts/peek_desktop.sh').stat().st_mode & 0o111)


if __name__ == '__main__':
    unittest.main()
