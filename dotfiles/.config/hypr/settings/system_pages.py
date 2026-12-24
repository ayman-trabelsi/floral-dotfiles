"""Keyboard, power, notifications, apps, about pages and the theme picker."""
import json
import os
from pathlib import Path
import platform
import re
import shutil
import socket
import subprocess
import sys

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Gdk, Gio, GLib
from backend import ROOT, OPTIONS, run, options, apply_desktop, atomic

sys.path.insert(0, str(ROOT.parent.parent / 'desktop'))
from floral_paths import CONFIG, SOURCE  # ~/.config, and the tracked folder Git runs in  # noqa: E402
import region  # noqa: E402
import bar  # noqa: E402
sys.path.insert(0, str(ROOT.parent / 'widgets'))
import widget_state  # noqa: E402
DESIGN = CONFIG / 'design'
THEMES = CONFIG / 'themes'
SWAYNC = CONFIG / 'swaync/config.json'
# config.json is rebuilt from right.json whenever SwayNC starts or the calendar view
# changes, so a choice has to land in both files to stick.
SWAYNC_BASE = CONFIG / 'swaync/right.json'
FLORAL = CONFIG / 'desktop/floral'

KEYBOARD_OPTIONS = ('input.kb_layout', 'input.repeat_delay', 'input.repeat_rate', 'input.sensitivity',
                    'input.accel_profile', 'input.touchpad.natural_scroll',
                    'input.touchpad.tap-to-click', 'input.touchpad.disable_while_typing')

# Default application roles and the MIME types each one claims.
DEFAULT_APPS = (
    ('Web browser', 'Opens links from other applications.',
     ('x-scheme-handler/https', 'x-scheme-handler/http', 'text/html')),
    ('File manager', 'Opens folders and the file picker’s “Show in folder”.', ('inode/directory',)),
    ('Text editor', 'Opens plain text and configuration files.', ('text/plain',)),
    ('Image viewer', 'Opens photos and screenshots.', ('image/png', 'image/jpeg', 'image/webp', 'image/gif')),
    ('Video player', 'Opens video files.', ('video/mp4', 'video/x-matroska', 'video/webm')),
    ('PDF viewer', 'Opens PDF documents.', ('application/pdf',)),
)

# Optional user services this desktop ships, by friendly name.
SERVICES = (
    ('Clipboard history', 'Remembers copied text and images for Super+V.',
     ('cliphist-text.service', 'cliphist-image.service')),
    ('Network tray icon', 'A second network icon in the tray with NetworkManager’s menu and VPN prompts. Off by default: the bar has its own.', ('nm-applet.service',)),
    ('Low battery alerts', 'Warns at low battery and suspends before it runs out.', ('battery-watch.timer',)),
    ('Dock', 'The auto-hiding application dock.', ('nwg-dock.service',)),
)


def palette(name):
    colors = {}
    path = THEMES / name / 'colors.conf'
    if path.is_file():
        for line in path.read_text().splitlines():
            key, sep, value = line.partition('=')
            if sep and re.fullmatch(r'#[0-9a-fA-F]{6}', value.strip()):
                colors[key.strip()] = value.strip()
    return colors


def list_themes():
    """Dark themes that have a palette, in name order."""
    themes = []
    if not THEMES.is_dir():
        return themes
    for folder in sorted(THEMES.iterdir()):
        info = folder / 'theme.json'
        if not re.fullmatch(r'[a-z0-9-]+', folder.name) or not info.is_file():
            continue
        try:
            data = json.loads(info.read_text())
        except ValueError:
            continue
        colors = palette(folder.name)
        if data.get('mode', 'dark') != 'dark' or not {'bg', 'surface', 'overlay', 'accent1', 'fg'} <= set(colors):
            continue
        themes.append(dict(slug=folder.name, name=data.get('name', folder.name),
                           description=data.get('description', ''), colors=colors))
    return themes


def current_theme():
    try:
        slug = (THEMES / '.current').read_text().strip()
    except OSError:
        return None
    return next((t for t in list_themes() if t['slug'] == slug), None)


