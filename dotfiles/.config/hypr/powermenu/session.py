"""What the power menu shows and runs, kept apart from GTK so it can be tested."""
import json
import os
from pathlib import Path
import shutil
import subprocess

HOME = Path.home()
SCRIPTS = HOME / '.config/hypr/scripts'
# Seconds a Restart, Log out or Shut down tile counts down before it acts.
COUNTDOWN = 3

# id, label, key, Nerd Font icon, whether it asks first, and the verb shown while counting down.
ACTIONS = (
    ('lock', 'Lock', 'l', '\U000f033e', False, ''),
    ('sleep', 'Sleep', 's', '\U000f04b2', False, ''),
    ('logout', 'Log out', 'o', '\U000f0343', True, 'Logging out'),
    ('reboot', 'Restart', 'r', '\U000f0709', True, 'Restarting'),
    ('poweroff', 'Shut down', 'p', '\U000f0425', True, 'Shutting down'),
)


def command(action):
    """The argv that performs an action."""
    if action == 'lock':
        return ['loginctl', 'lock-session']
    if action == 'sleep':
        return [str(SCRIPTS / 'suspend.sh')]
    if action == 'logout':
        # uwsm sessions stop through uwsm so every app gets to close cleanly.
        return ['sh', '-c', 'if uwsm check is-active hyprland.desktop 2>/dev/null; then uwsm stop || '
                "hyprctl dispatch 'hl.dsp.exit()'; else hyprctl dispatch 'hl.dsp.exit()'; fi"]
    if action in ('reboot', 'poweroff'):
        # Say why when systemd refuses (an app blocking shutdown, a missing polkit agent).
        verb = 'Restart' if action == 'reboot' else 'Shut down'
        return ['sh', '-c', f'out=$(systemctl {action} 2>&1) || notify-send -a Floral -u critical '
                f'"{verb} failed" "$out"']
    raise ValueError(f'Unknown power action: {action}')


def run(action):
    subprocess.Popen(command(action), start_new_session=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def uptime(proc=Path('/proc/uptime')):
    try:
        seconds = int(float(proc.read_text().split()[0]))
    except (OSError, ValueError, IndexError):
        return ''
    hours, minutes = divmod(seconds // 60, 60)
    if hours >= 24:
        days, hours = divmod(hours, 24)
        return f'Up {days} d {hours} h'
    return f'Up {hours} h {minutes} min' if hours else f'Up {minutes} min'


def battery(supplies=Path('/sys/class/power_supply')):
    try:
        for supply in sorted(supplies.iterdir()):
            if (supply / 'type').read_text().strip() == 'Battery' and (supply / 'capacity').is_file():
                return f'Battery {int((supply / "capacity").read_text())}%'
    except (OSError, ValueError):
        pass
    return ''


def open_apps():
    if not shutil.which('hyprctl'):
        return ''
    try:
        clients = json.loads(subprocess.run(['hyprctl', 'clients', '-j'], capture_output=True,
                                            text=True, timeout=2).stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return ''
    count = sum(1 for client in clients if client.get('mapped', True))
    return f'{count} app{"" if count == 1 else "s"} open' if count else 'No apps open'


def summary(parts=None):
    parts = [uptime(), battery(), open_apps()] if parts is None else parts
    return ' · '.join(part for part in parts if part)


def initial():
    name = os.environ.get('USER') or HOME.name
    return (name[:1] or '?').upper()
