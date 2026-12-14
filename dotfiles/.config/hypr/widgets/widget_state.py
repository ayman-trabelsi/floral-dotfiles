"""Desktop widgets without GTK: your choices, and the numbers the widgets show.

Your widgets live in hypr/custom/widgets.json (kept by Git ignore, like the rest of
hypr/custom/). Each widget has a corner of the screen and a distance from it:

    {"clock": {"on": true, "corner": "top-left", "x": 64, "y": 72}, ...}

The weather widget asks Open-Meteo (no account, no key) for your city's weather every
half hour and keeps the last answer in ~/.cache/floral/weather.json, so it still shows
something offline. With no city set it uses your time zone's city.
"""
import datetime
import json
import os
from pathlib import Path

SETTINGS = 'hypr/custom/widgets.json'
CORNERS = ('top-left', 'top-right', 'bottom-left', 'bottom-right')
NAMES = ('clock', 'weather', 'music', 'system', 'note')
TITLES = {'clock': 'Clock and date', 'weather': 'Weather', 'music': 'Now playing',
          'system': 'System rings', 'note': 'Quote or note'}
DETAILS = {
    'clock': 'Large time, date and a greeting in your language.',
    'weather': 'Now, feels like and today’s high and low for your city.',
    'music': 'Song, cover and controls; slides away when nothing plays.',
    'system': 'Processor, memory and battery as rings.',
    'note': 'A new quote every day, or a line of your own text.',
}
NOTE_MODES = ('quote', 'note')
UNITS = ('celsius', 'fahrenheit')
DEFAULT = {
    'enabled': True,
    'menu': True,  # right-click on the empty desktop opens a small menu
    'clock': {'on': True, 'corner': 'top-left', 'x': 72, 'y': 64},
    'music': {'on': True, 'corner': 'bottom-left', 'x': 72, 'y': 96},
    'system': {'on': True, 'corner': 'top-right', 'x': 72, 'y': 64},
    'weather': {'on': True, 'corner': 'top-left', 'x': 72, 'y': 290, 'city': '', 'units': ''},
    'note': {'on': True, 'corner': 'bottom-right', 'x': 72, 'y': 96, 'text': 'Make something lovely today.',
             'mode': 'quote'},
}
CITY_LENGTH = 60
LIMIT = 4000  # px: a margin past any screen means a broken file, not a choice
NOTE_LENGTH = 140


def _number(value, fallback):
    try:
        number = int(value)
    except (TypeError, ValueError):
        return fallback
    return number if 0 <= number <= LIMIT else fallback


def load(root):
    """Your widgets, with defaults for anything missing or broken."""
    try:
        saved = json.loads((Path(root) / SETTINGS).read_text())
    except (OSError, ValueError):
        saved = {}
    if not isinstance(saved, dict):
        saved = {}
    config = {'enabled': saved.get('enabled', True) is not False, 'menu': saved.get('menu', True) is not False}
    for name in NAMES:
        default = DEFAULT[name]
        mine = saved.get(name) if isinstance(saved.get(name), dict) else {}
        widget = {
            'on': bool(mine.get('on', default['on'])),
            'corner': mine.get('corner') if mine.get('corner') in CORNERS else default['corner'],
            'x': _number(mine.get('x'), default['x']),
            'y': _number(mine.get('y'), default['y']),
        }
        if name == 'note':
            text = mine.get('text', default['text'])
            widget['text'] = (text if isinstance(text, str) else default['text'])[:NOTE_LENGTH]
            # A note saved before quotes existed keeps showing your own text.
            mode = mine.get('mode', 'note' if 'text' in mine else default['mode'])
            widget['mode'] = mode if mode in NOTE_MODES else default['mode']
        if name == 'weather':
            city = mine.get('city', '')
            widget['city'] = city.strip()[:CITY_LENGTH] if isinstance(city, str) else ''
            widget['units'] = mine.get('units') if mine.get('units') in UNITS else ''
        config[name] = widget
    return config


def save(root, config):
    path = Path(root) / SETTINGS
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(config, indent=2, ensure_ascii=False) + '\n')
    tmp.replace(path)


