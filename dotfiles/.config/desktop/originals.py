"""What each home path Floral manages held before Floral first replaced it.

setup_desktop.py writes a path into this record the first time it sees it and never
again, so a reinstall cannot replace the original with a Floral link. `floral
uninstall` puts these back. The record lives in ~/.local/state/dark-floral/originals/:
record.json says what each path was (a file, a link or absent) and home/ keeps the
saved files. It does not depend on the per-run install-*/ snapshots.

Installs from before this record existed only have those snapshots. recover() reads
the oldest one that knows a path. When even that one holds a Floral link, the original
is unknown: it is reported, never guessed.
"""
import json
import os
from pathlib import Path
import shutil

FOLDER = 'originals'
DBUS = '.local/share/dbus-1/services/'


def managed_home(root):
    """{home path: the file in ~/.config it links to} for every link setup_desktop.py makes."""
    root = Path(root)
    links = {'.bashrc': 'bash/bashrc', '.bash_profile': 'bash/bash_profile',
             '.local/bin/theme-switch': 'themes/theme-switch', '.local/bin/floral': 'desktop/floral'}
    links.update({'.local/share/applications/' + p.name: 'desktop-overrides/' + p.name
                  for p in sorted((root / 'desktop-overrides').glob('*.desktop'))})
    links.update({DBUS + p.name: 'desktop/dbus/' + p.name for p in sorted((root / 'desktop/dbus').glob('*.service'))})
    return links


def floral_places(root):
    """Folders a link must not point into once Floral is gone: the clone and ~/.config's Floral entries."""
    root = Path(root)
    places = set()
    try:
        source = (root / 'desktop').resolve().parent
    except OSError:
        return []
    places.add(Path(root).parent / '.local/share/floral-dotfiles')
    places.update(root / source for source in managed_home(root).values())
    if source != root.resolve():
        places.add(source.parent.parent if source.parent.name == 'dotfiles' else source)
        places.update(p for p in root.iterdir() if p.is_symlink() and p.resolve().parent == source)
    else:
        import links
        places.update(root / name for name in links.entries(source))
    return sorted(places)


def points_into(link, places):
    """True when the symlink at link (or a saved link target) leads into one of places."""
    link = Path(link)
    try:
        target = os.readlink(link)
    except OSError:
        return False
    return target_into(link.parent, target, places)


def target_into(parent, target, places):
    lexical = Path(os.path.normpath(Path(parent) / target))
    candidates = {lexical}
    try:
        candidates.add(lexical.resolve())
    except OSError:
        pass
    for place in places:
        place = Path(place)
        options = {place}
        try:
            options.add(place.resolve())
        except OSError:
            pass
        for path in candidates:
            if any(path == o or o in path.parents for o in options):
                return True
    return False


def folder(state):
    return Path(state) / FOLDER


def load(state):
    """{path: entry}; entry kind is file (saved holds the copy), symlink (target), absent or unknown."""
    try:
        data = json.loads((folder(state) / 'record.json').read_text())
        return data.get('entries', {}) if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(state, entries):
    path = folder(state) / 'record.json'
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(dict(version=1, entries=entries), indent=2, sort_keys=True) + '\n')
    temporary.replace(path)


def snapshots(state):
    """The installer's per-run snapshots, oldest first."""
    rows = []
    for path in Path(state).glob('install-*'):
        if path.is_dir() and not path.is_symlink():
            marker = path / 'absent.json'
            rows.append(((marker if marker.exists() else path).stat().st_mtime, path.name, path))
    return [path for _, _, path in sorted(rows)]


def _read(path):
    """What is at path now, as an entry (without a saved copy)."""
    if path.is_symlink():
        return dict(kind='symlink', target=os.readlink(path))
    if path.is_file():
        return dict(kind='file')
    if path.exists():
        return None  # a folder: setup refuses to replace it, so there is nothing to record
    return dict(kind='absent')


def from_history(state, home, name, places):
    """The oldest install snapshot's view of name: (entry, file to copy) or (unknown entry, None)."""
    for snapshot in snapshots(state):
        saved = snapshot / 'home' / name
        try:
            absent = json.loads((snapshot / 'absent.json').read_text())
        except (OSError, ValueError):
            absent = []
        if saved.is_symlink():
            target = os.readlink(saved)
            # The snapshot keeps the link text; judge it from where the link really lived.
            if target_into(Path(home) / Path(name).parent, target, places):
                return dict(kind='unknown', why=f'the oldest install backup ({snapshot.name}) already '
                            'held a link into Floral'), None
            return dict(kind='symlink', target=target, came_from=snapshot.name), None
        if saved.is_file():
            return dict(kind='file', came_from=snapshot.name), saved
        if 'home/' + name in absent:
            return dict(kind='absent', came_from=snapshot.name), None
    return dict(kind='unknown', why='no install backup knows what was there before Floral'), None


def recover(state, home, names, places):
    """Entries for names without touching anything: the record first, then old snapshots."""
    entries = load(state)
    result = {}
    for name in names:
        if name in entries:
            entry = dict(entries[name])
            if entry.get('kind') == 'file':
                entry['saved'] = str(folder(state) / 'home' / name)
            result[name] = entry
            continue
        current = Path(home) / name
        if (current.exists() or current.is_symlink()) and not points_into(current, places):
            continue  # never replaced by Floral: nothing to put back
        entry, saved = from_history(state, home, name, places)
        if saved:
            entry['saved'] = str(saved)
        result[name] = entry
    return result


def record(state, home, names, places):
    """Add names not yet in the record, before setup_desktop.py replaces them. Returns new names."""
    entries = load(state)
    added = []
    for name in names:
        if name in entries:
            continue
        current = Path(home) / name
        if current.is_symlink() and points_into(current, places):
            entry, saved = from_history(state, home, name, places)  # an install from before this record
        else:
            entry, saved = _read(current), current
            if entry is None:
                continue
            if entry['kind'] != 'file':
                saved = None
        if saved is not None:
            folder(state).mkdir(parents=True, exist_ok=True, mode=0o700)
            copy = folder(state) / 'home' / name
            copy.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(saved, copy)
        entries[name] = entry
        added.append(name)
    if added:
        folder(state).mkdir(parents=True, exist_ok=True, mode=0o700)
        _save(state, entries)
    return added
