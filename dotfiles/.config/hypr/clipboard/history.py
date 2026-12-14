"""Clipboard history data for the picker: cliphist entries plus pinned items (no GTK)."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time

STATE = Path(os.environ.get('XDG_STATE_HOME', Path.home() / '.local/state')) / 'floral/clipboard'
IMAGE = re.compile(r'^\[\[ binary data (?P<size>[\d.]+ \w+) (?P<format>\w+) (?P<width>\d+)x(?P<height>\d+) \]\]$')
LINK = re.compile(r'^(https?|ftp)://\S+$|^www\.\S+\.\S+$', re.I)
FILTERS = ('All', 'Text', 'Images', 'Links', 'Pinned')
TERMINALS = {'kitty', 'foot', 'footclient', 'alacritty', 'wezterm', 'org.wezfurlong.wezterm',
             'com.mitchellh.ghostty', 'ghostty', 'xterm', 'konsole', 'org.gnome.console', 'st'}


def kind(preview):
    if IMAGE.match(preview):
        return 'image'
    if LINK.match(preview.strip()):
        return 'link'
    return 'text'


def describe(preview):
    """Title and the small line under it."""
    match = IMAGE.match(preview)
    if match:
        return 'Image', f"Image · {match['width']}×{match['height']} {match['format'].upper()} · {match['size']}"
    text = ' '.join(preview.split())
    if kind(preview) == 'link':
        return text, 'Link'
    return text, f'Text · {len(preview)} characters' if len(preview) < 1000 else 'Text'


def entries(output):
    """Parse `cliphist list`: one "id<TAB>preview" per line, newest first."""
    items = []
    for line in output.splitlines():
        ident, tab, preview = line.partition('\t')
        if not tab or not ident.strip().isdigit():
            continue
        title, meta = describe(preview)
        items.append({'source': 'history', 'line': line, 'id': ident.strip(), 'preview': preview,
                      'kind': kind(preview), 'title': title, 'meta': meta})
    return items


def cliphist(*args, data=None, timeout=5):
    return subprocess.run(['cliphist', *args], input=data, capture_output=True, timeout=timeout).stdout


def history():
    try:
        return entries(cliphist('list').decode(errors='replace'))
    except (OSError, subprocess.SubprocessError):
        return []


def decode(item):
    if item['source'] == 'pin':
        return (STATE / 'pins' / item['file']).read_bytes()
    return cliphist('decode', data=item['line'].encode())


def delete(item):
    if item['source'] == 'pin':
        unpin(item)
    else:
        cliphist('delete', data=item['line'].encode())


def wipe():
    """Clear the history; pins stay."""
    cliphist('wipe')


# --- pins -------------------------------------------------------------------------
def _index_path():
    return STATE / 'pins.json'


def pins():
    try:
        data = json.loads(_index_path().read_text())
        return [dict(item, source='pin') for item in data if isinstance(item, dict) and 'file' in item]
    except (OSError, ValueError):
        return []


def _save(items):
    STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
    temporary = _index_path().with_suffix('.tmp')
    keep = [{k: v for k, v in item.items() if k != 'source'} for item in items]
    with open(temporary, 'w', opener=lambda p, f: os.open(p, f, 0o600)) as stream:
        json.dump(keep, stream, indent=1)
    temporary.replace(_index_path())


def pin(item, data):
    folder = STATE / 'pins'
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    name = hashlib.sha256(data).hexdigest()[:24]
    path = folder / name
    if not path.exists():
        with open(path, 'wb', opener=lambda p, f: os.open(p, f, 0o600)) as stream:
            stream.write(data)
    current = [p for p in pins() if p['file'] != name]
    current.insert(0, {'file': name, 'preview': item['preview'], 'kind': item['kind'],
                       'title': item['title'], 'meta': item['meta'], 'pinned': int(time.time())})
    _save(current)
    return name


def unpin(item):
    current = pins()
    _save([p for p in current if p['file'] != item['file']])
    if not any(p['file'] == item['file'] for p in pins()):
        (STATE / 'pins' / item['file']).unlink(missing_ok=True)


def pinned_digest(data):
    return hashlib.sha256(data).hexdigest()[:24]


# --- listing ----------------------------------------------------------------------
def matches(item, query, view):
    if view == 'Text' and item['kind'] != 'text':
        return False
    if view == 'Images' and item['kind'] != 'image':
        return False
    if view == 'Links' and item['kind'] != 'link':
        return False
    if view == 'Pinned' and item['source'] != 'pin':
        return False
    words = query.lower().split()
    haystack = f"{item['title']} {item['preview']} {item['meta']}".lower()
    return all(word in haystack for word in words)


def listing(pinned, recent, query='', view='All'):
    """Pinned first, then history; a history entry equal to a pin's preview is not repeated."""
    seen = {p['preview'] for p in pinned}
    recent = [r for r in recent if r['preview'] not in seen]
    return ([p for p in pinned if matches(p, query, view)],
            [] if view == 'Pinned' else [r for r in recent if matches(r, query, view)])


def paste_keys(window_class):
    """wtype arguments for pasting into the focused app (terminals use Ctrl+Shift+V)."""
    if (window_class or '').lower() in TERMINALS:
        return ['-M', 'ctrl', '-M', 'shift', '-k', 'v', '-m', 'shift', '-m', 'ctrl']
    return ['-M', 'ctrl', '-k', 'v', '-m', 'ctrl']


def mime(item, data):
    if item['kind'] != 'image':
        return 'text/plain;charset=utf-8'
    if data.startswith(b'\x89PNG'):
        return 'image/png'
    if data[:3] == b'\xff\xd8\xff':
        return 'image/jpeg'
    if data[:4] == b'GIF8':
        return 'image/gif'
    if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        return 'image/webp'
    return 'image/png'
