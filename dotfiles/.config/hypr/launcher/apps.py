"""App list, categories, search ranking and saved choices for the Floral launcher.

Kept free of GTK so it can be tested anywhere. The window lives in launcher.py.
"""
from dataclasses import dataclass, field
import json
import math
import os
from pathlib import Path
import re
import shlex

# Sidebar order. Each entry: id, label, icon name, freedesktop categories that land there.
# An app goes to the first entry whose categories it lists, so Settings wins over System
# and Games over everything else.
CATEGORIES = (
    ('internet', 'Internet', 'applications-internet', ('Network', 'WebBrowser', 'Email', 'Chat',
                                                        'InstantMessaging', 'FileTransfer', 'P2P')),
    ('office', 'Office', 'applications-office', ('Office', 'WordProcessor', 'Spreadsheet',
                                                  'Presentation', 'Calendar', 'ContactManagement')),
    ('development', 'Development', 'applications-development', ('Development', 'IDE', 'TextEditor')),
    ('graphics', 'Graphics', 'applications-graphics', ('Graphics', 'Photography', '2DGraphics',
                                                        '3DGraphics', 'RasterGraphics', 'VectorGraphics')),
    ('media', 'Media', 'applications-multimedia', ('AudioVideo', 'Audio', 'Video', 'Music', 'Player',
                                                    'Recorder', 'TV')),
    ('games', 'Games', 'applications-games', ('Game',)),
    ('education', 'Education', 'applications-science', ('Education', 'Science')),
    ('settings', 'Settings', 'preferences-system', ('Settings', 'DesktopSettings', 'HardwareSettings')),
    ('system', 'System', 'applications-system', ('System', 'TerminalEmulator', 'Monitor', 'FileManager',
                                                  'PackageManager', 'Security')),
    ('utilities', 'Utilities', 'applications-utilities', ('Utility', 'Accessories', 'Archiving',
                                                          'Compression', 'Calculator', 'Viewer')),
)
# Games is checked first so a game tagged Graphics or AudioVideo still counts as a game.
_PRIORITY = ('games', 'settings') + tuple(c[0] for c in CATEGORIES if c[0] not in ('games', 'settings'))
OTHER = ('other', 'Other', 'applications-other')
ALL = ('all', 'All apps', 'view-app-grid-symbolic')
FAVORITES = ('favorites', 'Favorites', 'starred-symbolic')
HIDDEN = ('hidden', 'Hidden', 'view-conceal-symbolic')
FREQUENT_COUNT = 6


@dataclass
class App:
    id: str                       # desktop file id, e.g. firefox.desktop
    name: str
    generic: str = ''
    keywords: tuple = ()
    executable: str = ''
    categories: tuple = ()
    icon: object = None           # Gio.Icon, or None; never inspected here
    info: object = field(default=None, repr=False, compare=False)
    commandline: str = ''         # Exec= after key-file unescaping
    workdir: str = ''             # Path=
    terminal: bool = False
    filename: str = ''

    @property
    def category(self):
        return category_of(self.categories)


# uwsm reads Exec= by the letter of the spec and refuses these outside double quotes.
# Wine writes its shortcuts as `wine C:\\\\Program\\ Files\\\\...`, so uwsm rejects them
# while GLib (and every other launcher) runs them fine.
_UWSM_UNQUOTED = set("\t\n'\\><~|&;$*?#()`")
_FIELD_ARGS = {'%f', '%F', '%u', '%U'}
# uwsm also refuses ids outside this pattern; Wine names them after the Start menu
# path, spaces and all (wine-Programs-Safe Exam Browser.desktop).
_UWSM_ID = re.compile(r'\A[a-zA-Z0-9_][a-zA-Z0-9_.-]*\.desktop\Z')


def uwsm_accepts(commandline):
    """True when uwsm can parse this Exec line itself (mirrors its tokenizer)."""
    quoted = escaped = False
    for char in commandline.strip():
        if quoted:
            if escaped:
                escaped = False
            elif char == '"':
                quoted = False
            elif char == '\\':
                escaped = True
            elif char in '`$':
                return False
        elif char == '"':
            quoted = True
        elif char in _UWSM_UNQUOTED:
            return False
    return not quoted


