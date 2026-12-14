#!/usr/bin/env python3
"""Language, keyboard, time zone and clock style, read from the Arch install.

The Arch installer (or `localectl`, `timedatectl`) already records what the person
chose. Floral reads it instead of starting every machine on a "us" keyboard and a
24-hour clock:

- keyboard: localectl's X11 layout, then /etc/X11/xorg.conf.d, then the XKB lines
  or the KEYMAP in /etc/vconsole.conf (console keymap names mapped to XKB ones);
- language: LANG and LC_TIME in /etc/locale.conf;
- time zone: the /etc/localtime link;
- clock: 12 or 24 hours from the language's own time format, unless you pick one.

Your clock choice is kept in hypr/settings/region.json ("auto", "12" or "24").

    region.py            print what was found and where it came from
    region.py --json     the same as JSON
    region.py --apply    use it: keyboard layout (only if none was chosen yet) and clock
"""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from floral_paths import CONFIG  # noqa: E402

# Console keymaps (vconsole KEYMAP) whose XKB layout has another name or a variant.
# Anything else uses the part before the first "-" when XKB knows it ("fr-latin1" -> fr).
KEYMAPS = {
    'uk': ('gb', ''), 'azerty': ('fr', ''), 'fr-bepo': ('fr', 'bepo'), 'fr-bepo-latin9': ('fr', 'bepo'),
    'fr_CH': ('ch', 'fr'), 'fr_CH-latin1': ('ch', 'fr'), 'sg': ('ch', ''), 'sg-latin1': ('ch', ''),
    'de_CH-latin1': ('ch', ''), 'dvorak': ('us', 'dvorak'), 'colemak': ('us', 'colemak'),
    'us-acentos': ('us', 'intl'), 'la-latin1': ('latam', ''), 'br-abnt2': ('br', ''),
    'cf': ('ca', 'fr'), 'cz-qwertz': ('cz', ''), 'slovene': ('si', ''), 'croat': ('hr', ''),
    'dk-latin1': ('dk', ''), 'no-latin1': ('no', ''), 'sv-latin1': ('se', ''), 'fi': ('fi', ''),
    'mac-us': ('us', 'mac'), 'mac-fr': ('fr', 'mac'), 'mac-de-latin1': ('de', 'mac'),
    'jp106': ('jp', ''), 'ara': ('ara', ''), 'gr': ('gr', ''), 'ru': ('ru', ''), 'ua': ('ua', ''),
    'trq': ('tr', ''), 'trf': ('tr', 'f'), 'et': ('ee', ''), 'il': ('il', ''), 'kr': ('kr', ''),
}
# Places whose own language writes the time as 12 hours, for when `locale` can't tell.
TWELVE_HOUR = ('en_US', 'en_CA', 'en_AU', 'en_NZ', 'en_PH', 'en_IN', 'hi_IN', 'ur_PK', 'ar_EG', 'ar_SA')
LAYOUT = re.compile(r'[a-z]{2,12}(,[a-z]{2,12}){0,3}')
VARIANT = re.compile(r'[a-z0-9_-]{0,20}(,[a-z0-9_-]{0,20}){0,3}')
OPTIONS = re.compile(r'[a-z0-9_:+-]{0,40}(,[a-z0-9_:+-]{1,40}){0,7}')
CLOCK_FORMATS = {'24': ('%H:%M', '%H:%M'), '12': ('%I:%M %p', '%-I:%M %p')}  # (Waybar, date)
SETTINGS = 'hypr/settings/region.json'


def _run(*args, env=None):
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=10, env=env).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ''


def assignments(path):
    """KEY=value lines of a shell-style file such as /etc/locale.conf."""
    values = {}
    try:
        text = Path(path).read_text()
    except (OSError, UnicodeDecodeError):
        return values
    for line in text.splitlines():
        key, sep, value = line.strip().partition('=')
        if sep and re.fullmatch(r'[A-Z_][A-Z0-9_]*', key):
            values[key] = value.strip().strip('"\'')
    return values


def _clean(layout, variant='', options=''):
    layout, variant, options = (s.strip().replace(' ', '') for s in (layout or '', variant or '', options or ''))
    if not LAYOUT.fullmatch(layout):
        return None
    return dict(layout=layout, variant=variant if VARIANT.fullmatch(variant) else '',
                options=options if OPTIONS.fullmatch(options) else '')