def change(root, name=None, **values):
    """Change one widget (or, with no name, the whole desktop's on/off) and save."""
    config = load(root)
    if name is None:
        config['enabled'] = bool(values.get('enabled', config['enabled']))
        config['menu'] = bool(values.get('menu', config['menu']))
    elif name not in NAMES:
        raise ValueError(f'Widget must be one of: {", ".join(NAMES)}')
    else:
        widget = config[name]
        if 'on' in values:
            widget['on'] = bool(values['on'])
        if 'corner' in values:
            if values['corner'] not in CORNERS:
                raise ValueError(f'Corner must be one of: {", ".join(CORNERS)}')
            widget['corner'] = values['corner']
        for axis in ('x', 'y'):
            if axis in values:
                widget[axis] = _number(values[axis], widget[axis])
        if name == 'note' and 'text' in values:
            widget['text'] = str(values['text'])[:NOTE_LENGTH]
            widget['mode'] = 'note'
        if name == 'note' and 'mode' in values:
            if values['mode'] not in NOTE_MODES:
                raise ValueError('Show a quote or your note: quote or note')
            widget['mode'] = values['mode']
        if name == 'weather' and 'city' in values:
            widget['city'] = str(values['city']).strip()[:CITY_LENGTH]
        if name == 'weather' and 'units' in values:
            units = {'c': 'celsius', 'f': 'fahrenheit'}.get(values['units'], values['units'])
            if units not in UNITS + ('',):
                raise ValueError('Units must be celsius or fahrenheit')
            widget['units'] = units
    save(root, config)
    return config


def nearest_corner(x, y, width, height, screen_width, screen_height):
    """After a drag: the corner nearest the widget's middle and its distance from it."""
    middle_x, middle_y = x + width / 2, y + height / 2
    right = middle_x > screen_width / 2
    bottom = middle_y > screen_height / 2
    corner = ('bottom' if bottom else 'top') + '-' + ('right' if right else 'left')
    margin_x = screen_width - x - width if right else x
    margin_y = screen_height - y - height if bottom else y
    return corner, max(0, round(margin_x)), max(0, round(margin_y))


# ── What the widgets show ────────────────────────────────────────────────────

def cpu_times(stat='/proc/stat'):
    """(idle, total) jiffies for all processors."""
    try:
        with open(stat) as handle:
            fields = [int(value) for value in handle.readline().split()[1:]]
    except (OSError, ValueError):
        return 0, 0
    idle = fields[3] + (fields[4] if len(fields) > 4 else 0)
    return idle, sum(fields)


def cpu_share(before, after):
    """0-1 busy share between two cpu_times() readings."""
    idle = after[0] - before[0]
    total = after[1] - before[1]
    return 0.0 if total <= 0 else max(0.0, min(1.0, 1 - idle / total))


def memory_share(meminfo='/proc/meminfo'):
    values = {}
    try:
        with open(meminfo) as handle:
            for line in handle:
                key, _, rest = line.partition(':')
                values[key] = int(rest.split()[0])
    except (OSError, ValueError, IndexError):
        return 0.0
    total = values.get('MemTotal', 0)
    if not total:
        return 0.0
    return max(0.0, min(1.0, 1 - values.get('MemAvailable', total) / total))


def battery(supply=Path('/sys/class/power_supply')):
    """(0-1 charge, charging) of the first battery, or None on a desktop."""
    try:
        batteries = sorted(path for path in Path(supply).iterdir() if path.name.startswith('BAT'))
    except OSError:
        return None
    for path in batteries:
        try:
            capacity = int((path / 'capacity').read_text().strip())
        except (OSError, ValueError):
            continue
        try:
            status = (path / 'status').read_text().strip()
        except OSError:
            status = ''
        return max(0, min(100, capacity)) / 100, status in ('Charging', 'Full')
    return None


def quiet(runtime=None, state=None):
    """True in gaming mode or battery saver: the widgets stop their timers and cava."""
    runtime = Path(runtime or os.environ.get('XDG_RUNTIME_DIR') or '/tmp')
    if (runtime / 'floral-gaming').exists():
        return True
    state = Path(state or os.environ.get('XDG_STATE_HOME') or Path.home() / '.local/state')
    try:
        return (state / 'floral/power-mode').read_text().strip() == 'on'
    except OSError:
        return False


# ── Quote of the day ─────────────────────────────────────────────────────────

