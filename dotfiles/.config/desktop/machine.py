"""Machine profile (laptop or desktop) and GPU detection, read from sysfs."""
import os
from pathlib import Path

VENDORS = {'0x8086': 'intel', '0x1002': 'amd', '0x10de': 'nvidia'}
PROFILES = ('laptop', 'desktop')
NVIDIA_ENV = '''
# NVIDIA-only machine (added by the installer; see docs/GUIDE.md, GPU selection).
export LIBVA_DRIVER_NAME=nvidia
export __GLX_VENDOR_LIBRARY_NAME=nvidia
export NVD_BACKEND=direct
'''


def state_dir(env=None):
    env = os.environ if env is None else env
    return Path(env.get('XDG_STATE_HOME') or Path(env.get('HOME', '~')).expanduser() / '.local/state') / 'floral'


def gpus(sys_root=Path('/sys')):
    """Vendors of the display GPUs, e.g. {'intel', 'nvidia'}."""
    found = set()
    for card in sorted((Path(sys_root) / 'class/drm').glob('card[0-9]*')):
        if '-' in card.name:
            continue  # connectors such as card1-eDP-1
        try:
            vendor = (card / 'device/vendor').read_text().strip()
        except OSError:
            continue
        found.add(VENDORS.get(vendor, vendor))
    return found


def has_system_battery(sys_root=Path('/sys')):
    """True for a laptop battery; ignores device batteries (mice, headsets, UPS scope=Device)."""
    for supply in (Path(sys_root) / 'class/power_supply').glob('*'):
        try:
            if (supply / 'type').read_text().strip() != 'Battery':
                continue
            scope = (supply / 'scope').read_text().strip() if (supply / 'scope').exists() else 'System'
        except OSError:
            continue
        if scope != 'Device':
            return True
    return False


def detected_profile(sys_root=Path('/sys')):
    return 'laptop' if has_system_battery(sys_root) else 'desktop'


def chosen_profile(env=None):
    """The profile set with `floral profile`, or None when it follows detection."""
    try:
        value = (state_dir(env) / 'profile').read_text().strip()
    except OSError:
        return None
    return value if value in PROFILES else None


def set_profile(value, env=None):
    path = state_dir(env) / 'profile'
    if value == 'auto':
        path.unlink(missing_ok=True)
        return
    if value not in PROFILES:
        raise ValueError(f'Profile must be one of: {", ".join(PROFILES)}, auto')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value + '\n')


def gpu_env(env_text, vendors):
    """env-hyprland text with NVIDIA variables added on NVIDIA-only machines.

    Hybrid laptops are left alone: forcing the NVIDIA GLX vendor there would keep
    the dGPU awake for every app. Existing user choices are never replaced.
    """
    if vendors != {'nvidia'} or 'LIBVA_DRIVER_NAME' in env_text or '__GLX_VENDOR_LIBRARY_NAME' in env_text:
        return env_text
    return env_text.rstrip('\n') + '\n' + NVIDIA_ENV
