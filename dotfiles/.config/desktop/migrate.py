#!/usr/bin/env python3
"""Ordered, retryable desktop migrations; existing preferences stay personal."""
import json
import os
import shutil
from pathlib import Path
import subprocess

from defaults import seed_defaults
from floral_paths import CONFIG, source_of



MODULAR_MARK = 'hypr/floral.lua'


def _old_layout(config):
    """A personal single-file hyprland.lua that the old migrations still edit.

    The modular stub (see hypr/floral.lua) is skipped: its modules are tracked and
    already carry what those migrations used to add.
    """
    return config.is_file() and not config.is_symlink() and MODULAR_MARK not in config.read_text()


def rename_menu_script(root):
    """Retired: it renamed a menu script that only early private installs had."""


def split_local_shell(root):
    """Retired: machine-specific shell setup now lives in a hand-made bash/local.sh."""


OLD_AUTOSTART = {
    'wl-paste --type text --watch cliphist store': ('cliphist-text.service', 'cliphist-image.service'),
    'nm-applet --indicator': ('nm-applet.service',),
    'playerctld daemon': ('playerctld.service',),
    'polkit-kde-authentication-agent-1': ('hyprpolkitagent.service',),
}
NEW_BINDS_START = '-- Move a window to a workspace without following it'
NEW_BINDS_END = '-- Special workspace (Scratchpad)'
# The binds that migration added, as shipped then (old single-file layout only).
NEW_BINDS = '-- Move a window to a workspace without following it (Super+Ctrl+number row)\nfor i = 1, 10 do\n    hl.bind(mainMod .. " + CTRL + code:" .. (9 + i), hl.dsp.window.move({ workspace = i, follow = false }))\nend\n\n-- Jump back and forth\nhl.bind(mainMod .. " + TAB", hl.dsp.focus({ workspace = "previous" }))     -- last workspace\nhl.bind(mainMod .. " + U",   hl.dsp.focus({ urgent_or_last = true }))       -- urgent or last window\n\n-- Window groups (tabs) and pinning\nhl.bind(mainMod .. " + G",           hl.dsp.group.toggle())                   -- make/break a tab group\nhl.bind(mainMod .. " + ALT + right", hl.dsp.group.next())                     -- next tab in group\nhl.bind(mainMod .. " + ALT + left",  hl.dsp.group.prev())                     -- previous tab in group\nhl.bind(mainMod .. " + SHIFT + P",   hl.dsp.window.pin({ action = "toggle" }))  -- keep floating window on every workspace\n\n-- Touchpad: three-finger horizontal swipe switches workspace\nhl.gesture({ fingers = 3, direction = "horizontal", action = "workspace" })\n\n'


def desktop_refresh_2026_12(root, systemctl=('systemctl', '--user')):
    """Bring an existing personal hyprland.lua up to the 2026-12 defaults.

    Cursor fallback, new binds and gesture, removal of duplicate binds, and the
    switch from pgrep autostarts to systemd user units. An autostart line is only
    removed once its replacement unit was enabled, so nothing silently stops.
    """
    root = Path(root)
    config = root / 'hypr/hyprland.lua'
    if not _old_layout(config):
        return
    text = config.read_text()
    text = text.replace('or "oreo-black-cursor")', 'or "Adwaita")')
    for line in ('hl.bind(mainMod .. " + D", hl.dsp.exec_cmd(menu))\n',
                 'hl.bind(mainMod .. " + SHIFT + X", hl.dsp.exec_cmd("hyprshot -m region"))\n'):
        text = text.replace(line, '')
    if 'follow = false' not in text:
        block = NEW_BINDS
        text = (text.replace(NEW_BINDS_END, block + NEW_BINDS_END, 1) if NEW_BINDS_END in text
                else text.rstrip('\n') + '\n\n' + block)

    lines = text.splitlines(keepends=True)
    for marker, units in OLD_AUTOSTART.items():
        if not any(marker in line for line in lines):
            continue
        if not all(_unit_available(root, unit) for unit in units):
            continue
        try:
            enabled = subprocess.run([*systemctl, 'enable', *units], capture_output=True, timeout=30).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            enabled = False
        if enabled:
            lines = [line for line in lines if not (marker in line and 'hl.exec_cmd' in line)]
    text = ''.join(lines)
    if text != config.read_text():
        config.write_text(text)


def _unit_available(root, unit):
    return any(p.is_file() for p in (root / 'systemd/user' / unit,
                                     Path('/usr/lib/systemd/user') / unit))


