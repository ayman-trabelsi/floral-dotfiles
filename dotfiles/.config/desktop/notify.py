"""Desktop popups when a floral command finishes: success normal, failure critical.

On by default whenever a desktop session is reachable, also for commands run in a
terminal (the window is often hidden behind others by the time a long update ends).
`floral notify off` (or FLORAL_NOTIFY=0) turns them off; the terminal output stays.
"""
import os
import shutil
import subprocess

from machine import state_dir


def is_on(env=None):
    env = os.environ if env is None else env
    if env.get('FLORAL_NOTIFY', '').strip().lower() in ('0', 'off', 'no', 'false'):
        return False
    try:
        return (state_dir(env) / 'notify').read_text().strip() != 'off'
    except OSError:
        return True


def set_on(on, env=None):
    path = state_dir(env) / 'notify'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('on\n' if on else 'off\n')


def reachable(env=None):
    env = os.environ if env is None else env
    return bool(env.get('WAYLAND_DISPLAY') or env.get('DBUS_SESSION_BUS_ADDRESS')) and bool(shutil.which('notify-send'))


def send(title, body='', ok=True, env=None):
    """Show one popup; never raises, and does nothing when off or outside a desktop session."""
    if not is_on(env) or not reachable(env):
        return False
    icon = 'emblem-ok-symbolic' if ok else 'dialog-error-symbolic'
    try:
        subprocess.run(['notify-send', '-a', 'Floral', '-u', 'normal' if ok else 'critical', '-i', icon,
                        title, body[:300]], timeout=5, check=False, capture_output=True)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return True


def outcome(args, code, error=None, version=''):
    """(title, body, ok) for a finished command, or None when it should stay quiet."""
    command = getattr(args, 'command', None)
    action = {
        'update': 'Floral update' if getattr(args, 'apply', False) else None,
        'doctor': 'Doctor fixes' if getattr(args, 'fix', False) else None,
        'prune': 'Prune',
        'export': 'Settings export',
        'import': 'Settings import' if getattr(args, 'apply', False) else None,
        'firewall': f'Firewall: {args.action}' if command == 'firewall' and args.action != 'status' else None,
        'hibernate': f'Hibernate after sleep: {args.action}' if getattr(args, 'action', 'status') != 'status' else None,
        'module': f'Module {args.name}: {args.action}' if command == 'module' and args.action != 'list' else None,
    }.get(command)
    if not action:
        return None
    if code == 0 and error is None:
        body = f'Now on Floral {version}.' if command == 'update' and version else 'Done.'
        return (f'{action} finished' if command in ('update', 'doctor', 'prune', 'export', 'import') else action,
                body, True)
    detail = str(error).strip() if error else ''
    return (f'{action} failed', (detail + '\n' if detail else '') + 'Details are in the terminal.', False)
