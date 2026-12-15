#!/usr/bin/env python3
"""Back up and adapt the checkout for the installing user, without starting apps."""
import argparse
import configparser
from io import StringIO
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'desktop'))
from defaults import seed_defaults
from floral_paths import config_home
import autostart
import machine
import modules
import region
import thunar_actions


def system_layout():
    """Keyboard configured for this machine (localectl, xorg.conf.d or vconsole), or None."""
    return region.keyboard()


# D-Bus activation files that route a service through its systemd user unit.
DBUS = '.local/share/dbus-1/services/'


def prepare(root, home, state, keyboard=None, luminous=False, profile=None, sys_root=Path('/sys')):
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    backup = Path(tempfile.mkdtemp(prefix='install-', dir=state))
    # Git runs in the tracked folder (the clone's dotfiles/.config): paths come back relative to ~/.config.
    source = (root/'desktop').resolve().parent
    names = subprocess.check_output(['git', '-C', str(source), 'ls-files', '-z']).decode().split('\0')
    names = list(filter(None, names))
    manifest = json.loads((root/'desktop/runtime-files.json').read_text())
    names = list(dict.fromkeys(names + [p for group in manifest.values() for p in group]))
    external = ['.bashrc', '.bash_profile', '.local/bin/theme-switch', '.local/bin/floral']
    external += ['.local/share/applications/' + p.name for p in (root/'desktop-overrides').glob('*.desktop')]
    external += [DBUS + p.name for p in (root/'desktop/dbus').glob('*.service')]
    absent = []

    def snapshot(source, target):
        if not source.exists() and not source.is_symlink():
            absent.append(str(target.relative_to(backup)))
            return
        target.parent.mkdir(parents=True, exist_ok=True)
        if source.is_symlink():
            target.symlink_to(os.readlink(source))
        else:
            shutil.copy2(source, target)

    for name in dict.fromkeys(names + ['themes/.current', 'kitty/current-theme.conf']):
        snapshot(root/name, backup/'config'/name)
    for name in external:
        snapshot(home/name, backup/'home'/name)
    (backup/'absent.json').write_text(json.dumps(absent, indent=2) + '\n')
    (state/'last-install-backup').write_text(str(backup) + '\n')
    print(f'Original managed files backed up to {backup}', flush=True)
    created = seed_defaults(root)
    # A freshly seeded config follows the PC's own layout instead of the shipped default.
    found = dict(layout=keyboard, variant='', options='') if keyboard else None
    if not keyboard and 'hypr/hyprland.lua' in created:
        found = system_layout()
        keyboard = found and found['layout']

    def write(name, content):
        path = root/name
        if path.is_symlink():
            raise ValueError(f'Refusing to overwrite a configuration symlink: {path}')
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists() or path.read_text() != content:
            path.write_text(content)

    # Missing monitor configuration was seeded above with a portable default.
    # Existing hardware layouts are personal, including on the first installer run.
    # The modular layout keeps machine choices in hypr/custom/ (ignored by Git); an old
    # single-file hyprland.lua is edited in place as before.
    modular = 'hypr/floral.lua' in (root/'hypr/hyprland.lua').read_text()
    if keyboard:
        path = 'hypr/custom/input.lua' if modular else 'hypr/hyprland.lua'
        old = (root/path).read_text() if (root/path).is_file() else ''
        text, count = re.subn(r'kb_layout\s*=\s*"[^"]*"', 'kb_layout = ' + json.dumps(keyboard), old, count=1)
        if not count and modular:
            text = (old.rstrip('\n') + '\n\n' if old.strip() else '') + region.keyboard_lua(found)
        elif not count:
            raise ValueError('Could not find kb_layout in hypr/hyprland.lua')
        write(path, text)
    if not shutil.which('zen-browser'):
        if modular:
            path = 'hypr/custom/apps.lua'
            if not (root/path).exists():
                write(path, '-- Zen was not installed, so Super+B opens Firefox.\nfloral.browser = "firefox"\n')
        else:
            path = 'hypr/hyprland.lua'
            write(path, (root/path).read_text().replace('local browser = "zen-browser"', 'local browser = "firefox"'))
        # Only substitute the shipped Zen defaults; preserve other user choices.
        path = 'mimeapps.list'
        write(path, (root/path).read_text().replace('zen.desktop', 'firefox.desktop'))

    # A new install in another language gets home folders named in that language.
    if 'user-dirs.dirs' in created:
        region.localize_folders(root, home, region.language()[0])
    # The top bar clock follows the language's 12 or 24 hours.
    region.bar_clock(root, region.clock(root))

    wallpaper = root/'themes/default/wallpaper.png'
    if not wallpaper.is_file():
        raise ValueError(f'Default wallpaper missing: {wallpaper}')
    path = 'hypr/settings/appearance.json'
    appearance = json.loads((root/path).read_text()) if (root/path).exists() else {}
    if not Path(appearance.get('wallpaper') or '/nonexistent').expanduser().is_file():
        appearance.update(wallpaper=str(wallpaper), fit='cover')
    # Keep existing valid settings; replace icon themes absent on this machine.
    icons = appearance.get('icon_theme', '')
    if not icons or not any((base/icons).is_dir() for base in (home/'.icons', home/'.local/share/icons', Path('/usr/share/icons'))):
        appearance['icon_theme'] = 'Papirus-Dark'
    appearance.setdefault('theme', 'dark-floral')
    write(path, json.dumps(appearance, indent=2) + '\n')
    paper = 'hypr/hyprpaper.conf'
    current = re.search(r'^\s*path\s*=\s*(.+)$', (root/paper).read_text(), re.M)
    if not current or not Path(current[1].strip()).expanduser().is_file():
        write(paper, f'wallpaper {{\n    monitor =\n    path = {appearance["wallpaper"]}\n    fit_mode = cover\n}}\nsplash = false\nipc = true\n')
    picker = configparser.ConfigParser(interpolation=None)
    picker.optionxform = str
    picker.read(root/'waypaper/config.ini')
    if not picker.has_section('Settings'):
        picker.add_section('Settings')
    if not Path(picker['Settings'].get('wallpaper') or '/nonexistent').expanduser().is_file():
        picker['Settings']['wallpaper'] = appearance['wallpaper']
    if not Path(picker['Settings'].get('folder') or '/nonexistent').expanduser().is_dir():
        picker['Settings']['folder'] = str(home/'.backgrounds')
    output = StringIO()
    picker.write(output)
    write('waypaper/config.ini', output.getvalue())

    env = (root/'uwsm/env-hyprland').read_text()
    if 'export PATH="$HOME/.local/bin:$PATH"' not in env:
        env += '\nexport PATH="$HOME/.local/bin:$PATH"\n'
    for key in ('XCURSOR_THEME', 'HYPRCURSOR_THEME'):
        if not re.search(r'^export ' + key + '=', env, re.M):
            env += f'export {key}=Adwaita\n'
    env = machine.gpu_env(env, machine.gpus(sys_root))
    write('uwsm/env-hyprland', env)
    if profile:
        machine.set_profile(profile, {'XDG_STATE_HOME': str(state.parent), 'HOME': str(home)})
    if not luminous:
        path = 'xdg-desktop-portal/hyprland-portals.conf'
        write(path, re.sub(r'^org\.freedesktop\.impl\.portal\.RemoteDesktop=luminous\n?', '', (root/path).read_text(), flags=re.M))
    else:
        path = 'xdg-desktop-portal/hyprland-portals.conf'
        text = (root/path).read_text()
        if 'org.freedesktop.impl.portal.RemoteDesktop=' not in text:
            write(path, text.rstrip() + '\norg.freedesktop.impl.portal.RemoteDesktop=luminous\n')

    # Avoid a broken Intel-specific temperature widget on other CPUs.
    path = 'waybar/config'
    bar = json.loads((root/path).read_text())
    sensor = bar.get('temperature', {}).get('hwmon-path-abs')
    if sensor and not Path(sensor).exists():
        for value in bar.values():
            if isinstance(value, dict) and isinstance(value.get('modules'), list):
                value['modules'] = [m for m in value['modules'] if m != 'temperature']
        write(path, json.dumps(bar, indent=2) + '\n')

    for name in external:
        target = home/name
        if name in ('.bashrc', '.bash_profile'):
            source = root/'bash'/name[1:]
        elif name == '.local/bin/theme-switch':
            source = root/'themes/theme-switch'
        elif name == '.local/bin/floral':
            source = root/'desktop/floral'
        elif name.startswith(DBUS):
            source = root/'desktop/dbus'/Path(name).name
        else:
            source = root/'desktop-overrides'/Path(name).name
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.is_symlink() and target.resolve() == source.resolve():
            continue
        if target.is_dir():
            raise ValueError(f'Refusing to replace a directory: {target}')
        target.unlink(missing_ok=True)
        target.symlink_to(source)
    if not (root/'themes/.current').exists():
        write('themes/.current', 'dark-floral\n')
    # Opt-in extras (floral module): only installed ones are switched on by default.
    modules.apply(root, home, {'XDG_STATE_HOME': str(state.parent), 'HOME': str(home)})
    autostart.hide_duplicates(root)
    thunar_actions.add(root)  # Compress in the Files right-click menu
    (state/'prepared').touch()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--keyboard')
    parser.add_argument('--luminous', action='store_true')
    parser.add_argument('--profile', choices=('laptop', 'desktop', 'auto'),
                        help='Override laptop/desktop detection (battery-only idle and battery saver)')
    args = parser.parse_args()
    home = Path.home()
    root = config_home()
    if root != home/'.config':
        parser.error("Floral's folders must be linked into ~/.config first (setup/bootstrap.sh)")
    prepare(root, home, Path(os.environ.get('XDG_STATE_HOME') or home/'.local/state')/'dark-floral',
            args.keyboard, args.luminous, args.profile)


if __name__ == '__main__':
    main()