QUOTES = (
    ('Well begun is half done.', 'Aristotle'),
    ('The secret of getting ahead is getting started.', 'Mark Twain'),
    ('Simplicity is the ultimate sophistication.', 'Leonardo da Vinci'),
    ('Nothing will work unless you do.', 'Maya Angelou'),
    ('Whatever you are, be a good one.', 'Abraham Lincoln'),
    ('Do what you can, with what you have, where you are.', 'Theodore Roosevelt'),
    ('It always seems impossible until it is done.', 'Nelson Mandela'),
    ('The best way out is always through.', 'Robert Frost'),
    ('What we think, we become.', 'Buddha'),
    ('Little by little, one travels far.', 'J. R. R. Tolkien'),
    ('Act as if what you do makes a difference. It does.', 'William James'),
    ('He who has a why to live can bear almost any how.', 'Friedrich Nietzsche'),
    ('Knowing yourself is the beginning of all wisdom.', 'Aristotle'),
    ('The journey of a thousand miles begins with one step.', 'Lao Tzu'),
    ('Patience is bitter, but its fruit is sweet.', 'Jean-Jacques Rousseau'),
    ('Where there is love there is life.', 'Mahatma Gandhi'),
    ('Imagination is more important than knowledge.', 'Albert Einstein'),
    ('Even the darkest night will end and the sun will rise.', 'Victor Hugo'),
    ('No act of kindness, no matter how small, is ever wasted.', 'Aesop'),
    ('You must be the change you wish to see in the world.', 'Mahatma Gandhi'),
    ('Happiness depends upon ourselves.', 'Aristotle'),
    ('Life is really simple, but we insist on making it complicated.', 'Confucius'),
    ('In the middle of difficulty lies opportunity.', 'Albert Einstein'),
    ('Fall seven times, stand up eight.', 'Japanese proverb'),
    ('Quality is not an act, it is a habit.', 'Aristotle'),
    ('Be kind, for everyone you meet is fighting a hard battle.', 'Ian Maclaren'),
    ('Do not wait to strike till the iron is hot; make it hot by striking.', 'W. B. Yeats'),
    ('Seek knowledge from the cradle to the grave.', 'Arab proverb'),
)


def quote(day=None):
    """(text, author) for a day: the same all day, a new one tomorrow."""
    day = day or datetime.date.today()
    return QUOTES[day.toordinal() % len(QUOTES)]


def note_text(conf, day=None):
    """(text, author or '') the note widget shows."""
    if conf.get('mode') == 'quote':
        return quote(day)
    return conf.get('text', ''), ''


def greeting(hour):
    if 5 <= hour < 12:
        return 'Good morning'
    if 12 <= hour < 18:
        return 'Good afternoon'
    if 18 <= hour < 22:
        return 'Good evening'
    return 'Good night'


# ── Weather (Open-Meteo, no key) ─────────────────────────────────────────────

WEATHER_EVERY = 30 * 60  # seconds between forecasts
WEATHER_STALE = 6 * 3600  # an older forecast is not shown
GEOCODE_URL = 'https://geocoding-api.open-meteo.com/v1/search'
FORECAST_URL = 'https://api.open-meteo.com/v1/forecast'
# WMO weather codes as Open-Meteo returns them: (icon kind, words).
WEATHER_CODES = {
    0: ('clear', 'Clear'), 1: ('partly', 'Mostly clear'), 2: ('partly', 'Partly cloudy'),
    3: ('cloudy', 'Cloudy'), 45: ('fog', 'Fog'), 48: ('fog', 'Freezing fog'),
    51: ('drizzle', 'Light drizzle'), 53: ('drizzle', 'Drizzle'), 55: ('drizzle', 'Heavy drizzle'),
    56: ('drizzle', 'Freezing drizzle'), 57: ('drizzle', 'Freezing drizzle'),
    61: ('rain', 'Light rain'), 63: ('rain', 'Rain'), 65: ('rain', 'Heavy rain'),
    66: ('rain', 'Freezing rain'), 67: ('rain', 'Freezing rain'),
    71: ('snow', 'Light snow'), 73: ('snow', 'Snow'), 75: ('snow', 'Heavy snow'), 77: ('snow', 'Snow grains'),
    80: ('rain', 'Showers'), 81: ('rain', 'Showers'), 82: ('rain', 'Heavy showers'),
    85: ('snow', 'Snow showers'), 86: ('snow', 'Snow showers'),
    95: ('storm', 'Thunderstorm'), 96: ('storm', 'Thunderstorm, hail'), 99: ('storm', 'Thunderstorm, hail'),
}
# Time zones where people read Fahrenheit.
FAHRENHEIT_ZONES = ('America/New_York', 'America/Chicago', 'America/Denver', 'America/Los_Angeles',
                    'America/Phoenix', 'America/Anchorage', 'America/Detroit', 'America/Boise',
                    'America/Indiana/', 'America/Kentucky/', 'America/North_Dakota/', 'Pacific/Honolulu')