def keymap_to_xkb(keymap, known=None):
    """('fr', '') for the console keymap 'fr-latin1'; None when there is no sure match."""
    if not keymap:
        return None
    if keymap in KEYMAPS:
        return KEYMAPS[keymap]
    base = re.split(r'[-_]', keymap, maxsplit=1)[0].lower()
    if known is not None and base not in known:
        return None
    return (base, '') if LAYOUT.fullmatch(base) else None


def xkb_layouts(path=Path('/usr/share/X11/xkb/rules/evdev.lst')):
    """Layout names XKB knows, or None when the list can't be read."""
    try:
        block = path.read_text().split('! layout', 1)[1].split('!', 1)[0]
    except (OSError, IndexError):
        return None
    return {m[1] for m in re.finditer(r'^\s+(\S+)\s', block, re.M)}


def keyboard(etc=Path('/etc'), localectl=None, known=None):
    """The installed keyboard: dict(layout, variant, options, source) or None."""
    text = _run('localectl', 'status') if localectl is None else localectl
    fields = dict(re.findall(r'^\s*(X11 Layout|X11 Variant|X11 Options):\s*(\S*)\s*$', text, re.M))
    found = _clean(fields.get('X11 Layout'), fields.get('X11 Variant'), fields.get('X11 Options'))
    if found:
        return dict(found, source='localectl')
    for conf in sorted((Path(etc) / 'X11/xorg.conf.d').glob('*.conf')):
        try:
            conf_text = conf.read_text()
        except (OSError, UnicodeDecodeError):
            continue
        option = dict(re.findall(r'Option\s+"(Xkb\w+)"\s+"([^"]*)"', conf_text))
        found = _clean(option.get('XkbLayout'), option.get('XkbVariant'), option.get('XkbOptions'))
        if found:
            return dict(found, source=str(conf))
    console = assignments(Path(etc) / 'vconsole.conf')
    found = _clean(console.get('XKBLAYOUT'), console.get('XKBVARIANT'), console.get('XKBOPTIONS'))
    if found:
        return dict(found, source=str(Path(etc) / 'vconsole.conf'))
    mapped = keymap_to_xkb(console.get('KEYMAP'), xkb_layouts() if known is None else known)
    if mapped:
        return dict(layout=mapped[0], variant=mapped[1], options='', source=str(Path(etc) / 'vconsole.conf'))
    return None


def language(etc=Path('/etc'), environ=os.environ, localectl=''):
    """(LANG, LC_TIME) of the install, falling back to localectl, then the session's own."""
    conf = assignments(Path(etc) / 'locale.conf')
    system = re.search(r'System Locale:\s*LANG=(\S+)', localectl or '')
    lang = conf.get('LANG') or (system and system[1]) or environ.get('LANG') or ''
    return lang, conf.get('LC_TIME') or environ.get('LC_TIME') or lang


def timezone(etc=Path('/etc')):
    try:
        target = os.readlink(Path(etc) / 'localtime')
    except OSError:
        try:
            return (Path(etc) / 'timezone').read_text().strip() or None
        except OSError:
            return None
    return target.split('zoneinfo/', 1)[1] if 'zoneinfo/' in target else None


def twelve_hour(lc_time, t_fmt=None):
    """True when the language writes times with AM/PM.

    `locale t_fmt` answers for generated locales; one that isn't generated falls back
    to C's "%H:%M:%S", and then the short TWELVE_HOUR list decides."""
    lc_time = lc_time or ''
    if t_fmt is None:
        t_fmt = _run('locale', 't_fmt', env={**os.environ, 'LC_ALL': lc_time}).strip() if lc_time else ''
    if re.search(r'%[IlrpP]', t_fmt):
        return True
    return t_fmt in ('', '%H:%M:%S') and lc_time.startswith(TWELVE_HOUR)


def detect(etc=Path('/etc'), localectl=None, known=None, t_fmt=None, environ=os.environ):
    if localectl is None:
        localectl = _run('localectl', 'status')
    lang, lc_time = language(etc, environ, localectl)
    return dict(keyboard=keyboard(etc, localectl, known), language=lang, lc_time=lc_time,
                timezone=timezone(etc), clock='12' if twelve_hour(lc_time, t_fmt) else '24')


def choice(root=CONFIG):
    """The clock picked in Settings: 'auto', '12' or '24'."""
    try:
        value = json.loads((Path(root) / SETTINGS).read_text()).get('clock', 'auto')
    except (OSError, ValueError, AttributeError):
        value = 'auto'
    return value if value in ('auto', '12', '24') else 'auto'