POWER_BLOCK = '''-- Battery saver (tracked, see hypr/power.lua) goes last so it can switch effects off.
local power_ok, power_err = pcall(dofile, home .. "/.config/hypr/power.lua")
if not power_ok then io.stderr:write("Floral battery saver: " .. tostring(power_err) .. "\\n") end
'''


def battery_saver(root, systemctl=('systemctl', '--user')):
    """Load hypr/power.lua from an existing personal hyprland.lua and enable its watcher."""
    root = Path(root)
    config = root / 'hypr/hyprland.lua'
    if _old_layout(config):
        text = config.read_text()
        if 'hypr/power.lua' not in text:
            config.write_text(text.rstrip('\n') + '\n\n' + POWER_BLOCK)
    try:
        subprocess.run([*systemctl, 'enable', 'power-saver.service'], capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        pass  # enabled again by the installer; the saver also applies at every config load


def switch_polkit(root, systemctl=('systemctl', '--user'), units=Path('/usr/lib/systemd/user')):
    """Finish migration 4's polkit switch on machines that lacked hyprpolkitagent then.

    floral update installs missing core packages before migrations run, so the unit
    normally exists by now; the old KDE agent line goes only once the new one is enabled.
    """
    config = Path(root) / 'hypr/hyprland.lua'
    if not (Path(units) / 'hyprpolkitagent.service').is_file():
        return  # floral doctor reports the missing package with a fix command
    try:
        enabled = subprocess.run([*systemctl, 'enable', 'hyprpolkitagent.service'],
                                 capture_output=True, timeout=30).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        enabled = False
    if enabled and _old_layout(config):
        lines = config.read_text().splitlines(keepends=True)
        kept = [l for l in lines if not ('polkit-kde-authentication-agent-1' in l and 'hl.exec_cmd' in l)]
        if kept != lines:
            config.write_text(''.join(kept))


KEYRING_AND_DRIVES = ('udiskie.service', 'gnome-keyring-daemon.socket', 'gcr-ssh-agent.socket')


def keyring_and_drives(root, systemctl=('systemctl', '--user')):
    """Enable drive automount and the keyring/ssh agent; floral update installed their packages."""
    root = Path(root)
    available = [u for u in KEYRING_AND_DRIVES if _unit_available(root, u)]
    try:
        subprocess.run([*systemctl, 'daemon-reload'], capture_output=True, timeout=30)
        if available:
            subprocess.run([*systemctl, 'enable', *available], capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        pass  # floral doctor reports units that are still disabled, with the command


def playerctld_through_systemd(root, home=None, systemctl=('systemctl', '--user')):
    """Route D-Bus activation of playerctld through playerctld.service (see desktop/dbus/)."""
    root = Path(root)
    home = Path(home) if home else root.parent
    for source in (root / 'desktop/dbus').glob('*.service'):
        target = home / '.local/share/dbus-1/services' / source.name
        if target.exists() and not target.is_symlink():
            continue  # a file of the user's own; leave it alone
        target.parent.mkdir(parents=True, exist_ok=True)
        target.unlink(missing_ok=True)
        target.symlink_to(source)
    try:
        subprocess.run(['busctl', '--user', 'call', 'org.freedesktop.DBus', '/org/freedesktop/DBus',
                        'org.freedesktop.DBus', 'ReloadConfig'], capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        pass  # the bus rereads service files at next login


def drawer_popin(root):
    """Give the app launcher the pop-in open animation in an existing personal hyprland.lua."""
    config = Path(root) / 'hypr/hyprland.lua'
    if not _old_layout(config):
        return
    text = config.read_text()
    if 'nwg-drawer-popin' in text:
        return
    rule = DRAWER_POPIN + '\n'
    anchor = next((line for line in text.splitlines(keepends=True) if 'nwg-drawer-blur' in line), None)
    if anchor:
        text = text.replace(anchor, anchor + rule, 1)
    else:
        text = text.rstrip('\n') + '\n\n-- App launcher opens with a pop-in\n' + rule
    config.write_text(text)


DRAWER_POPIN = ('hl.layer_rule({ name = "nwg-drawer-popin", match = { namespace = "^nwg-drawer$" }, '
                'animation = "popin 94%" })')


def follow_main_only(root):
    """Fetch only main from now on (plain git pull too) and drop other remote-tracking branches."""
    git = ('git', '-C', str(source_of(root)))
    def read(*args):
        result = subprocess.run([*git, *args], capture_output=True, text=True, timeout=30)
        return result.stdout.strip() if result.returncode == 0 else ''
    remote = read('config', '--get', 'branch.main.remote')
    if not remote or read('config', '--get', 'branch.main.merge') != 'refs/heads/main':
        return  # not a standard checkout; floral update itself refuses other branches
    subprocess.run([*git, 'config', f'remote.{remote}.fetch', f'+refs/heads/main:refs/remotes/{remote}/main'],
                   capture_output=True, timeout=30)
    for ref in read('for-each-ref', '--format=%(refname)', f'refs/remotes/{remote}/').splitlines():
        if ref not in (f'refs/remotes/{remote}/main', f'refs/remotes/{remote}/HEAD'):
            subprocess.run([*git, 'update-ref', '-d', ref], capture_output=True, timeout=30)


def no_duplicate_agents(root):
    """Route notifications to SwayNC (new desktop/dbus file) and hide autostart duplicates."""
    import autostart
    playerctld_through_systemd(root)  # links every desktop/dbus file, including the new one
    autostart.hide_duplicates(root)


def one_network_icon(root, systemctl=('systemctl', '--user')):
    """The bar's own network icon stays; nm-applet's tray icon was a second one. Settings can bring it back."""
    try:
        subprocess.run([*systemctl, 'disable', '--now', 'nm-applet.service'], capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        pass


def waybar_refresh(root):
    """Wi-Fi icon shows the signal strength (31). AI assistants island (30). Night light moon (27). Screen recording dot and timer (26). System and Sound & light islands show everything, no hover drawers (24, 25). Top bar islands (status, tray + bell), hover-card tooltips and drawer speed (23), bell opens notification history, network click lists Wi-Fi, this machine's CPU sensor,
    battery tooltip and click, power-profile, keyboard-layout and gaming-mode indicators, and the
    display-mode watcher that asks mirror or extend when a projector is plugged in
    (desktop/waybar_config.py)."""
    import waybar_config
    if waybar_config.update_file(root):
        subprocess.run(['systemctl', '--user', 'try-restart', 'waybar.service'], capture_output=True, timeout=30)


WAYPAPER_HOOK = 'python3 ~/.config/hypr/scripts/wallpaper_picked.py $wallpaper'


def themed_lock_screen(root):
    """The lock screen follows the theme and the desktop wallpaper on every install.

    A hypr/hyprlock.conf that does not source the generated design/hyprlock.conf (an old
    theme copy, a symlink into a removed theme file, or an edited one) is kept as
    hypr/hyprlock.conf.before-theme and replaced by the shipped stub. Waypaper gets a
    post_command so a wallpaper picked there reaches the lock screen too.
    """
    import configparser
    lock, stub = root / 'hypr/hyprlock.conf', root / 'desktop/defaults/hypr/hyprlock.conf'
    source = 'source = ~/.config/design/hyprlock.conf'
    if stub.is_file() and (lock.is_symlink() or not lock.is_file() or source not in lock.read_text()):
        if lock.is_file() and not lock.is_symlink():
            lock.replace(lock.with_name('hyprlock.conf.before-theme'))
        elif lock.is_symlink():
            lock.unlink()
        lock.parent.mkdir(parents=True, exist_ok=True)
        lock.write_text(stub.read_text())
    picker = root / 'waypaper/config.ini'
    if picker.is_file():
        ini = configparser.ConfigParser(interpolation=None)
        ini.optionxform = str
        ini.read(picker)
        if ini.has_section('Settings') and not ini['Settings'].get('post_command', '').strip():
            ini['Settings']['post_command'] = WAYPAPER_HOOK
            with open(picker, 'w') as stream:
                ini.write(stream)
    subprocess.run(['python3', str(root / 'design/apply.py'), '--no-reload'], capture_output=True, timeout=120)


LOCK_BIND = 'hl.bind(mainMod .. " + L", hl.dsp.exec_cmd("pidof hyprlock || hyprlock"))  -- lock now (Super+Right focuses right)\n'


def super_l_locks(root):
    """Super+L locks the screen. It used to move focus right (Super+Right still does), so the
    lock shortcut the docs and lock screen promised never fired."""
    config = Path(root) / 'hypr/hyprland.lua'
    if not _old_layout(config):
        return
    text = config.read_text()
    if 'pidof hyprlock || hyprlock' in text:
        return
    text = text.replace('hl.bind(mainMod .. " + l", hl.dsp.focus({ direction = "right" }))\n', '', 1)
    anchor = next((line for line in text.splitlines(keepends=True)
                   if line.startswith('hl.bind(mainMod .. " + ESCAPE"')), None)
    marker = '-- Shared desktop design'
    if anchor:
        text = text.replace(anchor, LOCK_BIND + anchor, 1)
    elif marker in text:
        text = text.replace(marker, LOCK_BIND + '\n' + marker, 1)
    else:
        text = text.rstrip('\n') + '\n\n' + LOCK_BIND
    config.write_text(text)
    try:
        subprocess.run(['hyprctl', 'reload'], capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        pass  # Hyprland is not running; the next login reads the new bind.


def _rename_theme(root, old, new, copy_wallpaper=False):
    """Carry the active theme and the wallpaper picked for it from a retired theme name to
    its new one. Personal files left in themes/<old>/ are not touched; with copy_wallpaper,
    a personal wallpaper there is also copied to themes/<new>/ unless that has its own."""
    changed = False
    if copy_wallpaper:
        mine = [p for p in sorted((root / 'themes' / old).glob('wallpaper.*')) if p.is_file() and not p.is_symlink()]
        target = root / 'themes' / new
        if mine and not any(target.glob('wallpaper.*')):
            target.mkdir(parents=True, exist_ok=True)
            shutil.copy2(mine[0], target / mine[0].name)
            changed = (root / 'themes/.current').is_file() and \
                (root / 'themes/.current').read_text().strip() in (old, new)
    current = root / 'themes/.current'
    if current.is_file() and current.read_text().strip() == old:
        current.write_text(new)
        changed = True
    prefs = root / 'hypr/settings/appearance.json'
    try:
        data = json.loads(prefs.read_text())
    except (OSError, ValueError):
        data = None
    if isinstance(data, dict) and data.get('theme') == old:
        data['theme'] = new
        prefs.write_text(json.dumps(data, indent=2) + '\n')
    if changed:
        subprocess.run(['python3', str(root / 'themes/theme-switch'), '--sync-wallpaper'], capture_output=True, timeout=60)
        subprocess.run(['python3', str(root / 'design/apply.py'), '--no-reload'], capture_output=True, timeout=120)


def moon_night_is_sportcar(root):
    """The Moon Night theme is now Sportcar."""
    _rename_theme(root, 'moon-night', 'sportcar')


def renamed_theme(root):
    """Retired: it renamed a theme that only early private installs had."""


POPUP_TIMEOUTS = {'timeout': (6, 4), 'timeout-critical': (0, 4)}


def popups_go_away(root):
    """Notification popups close after 4 seconds, urgent ones too (they stay in the history).

    Only values still at the old shipped defaults change, in both swaync/right.json (what
    the notification view is rebuilt from) and swaync/config.json (what SwayNC reads now).
    """
    changed = False
    for name in ('swaync/right.json', 'swaync/config.json'):
        path = root / name
        if path.is_symlink() or not path.is_file():
            continue
        try:
            config = json.loads(path.read_text())
        except ValueError:
            continue
        if not isinstance(config, dict):
            continue
        edits = {key: new for key, (old, new) in POPUP_TIMEOUTS.items() if config.get(key) == old}
        if edits:
            config.update(edits)
            path.write_text(json.dumps(config, indent=2) + '\n')
            changed = True
    if changed:
        try:
            subprocess.run(['swaync-client', '-R'], capture_output=True, timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            pass  # SwayNC is not running; it reads the new values when it starts.


# Bodies (text before "-- Shared desktop design", blank lines and trailing spaces
# dropped) of every hyprland.lua Floral shipped before the modular layout.
SHIPPED_SINGLE_FILE = {
    '75fc041dcbddf0f8', '4b825d3109a9050a', 'bb1d570f1778558b', 'fd1fdfe0a22e7f34',
    '26b4cb3f4689c57a', '92913370b267d261', 'c6dccf4fa081db0e', '82e4cfa39aa36cf4',
}


def single_file_body(text):
    import hashlib
    text = text.split('-- Shared desktop design')[0]
    lines = '\n'.join(line.rstrip() for line in text.splitlines() if line.strip())
    return hashlib.sha256(lines.encode()).hexdigest()[:16]


def modular_hyprland(root):
    """Move an unedited hyprland.lua to the modular layout (hypr/floral.lua + hypr/modules/).

    Only a file whose body matches one Floral shipped is replaced, and it is kept as
    hypr/hyprland.lua.before-modules. An edited file stays as it is: `floral doctor`
    explains how to move its edits into hypr/custom/ and switch.
    """
    config, stub = root / 'hypr/hyprland.lua', root / 'desktop/defaults/hypr/hyprland.lua'
    if not stub.is_file() or not _old_layout(config):
        return
    if single_file_body(config.read_text()) not in SHIPPED_SINGLE_FILE:
        return
    config.replace(config.with_name('hyprland.lua.before-modules'))
    config.write_text(stub.read_text())


def floral_launcher(root, systemctl=('systemctl', '--user')):
    """Super + Space opens the Floral launcher (hypr/launcher); its service replaces the resident
    nwg-drawer, which stays installed. A drawer you chose in hypr/custom/apps.lua keeps running."""
    root = Path(root)
    custom = root / 'hypr/custom/apps.lua'
    try:
        keeps_drawer = 'nwg-drawer' in custom.read_text()
    except OSError:
        keeps_drawer = False
    try:
        subprocess.run([*systemctl, 'daemon-reload'], capture_output=True, timeout=30)
        if _unit_available(root, 'floral-launcher.service'):
            subprocess.run([*systemctl, 'enable', '--now', 'floral-launcher.service'], capture_output=True, timeout=30)
        if not keeps_drawer:
            subprocess.run([*systemctl, 'disable', '--now', 'nwg-drawer.service'], capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        pass  # the installer and the next login start it too


def desktop_widgets(root, systemctl=('systemctl', '--user')):
    """Desktop widgets (32): the clock, music card and system rings start with the session."""
    try:
        subprocess.run([*systemctl, 'daemon-reload'], capture_output=True, timeout=30)
        if _unit_available(Path(root), 'floral-widgets.service'):
            subprocess.run([*systemctl, 'enable', '--now', 'floral-widgets.service'], capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        pass  # the installer and the next login start it too


def welcome_already_seen(root):
    """The welcome screen is for the first login of a new install: a desktop that is
    already set up (this runs on its update) does not get it. `floral welcome` shows it."""
    seen = Path(os.environ.get('XDG_STATE_HOME') or Path.home() / '.local/state') / 'floral/welcome-seen'
    try:
        seen.parent.mkdir(parents=True, exist_ok=True)
        seen.touch()
    except OSError:
        pass


def region_from_install(root):
    """Keyboard layout and clock style read from the Arch install (desktop/region.py).
    The layout is only written where none was chosen yet: "us" used to be filled in
    for everyone. The clock follows the language's 12 or 24 hours."""
    import region
    region.apply(root)


def compress_in_files(root):
    """Compress in the Files (Thunar) right-click menu (33): added once, so removing it
    in Thunar's custom actions keeps it removed."""
    import thunar_actions
    thunar_actions.add(root)


MIGRATIONS = ((1, seed_defaults), (2, rename_menu_script), (3, split_local_shell),
              (4, desktop_refresh_2026_12), (5, battery_saver), (6, switch_polkit),
              (7, keyring_and_drives), (8, playerctld_through_systemd),
              (9, drawer_popin), (10, follow_main_only), (11, no_duplicate_agents), (12, one_network_icon),
              (13, waybar_refresh), (14, waybar_refresh), (15, themed_lock_screen), (16, super_l_locks),
              (17, moon_night_is_sportcar), (18, popups_go_away), (19, modular_hyprland),
              (20, waybar_refresh), (21, renamed_theme), (22, floral_launcher),
              (23, waybar_refresh), (24, waybar_refresh), (25, waybar_refresh),
              (26, waybar_refresh), (27, waybar_refresh), (28, welcome_already_seen),
              (29, region_from_install), (30, waybar_refresh),
              (31, waybar_refresh), (32, desktop_widgets),
              (33, compress_in_files))


def apply_migrations(root):
    root = Path(root)
    state = root / 'dark-floral/migrations.json'
    completed = json.loads(state.read_text()).get('completed', []) if state.exists() else []
    known = [number for number, _ in MIGRATIONS]
    if (not isinstance(completed, list) or any(type(n) is not int for n in completed)
            or completed != known[:len(completed)]):
        raise ValueError('Migration history is newer or inconsistent; refusing to overwrite it.')
    applied = []
    for number, migration in MIGRATIONS:
        if number in completed:
            continue
        migration(root)
        state.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        temporary = state.with_suffix('.tmp')
        with open(temporary, 'w', opener=lambda p, flags: os.open(p, flags, 0o600)) as stream:
            json.dump({'completed': completed + [number]}, stream)
            stream.write('\n'); stream.flush(); os.fsync(stream.fileno())
        temporary.replace(state)
        completed.append(number)
        applied.append(number)
    # Newly added defaults can be seeded on every update without replacing choices.
    seed_defaults(root)
    return applied


if __name__ == '__main__':
    for version in apply_migrations(CONFIG):
        print(f'Applied desktop migration {version}')
