"""Bounded, read-only desktop diagnostics. Never install, restart or repair."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess


def probe(args):
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=4)
    except (OSError, subprocess.TimeoutExpired) as error:
        return subprocess.CompletedProcess(args, 1, '', str(error) or 'Command unavailable')


def inspect_desktop(root, env=None, run=probe):
    root = Path(root)
    env = os.environ if env is None else env
    checks = []

    def add(name, status, detail, fix='', command=''):
        # suggestion: what to do, in words. fix: a shell command `floral doctor --fix` can run.
        checks.append(dict(name=name, status=status, detail=detail, suggestion=fix, fix=command))

    required = ('hyprland', 'hyprctl', 'hyprlock', 'hypridle', 'hyprpaper', 'waybar',
                'swaync', 'rofi', 'kitty', 'nwg-drawer', 'nwg-dock-hyprland',
                'nmcli', 'bluetoothctl', 'wpctl', 'uwsm', 'brightnessctl', 'cliphist')
    missing = [name for name in required if not shutil.which(name)]
    add('Dependencies', 'fail' if missing else 'pass',
        'Missing: ' + ', '.join(missing) if missing else 'Required desktop commands found.',
        'Review install.sh for the package list.' if missing else '')
    try:
        import packages as package_list
        def read(*args, check=True):
            return run(list(args)).stdout
        absent_packages = package_list.missing_core(root, read) if shutil.which('pacman') else []
        add('Core packages', 'warn' if absent_packages else 'pass',
            'Not installed: ' + ', '.join(absent_packages) if absent_packages else 'Every core package is installed.',
            'Install them; floral update --apply also does this.' if absent_packages else '',
            'sudo pacman -S --needed ' + ' '.join(absent_packages) if absent_packages else '')
    except (ImportError, OSError) as error:
        add('Core packages', 'warn', str(error))
    for check in optional_checks():
        checks.append(check)
    for check in upkeep_checks(run):
        checks.append(check)
    import firewall
    checks.append(firewall.doctor_check(lambda *args: run(list(args)).stdout))
    try:
        import modules
        row = modules.doctor_check(root, root.parent, lambda *args, check=False: run(list(args)).stdout, env)
        if row:
            checks.append(row)
    except (ImportError, OSError, ValueError) as error:
        add('Modules', 'warn', str(error))
    gtk = run(['/usr/bin/python', '-c',
               'import gi; gi.require_version("Gtk", "3.0"); gi.require_version("GtkLayerShell", "0.1"); from gi.repository import Gtk, GtkLayerShell; import cairo'])
    add('Settings runtime', 'pass' if gtk.returncode == 0 else 'fail',
        'GTK bindings available.' if gtk.returncode == 0 else (gtk.stderr or gtk.stdout).strip()[:300],
        'Check python-gobject, python-cairo, gtk3 and gtk-layer-shell.' if gtk.returncode else '')

    try:
        import machine
        chosen = machine.chosen_profile(env)
        add('Machine', 'pass', f"{chosen or machine.detected_profile()} profile"
            f"{' (set by you)' if chosen else ' (detected)'}; GPUs: {', '.join(sorted(machine.gpus())) or 'none found'}.")
        gpu = gpu_power_check(machine.gpus())
        if gpu:
            checks.append(gpu)
        import hibernate
        sleep = hibernate.doctor_check(run, env, laptop=(chosen or machine.detected_profile()) == 'laptop')
        if sleep:
            checks.append(sleep)
    except (ImportError, OSError) as error:
        add('Machine', 'warn', str(error))

    try:
        from floral_paths import floral_link, source_of
        import links
        source = source_of(root)
        if source != root.resolve():
            unlinked = [n for n in links.entries(source) if not floral_link(root / n, root)]
            add('Floral links', 'warn' if unlinked else 'pass',
                'Not linked into ~/.config: ' + ', '.join(unlinked[:8]) if unlinked
                else f'Every Floral folder in ~/.config links to {str(source).replace(str(Path.home()), "~", 1)}.',
                'Link them; anything in the way moves to a backup folder first.' if unlinked else '',
                f'python {source}/desktop/links.py {source} --backup ~/floral-backup-$(date +%Y%m%d-%H%M%S)'
                if unlinked else '')
    except (ImportError, OSError) as error:
        add('Floral links', 'warn', str(error))

    manifest = root / 'desktop/runtime-files.json'
    try:
        files = json.loads(manifest.read_text())
        absent = [name for kind, group in files.items() if kind != 'optional' for name in group if not (root / name).is_file()]
        add('Runtime files', 'warn' if absent else 'pass',
            'Missing: ' + ', '.join(absent[:8]) if absent else 'Personal and generated files present.',
            'Recreate missing defaults and generated styles (existing files are kept).' if absent else '',
            'floral defaults && python ~/.config/design/apply.py --no-reload' if absent else '')
    except (OSError, ValueError) as error:
        add('Runtime files', 'fail', str(error), 'Restore desktop/runtime-files.json from the checkout.')

    config = root / 'hypr/hyprland.lua'
    if config.is_file() and not config.is_symlink():
        if 'hypr/floral.lua' in config.read_text():
            custom = sorted(p.name for p in (root / 'hypr/custom').glob('*.lua'))
            add('Hyprland layout', 'pass', 'Modular: hypr/modules/ updates with Floral'
                + (f"; your changes: hypr/custom/{', '.join(custom)}." if custom else '; no hypr/custom/ files yet.'))
        else:
            # Only an edited file is left on the old layout; the migration moves the rest.
            add('Hyprland layout', 'warn',
                'hypr/hyprland.lua is the old single file with your own edits, so new Floral keys, '
                'rules and animations no longer reach it.',
                'Move your edits into hypr/custom/<module>.lua (see docs/GUIDE.md), then switch to '
                'the modular file. The old one is kept as hypr/hyprland.lua.before-modules.',
                'cp -n ~/.config/hypr/hyprland.lua ~/.config/hypr/hyprland.lua.before-modules && '
                'cp ~/.config/desktop/defaults/hypr/hyprland.lua ~/.config/hypr/hyprland.lua && hyprctl reload')

    for name in ('hypr/settings/desktop.json', 'hypr/settings/appearance.json',
                 'design/design.json', 'dark-floral/design.json'):
        path = root / name
        if name.startswith('dark-floral/') and not path.exists():
            continue
        try:
            value = json.loads(path.read_text())
            if not isinstance(value, dict):
                raise ValueError('Expected a JSON object')
            add(name, 'pass', 'Valid JSON object.')
        except (OSError, ValueError) as error:
            add(name, 'fail', str(error), 'Correct this file; preserve a backup before editing.')

    try:
        theme = (root / 'themes/.current').read_text().strip()
        valid = bool(re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_-]*', theme))
        if not valid or not (root / 'themes' / theme / 'theme.json').is_file():
            raise ValueError('Selected theme is invalid or missing.')
        add('Theme', 'pass', theme)
    except (OSError, ValueError) as error:
        add('Theme', 'fail', str(error), 'Use theme-switch --list and select an installed theme.')
    try:
        paper = (root / 'hypr/hyprpaper.conf').read_text()
        paths = re.findall(r'^\s*path\s*=\s*(.+)$', paper, re.M)
        broken = [p for p in paths if not Path(os.path.expandvars(p)).expanduser().is_file()]
        if not paths or broken:
            raise ValueError('Wallpaper paths missing or unavailable: ' + ', '.join(broken))
        add('Wallpaper paths', 'pass', 'Configured wallpaper images exist.')
    except (OSError, ValueError) as error:
        add('Wallpaper paths', 'warn', str(error), 'Choose an existing image in Settings → Appearance.')

    if env.get('HYPRLAND_INSTANCE_SIGNATURE'):
        result = run(['hyprctl', 'configerrors'])
        errors = result.stdout.strip()
        failed = result.returncode != 0 or errors not in ('', 'ok', '[]')
        add('Hyprland configuration', 'fail' if failed else 'pass',
            (result.stderr or errors or 'Compositor unavailable.').strip()[:500] if failed else 'No compositor configuration errors.',
            'Review hyprctl configerrors; check personal overrides too.' if failed else '')
        for check in service_checks(run, root=root):
            checks.append(check)
        checks.append(notification_check(run))
        portals = run(['systemctl', '--user', 'is-active', 'xdg-desktop-portal.service',
                       'xdg-desktop-portal-hyprland.service'])
        portals_active = portals.returncode == 0 and portals.stdout.splitlines() == ['active', 'active']
        add('Desktop portals', 'pass' if portals_active else 'warn',
            'Desktop portal services active.' if portals_active else 'Portal services inactive or unavailable; they may start on demand.',
            '' if portals_active else 'If sharing fails, inspect journalctl --user -u xdg-desktop-portal-hyprland.')
    else:
        for name in ('Hyprland configuration', 'Desktop services', 'Notifications', 'Desktop portals'):
            add(name, 'skip', 'Run inside your Hyprland session to check live state.')
    return checks


# Tools the UI offers but the desktop works without: commands, package, AUR?, what it unlocks.
OPTIONAL_TOOLS = (('powerprofilesctl', 'power-profiles-daemon', False, 'power modes in Settings › Power & battery'),
                  (('wf-recorder', 'wl-screenrec'), 'wf-recorder', False, 'screen recording'),
                  ('seahorse', 'seahorse', False, 'viewing saved passwords and keys'),
                  ('fwupdmgr', 'fwupd', False, 'firmware updates (fwupdmgr refresh && fwupdmgr update)'),
                  ('qalc', 'libqalculate', False, 'units, currencies and dates in the calculator'),
                  ('satty', 'satty', False, 'annotating screenshots'))


HYBRID_TOOLS = (('prime-run', 'nvidia-prime', False, 'running an app on the NVIDIA GPU (Floral menu)'),)


def optional_checks(which=shutil.which, gpus=None):
    if gpus is None:
        try:
            import machine
            gpus = machine.gpus()
        except (ImportError, OSError):
            gpus = set()
    tools = OPTIONAL_TOOLS + (HYBRID_TOOLS if 'nvidia' in gpus and len(gpus) > 1 else ())
    absent = [(package, aur, feature) for commands, package, aur, feature in tools
              if not any(which(c) for c in ((commands,) if isinstance(commands, str) else commands))]
    if not absent:
        return [dict(name='Optional tools', status='pass', detail='Every optional tool is installed.',
                     suggestion='', fix='')]
    official = [p for p, aur, _ in absent if not aur]
    aur = [p for p, is_aur, _ in absent if is_aur]
    return [dict(name='Optional tools', status='warn',
                 detail='Not installed: ' + '; '.join(f'{p} ({f})' for p, _, f in absent),
                 # No automatic fix: floral doctor --fix never adds optional software.
                 suggestion='Install only the features you want' +
                            (': sudo pacman -S --needed ' + ' '.join(official) if official else '') +
                            ('; from the AUR (e.g. yay -S): ' + ' '.join(aur) if aur else '') + '.',
                 fix='')]


CACHE_LIMIT = 5 * 1024 ** 3


def cache_size(folder):
    try:
        return sum(entry.stat().st_size for entry in os.scandir(folder) if entry.is_file(follow_symlinks=False))
    except OSError:
        return 0


def upkeep_checks(run, cache=Path('/var/cache/pacman/pkg'), pam=Path('/etc/pam.d')):
    """Package cache cleanup and keyring unlock at login; both are system settings."""
    checks = []
    def check(name, status, detail, suggestion='', fix=''):
        checks.append(dict(name=name, status=status, detail=detail, suggestion=suggestion, fix=fix))
    if shutil.which('pacman'):
        size = cache_size(cache)
        timer = run(['systemctl', 'is-enabled', 'paccache.timer']).stdout.strip() == 'enabled'
        gib = f'{size / 1024 ** 3:.1f} GiB'
        if not shutil.which('paccache'):
            check('Package cache', 'warn', f'{gib} of old packages, never cleaned.',
                  'Install pacman-contrib for the weekly cleanup timer.',
                  'sudo pacman -S --needed pacman-contrib && sudo systemctl enable --now paccache.timer')
        else:
            # Only suggest a cleanup that would remove something (dry runs need no root).
            cleanups = []
            if size > CACHE_LIMIT:
                for flags, dry_flags in (('-ruk0', ['-d', '-u', '-k0']), ('-rk2', ['-d', '-k2'])):
                    dry = run(['paccache', *dry_flags, '-c', str(cache)]).stdout
                    if 'finished dry run' in dry:
                        cleanups.append('sudo paccache ' + flags)
            fixes = ([] if timer else ['sudo systemctl enable --now paccache.timer']) + cleanups
            if fixes:
                check('Package cache', 'warn',
                      f'{gib} cached' + ('' if timer else '; weekly cleanup is off') + '.',
                      'Remove cached copies of uninstalled packages and all but the last two versions'
                      + ('' if timer else ', and turn on the weekly cleanup') + '.',
                      ' && '.join(fixes))
            else:
                check('Package cache', 'pass', f'{gib} cached; cleaned weekly, nothing old left to remove.')
    if shutil.which('gnome-keyring-daemon'):
        manager = run(['systemctl', 'show', 'display-manager.service', '--property=Id', '--value']).stdout.strip()
        login = {'sddm.service': 'sddm', 'gdm.service': 'gdm-password', 'lightdm.service': 'lightdm',
                 'greetd.service': 'greetd'}.get(manager, 'login')
        try:
            unlocks = 'pam_gnome_keyring.so' in (pam / login).read_text()
        except OSError:
            unlocks = False
        check('Keyring unlock', 'pass' if unlocks else 'warn',
              f'Unlocked by your login password ({login}).' if unlocks else
              f'/etc/pam.d/{login} does not unlock the keyring, so apps ask for its password once per login.',
              '' if unlocks else 'Add "auth optional pam_gnome_keyring.so" and "session optional '
              'pam_gnome_keyring.so auto_start" to /etc/pam.d/' + login + ' (see the Arch wiki GNOME/Keyring page).')
    return checks


UNITS = ('waybar', 'swaync', 'hyprpaper', 'hypridle', 'floral-launcher', 'nwg-dock', 'osd-server', 'floral-widgets',
         'cliphist-text', 'cliphist-image', 'nm-applet', 'playerctld', 'hyprpolkitagent', 'power-saver',
         'udiskie', 'gnome-keyring-daemon.socket', 'gcr-ssh-agent.socket', 'floral-calendar')
# Off unless you turn them on in Settings › Apps & startup; disabled is fine.
OPTIONAL_UNITS = ('nm-applet',)
# Units shipped by a package rather than by ~/.config/systemd/user.
PACKAGE_UNITS = {'waybar': 'waybar', 'swaync': 'swaync', 'hyprpaper': 'hyprpaper',
                 'hypridle': 'hypridle', 'hyprpolkitagent': 'hyprpolkitagent',
                 'gnome-keyring-daemon.socket': 'gnome-keyring', 'gcr-ssh-agent.socket': 'gcr-4'}


# Another copy of the program, started outside systemd, keeps the unit from starting.
# pgrep arguments, the unit's own program (never a rival), and why it matters.
RIVALS = {
    'playerctld': (('-x', 'playerctld'), None,
                   'A playerctld started outside systemd (by a media key or "playerctld daemon") holds its D-Bus name.'),
    'nm-applet': (('-x', 'nm-applet'), None,
                  'An nm-applet started by its autostart entry runs outside systemd.'),
    # Any polkit agent: KDE, GNOME, LXQt, MATE, Xfce, lxpolkit, soteria and the like.
    'hyprpolkitagent': (('-f', 'polkit.*agent|agent.*polkit|policykit|lxpolkit|soteria'), 'hyprpolkitagent',
                        'Another polkit agent is running; only one can register per session.'),
}
# Old autostart lines in a personal hyprland.lua that start those rivals at every login.
OLD_AUTOSTART = {'playerctld': 'playerctld daemon', 'hyprpolkitagent': 'polkit-kde-authentication-agent-1'}
SYSTEMD_NOISE = ('Started ', 'Starting ', 'Stopped ', 'Stopping ', 'Failed to start ', 'Scheduled restart')


def rival_processes(run, unit):
    """(pid, command) of other copies, as the user; the unit's own program is never one."""
    flags, own, _ = RIVALS[unit]
    found = []
    for line in run(['pgrep', '-u', str(os.getuid()), '-a', *flags]).stdout.splitlines():
        pid, _, command = line.strip().partition(' ')
        if pid.isdigit() and not (own and own in command) and 'pgrep' not in command:
            found.append((pid, command or '?'))
    return found