def exec_argv(app):
    """Exec= as an argv with no files passed, the way GLib would run it."""
    try:
        words = shlex.split(app.commandline)
    except ValueError:
        return []
    argv = []
    for word in words:
        if word in _FIELD_ARGS or word == '%i':
            continue
        word = re.sub(r'%[fFuUdDnNvm]', '', word)
        word = word.replace('%c', app.name).replace('%k', app.filename).replace('%%', '%')
        if word or argv:
            argv.append(word)
    return argv


def launch_command(app, have_uwsm):
    """(argv, cwd) that starts app under uwsm, or (None, None) to let GLib launch it.

    Entries uwsm can parse, with an id it accepts, go by id so it keeps their name and Path=. The rest (Wine
    shortcuts) get the argv GLib would build, run from their Path= folder.
    """
    if not have_uwsm:
        return None, None
    if _UWSM_ID.match(app.id) and (not app.commandline or uwsm_accepts(app.commandline)):
        return ['uwsm', 'app', '--', app.id], None
    argv = exec_argv(app)
    if not argv:
        return None, None
    cwd = app.workdir if app.workdir and os.path.isdir(app.workdir) else None
    name = re.sub(r'[^A-Za-z0-9_.-]', '_', app.id.removesuffix('.desktop')) or 'app'
    return ['uwsm', 'app', '-a', name] + (['-T'] if app.terminal else []) + ['--'] + argv, cwd


def category_of(categories):
    present = set(categories)
    by_id = {entry[0]: entry for entry in CATEGORIES}
    for key in _PRIORITY:
        if present & set(by_id[key][3]):
            return key
    return OTHER[0]


def state_path():
    base = Path(os.environ.get('XDG_STATE_HOME') or Path.home() / '.local/state')
    return base / 'floral/launcher.json'


class State:
    """Launch counts, favorites and hidden apps. Small, written on every change."""

    def __init__(self, path=None):
        self.path = Path(path) if path else state_path()
        self.counts, self.favorites, self.hidden = {}, [], []
        try:
            data = json.loads(self.path.read_text())
        except (OSError, ValueError):
            data = {}
        if isinstance(data, dict):
            counts = data.get('counts', {})
            if isinstance(counts, dict):
                self.counts = {k: float(v) for k, v in counts.items()
                               if isinstance(k, str) and isinstance(v, (int, float)) and not isinstance(v, bool)}
            for name in ('favorites', 'hidden'):
                value = data.get(name, [])
                if isinstance(value, list):
                    setattr(self, name, [v for v in value if isinstance(v, str)])

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix('.tmp')
        temporary.write_text(json.dumps({'counts': self.counts, 'favorites': self.favorites,
                                         'hidden': self.hidden}, indent=1) + '\n')
        temporary.replace(self.path)

    def launched(self, app_id):
        # Older launches fade slowly so the Frequently used row follows changing habits.
        for key in list(self.counts):
            self.counts[key] *= 0.98
            if self.counts[key] < 0.05:
                del self.counts[key]
        self.counts[app_id] = self.counts.get(app_id, 0) + 1
        self.save()

    def toggle(self, name, app_id):
        items = getattr(self, name)
        if app_id in items:
            items.remove(app_id)
        else:
            items.append(app_id)
        self.save()
        return app_id in items


def sort_key(app):
    return app.name.casefold()


def visible(apps, state):
    hidden = set(state.hidden)
    return sorted((a for a in apps if a.id not in hidden), key=sort_key)


def frequent(apps, state, count=FREQUENT_COUNT):
    used = [a for a in apps if state.counts.get(a.id, 0) > 0]
    used.sort(key=lambda a: (-state.counts[a.id], sort_key(a)))
    return used[:count]


def sidebar(apps, state):
    """(id, label, icon, count) for every non-empty group, in sidebar order."""
    shown = visible(apps, state)
    rows = [(*ALL, len(shown))]
    favorites = [a for a in shown if a.id in state.favorites]
    if favorites:
        rows.append((*FAVORITES, len(favorites)))
    for key, label, icon, _ in CATEGORIES:
        count = sum(1 for a in shown if a.category == key)
        if count:
            rows.append((key, label, icon, count))
    other = sum(1 for a in shown if a.category == OTHER[0])
    if other:
        rows.append((*OTHER, other))
    hidden = sum(1 for a in apps if a.id in state.hidden)
    if hidden:
        rows.append((*HIDDEN, hidden))
    return rows