def theme_switch_command():
    found = shutil.which('theme-switch')
    if found:
        return [found]
    return [sys.executable, str(THEMES / 'theme-switch')]


def keyboard_layouts():
    layouts = []
    try:
        text = Path('/usr/share/X11/xkb/rules/evdev.lst').read_text()
        block = text.split('! layout', 1)[1].split('!', 1)[0]
        for line in block.splitlines():
            match = re.match(r'\s+(\S+)\s+(.+)', line)
            if match:
                layouts.append((match[1], match[2].strip()))
    except (OSError, IndexError):
        pass
    return layouts


def read_keyboard():
    return dict(options=options(KEYBOARD_OPTIONS), layouts=keyboard_layouts())


def battery():
    for path in sorted(Path('/sys/class/power_supply').glob('BAT*')):
        try:
            level = int((path / 'capacity').read_text())
            status = (path / 'status').read_text().strip()
        except (OSError, ValueError):
            continue
        detail = {'Charging': 'Charging', 'Discharging': 'On battery power', 'Full': 'Fully charged',
                  'Not charging': 'Plugged in, not charging'}.get(status, status)
        return dict(level=f'{level}%', detail=detail)
    return None


IDLE = CONFIG / 'hypr/scripts/idle_step.sh'


def idle_schedule():
    """The idle steps in words, e.g. 'On battery: dim 2 min 30 s, lock 5 min, … Plugged in: …'."""
    return _quiet(lambda: run(str(IDLE), 'summary'), '')


def idle_choice(source):
    """Seconds before the lock on battery or plugged in (0 = never)."""
    return _quiet(lambda: int(run(str(IDLE), 'get', source)), 300 if source == 'battery' else 600)

def read_power(quick):
    data = dict(battery=battery(), idle=idle_schedule(), profiles=[], profile=None, brightness=None)
    data['idle_battery'], data['idle_ac'] = idle_choice('battery'), idle_choice('ac')
    try:
        data['brightness'] = int(run('brightnessctl', 'get')) / int(run('brightnessctl', 'max')) * 100
    except Exception:
        pass
    data['awake'] = _quiet(lambda: run(quick, 'awake', 'status') == 'true', False)
    data['night'] = subprocess.run(['pgrep', '-x', 'hyprsunset'], stdout=subprocess.DEVNULL).returncode == 0
    night = str(CONFIG / 'hypr/scripts/night_light.sh')
    data['night_temp'] = _quiet(lambda: int(run(night, 'temperature')), 4500)
    # Battery saver (floral power): "mode=auto active=no"
    status = _quiet(lambda: run(str(CONFIG / 'hypr/scripts/power_mode.sh'), 'status'), '')
    data['saver'] = dict(re.findall(r'(\w+)=(\w+)', status)) or None
    data['gaming'] = _quiet(lambda: run(str(CONFIG / 'hypr/scripts/gaming_mode.sh'), 'status') == 'on', False)
    if shutil.which('powerprofilesctl'):
        try:
            listing = run('powerprofilesctl', 'list')
            data['profiles'] = [p for p in ('power-saver', 'balanced', 'performance')
                                if re.search(rf'^\*?\s*{p}:', listing, re.M)]
            data['profile'] = run('powerprofilesctl', 'get')
        except Exception:
            data['profiles'] = []
    return data


def _quiet(read, default):
    try:
        return read()
    except Exception:
        return default


def swaync_config():
    try:
        return json.loads(SWAYNC.read_text())
    except (OSError, ValueError):
        return {}


def set_swaync(changes):
    config = swaync_config()
    if not config:
        raise RuntimeError('swaync/config.json is missing or invalid.')
    config.update(changes)
    try:
        base = json.loads(SWAYNC_BASE.read_text())
    except (OSError, ValueError):
        base = None
    if isinstance(base, dict):
        base.update(changes)
        atomic(SWAYNC_BASE, json.dumps(base, indent=2) + '\n')
    atomic(SWAYNC, json.dumps(config, indent=2) + '\n')
    run('swaync-client', '-R')