def rival_pids(run, unit):
    return [pid for pid, _ in rival_processes(run, unit)]


def autostart_sources(commands, folders=(Path('/etc/xdg/autostart'),)):
    """System autostart entries (run at login by uwsm) that start one of these commands."""
    found = []
    for folder in folders:
        try:
            entries = sorted(folder.glob('*.desktop'))
        except OSError:
            continue
        for entry in entries:
            try:
                text = entry.read_text(errors='replace')
            except OSError:
                continue
            match = re.search(r'^Exec=\s*(\S+)', text, re.M)
            program = Path(match.group(1)).name if match else ''
            if program and any(program in command for command in commands):
                found.append(entry.name)
    return found


def last_error(run, unit):
    """The program's own last log line; systemd's generic start/stop lines say nothing."""
    out = run(['journalctl', '--user', '-b', '-u', unit_name(unit), '-n', '30', '-o', 'cat', '--no-pager']).stdout
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    if any('Start request repeated too quickly' in l for l in lines):
        return 'systemd stopped retrying after repeated crashes (start limit hit)'
    own = [l for l in lines if not l.startswith(SYSTEMD_NOISE) and not l.startswith(unit_name(unit) + ':')]
    return (own or [''])[-1][:200]


def failed_check(run, unit, root=None, autostart=(Path('/etc/xdg/autostart'),)):
    """A crashed unit: its last log line, and a fix aimed at the cause when it is a known one."""
    name = unit_name(unit)
    error = last_error(run, unit)
    detail = f'{unit} is not running' + (f': "{error}"' if error else '.')
    suggestion = f'See the full log with: journalctl --user -b -u {name}'
    steps = []
    if unit in RIVALS:
        rivals = rival_processes(run, unit)
        if rivals:
            shown = '; '.join(f'PID {pid}: {command[:80]}' for pid, command in rivals[:3])
            detail += f' {RIVALS[unit][2]} ({shown})'
            steps.append('kill ' + ' '.join(pid for pid, _ in rivals))
            suggestion = 'Stop the other copy and let systemd run it.'
            for entry in autostart_sources([c for _, c in rivals], autostart):
                detail += f' /etc/xdg/autostart/{entry} starts it at every login.'
                steps.insert(0, f"mkdir -p ~/.config/autostart && printf '[Desktop Entry]\\nHidden=true\\n' "
                                f'> ~/.config/autostart/{entry}')
                suggestion = 'Hide that autostart entry for your user, stop the other copy and let systemd run it.'
    line = OLD_AUTOSTART.get(unit)
    configs = ([Path(root) / 'hypr/hyprland.lua', *sorted((Path(root) / 'hypr/custom').glob('*.lua'))]
               if root else [])
    for config in configs:
        if line and config.is_file() and any(
                line in l and 'exec' in l and not l.lstrip().startswith('--') for l in config.read_text().splitlines()):
            name_ = config.relative_to(root).as_posix()
            detail += f' {name_} still starts it with "{line}" at login.'
            suggestion = 'Remove that autostart line; the systemd unit replaces it. ' + suggestion
            steps.insert(0, f"sed -i '/exec.*{line}/d' ~/.config/{name_}")
    if steps or not error or 'start limit' in error:
        # reset-failed clears the start limit, which otherwise makes every restart fail at once.
        steps += [f'systemctl --user reset-failed {name}', f'systemctl --user restart {name}']
    return dict(name=f'Failed service: {unit}', status='warn', detail=detail, suggestion=suggestion,
                fix='; '.join(steps))