def in_group(apps, state, group):
    if group == HIDDEN[0]:
        return sorted((a for a in apps if a.id in state.hidden), key=sort_key)
    shown = visible(apps, state)
    if group == ALL[0]:
        return shown
    if group == FAVORITES[0]:
        order = {app_id: i for i, app_id in enumerate(state.favorites)}
        return sorted((a for a in shown if a.id in order), key=lambda a: order[a.id])
    return [a for a in shown if a.category == group]


def _words(text):
    return [w for w in re.split(r'[\s\-_.]+', text.casefold()) if w]


def _subsequence(needle, hay):
    position = 0
    for char in needle:
        position = hay.find(char, position) + 1
        if not position:
            return False
    return True


def match_score(app, query):
    """0 when the app does not match; higher is better."""
    query = query.strip().casefold()
    if not query:
        return 0
    name = app.name.casefold()
    if name == query:
        return 120
    if name.startswith(query):
        return 100
    if any(w.startswith(query) for w in _words(app.name)):
        return 85
    if query in name:
        return 70
    extra = ' '.join((app.generic, ' '.join(app.keywords), app.executable, app.id.removesuffix('.desktop')))
    if any(w.startswith(query) for w in _words(extra)):
        return 50
    if query in extra.casefold():
        return 35
    if len(query) > 1 and _subsequence(query, name):
        return 20
    return 0


def search(apps, state, query):
    """Matching visible apps, best first; how often you open an app breaks near-ties."""
    hidden = set(state.hidden)
    scored = []
    for app in apps:
        if app.id in hidden:
            continue
        score = match_score(app, query)
        if score:
            scored.append((score + 6 * math.log1p(state.counts.get(app.id, 0)), app))
    scored.sort(key=lambda pair: (-pair[0], sort_key(pair[1])))
    return [app for _, app in scored]


SKIP_DIRS = {'node_modules', '__pycache__', 'venv', 'site-packages', 'target', 'build', 'dist'}


def home_files(folders, limit=20000, depth=4):
    """(name, folder, modified, uri) for the files in FOLDERS (your Documents, Downloads…).

    Hidden files and folders, and build or package folders, are skipped; the walk stops at
    DEPTH levels and LIMIT files so a huge folder can't slow the launcher down.
    """
    home = str(Path.home())
    found, seen = [], set()
    for top in folders:
        top = os.path.realpath(top)
        if top in seen or not os.path.isdir(top) or top == os.path.realpath(home):
            continue
        seen.add(top)
        base = top.count(os.sep)
        for root, dirs, names in os.walk(top):
            dirs[:] = [d for d in dirs if not d.startswith('.') and d not in SKIP_DIRS]
            if root.count(os.sep) - base >= depth:
                dirs[:] = []
            folder = root.replace(home, '~', 1)
            for name in names:
                if name.startswith('.'):
                    continue
                path = os.path.join(root, name)
                try:
                    modified = int(os.stat(path).st_mtime)
                except OSError:
                    continue
                found.append((name, folder, modified, Path(path).as_uri()))
                if len(found) >= limit:
                    return found
    return found


def match_files(files, query, limit=6):
    """Files whose name holds every word of the query, best first (each file once).

    FILES are (name, folder, modified, uri) tuples; names that start with the query come
    first, then the newest.
    """
    words = query.casefold().split()
    if not words or len(query.strip()) < 2:
        return []
    found, uris = [], set()
    for name, folder, modified, uri in files:
        lower = name.casefold()
        if uri not in uris and all(word in lower for word in words):
            uris.add(uri)
            found.append((0 if lower.startswith(words[0]) else 1, -modified, name, folder, uri))
    found.sort(key=lambda item: item[:3])
    return [(name, folder, uri) for _f, _m, name, folder, uri in found[:limit]]
