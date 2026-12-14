"""Opt-in desktop modules: machine-specific extras that stay off unless wanted.

A module is on when you enabled it with `floral module enable NAME`, or, when you
never chose, when its program is installed. State: ~/.local/state/floral/modules.json.
A module's packages are the section of desktop/packages.txt with its name; `floral
module enable` installs them and enables its system services after you confirm.
"""
import json
import os
from pathlib import Path
import secrets
import shutil

from machine import state_dir

MODULES = {
    'local-ai': dict(
        description='Waybar button and the claude-local shell command for a local llama.cpp server',
        detect=lambda home: any((home / p).exists() for p in ('llama.cpp/llama-server', 'llama.cpp/build/bin/llama-server'))
        or bool(shutil.which('llama-server'))),
    'printing': dict(
        description='Printing: CUPS, network printer discovery and Print to PDF',
        detect=lambda home: bool(shutil.which('cupsd')),
        services=('cups.socket', 'avahi-daemon.service')),
    'bluetooth-audio': dict(
        description='Better Bluetooth headphones: LDAC, aptX and LC3 codecs, SBC-XQ, mSBC calls, synced volume',
        detect=lambda home: (home / '.config' / BLUETOOTH_CONF).is_file()),
}

BLUETOOTH_CONF = 'wireplumber/wireplumber.conf.d/51-floral-bluetooth.conf'
BLUETOOTH_TEXT = """# Written by floral module enable bluetooth-audio; disabling the module removes it.
# Codecs are picked automatically from what the headphones support (LDAC, aptX, LC3 when installed).
monitor.bluez.properties = {
  bluez5.enable-sbc-xq = true
  bluez5.enable-msbc = true
  bluez5.enable-hw-volume = true
}
"""


def packages(name, root):
    import packages as package_list
    try:
        return package_list.read(root).get(name, [])
    except OSError:
        return []


def system_steps(name, root, read):
    """Shell commands still needed for an enabled module: missing packages, then disabled services."""
    steps = []
    wanted = packages(name, root)
    missing = read('pacman', '-T', *wanted).split() if wanted and shutil.which('pacman') else []
    if missing:
        steps.append('sudo pacman -S --needed ' + ' '.join(missing))
    services = MODULES[name].get('services', ())
    off = [unit for unit in services if read('systemctl', 'is-enabled', unit).strip() not in ('enabled', 'static')]
    if off:
        steps.append('sudo systemctl enable --now ' + ' '.join(off))
    return steps


# What disabling stops; packages stay installed (remove them with pacman -Rs if you like).
STOP = {'printing': 'sudo systemctl disable --now cups.socket cups.service'}


def doctor_check(root, home, read, env=None):
    """One row listing what enabled modules still need, or None when nothing is enabled."""
    enabled = [name for name in MODULES if is_enabled(name, home, env)]
    if not enabled:
        return None
    steps = [step for name in enabled for step in system_steps(name, root, read)]
    return dict(name='Modules', status='warn' if steps else 'pass',
                detail=('On: ' + ', '.join(enabled) + '.') + (' Missing packages or services.' if steps else ''),
                suggestion='Finish setting up the modules you turned on.' if steps else '',
                fix=' && '.join(steps))


def _choices(env=None):
    try:
        data = json.loads((state_dir(env) / 'modules.json').read_text())
        return {k: v for k, v in data.items() if k in MODULES and isinstance(v, bool)}
    except (OSError, ValueError, AttributeError):
        return {}


def is_enabled(name, home, env=None):
    choice = _choices(env).get(name)
    return MODULES[name]['detect'](Path(home)) if choice is None else choice


def choose(name, value, env=None):
    """value True/False records a choice; None goes back to detection."""
    if name not in MODULES:
        raise ValueError(f'Unknown module {name!r}. Known: {", ".join(MODULES)}')
    choices = _choices(env)
    if value is None:
        choices.pop(name, None)
    else:
        choices[name] = bool(value)
    path = state_dir(env) / 'modules.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(choices, indent=2) + '\n')


def apply(root, home, env=None):
    """Bring personal config files in line with the module choices. Returns changed paths."""
    root, home = Path(root), Path(home)
    changed = []
    local_ai = is_enabled('local-ai', home, env)
    bar_path = root / 'waybar/config'
    if bar_path.is_file() and not bar_path.is_symlink():
        bar = json.loads(bar_path.read_text())
        group = bar.get('group/hardware', {}).get('modules')
        if isinstance(group, list) and local_ai != ('custom/llama' in group):
            if local_ai:
                group.append('custom/llama')
            else:
                group.remove('custom/llama')
            bar_path.write_text(json.dumps(bar, indent=2) + '\n')
            changed.append('waybar/config')
    secret = root / 'llama.env'
    if local_ai and not secret.exists():
        with open(secret, 'x', opener=lambda p, flags: os.open(p, flags, 0o600)) as stream:
            stream.write('LLAMA_API_KEY=' + secrets.token_urlsafe(24) + '\n')
        changed.append('llama.env')
    conf = root / BLUETOOTH_CONF
    if is_enabled('bluetooth-audio', home, env) != conf.is_file() and not conf.is_symlink():
        if conf.is_file():
            conf.unlink()
        else:
            conf.parent.mkdir(parents=True, exist_ok=True)
            conf.write_text(BLUETOOTH_TEXT)
        changed.append(BLUETOOTH_CONF)
    return changed