def notification_check(run):
    """Which program receives notifications: SwayNC, a rival daemon, or nobody."""
    status = run(['busctl', '--user', 'status', 'org.freedesktop.Notifications'])
    info = dict(line.split('=', 1) for line in status.stdout.splitlines() if '=' in line)
    pid, comm = info.get('PID', ''), info.get('Comm', '')
    restart = 'systemctl --user reset-failed swaync.service; systemctl --user restart swaync.service'
    if status.returncode != 0 or not pid:
        return dict(name='Notifications', status='warn', detail='Nothing is receiving notifications right now.',
                    suggestion='Start SwayNC; floral notify-test then shows a test popup.', fix=restart)
    if comm != 'swaync':
        return dict(name='Notifications', status='warn',
                    detail=f'{comm or "another program"} (PID {pid}) receives notifications instead of SwayNC, '
                           'so popups, history and Do Not Disturb are not Floral\'s.',
                    suggestion='Stop it and let SwayNC take over; Floral routes notification start-up to SwayNC.',
                    fix=f'kill {pid}; {restart}')
    return dict(name='Notifications', status='pass', detail=f'SwayNC receives notifications (PID {pid}).',
                suggestion='', fix='')


NVIDIA_RULES = '/etc/udev/rules.d/80-nvidia-pm.rules'
NVIDIA_MODPROBE = '/etc/modprobe.d/nvidia-pm.conf'


