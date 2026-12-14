#!/usr/bin/env python3
"""Centered SwayNC history, top-right popups and a separate compact quick-settings popup."""
import argparse
import calendar
import copy
from datetime import date
import fcntl
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile

from dropdown_layout import HEIGHT, NOTIFICATION_WIDTH, bar_anchor

ROOT = Path(__file__).resolve().parent
SCRIPT = ROOT / 'panel.py'


def action(*args):
    return shlex.join(['/usr/bin/python', str(SCRIPT), *map(str, args)])


def shift_month(current, delta):
    index = current.year * 12 + current.month - 1 + delta
    year, month = divmod(index, 12)
    return date(year, month + 1, 1)


# Silent (Do Not Disturb) lives in quick settings with the other toggles; quick.sh flips it.
SILENT = {'label': '\U000f009b  Silent', 'type': 'toggle',
          'command': shlex.join([str(ROOT / 'quick.sh'), 'dnd']),
          'update-command': shlex.join([str(ROOT / 'quick.sh'), 'dnd', 'status'])}
SHIPPED_TRANSITION = 180


def toggle_name(action):
    """The quick.sh state a toggle flips (wifi, bt, ...), or None for other commands."""
    words = str(action.get('command', '')).split()
    return words[-1] if len(words) >= 2 and words[-2].endswith('quick.sh') else None


def quick_settings_toggles(base):
    """Quick settings toggles from right.json, plus Silent when the file has none."""
    actions = list(base.get('widget-config', {}).get('buttons-grid', {}).get('actions', []))
    if 'dnd' not in {toggle_name(a) for a in actions}:
        actions.append(dict(SILENT))
    return actions


def motion_ms():
    """Card motion inside the dropdown: twice the design token's hover speed."""
    speed = 150
    for path in (ROOT.parent / 'design/design.json', ROOT.parent / 'dark-floral/design.json'):
        try:
            speed = int(json.loads(path.read_text()).get('transition_ms', speed))
        except (OSError, ValueError, TypeError, AttributeError):
            pass
    return max(0, min(speed, 500)) * 2


def build_view(base, mode, month, selected):
    if mode != 'calendar':
        raise ValueError('Unknown panel view')
    config = copy.deepcopy(base)
    # Popups come in at the top right, under the bell; the history dropdown stays under the clock.
    # With the bar at the bottom they come in at the bottom, and on the left with a left bar.
    edge = bar_anchor()
    config.update(positionX=edge['horizontal'], positionY=edge['vertical'])
    config['control-center-positionX'] = 'center'
    config['control-center-positionY'] = edge['vertical']
    config.update({
        'control-center-width': NOTIFICATION_WIDTH,
        'control-center-height': HEIGHT,
        'control-center-margin-top': 10 if edge['vertical'] == 'top' else 12,
        'control-center-margin-bottom': 10 if edge['vertical'] == 'bottom' else 12,
        'control-center-margin-left': 12,
        'control-center-margin-right': 12,
        'fit-to-screen': False,
        # Wi-Fi, Bluetooth, Night light and Silent are in quick settings, not here.
        'widgets': ['title', 'mpris', 'notifications'],
    })
    widgets = config.setdefault('widget-config', {})
    widgets.setdefault('notifications', {})['vexpand'] = True
    # A personal right.json entry wins; older files get the shipped media card.
    widgets.setdefault('mpris', {'autohide': True, 'show-album-art': 'always', 'loop-carousel': False})
    config.setdefault('notification-grouping', True)
    if config.get('transition-time', SHIPPED_TRANSITION) == SHIPPED_TRANSITION:
        config['transition-time'] = motion_ms()
    return config


def runtime_directory():
    parent = Path(os.environ.get('XDG_RUNTIME_DIR', f'/run/user/{os.getuid()}'))
    if not parent.is_dir() or parent.stat().st_uid != os.getuid():
        raise RuntimeError('Your desktop runtime directory is unavailable')
    folder = parent / 'dark-floral-notifications'
    folder.mkdir(mode=0o700, exist_ok=True)
    if folder.is_symlink() or folder.stat().st_uid != os.getuid():
        raise RuntimeError('Unsafe notification runtime directory')
    folder.chmod(0o700)
    return folder


def atomic_json(path, data):
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix='.panel-')
    try:
        with os.fdopen(fd, 'w') as stream:
            json.dump(data, stream, indent=2)
            stream.write('\n')
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


SHIPPED = ROOT.parent / 'desktop/defaults/swaync/right.json'