def _timezone():
    import sys
    desktop = str(Path(__file__).resolve().parents[2] / 'desktop')
    if desktop not in sys.path:
        sys.path.append(desktop)
    try:
        import region
        return region.timezone() or ''
    except Exception:
        return ''


def city_from_timezone(zone):
    """"Africa/Tunis" -> "Tunis", "America/New_York" -> "New York"."""
    if not zone or '/' not in zone or zone.startswith('Etc/'):
        return ''
    return zone.rsplit('/', 1)[1].replace('_', ' ')


def units(conf, zone=None):
    if conf.get('units') in UNITS:
        return conf['units']
    zone = _timezone() if zone is None else zone
    return 'fahrenheit' if zone.startswith(FAHRENHEIT_ZONES) else 'celsius'


def weather_city(conf, zone=None):
    return conf.get('city') or city_from_timezone(_timezone() if zone is None else zone)


def geocode_url(city):
    from urllib.parse import urlencode
    return GEOCODE_URL + '?' + urlencode({'name': city, 'count': 1, 'format': 'json'})


def forecast_url(latitude, longitude, unit):
    from urllib.parse import urlencode
    return FORECAST_URL + '?' + urlencode({
        'latitude': latitude, 'longitude': longitude, 'timezone': 'auto', 'forecast_days': 1,
        'current': 'temperature_2m,apparent_temperature,weather_code,is_day',
        'daily': 'temperature_2m_max,temperature_2m_min', 'temperature_unit': unit})


def parse_place(data):
    """(name, latitude, longitude) from a geocoding answer, or None."""
    try:
        first = data['results'][0]
        return first['name'], float(first['latitude']), float(first['longitude'])
    except (KeyError, IndexError, TypeError, ValueError):
        return None


def parse_forecast(data):
    """The numbers the widget shows from a forecast answer, or None."""
    try:
        now, daily = data['current'], data['daily']
        code = int(now['weather_code'])
        kind, words = WEATHER_CODES.get(code, ('cloudy', 'Cloudy'))
        return {'temperature': round(now['temperature_2m']), 'feels': round(now['apparent_temperature']),
                'high': round(daily['temperature_2m_max'][0]), 'low': round(daily['temperature_2m_min'][0]),
                'kind': kind, 'words': words, 'day': bool(now.get('is_day', 1))}
    except (KeyError, IndexError, TypeError, ValueError):
        return None


def _get(url, timeout=10):
    from urllib.request import Request, urlopen
    with urlopen(Request(url, headers={'User-Agent': 'floral-widgets'}), timeout=timeout) as answer:
        return json.loads(answer.read().decode())


def cache_path():
    cache = Path(os.environ.get('XDG_CACHE_HOME') or Path.home() / '.cache')
    return cache / 'floral/weather.json'


def weather(conf, now=None, get=_get, cache=None, zone=None):
    """The weather to show: a fresh forecast every WEATHER_EVERY seconds, else the cached one.
    Returns a dict (with 'city' and 'unit') or None when there is nothing recent to show."""
    now = time_now() if now is None else now
    cache = Path(cache or cache_path())
    city, unit = weather_city(conf, zone), units(conf, zone)
    try:
        saved = json.loads(cache.read_text())
    except (OSError, ValueError):
        saved = {}
    if not isinstance(saved, dict):
        saved = {}
    same = saved.get('city') == city and saved.get('unit') == unit
    if same and now - saved.get('time', 0) < WEATHER_EVERY and saved.get('weather'):
        return dict(saved['weather'], city=saved.get('place') or city, unit=unit)
    if not city:
        return None
    try:
        place = saved.get('place_data') if saved.get('city') == city else None
        if not place:
            place = parse_place(get(geocode_url(city)))
        found = place and parse_forecast(get(forecast_url(place[1], place[2], unit)))
    except Exception:  # offline or the service is down: keep the last forecast a while
        found, place = None, None
    if found:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps({'city': city, 'unit': unit, 'time': now, 'place': place[0],
                                     'place_data': list(place), 'weather': found}))
        return dict(found, city=place[0], unit=unit)
    if same and saved.get('weather') and now - saved.get('time', 0) < WEATHER_STALE:
        return dict(saved['weather'], city=saved.get('place') or city, unit=unit)
    return None