def clock(root=CONFIG, detected=None):
    """'12' or '24': the Settings choice, else what the language uses."""
    picked = choice(root)
    if picked != 'auto':
        return picked
    if detected:
        return detected['clock']
    return '12' if twelve_hour(language()[1]) else '24'


def lock_time_format(root=CONFIG, detected=None):
    """The `date` format for the lock screen clock."""
    return CLOCK_FORMATS[clock(root, detected)][1]


def save_choice(root, value):
    if value not in ('auto', '12', '24'):
        raise ValueError('Clock must be auto, 12 or 24')
    path = Path(root) / SETTINGS
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        data = json.loads(path.read_text())
        data = data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        data = {}
    data['clock'] = value
    temporary = path.with_name('.region.json.tmp')
    temporary.write_text(json.dumps(data, indent=2) + '\n')
    temporary.replace(path)


def bar_clock(root, hours):
    """Switch the top bar's clock between 24 and 12 hours. True when the file changed.

    Only the time part ({:%H:%M} or {:%I:%M %p}) is replaced, so any other edit stays."""
    path = Path(root) / 'waybar/config'
    if not path.is_file() or path.is_symlink():
        return False
    try:
        config = json.loads(path.read_text())
    except ValueError:
        return False
    clock_module = config.get('clock') if isinstance(config, dict) else None
    if not isinstance(clock_module, dict) or not isinstance(clock_module.get('format'), str):
        return False
    new = CLOCK_FORMATS[hours][0]
    old = CLOCK_FORMATS['12' if hours == '24' else '24'][0]
    def switch(text):
        text = text.replace('{0:' + old + '}', '{0:' + new + '}').replace('{:' + old + '}', '{:' + new + '}')
        # A side bar's clock shows the hours on their own line.
        return text.replace('{0:' + old[:2] + '}', '{0:' + new[:2] + '}')
    text = switch(clock_module['format'])
    if text == clock_module['format']:
        return False
    clock_module['format'] = text
    saved = Path(root) / 'hypr/settings/bar.json'  # the horizontal clock kept while the bar is on a side
    try:
        bar = json.loads(saved.read_text())
        if isinstance(bar.get('horizontal_clock'), str):
            bar['horizontal_clock'] = switch(bar['horizontal_clock'])
            saved.write_text(json.dumps(bar, indent=2) + '\n')
    except (OSError, ValueError, AttributeError):
        pass
    path.write_text(json.dumps(config, indent=2, ensure_ascii=False) + '\n')
    return True


def chosen_layout(root):
    """The layout already set in Settings or hypr/custom/input.lua, if any."""
    try:
        saved = json.loads((Path(root) / 'hypr/settings/desktop.json').read_text())
        if saved.get('input.kb_layout'):
            return saved['input.kb_layout']
    except (OSError, ValueError, AttributeError):
        pass
    try:
        match = re.search(r'kb_layout\s*=\s*"([^"]*)"', (Path(root) / 'hypr/custom/input.lua').read_text())
    except OSError:
        match = None
    return match[1] if match and match[1] else None


def keyboard_lua(found):
    fields = [f'kb_layout = {json.dumps(found["layout"])}']
    for key in ('variant', 'options'):
        if found.get(key):
            fields.append(f'kb_{key} = {json.dumps(found[key])}')
    return ('-- Keyboard read from this Arch install (desktop/region.py); Settings › Keyboard & mouse can change it.\n'
            'hl.config({ input = { ' + ', '.join(fields) + ' } })\n')


def apply_keyboard(root, found):
    """Write the installed keyboard to hypr/custom/input.lua unless a layout was already chosen.
    Returns True when it wrote one."""
    if not found or chosen_layout(root):
        return False
    path = Path(root) / 'hypr/custom/input.lua'
    if path.is_symlink():
        return False
    old = path.read_text() if path.is_file() else ''
    if 'kb_layout' in old:
        return False  # an empty or unusual line: leave the person's file alone
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text((old.rstrip('\n') + '\n\n' if old.strip() else '') + keyboard_lua(found))
    return True


def reload_keyboard(found):
    """Use the layout now when Hyprland is running."""
    if not os.environ.get('HYPRLAND_INSTANCE_SIGNATURE'):
        return
    _run('hyprctl', 'eval', keyboard_lua(found).split('\n', 1)[1])