def gpu_power_check(gpus, sys_root=Path('/sys')):
    """Hybrid Intel/AMD + NVIDIA laptops: the NVIDIA GPU should sleep (runtime D3) when unused."""
    if 'nvidia' not in gpus or len(gpus) < 2:
        return None
    devices = []
    for device in sorted((Path(sys_root) / 'bus/pci/devices').glob('*')):
        try:
            if (device / 'vendor').read_text().strip() != '0x10de' or \
                    not (device / 'class').read_text().strip().startswith('0x03'):
                continue
            devices.append((device.name, (device / 'power/control').read_text().strip(),
                            (device / 'power/runtime_status').read_text().strip()))
        except OSError:
            continue
    if not devices:
        return None
    awake = [d for d in devices if d[1] != 'auto']
    if awake:
        rule = ('ACTION=="bind", SUBSYSTEM=="pci", ATTR{vendor}=="0x10de", ATTR{class}=="0x03*", '
                'TEST=="power/control", ATTR{power/control}="auto"')
        now = '; '.join(f'echo auto | sudo tee /sys/bus/pci/devices/{name}/power/control >/dev/null'
                        for name, _, _ in awake)
        return dict(name='NVIDIA power', status='warn',
                    detail='The NVIDIA GPU never sleeps (power control "on"), which costs battery even when no app uses it.',
                    suggestion='Let it power down when idle (NVIDIA runtime D3, as on the Arch wiki NVIDIA Optimus page); '
                               'apps you start with prime-run wake it.',
                    fix=f"echo '{rule}' | sudo tee {NVIDIA_RULES} >/dev/null && "
                        f"echo 'options nvidia \"NVreg_DynamicPowerManagement=0x02\"' | sudo tee {NVIDIA_MODPROBE} >/dev/null; "
                        + now)
    states = ', '.join(state for _, _, state in devices)
    if any(state == 'active' for _, _, state in devices):
        return dict(name='NVIDIA power', status='pass',
                    detail=f'Power management is on; the GPU is awake now ({states}). nvidia-smi shows which apps keep it busy.',
                    suggestion='', fix='')
    return dict(name='NVIDIA power', status='pass', detail=f'The NVIDIA GPU sleeps when unused ({states}).',
                suggestion='', fix='')


