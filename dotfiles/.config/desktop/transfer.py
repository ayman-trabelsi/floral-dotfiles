"""Carry personal settings to another machine: floral export / floral import.

Git holds the shared desktop; this archive holds what Git deliberately does not:
the runtime manifest's personal files, personal overrides, shell additions,
autostart and launcher overrides, opt-in choices and the wallpapers they use.
Generated files are left out (design/apply.py rebuilds them) and so are secrets
(llama.env) and the machine profile. Display layouts are machine-specific and
are only carried with --displays.

Home paths are stored as @HOME@ so the archive works under another user name.
"""
from datetime import datetime, timezone
import fnmatch
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import tarfile

from floral_paths import floral_link, source_of

FORMAT = 1
MANIFEST = 'floral-export.json'
TOKEN = '@HOME@'
MAX_FILE = 50 * 1024 ** 2
MAX_TOTAL = 300 * 1024 ** 2

# Paths below ~/.config (glob patterns) besides the manifest's personal list.
EXTRA = ('hypr/local.lua', 'hypr/custom/*.lua', 'dark-floral/design.json', 'dark-floral/update.json', 'themes/.current',
         'bash/local.sh', 'bash/profile.local.sh', 'autostart/*.desktop', 'desktop-overrides/*.desktop')
DISPLAYS = ('hypr/monitors.lua', 'nwg-displays/*')
NEVER = ('llama.env', 'dark-floral/migrations.json')
STATE = ('modules.json', 'power-mode')  # in ~/.local/state/floral; the profile stays per machine
IMAGES = ('.png', '.jpg', '.jpeg', '.webp')


def _matches(name, patterns):
    return any(fnmatch.fnmatchcase(name, p) for p in patterns)


def allowed(member, displays=False, personal=()):
    """Whether an archive member may be written; import re-checks every name with this."""
    path = PurePosixPath(member)
    if path.is_absolute() or '..' in path.parts or len(path.parts) < 2:
        return False
    area, name = path.parts[0], str(PurePosixPath(*path.parts[1:]))
    if area == 'config':
        if _matches(name, NEVER) or (not displays and _matches(name, DISPLAYS)):
            return False
        return name in personal or _matches(name, EXTRA) or _matches(name, DISPLAYS)
    if area == 'state':
        return name in STATE
    if area == 'home':
        return name.lower().endswith(IMAGES) and not name.startswith('.config/')
    return False


def _personal(root):
    try:
        return set(json.loads((Path(root) / 'desktop/runtime-files.json').read_text()).get('personal', []))
    except (OSError, ValueError):
        return set()


def _tracked(root):
    import subprocess
    try:
        out = subprocess.run(['git', '-C', str(source_of(root)), 'ls-files', '-z'], capture_output=True, text=True, timeout=30)
        return set(filter(None, out.stdout.split('\0'))) if out.returncode == 0 else set()
    except (OSError, subprocess.TimeoutExpired):
        return set()


def _wallpapers(root, home):
    try:
        text = (Path(root) / 'hypr/hyprpaper.conf').read_text()
    except OSError:
        return []
    found = []
    for raw in re.findall(r'^\s*path\s*=\s*(.+?)\s*$', text, re.M):
        path = Path(os.path.expandvars(raw.replace(TOKEN, str(home)))).expanduser()
        try:
            relative = path.resolve().relative_to(Path(home).resolve())
        except (OSError, ValueError):
            continue
        if path.is_file() and not path.is_symlink():
            found.append(relative.as_posix())
    return found


def collect(root, home, state, displays=False):
    """(archive name, source path) pairs for everything that would be exported."""
    root, home, state = Path(root), Path(home), Path(state)
    personal, tracked = _personal(root), _tracked(root)
    names = set(personal)
    for pattern in EXTRA + DISPLAYS:
        names.update(str(p.relative_to(root)) for p in root.glob(pattern) if p.is_file())
    pairs = [('config/' + n, root / n) for n in sorted(names)
             if n not in tracked and (root / n).is_file() and not (root / n).is_symlink()]
    pairs += [('state/' + n, state / n) for n in STATE if (state / n).is_file()]
    pairs += [('home/' + n, home / n) for n in _wallpapers(root, home)]  # shipped ones are refused below
    return [(name, path) for name, path in pairs if allowed(name, displays, personal)]


def _portable(data, home):
    try:
        return data.decode().replace(str(home), TOKEN).encode()
    except UnicodeDecodeError:
        return data