def apply(root=CONFIG, detected=None, live=False):
    """Apply what the install says. Returns a list of short notes on what changed."""
    detected = detected or detect()
    notes = []
    found = detected.get('keyboard')
    if found and apply_keyboard(root, found):
        notes.append('keyboard ' + found['layout'] + (f' ({found["variant"]})' if found.get('variant') else ''))
        if live:
            reload_keyboard(found)
    hours = clock(root, detected)
    if bar_clock(root, hours):
        notes.append(f'{hours}-hour clock')
    if waypaper_language(root, detected.get('language')):
        notes.append('waypaper in your language')
    return notes


# Languages Waypaper (the optional wallpaper app) has translations for.
WAYPAPER_LANGUAGES = ('en', 'fr', 'de', 'ru', 'pl', 'zh', 'es', 'it', 'uk', 'be')


def waypaper_language(root, lang):
    """Waypaper was seeded in English: follow the install's language when Waypaper has it."""
    code = (lang or '').split('_')[0].split('.')[0].lower()
    if code not in WAYPAPER_LANGUAGES or code == 'en':
        return False
    path = Path(root) / 'waypaper/config.ini'
    try:
        text = path.read_text()
    except OSError:
        return False
    new = re.sub(r'(?m)^language = en$', f'language = {code}', text)
    if new == text or path.is_symlink():
        return False
    path.write_text(new)
    return True


ENGLISH_FOLDERS = ('Desktop', 'Downloads', 'Templates', 'Public', 'Documents', 'Music', 'Pictures', 'Videos')


def folder_names(root=CONFIG, home=None):
    """{'DOWNLOAD': '~/Téléchargements', …} from user-dirs.dirs."""
    home = str(home or Path(root).parent)
    names = {}
    for key, value in assignments(Path(root) / 'user-dirs.dirs').items():
        match = re.fullmatch(r'XDG_(\w+)_DIR', key)
        if match:
            names[match[1]] = value.replace('$HOME', '~').replace(home, '~')
    return names


def localize_folders(root, home, lang, run=_run, which=None):
    """On a new install in another language, name the home folders in that language.

    Runs only while none of the English folders exist yet, so no file is ever left
    behind in an old folder. Returns True when user-dirs.dirs was rewritten."""
    import shutil
    if not lang or lang.split('.')[0] in ('C', 'POSIX') or lang.startswith('en'):
        return False
    if not (which or shutil.which)('xdg-user-dirs-update'):
        return False
    if any((Path(home) / name).exists() for name in ENGLISH_FOLDERS):
        return False
    path = Path(root) / 'user-dirs.dirs'
    extra = [line for line in (path.read_text().splitlines() if path.is_file() else [])
             if line.startswith('XDG_PROJECTS_DIR=')]  # Floral's own; xdg-user-dirs doesn't know it
    run('xdg-user-dirs-update', '--force', env={**os.environ, 'LANG': lang, 'LC_ALL': lang,
                                                 'XDG_CONFIG_HOME': str(root), 'HOME': str(home)})
    if extra and path.is_file() and 'XDG_PROJECTS_DIR=' not in path.read_text():
        with path.open('a') as stream:
            stream.write('\n'.join(extra) + '\n')
    return True


def describe(detected):
    board = detected['keyboard']
    rows = [('Keyboard', (board['layout'] + (f' ({board["variant"]})' if board['variant'] else '')
                          + f'  from {board["source"]}') if board else 'not set, "us" is used'),
            ('Language', detected['language'] or 'not set'),
            ('Time format', detected['lc_time'] or 'not set'),
            ('Time zone', detected['timezone'] or 'not set'),
            ('Clock', detected['clock'] + '-hour')]
    return '\n'.join(f'{name:<12} {value}' for name, value in rows)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--clock', choices=('auto', '12', '24'), help='pick the clock style and apply it')
    args = parser.parse_args(argv)
    detected = detect()
    if args.clock:
        save_choice(CONFIG, args.clock)
        args.apply = True
    if args.apply:
        notes = apply(CONFIG, detected, live=True)
        if args.clock:  # the lock screen clock is generated by design/apply.py
            _run(sys.executable, str(CONFIG / 'design/apply.py'), '--no-reload')
        if any(note.endswith('clock') for note in notes):
            _run('systemctl', '--user', 'reload-or-restart', 'waybar.service')
        print('Set ' + ', '.join(notes) + '.' if notes else 'Nothing to change.')
        return 0
    print(json.dumps(detected, indent=2) if args.json else describe(detected))
    return 0


if __name__ == '__main__':
    sys.exit(main())