def unit_name(unit):
    return unit if '.' in unit else unit + '.service'


def service_checks(run, units=UNITS, root=None):
    """One summary check: failed, missing and disabled units are problems with a fix;
    enabled units that simply have not started yet (e.g. right after an update) are not."""
    result = run(['systemctl', '--user', 'show', '--property=Id,LoadState,ActiveState,UnitFileState',
                  *map(unit_name, units)])
    blocks = [dict(line.split('=', 1) for line in block.splitlines() if '=' in line)
              for block in result.stdout.strip().split('\n\n')] if result.returncode == 0 else []
    if len(blocks) != len(units):
        return [dict(name='Desktop services', status='warn', detail='Could not read service states.',
                     suggestion='Run systemctl --user status to inspect them.', fix='')]
    failed, missing, disabled, pending = [], [], [], []
    for unit, info in zip(units, blocks):
        active, load, enabled = info.get('ActiveState'), info.get('LoadState'), info.get('UnitFileState')
        if active == 'active':
            continue
        if load == 'not-found':
            missing.append(unit)
        elif active == 'failed' or (unit in RIVALS and rival_pids(run, unit)):
            # An inactive unit whose program is running anyway was started outside systemd;
            # starting the unit would fail, so treat it like a crash with its targeted fix.
            failed.append(unit)
        elif enabled in ('enabled', 'static', 'linked', 'enabled-runtime'):
            pending.append(unit)
        elif unit not in OPTIONAL_UNITS:
            disabled.append(unit)
    checks = []
    def check(name, status, detail, suggestion='', fix=''):
        checks.append(dict(name=name, status=status, detail=detail, suggestion=suggestion, fix=fix))
    names = lambda items: ' '.join(map(unit_name, items))
    for unit in failed:
        checks.append(failed_check(run, unit, root))
    if missing:
        packaged = sorted({PACKAGE_UNITS[u] for u in missing if u in PACKAGE_UNITS})
        ours = [u for u in missing if u not in PACKAGE_UNITS]
        fixes = []
        if packaged:
            fixes.append('sudo pacman -S --needed ' + ' '.join(packaged))
        fixes.append('systemctl --user daemon-reload')
        fixes.append('systemctl --user enable --now ' + names(missing))
        check('Missing services', 'warn', 'Not found: ' + ', '.join(missing),
              ('Install ' + ', '.join(packaged) + '. ' if packaged else '') +
              ('Unit files for ' + ', '.join(ours) + ' come from ~/.config/systemd/user; reload systemd.' if ours else ''),
              ' && '.join(fixes))
    if disabled:
        check('Disabled services', 'warn', 'Not enabled: ' + ', '.join(disabled),
              'Enable them so they start with the desktop.', 'systemctl --user enable --now ' + names(disabled))
    if pending:
        check('Services waiting for next login', 'pass',
              'Enabled, start at your next login: ' + ', '.join(pending),
              'Log out and back in, or start them now.', 'systemctl --user start ' + names(pending))
    if not checks:
        check('Desktop services', 'pass', 'Desktop services active.')
    return checks
