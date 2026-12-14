"""Suspend then hibernate: `floral hibernate on|off|status`.

When on, sleeping on battery (idle, lid, power menu) becomes suspend-then-hibernate:
the laptop sleeps as usual and, after HibernateDelaySec still asleep on battery,
saves the session to swap and powers off, so a forgotten laptop never runs flat.
The low-battery guard hibernates straight away instead of suspending.

Hibernation needs swap at least as large as RAM (zram does not count) and an
initramfs that can resume. This module only reads; floral writes the two drop-ins
below with sudo after you confirm, and never edits swap, fstab or the bootloader.
"""
from pathlib import Path
import re

from machine import state_dir

DELAY = '3h'
SLEEP_CONF = Path('/etc/systemd/sleep.conf.d/floral-hibernate.conf')
LOGIND_CONF = Path('/etc/systemd/logind.conf.d/floral-hibernate.conf')
SLEEP_TEXT = f'# Written by floral hibernate on; floral hibernate off removes it.\n[Sleep]\nHibernateDelaySec={DELAY}\nHibernateOnACPower=no\n'
LOGIND_TEXT = ('# Written by floral hibernate on; floral hibernate off removes it.\n[Login]\n'
               'HandleLidSwitch=suspend-then-hibernate\nHandleLidSwitchExternalPower=suspend\n')


def is_on(env=None):
    try:
        return (state_dir(env) / 'hibernate').read_text().strip() == 'on'
    except OSError:
        return False


def set_state(on, env=None):
    path = state_dir(env) / 'hibernate'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('on\n' if on else 'off\n')


def _read(path):
    try:
        return Path(path).read_text()
    except OSError:
        return ''


def ram_bytes(meminfo=Path('/proc/meminfo')):
    try:
        found = re.search(r'^MemTotal:\s+(\d+) kB', Path(meminfo).read_text(), re.M)
    except OSError:
        return 0
    return int(found[1]) * 1024 if found else 0


def swap_areas(swaps=Path('/proc/swaps')):
    """[(name, type, bytes)] for swap usable by hibernation (zram lives in RAM, so it is left out)."""
    try:
        lines = Path(swaps).read_text().splitlines()[1:]
    except OSError:
        return []
    areas = []
    for line in lines:
        fields = line.split()
        if len(fields) >= 3 and not fields[0].startswith('/dev/zram'):
            areas.append((fields[0].replace('\\040', ' '), fields[1], int(fields[2]) * 1024))
    return areas


def initramfs_hooks(paths=(Path('/etc/mkinitcpio.conf'),), dropins=Path('/etc/mkinitcpio.conf.d')):
    """The HOOKS mkinitcpio uses (the last HOOKS= wins), or None when mkinitcpio is not configured."""
    files = [Path(p) for p in paths] + (sorted(Path(dropins).glob('*.conf')) if Path(dropins).is_dir() else [])
    hooks = None
    for path in files:
        try:
            text = path.read_text()
        except OSError:
            continue
        for found in re.finditer(r'^\s*HOOKS\s*=\s*\((.*?)\)', text, re.M | re.S):
            hooks = found[1].split()
    return hooks


def systemd_version(run):
    out = run(['systemctl', '--version']).stdout
    found = re.match(r'systemd (\d+)', out or '')
    return int(found[1]) if found else 0


def can(run, action):
    """logind's answer for CanHibernate / CanSuspendThenHibernate: yes, no, na or challenge."""
    out = run(['busctl', 'call', 'org.freedesktop.login1', '/org/freedesktop/login1',
               'org.freedesktop.login1.Manager', 'Can' + action]).stdout or ''
    found = re.search(r'"(\w+)"', out)
    return found[1] if found else 'unknown'


def gib(size):
    return f'{size / 1024 ** 3:.1f} GiB'