def time_now():
    import time
    return time.time()


# playerctl --follow prints one line per change in this format; an empty line means
# no player is left.
PLAYER_FORMAT = '{{status}}\t{{artist}}\t{{title}}\t{{mpris:artUrl}}\t{{playerName}}'


def player_line(line):
    """A dict from one playerctl line, or None when no player is running."""
    parts = line.rstrip('\n').split('\t')
    if len(parts) < 3 or parts[0] not in ('Playing', 'Paused'):
        return None
    parts += [''] * (5 - len(parts))
    status, artist, title, art, player = parts[:5]
    return {'playing': status == 'Playing', 'artist': artist, 'title': title or 'Unknown title',
            'art': art[7:] if art.startswith('file://') else '', 'player': player}


BARS = 18


def cava_config(path):
    """A cava config that prints BARS numbers 0-100 per line on stdout."""
    text = f"""[general]
bars = {BARS}
framerate = 30
[input]
method = pulse
[output]
method = raw
raw_target = /dev/stdout
data_format = ascii
ascii_max_range = 100
bar_delimiter = 59
frame_delimiter = 10
[smoothing]
noise_reduction = 77
"""
    Path(path).write_text(text)
    return path


def cava_frame(line):
    """Bar heights 0-1 from one cava line ("12;40;7;...")."""
    values = []
    for part in line.strip().split(';'):
        if part:
            try:
                values.append(max(0, min(100, int(part))) / 100)
            except ValueError:
                return []
    return values[:BARS]


USAGE = """floral widgets                    show which widgets are on
floral widgets on|off             all desktop widgets
floral widgets edit               drag widgets to move them (Esc or Done saves)
floral widgets NAME on|off        clock, weather, music, system or note
floral widgets note "TEXT"        show your own text
floral widgets quote              show a new quote every day instead
floral widgets city "NAME"        the weather's city ("" for your time zone's)
floral widgets units c|f          Celsius or Fahrenheit"""


def tell(*args):
    """Pass a command to the running widgets (starting their service first)."""
    import subprocess
    subprocess.run(['systemctl', '--user', 'start', 'floral-widgets.service'], capture_output=True, timeout=30)
    widgets = Path(__file__).resolve().parent / 'desktop_widgets.py'
    subprocess.run([str(widgets), *args], capture_output=True, timeout=30)


def main(argv, root=None):
    import sys
    root = Path(root) if root else Path(__file__).resolve().parents[2]
    if not argv:
        config = load(root)
        print('Desktop widgets:', 'on' if config['enabled'] else 'off')
        for name in NAMES:
            widget = config[name]
            extra = ''
            if name == 'note':
                extra = '  quote of the day' if widget['mode'] == 'quote' else '  your note'
            elif name == 'weather':
                extra = f"  {weather_city(widget) or 'no city'} · {units(widget)}"
            print(f"  {name:7} {'on ' if widget['on'] else 'off'}  {widget['corner']} +{widget['x']}+{widget['y']}{extra}")
        return 0
    try:
        if argv == ['edit']:
            tell('--edit')
            return 0
        if len(argv) == 1 and argv[0] in ('on', 'off'):
            change(root, enabled=argv[0] == 'on')
        elif len(argv) == 2 and argv[0] in NAMES and argv[1] in ('on', 'off'):
            change(root, argv[0], on=argv[1] == 'on')
        elif len(argv) == 2 and argv[0] == 'note':
            change(root, 'note', text=argv[1], on=True)
        elif argv == ['quote']:
            change(root, 'note', mode='quote', on=True)
        elif len(argv) == 2 and argv[0] == 'city':
            change(root, 'weather', city=argv[1], on=True)
        elif len(argv) == 2 and argv[0] == 'units':
            change(root, 'weather', units=argv[1])
        else:
            print(USAGE, file=sys.stderr)
            return 2
    except ValueError as error:
        print(error, file=sys.stderr)
        return 2
    tell('--reload')
    return 0


if __name__ == '__main__':
    import sys
    sys.exit(main(sys.argv[1:]))