def notification_options(command):
    """right.json; at SwayNC startup a broken file falls back to the shipped one.

    swaync.service runs `prepare` before SwayNC starts, so an error here would leave
    the whole desktop without notifications.
    """
    try:
        base = json.loads((ROOT/'right.json').read_text())
        if not isinstance(base, dict):
            raise ValueError('expected a JSON object')
        return base
    except (OSError, ValueError) as error:
        if command != 'prepare':
            raise
        print(f'Notification view: swaync/right.json is unusable ({error}); using the shipped defaults. '
              'Fix the file and run: systemctl --user restart swaync', file=sys.stderr)
        return json.loads(SHIPPED.read_text())


def call(proxy, method, value=None):
    from gi.repository import Gio, GLib
    args = None if value is None else GLib.Variant('(b)', (value,))
    return proxy.call_sync(method, args, Gio.DBusCallFlags.NONE, 4000, None).unpack()


def run(command, argument=None):
    if command not in ('prepare', 'calendar', 'month', 'today', 'select'):
        raise ValueError('Unknown notification command')
    folder = runtime_directory()
    config_path, state_path = ROOT/'config.json', folder/'state.json'
    # Clock and bell clicks may arrive together; only one view transition runs.
    with (folder/'lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        today = date.today()
        try:
            state = json.loads(state_path.read_text())
            mode = state['mode']
            month = date.fromisoformat(state['month'])
            selected = date.fromisoformat(state['selected'])
            if mode != 'calendar':
                raise ValueError('Unknown view')
        except (OSError, ValueError, KeyError, TypeError):
            mode, month, selected = 'calendar', today.replace(day=1), today
        previous_mode = mode
        if command in ('prepare', 'calendar'):
            mode = 'calendar'
            month, selected = today.replace(day=1), today
        elif command == 'month':
            mode, month = 'calendar', shift_month(month, int(argument))
        elif command == 'today':
            mode, month, selected = 'calendar', today.replace(day=1), today
        elif command == 'select':
            selected = date.fromisoformat(argument)
            mode, month = 'calendar', selected.replace(day=1)
        base = notification_options(command)
        config = build_view(base, mode, month, selected)
        state = dict(mode=mode, month=month.isoformat(), selected=selected.isoformat())
        if command == 'prepare':
            atomic_json(config_path, config)
            atomic_json(state_path, state)
            return
        from gi.repository import Gio
        proxy = Gio.DBusProxy.new_for_bus_sync(
            Gio.BusType.SESSION, Gio.DBusProxyFlags.DO_NOT_LOAD_PROPERTIES,
            None, 'org.erikreider.swaync.cc', '/org/erikreider/swaync/cc',
            'org.erikreider.swaync.cc', None)
        visible = call(proxy, 'GetVisibility')[0]
        if command == 'calendar' and visible and mode == previous_mode:
            call(proxy, 'SetVisibility', False)
            return
        old_config = config_path.read_text() if config_path.exists() else None
        call(proxy, 'SetVisibility', False)
        atomic_json(config_path, config)
        try:
            call(proxy, 'ReloadConfig')
            call(proxy, 'SetVisibility', True)
        except Exception:
            if old_config:
                atomic_json(config_path, json.loads(old_config))
                try:
                    call(proxy, 'ReloadConfig')
                    call(proxy, 'SetVisibility', visible)
                except Exception:
                    pass
            raise
        atomic_json(state_path, state)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('prepare', 'right', 'calendar', 'today'):
        sub.add_parser(name)
    sub.add_parser('month').add_argument('argument', type=int, choices=(-1, 1))
    sub.add_parser('select').add_argument('argument', type=lambda s: date.fromisoformat(s).isoformat())
    args = parser.parse_args()
    try:
        if args.command == 'right':
            subprocess.run(['swaync-client', '-cp', '-sw'], check=True, timeout=5,
                           stdout=subprocess.DEVNULL)
            with (runtime_directory()/'quick-panel.log').open('a') as log:
                subprocess.Popen(['/usr/bin/python', str(ROOT/'quick_panel.py')],
                                 stdout=subprocess.DEVNULL, stderr=log, start_new_session=True)
            return 0
        if args.command != 'prepare':
            subprocess.run(['/usr/bin/python', str(ROOT/'quick_panel.py'), '--close'],
                           check=True, timeout=5)
        run(args.command, getattr(args, 'argument', None))
    except Exception as error:
        print(f'Notification view: {error}', file=sys.stderr)
        # Never block SwayNC itself: it starts with the last good config.json.
        return 0 if args.command == 'prepare' else 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
