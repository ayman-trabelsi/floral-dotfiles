"""Emoji list, search and recently used emoji for the Floral emoji picker.

The list is emoji.tsv next to this file (emoji, group, name, keywords). Recently used
emoji are kept in ~/.local/state/floral/emoji.json, newest first.
"""
from collections import namedtuple
import json
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / 'emoji.tsv'
RECENT_COUNT = 30
RECENT = 'Recent'

Emoji = namedtuple('Emoji', 'char group name keywords')

# Tab order, with the emoji drawn on each tab and a short label for the preview.
GROUPS = (
    (RECENT, '\U0001F552', 'Recently used'),
    ('Smileys & Emotion', '\U0001F600', 'Smileys'),
    ('People & Body', '\U0001F44B', 'People'),
    ('Animals & Nature', '\U0001F33F', 'Nature'),
    ('Food & Drink', '\U0001F354', 'Food'),
    ('Activities', '⚽', 'Activities'),
    ('Travel & Places', '✈️', 'Travel'),
    ('Objects', '\U0001F4A1', 'Objects'),
    ('Symbols', '❤️', 'Symbols'),
    ('Flags', '\U0001F3F3️', 'Flags'),
)
GROUP_NAMES = tuple(name for name, _icon, _label in GROUPS)
SHORT = {name: label for name, _icon, label in GROUPS}


def load(path=DATA):
    emojis = []
    try:
        lines = Path(path).read_text(encoding='utf-8').splitlines()
    except OSError:
        return emojis
    for line in lines:
        if not line or line.startswith('#'):
            continue
        parts = line.split('\t')
        if len(parts) < 3:
            continue
        keywords = parts[3] if len(parts) > 3 else ''
        emojis.append(Emoji(parts[0], parts[1], parts[2], keywords))
    return emojis


def in_group(emojis, group, recent=()):
    if group == RECENT:
        known = {e.char: e for e in emojis}
        return [known[c] for c in recent if c in known]
    return [e for e in emojis if e.group == group]


def _score(emoji, words):
    """Higher is better; 0 means some word does not match at all."""
    name = emoji.name.casefold()
    name_words = name.replace('-', ' ').replace(':', ' ').split()
    keywords = emoji.keywords.casefold().split()
    total = 0
    for word in words:
        if word == name:
            total += 100
        elif any(w == word for w in name_words):
            total += 40
        elif any(w.startswith(word) for w in name_words):
            total += 25
        elif any(k == word for k in keywords):
            total += 15
        elif any(k.startswith(word) for k in keywords):
            total += 8
        elif word in name or word in emoji.keywords.casefold():
            total += 3
        else:
            return 0
    return total


def search(emojis, query, recent=(), limit=240):
    """Emoji whose name or keywords contain every word of the query, best first.

    Ties keep the list's own order, with recently used emoji ahead.
    """
    words = query.casefold().split()
    if not words:
        return []
    if any(e.char == query.strip() for e in emojis):
        return [e for e in emojis if e.char == query.strip()]
    rank = {char: index for index, char in enumerate(recent)}
    scored = []
    for order, emoji in enumerate(emojis):
        score = _score(emoji, words)
        if score:
            boost = 5 if emoji.char in rank else 0
            scored.append((-(score + boost), order, emoji))
    scored.sort(key=lambda item: item[:2])
    return [emoji for _s, _o, emoji in scored[:limit]]


def state_path():
    base = Path(os.environ.get('XDG_STATE_HOME') or Path.home() / '.local/state')
    return base / 'floral/emoji.json'


def recent(path=None):
    path = Path(path or state_path())
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return []
    items = data.get('recent', []) if isinstance(data, dict) else []
    return [c for c in items if isinstance(c, str)][:RECENT_COUNT]


def remember(char, path=None):
    """Put CHAR first in the recently used list and save it."""
    path = Path(path or state_path())
    items = [char] + [c for c in recent(path) if c != char]
    items = items[:RECENT_COUNT]
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix('.tmp')
        temp.write_text(json.dumps({'recent': items}, ensure_ascii=False), encoding='utf-8')
        temp.replace(path)
    except OSError:
        pass
    return items