def export(root, home, state, destination, displays=False, now=None):
    pairs = collect(root, home, state, displays)
    total = 0
    destination = Path(destination)
    with open(destination, 'xb', opener=lambda p, flags: os.open(p, flags, 0o600)) as stream:
        with tarfile.open(fileobj=stream, mode='w:gz') as archive:
            def put(name, data):
                info = tarfile.TarInfo(name)
                info.size, info.mode, info.mtime = len(data), 0o600, int((now or datetime.now(timezone.utc)).timestamp())
                archive.addfile(info, io.BytesIO(data))
            written = []
            for name, path in pairs:
                size = path.stat().st_size
                if size > MAX_FILE or total + size > MAX_TOTAL:
                    continue
                data = path.read_bytes()
                put(name, _portable(data, home) if not name.startswith('home/') else data)
                total += size
                written.append(name)
            manifest = dict(format=FORMAT, displays=displays, files=written,
                            created=(now or datetime.now(timezone.utc)).isoformat(timespec='seconds'))
            put(MANIFEST, (json.dumps(manifest, indent=2) + '\n').encode())
    return written


def read_archive(source, root):
    """Validated {name: bytes} and the manifest; raises ValueError on anything unexpected."""
    personal = _personal(root)
    files, total = {}, 0
    try:
        with tarfile.open(source, mode='r:gz') as archive:
            members = archive.getmembers()
            if len(members) > 2000:
                raise ValueError('Archive has too many entries.')
            by_name = {m.name: m for m in members}
            if MANIFEST not in by_name or not by_name[MANIFEST].isfile():
                raise ValueError('Not a Floral export (no floral-export.json).')
            manifest = json.loads(archive.extractfile(by_name[MANIFEST]).read())
            if manifest.get('format') != FORMAT:
                raise ValueError('Made by a newer Floral; update first.')
            displays = bool(manifest.get('displays'))
            for member in members:
                if member.name == MANIFEST:
                    continue
                if not member.isfile() or not allowed(member.name, displays, personal) or member.name in files:
                    raise ValueError(f'Refusing unexpected archive entry: {member.name}')
                total += member.size
                if member.size > MAX_FILE or total > MAX_TOTAL:
                    raise ValueError('Archive is larger than an export can be.')
                files[member.name] = archive.extractfile(member).read()
    except (OSError, tarfile.TarError, json.JSONDecodeError) as error:
        raise ValueError(f'Cannot read {source}: {error}') from error
    return files, manifest


def _base(name, root, home, state):
    return {'config': Path(root), 'state': Path(state), 'home': Path(home)}[name.split('/', 1)[0]]


def destination(name, root, home, state):
    return _base(name, root, home, state) / name.split('/', 1)[1]


def plan(files, root, home, state):
    """(name, target, data, status) with status new, changed or same."""
    rows = []
    for name, data in sorted(files.items()):
        target = destination(name, root, home, state)
        if not name.startswith('home/'):
            try:
                data = data.decode().replace(TOKEN, str(home)).encode()
            except UnicodeDecodeError:
                pass
        if target.is_file():
            status = 'same' if target.read_bytes() == data else 'changed'
        else:
            status = 'new'
        rows.append((name, target, data, status))
    return rows


def _safe_parent(target, base):
    """Create parents below base, refusing to follow a symlink out of it."""
    base = Path(base)
    for parent in reversed(target.parents):
        if parent == base or base not in parent.parents:
            continue
        if parent.is_symlink() and not floral_link(parent, base):
            raise ValueError(f'Refusing to write through a symlink: {parent}')
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_symlink():
        raise ValueError(f'Refusing to replace a symlink: {target}')


def apply(rows, root, home, state, backups):
    """Write new and changed files; the old copies go to `backups` first."""
    written = []
    for name, target, data, status in rows:
        if status == 'same':
            continue
        _safe_parent(target, _base(name, root, home, state))
        if status == 'changed':
            saved = Path(backups) / name
            saved.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            shutil.copy2(target, saved)
        temporary = target.with_name('.' + target.name + '.floral-import')
        with open(temporary, 'wb', opener=lambda p, flags: os.open(p, flags, 0o600)) as stream:
            stream.write(data)
        if target.exists():
            shutil.copymode(target, temporary)
        elif name.startswith('config/bash/'):
            temporary.chmod(0o600)
        temporary.replace(target)
        written.append(name)
    return written