def swapfile_commands(ram, btrfs=False):
    size = -(-ram // 1024 ** 3) + 1  # RAM rounded up, plus 1 GiB of headroom
    if btrfs:
        make = (f'sudo btrfs subvolume create /swap && '
                f'sudo btrfs filesystem mkswapfile --size {size}g --uuid clear /swap/swapfile')
        path = '/swap/swapfile'
    else:
        make = f'sudo mkswap -U clear --size {size}G --file /swapfile'
        path = '/swapfile'
    return [make, f'sudo swapon {path}', f"echo '{path} none swap defaults 0 0' | sudo tee -a /etc/fstab"]


def readiness(run, meminfo=Path('/proc/meminfo'), swaps=Path('/proc/swaps'), cmdline=Path('/proc/cmdline'),
              efi=Path('/sys/firmware/efi'), hooks=None, btrfs=False):
    """{'ok': bool, 'problems': [text], 'commands': [shell], 'detail': text}."""
    problems, commands = [], []
    ram = ram_bytes(meminfo)
    areas = swap_areas(swaps)
    swap = sum(size for _, _, size in areas)
    if not ram or swap < ram:
        problems.append(f'Swap is {gib(swap)} but RAM is {gib(ram)}; hibernation needs swap at least as large as RAM'
                        + (' (zram does not count)' if 'zram' in _read(swaps) else '') + '.')
        commands += swapfile_commands(ram, btrfs)
    hooks = initramfs_hooks() if hooks is None else hooks
    try:
        kernel = Path(cmdline).read_text()
    except OSError:
        kernel = ''
    if hooks is not None:
        systemd_hook, resume_hook = 'systemd' in hooks, 'resume' in hooks
        if not systemd_hook and not resume_hook:
            problems.append("The initramfs cannot resume: add 'resume' after 'filesystems' to HOOKS in "
                            '/etc/mkinitcpio.conf, then run sudo mkinitcpio -P.')
        # The systemd hook finds the swap through an EFI variable (systemd 255+); the busybox hook needs resume=.
        efi_resume = systemd_hook and Path(efi).is_dir() and systemd_version(run) >= 255
        if 'resume=' not in kernel and not efi_resume:
            problems.append('Add resume=UUID=<swap UUID> (and resume_offset= for a swap file) to the kernel '
                            'command line; see the Arch wiki page "Power management/Suspend and hibernate".')
    answer = can(run, 'SuspendThenHibernate')
    if answer not in ('yes', 'challenge') and not problems:
        problems.append(f'logind reports suspend-then-hibernate as "{answer}". Check Secure Boot lockdown and '
                        'journalctl -b -u systemd-logind.')
    detail = (f'Swap {gib(swap)} for {gib(ram)} RAM; resumes ' +
              ('via resume= on the kernel command line.' if 'resume=' in kernel else 'via the systemd initramfs.'))
    return dict(ok=not problems, problems=problems, commands=commands, detail=detail)


def installed(sleep_conf=SLEEP_CONF, logind_conf=LOGIND_CONF):
    return Path(sleep_conf).is_file() and Path(logind_conf).is_file()


def doctor_check(run, env=None, laptop=True, **paths):
    """The doctor's Hibernation row, or None when it does not apply (off on a desktop)."""
    on = is_on(env)
    if not on:
        if not laptop:
            return None
        return dict(name='Hibernation', status='skip', suggestion='', fix='',
                    detail='Off. floral hibernate on makes a sleeping laptop hibernate after '
                           f'{DELAY.replace("h", " hours")} on battery.')
    ready = readiness(run, **paths)
    if not ready['ok']:
        return dict(name='Hibernation', status='fail', detail=' '.join(ready['problems']), fix='',
                    suggestion='Until this is fixed the laptop only suspends. Run floral hibernate status.')
    if not installed():
        return dict(name='Hibernation', status='warn', detail='On, but the systemd drop-ins are missing.',
                    suggestion='Write them again.', fix='floral hibernate on --yes')
    return dict(name='Hibernation', status='pass', suggestion='', fix='',
                detail=f'Sleeping on battery hibernates after {DELAY}. ' + ready['detail'])