def read_notifications():
    config = swaync_config()
    return dict(dnd=_quiet(lambda: run('swaync-client', '-D') == 'true', False),
                timeout=config.get('timeout', 4), grouping=config.get('notification-grouping', True),
                available=bool(config))


def read_apps():
    roles = []
    for title, detail, types in DEFAULT_APPS:
        seen, choices = set(), []
        for mime in types:
            for app in Gio.AppInfo.get_all_for_type(mime):
                if app.get_id() and app.get_id() not in seen and app.should_show():
                    seen.add(app.get_id())
                    choices.append((app.get_id(), app.get_display_name()))
        default = Gio.AppInfo.get_default_for_type(types[0], False)
        roles.append(dict(title=title, detail=detail, types=types, choices=sorted(choices, key=lambda c: c[1].casefold()),
                          current=default.get_id() if default else ''))
    services = []
    for title, detail, units in SERVICES:
        states = [_quiet(lambda u=unit: subprocess.run(['systemctl', '--user', 'is-enabled', u],
                                                       capture_output=True, text=True, timeout=5).stdout.strip(), '')
                  for unit in units]
        if any(state in ('', 'not-found') for state in states):
            continue
        services.append(dict(title=title, detail=detail, units=units, enabled=all(s == 'enabled' for s in states)))
    startup = []
    for folder in (CONFIG / 'autostart',):
        for entry in sorted(folder.glob('*.desktop')) if folder.is_dir() else ():
            try:
                info = Gio.DesktopAppInfo.new_from_filename(str(entry))
            except TypeError:
                info = None
            if info and not info.get_boolean('Hidden'):
                startup.append(info.get_name())
    return dict(roles=roles, services=services, startup=startup)


def set_default_app(app_id, types):
    try:
        app = Gio.DesktopAppInfo.new(app_id)
    except TypeError:
        app = None
    if app is None:
        raise RuntimeError('Application not found: ' + app_id)
    for mime in types:
        app.set_as_default_for_type(mime)


def read_about():
    data = dict(device=socket.gethostname(), os='', kernel=platform.release(), hyprland='',
                cpu='', memory='', dotfiles='', health=None, theme=current_theme())
    try:
        release = dict(line.split('=', 1) for line in Path('/etc/os-release').read_text().splitlines() if '=' in line)
        data['os'] = release.get('PRETTY_NAME', '').strip('"')
    except OSError:
        pass
    try:
        version = json.loads(run('hyprctl', 'version', '-j'))
        data['hyprland'] = version.get('tag') or version.get('version', '')
    except Exception:
        pass
    try:
        data['cpu'] = next(line.split(':', 1)[1].strip() for line in Path('/proc/cpuinfo').read_text().splitlines()
                           if line.startswith('model name'))
    except (OSError, StopIteration):
        pass
    try:
        kib = int(re.search(r'MemTotal:\s+(\d+)', Path('/proc/meminfo').read_text())[1])
        data['memory'] = f'{kib / 1024 / 1024:.1f} GiB'
    except (OSError, TypeError):
        pass
    try:
        data['dotfiles'] = run('git', '-C', str(SOURCE), 'log', '-1', '--format=%h · %cs')
    except Exception:
        pass
    try:
        sys.path.insert(0, str(CONFIG / 'desktop'))
        from doctor import inspect_desktop
        checks = inspect_desktop(CONFIG)
        data['health'] = dict(fail=[c for c in checks if c['status'] == 'fail'],
                              warn=[c for c in checks if c['status'] == 'warn'], total=len(checks))
    except Exception as error:
        data['health'] = dict(error=str(error)[:200])
    return data


LANGUAGE_NAMES = {'ar': 'Arabic', 'de': 'German', 'en': 'English', 'es': 'Spanish', 'fr': 'French', 'it': 'Italian',
                  'ja': 'Japanese', 'ko': 'Korean', 'nl': 'Dutch', 'pl': 'Polish', 'pt': 'Portuguese', 'ru': 'Russian',
                  'sv': 'Swedish', 'tr': 'Turkish', 'uk': 'Ukrainian', 'zh': 'Chinese'}
FOLDER_LABELS = (('DESKTOP', 'Desktop'), ('DOWNLOAD', 'Downloads'), ('DOCUMENTS', 'Documents'), ('MUSIC', 'Music'),
                 ('PICTURES', 'Pictures'), ('VIDEOS', 'Videos'))


def language_name(locale_name):
    """'French (fr_FR.UTF-8)' for fr_FR.UTF-8."""
    if not locale_name or locale_name.split('.')[0] in ('C', 'POSIX'):
        return 'Not set (C)'
    code = locale_name.split('_')[0].split('.')[0]
    return f"{LANGUAGE_NAMES.get(code, code)} ({locale_name})"


def read_region():
    detected = region.detect()
    current = options(('input.kb_layout',)).get('input.kb_layout') or ''
    return dict(detected=detected, current=current, choice=region.choice(CONFIG),
                folders=region.folder_names(CONFIG))


def read_bar():
    screens = []
    try:
        screens = [m['name'] for m in json.loads(run('hyprctl', 'monitors', '-j')) if m.get('name')]
    except Exception:
        pass
    return dict(choice=bar.load(CONFIG), screens=screens)


def read_widgets():
    return dict(config=widget_state.load(CONFIG))


class SystemPages:
    def segmented(self, choices, current, on_change):
        """A row of linked buttons for a short list of exclusive choices."""
        box = Gtk.Box()
        box.get_style_context().add_class('linked')
        box.get_style_context().add_class('segmented')
        buttons = {}
        def clicked(button, value):
            if not button.get_active():
                if all(not b.get_active() for b in buttons.values()):
                    button.set_active(True)
                return
            for other, b in buttons.items():
                if other != value and b.get_active():
                    b.set_active(False)
            if value != box.value:
                box.value = value
                on_change(value)
        box.value = current
        for value, label in choices:
            button = Gtk.ToggleButton(label=label)
            button.set_active(value == current)
            button.connect('toggled', clicked, value)
            box.pack_start(button, False, False, 0)
            buttons[value] = button
        box.set_valign(Gtk.Align.CENTER)
        return box

    # Appearance: theme picker cards.
    def theme_picker(self):
        themes = list_themes()
        if not themes:
            return
        current = current_theme()
        self.section('Theme')
        css = ''.join(
            f'.theme-{t["slug"]} .theme-preview {{ background-color: {t["colors"]["bg"]}; }}\n'
            f'.theme-{t["slug"]} .theme-bar, .theme-{t["slug"]} .theme-window {{ background-color: {t["colors"]["surface"]}; }}\n'
            f'.theme-{t["slug"]} .theme-pane {{ background-color: {t["colors"]["overlay"]}; }}\n'
            f'.theme-{t["slug"]} .theme-accent, .theme-{t["slug"]} .theme-chip {{ background-color: {t["colors"]["accent1"]}; }}\n'
            for t in themes)
        if not hasattr(self, 'theme_css'):
            self.theme_css = Gtk.CssProvider()
            Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), self.theme_css,
                                                     Gtk.STYLE_PROVIDER_PRIORITY_USER + 2)
        self.theme_css.load_from_data(css.encode())
        grid = Gtk.FlowBox()
        grid.set_selection_mode(Gtk.SelectionMode.NONE)
        grid.set_homogeneous(True)
        grid.set_min_children_per_line(min(len(themes), 3))
        grid.set_max_children_per_line(max(3, min(len(themes), 4)))
        grid.set_column_spacing(12)
        grid.set_row_spacing(12)
        grid.get_style_context().add_class('theme-grid')
        for theme in themes:
            active = current is not None and theme['slug'] == current['slug']
            button = Gtk.Button()
            ctx = button.get_style_context()
            ctx.add_class('theme-card')
            ctx.add_class('theme-' + theme['slug'])
            if active:
                ctx.add_class('active')
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            preview = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            preview.get_style_context().add_class('theme-preview')
            bar = Gtk.Box()
            bar.get_style_context().add_class('theme-bar')
            preview.pack_start(bar, False, False, 0)
            window = Gtk.Box(spacing=6)
            window.get_style_context().add_class('theme-window')
            for cls in ('theme-pane', 'theme-accent'):
                part = Gtk.Box()
                part.get_style_context().add_class(cls)
                window.pack_start(part, True, True, 0)
            preview.pack_start(window, True, True, 0)
            card.pack_start(preview, False, False, 0)
            caption = Gtk.Box(spacing=8)
            caption.get_style_context().add_class('theme-caption')
            chip = Gtk.Box()
            chip.set_valign(Gtk.Align.CENTER)
            chip.get_style_context().add_class('theme-chip')
            caption.pack_start(chip, False, False, 0)
            name = Gtk.Label(label=theme['name'], xalign=0)
            name.get_style_context().add_class('setting-title')
            caption.pack_start(name, True, True, 0)
            if active:
                state = Gtk.Label(label='Active')
                state.get_style_context().add_class('theme-state')
                caption.pack_end(state, False, False, 0)
            card.pack_start(caption, False, False, 0)
            button.add(card)
            button.set_tooltip_text(theme['description'] or theme['name'])
            button.get_accessible().set_name(theme['name'] + (' (active theme)' if active else ''))
            button.connect('clicked', lambda b, t=theme: self.apply_theme(t, b))
            grid.add(button)
        self._section.pack_start(grid, False, False, 0)
        self.row_controls.setdefault('Theme', grid)

    def apply_theme(self, theme, button):
        current = current_theme()
        if current and current['slug'] == theme['slug']:
            self.message.set_text(theme['name'] + ' is already active.')
            return
        self.theme_busy = True
        button.set_sensitive(False)
        self.message.set_text('Applying ' + theme['name'] + '… panels and apps restyle in a moment.')
        def task():
            try:
                result = subprocess.run(theme_switch_command() + [theme['slug']], capture_output=True, text=True, timeout=120)
                if result.returncode:
                    raise RuntimeError((result.stderr or result.stdout or 'theme-switch failed').strip()[-300:])
            finally:
                self.theme_busy = False
        def done(_):
            self.select('Appearance')
            self.message.set_text(theme['name'] + ' applied.')
        self.work(task, done, success='')

    def build_keyboard(self, data):
        d = data['options']
        self.label('Typing, pointer and touchpad. Changes apply immediately and survive future logins.', 'muted')
        self.section('Keyboard')
        if d.get('input.kb_layout') is not None:
            current = d['input.kb_layout'] or 'us'
            names = dict(data['layouts'])
            choices = list(data['layouts'])
            if current not in names:
                choices.insert(0, (current, current.replace(',', ', ')))
            def layout(value):
                if value:
                    self.work(lambda: apply_desktop({'input.kb_layout': value}), success='Keyboard layout: ' + value)
            combo = self.combo(choices, current, layout)
            combo.set_size_request(220, -1)
            self.row('Keyboard layout', 'Used by every window. Several layouts can be listed in hypr/custom/input.lua.', combo)
        self.desktop_slider('Repeat delay', 'Milliseconds before a held key starts repeating.', d, 'input.repeat_delay', 50)
        self.desktop_slider('Repeat rate', 'Characters per second while a key is held.', d, 'input.repeat_rate')
        change = Gtk.Button(label='Change shortcuts')
        change.connect('clicked', lambda *_: self.select('Keys'))
        self.row('Keyboard shortcuts', 'See, change, turn off or add shortcuts on the Keys page.', change)
        self.section('Mouse')
        self.desktop_slider('Pointer sensitivity', 'Mouse and touchpad pointer speed.', d, 'input.sensitivity', 0.05)
        if d.get('input.accel_profile') is not None:
            self.row('Pointer acceleration', 'Flat moves the pointer exactly with your hand, good for games.',
                     self.segmented([('', 'Default'), ('adaptive', 'Adaptive'), ('flat', 'Flat')], d['input.accel_profile'],
                                    lambda v: self.work(lambda: apply_desktop({'input.accel_profile': v}))))
        self.section('Touchpad')
        self.desktop_toggle('Natural scrolling', 'Content follows your fingers, like a phone.', d, 'input.touchpad.natural_scroll')
        self.desktop_toggle('Tap to click', 'Tap the touchpad instead of pressing it.', d, 'input.touchpad.tap-to-click')
        self.desktop_toggle('Disable touchpad while typing', 'Ignore palm touches while you type.', d,
                            'input.touchpad.disable_while_typing')

    def build_notifications(self, d):
        self.label('Popups, history and focus time.', 'muted')
        self.section('Focus')
        self.toggle('Do not disturb', 'Keep notifications in history without popups.', d['dnd'],
                    lambda v: run('swaync-client', '-dn' if v else '-df'))
        self.button('Notification history', 'Open your notification center.', 'Open', ['swaync-client', '-op'])
        self.section('Popups')
        if not d['available']:
            self.label('swaync/config.json is missing, so popup options are unavailable. Run “floral defaults”.', 'muted')
            return
        self.slider('Popup duration', 'Seconds a popup stays on screen before it goes to the history.',
                    d['timeout'], 2, 20, 1, lambda v: set_swaync({'timeout': v, 'timeout-critical': v}))
        self.toggle('Group notifications', 'Stack notifications from the same app together.', d['grouping'],
                    lambda v: set_swaync({'notification-grouping': v}))

    def build_apps(self, d):
        self.label('Default applications, background services and startup apps.', 'muted')
        self.section('Default applications')
        for role in d['roles']:
            if not role['choices']:
                self.info(role['title'], role['detail'], 'No installed app')
                continue
            def changed(value, role=role):
                if value and value != role['current']:
                    try:
                        set_default_app(value, role['types'])
                        role['current'] = value
                        self.message.set_text(role['title'] + ' updated.')
                    except Exception as error:
                        self.error(str(error))
            choices = role['choices'] if role['current'] in dict(role['choices']) else [('', 'Not set')] + role['choices']
            combo = self.combo(choices, role['current'], changed)
            combo.set_size_request(220, -1)
            self.row(role['title'], role['detail'], combo)
        if d['services']:
            self.section('Background services')
            for service in d['services']:
                def toggle(enabled, units=service['units']):
                    run('systemctl', '--user', 'enable' if enabled else 'disable', '--now', *units)
                self.toggle(service['title'], service['detail'], service['enabled'], toggle)
        self.section('Startup')
        names = ', '.join(d['startup']) or 'None'
        self.info('Startup applications', 'Programs started from ~/.config/autostart at login.', names)
        self.button('Manage startup files', 'Add or remove .desktop entries in the autostart folder.', 'Open folder',
                    ['xdg-open', str(CONFIG / 'autostart')], icon='folder-open-symbolic')

    def build_region(self, d):
        found = d['detected']
        board = found['keyboard']
        self.label('Keyboard, language, time zone and clock style. Floral reads them from your Arch install.', 'muted')
        self.section('Keyboard')
        current = d['current'] or 'us'
        if board and board['layout'] == current:
            detail = 'Read from your Arch install (' + Path(board['source']).name + ').'
        elif board:
            detail = f"You changed it. Your Arch install says {board['layout']}."
        else:
            detail = 'Your Arch install sets none, so "us" is used.'
        change = Gtk.Button(label='Change')
        change.connect('clicked', lambda *_: self.select('Keyboard & mouse'))
        self.row('Keyboard layouts', current.replace(',', ' · ') + ' · ' + detail, change)
        self.section('Language and time')
        self.info('Language', 'Change it with sudo localectl set-locale.',
                  language_name(found['language']))
        if found['lc_time'] and found['lc_time'] != found['language']:
            self.info('Dates and times', 'LC_TIME in /etc/locale.conf.', language_name(found['lc_time']))
        self.info('Time zone', 'Change it with sudo timedatectl set-timezone Region/City.',
                  found['timezone'] or 'Not set')
        auto = ('Auto, ' + found['clock'] + '-hour')
        def clock(value):
            def task():
                region.save_choice(CONFIG, value)
                region.bar_clock(CONFIG, region.clock(CONFIG, found))
                run(sys.executable, str(DESIGN / 'apply.py'), '--no-reload')  # the lock screen clock
                run('systemctl', '--user', 'reload-or-restart', 'waybar.service')
            self.work(task, success='Clock: ' + ('follows your language' if value == 'auto' else value + '-hour'))
        self.row('Clock', 'Top bar and lock screen. Auto follows your language.',
                 self.segmented([('auto', auto), ('24', '24-hour'), ('12', '12-hour')], d['choice'], clock))
        folders = d['folders']
        if folders:
            self.section('Home folders')
            names = ', '.join(Path(folders[key]).name for key, _ in FOLDER_LABELS if key in folders)
            self.info('Home folder names', 'From user-dirs.dirs. A new install in another language uses its names.', names)

    def build_bar(self, d):
        choice = d['choice']
        self.label('Where the bar sits. It slides in from its new edge; popovers and notifications follow it.', 'muted')
        def change(**values):
            def task():
                bar.set_choice(CONFIG, **values)
                bar.refresh(CONFIG, run=subprocess.run)
            self.work(task, success='Top bar moved')
        self.section('Layout')
        layouts = [(name, layout['label']) for name, layout in bar.LAYOUTS.items()]
        self.row('Bar layout', bar.LAYOUTS[choice['layout']]['about'],
                 self.combo(layouts, choice['layout'], lambda v: v and v != choice['layout'] and change(layout=v)))
        gallery = Gtk.Button(label='Open gallery')
        gallery.connect('clicked', lambda *_: self.launch([sys.executable, str(CONFIG / 'hypr/gallery/gallery.py'), 'bars']))
        self.row('Bar gallery', 'See every layout side by side (Super+Shift+B).', gallery)
        self.section('Position')
        self.row('Bar edge', 'Left and right make a slim column: values sit under their icons.',
                 self.segmented([('top', 'Top'), ('bottom', 'Bottom'), ('left', 'Left'), ('right', 'Right')],
                                choice['edge'], lambda v: change(edge=v)))
        self.row('Gap from the edge', 'None puts the bar flush against the screen edge.',
                 self.segmented([('none', 'None'), ('small', 'Small'), ('large', 'Large')],
                                choice['gap'], lambda v: change(gap=v)))
        if len(d['screens']) > 1 or choice['output']:
            screens = [('all', 'All screens')] + [(name, name) for name in d['screens']]
            if choice['output'] and choice['output'] not in d['screens']:
                screens.append((choice['output'], choice['output'] + ' (not connected)'))
            self.row('Bar screens', 'Show the bar on every screen or on one only.',
                     self.combo(screens, choice['output'] or 'all', lambda v: v and change(output=v)))

    def build_widgets(self, d):
        config = d['config']
        self.label('A clock, the weather, the song playing, system rings and a quote or note on your wallpaper, '
                   'under your windows. '
                   'Super+D clears the windows away to show them.', 'muted')
        def change(name=None, **values):
            widget_state.change(CONFIG, name, **values)
            widget_state.tell('--reload')
        self.section('On the desktop')
        self.toggle('Desktop widgets', 'Show widgets on the desktop.', config['enabled'],
                    lambda on: change(enabled=on))
        self.toggle('Desktop menu', 'Right-click the empty desktop for Edit widgets, wallpaper and theme.',
                    config['menu'], lambda on: change(menu=on))
        self.section('Widgets')
        for name in widget_state.NAMES:
            self.toggle(widget_state.TITLES[name], widget_state.DETAILS[name], config[name]['on'],
                        lambda on, n=name: change(n, on=on))
        self.section('Quote or note')
        self.row('Show', 'A new quote every day, or your own line of text.',
                 self.segmented([('quote', 'Quote of the day'), ('note', 'My note')], config['note']['mode'],
                                lambda v: change('note', mode=v, on=True)))
        entry = Gtk.Entry()
        entry.set_text(config['note']['text'])
        entry.set_max_length(widget_state.NOTE_LENGTH)
        entry.set_width_chars(28)
        entry.connect('activate', lambda e: self.work(lambda: change('note', text=e.get_text(), on=True),
                                                      success='Note saved'))
        self.row('Note text', 'Press Enter to put it on the desktop.', entry)
        self.section('Weather')
        city = Gtk.Entry()
        city.set_text(config['weather']['city'])
        city.set_placeholder_text(widget_state.city_from_timezone(widget_state._timezone()) or 'City')
        city.set_max_length(widget_state.CITY_LENGTH)
        city.set_width_chars(22)
        city.connect('activate', lambda e: self.work(lambda: change('weather', city=e.get_text(), on=True),
                                                     success='Weather city saved'))
        self.row('City', 'Press Enter to save. Empty uses your time zone’s city. '
                 'The forecast comes from Open-Meteo, without an account.', city)
        self.row('Units', 'Temperatures in Celsius or Fahrenheit.',
                 self.segmented([('celsius', '°C'), ('fahrenheit', '°F')], widget_state.units(config['weather']),
                                lambda v: change('weather', units=v)))
        self.section('Arrange')
        edit = Gtk.Button(label='Edit widgets')
        edit.connect('clicked', lambda *_: self.work(lambda: widget_state.tell('--edit'),
                                                     success='Drag widgets to move them; Esc or Done saves'))
        self.row('Move widgets', 'Drag each widget where you like; it keeps to the nearest corner.', edit)

    def build_about(self, d):
        self.label('This computer, your desktop’s health and updates.', 'muted')
        self.section('This computer')
        for title, key in (('Device', 'device'), ('Operating system', 'os'), ('Processor', 'cpu'), ('Memory', 'memory')):
            if d[key]:
                self.info(title, '', d[key])
        self.info('Hyprland', 'Kernel ' + d['kernel'], d['hyprland'] or 'Not running')
        theme = d['theme']['name'] if d['theme'] else 'Custom palette'
        self.info('Dotfiles version', 'Active theme: ' + theme, d['dotfiles'] or 'Not a git checkout')
        self.section('Health & updates')
        health = d['health'] or {}
        if 'error' in health:
            self.info('Desktop health', 'Could not run the health check: ' + health['error'], 'Unknown')
        else:
            problems = health['fail'] + health['warn']
            summary = ('All checks passed' if not problems else
                       f"{len(health['fail'])} failing · {len(health['warn'])} to review")
            self.info('Desktop health', f"{health['total']} checks from floral doctor.", summary)
        terminal = lambda *args: ['kitty', '--hold', str(FLORAL), *args]
        for check in [] if 'error' in health else problems:
            # Each problem gets a real button: Fix opens floral doctor --fix (it shows the
            # command and asks first), Details opens the full report when there is no fix.
            status = 'Fails' if check['status'] == 'fail' else 'To review'
            detail = (status + ': ' + check['detail'].rstrip('.') + '.' +
                      (' ' + check['suggestion'] if check['suggestion'] else ''))
            if check.get('fix'):
                self.button(check['name'], detail, 'Fix…', terminal('doctor', '--fix'), icon='dialog-warning-symbolic')
            else:
                self.button(check['name'], detail, 'Details', terminal('doctor'), icon='dialog-warning-symbolic')
        self.button('Run full health check', 'Show every check with details in a terminal.', 'Open',
                    terminal('doctor'), icon='utilities-terminal-symbolic')
        self.button('Check for updates', 'Shows the update plan first; nothing changes until you confirm with --apply.',
                    'Show plan', terminal('update'))
        self.button('Recovery points', 'List Timeshift snapshots and recovery bundles. Read only.', 'Show',
                    terminal('recovery'))
