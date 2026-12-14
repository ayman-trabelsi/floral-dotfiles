#!/usr/bin/env python3
"""What bootstrap.sh and install.sh would do on this machine, without changing anything.

Usage: install_plan.py [--aur] [--firewall] [--login sddm|console|keep] [--display-manager UNIT]
                       [--keyboard LAYOUT] [--source DIR] [--config DIR] [--revision TEXT]
                       [--clone DIR] [--packages P...] [--aur-packages P...] [--units U...]
install.sh --dry-run passes its own package and unit lists, so the plan and the install never
differ; bootstrap.sh --dry-run runs that same install.sh from the revision it would install.
Only read-only commands run here (pacman -T, checkupdates, systemctl is-enabled/is-active).
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

from floral_paths import CONFIG as ROOT  # ~/.config, through Floral's links
import links
import originals


def _run(args):
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None  # the command is missing or hung: its answer is unknown


def missing_packages(packages, run=_run):
    """Packages pacman does not have installed (pacman -T prints the unsatisfied ones)."""
    if not packages:
        return []
    result = run(['pacman', '-T', *packages])  # exits 127 when some are missing
    if result is None:
        return None  # no pacman here: cannot tell
    return [p for p in result.stdout.split() if p]


def where(source, config, rel):
    """Where rel ends up once Floral is linked: in the clone for Floral's folders, else in ~/.config."""
    rel = Path(rel)
    tops = set(links.entries(source))
    return (Path(source) if rel.parts[0] in tops else Path(config)) / rel


def new_settings_files(source, config=None):
    """Personal files that would be seeded from desktop/defaults/ (existing ones are kept)."""
    config = config or source
    defaults = Path(source) / 'desktop/defaults'
    return sorted(str(t.relative_to(defaults)) for t in defaults.rglob('*')
                  if t.is_file() and not where(source, config, t.relative_to(defaults)).exists())


def moved_folders(source, config):
    """Entries in ~/.config that linking Floral moves to ~/floral-backup-<date>/ first."""
    moved = []
    for name in links.entries(source):
        dest = Path(config) / name
        if os.path.lexists(dest) and not links.points_to(dest, Path(source) / name):
            moved.append(name)
    return moved


def replaced_home_files(source, home):
    """Files in your home folder that would be replaced by links into ~/.config (backed up first)."""
    replaced = []
    for name, rel in sorted(originals.managed_home(source).items()):
        target = Path(home) / name
        if target.is_symlink() and target.resolve() == (Path(source) / rel).resolve():
            continue
        if target.exists() or target.is_symlink():
            replaced.append(name)
    return replaced


def upgrades(run=_run):
    """Installed packages with a newer version in the repositories (checkupdates, a temporary
    database copy), or None when checkupdates is not available."""
    result = run(['checkupdates'])
    if result is None or result.returncode not in (0, 2):
        return None
    return [line.split()[0] for line in result.stdout.splitlines() if line.strip()]


def units_to_enable(units, run=_run, scope='--user'):
    """Units that are not enabled yet."""
    todo = []
    for unit in units:
        result = run(['systemctl', scope, 'is-enabled', unit])
        state = result.stdout.strip() if result else ''
        if state not in ('enabled', 'static', 'alias', 'indirect'):
            todo.append(unit)
    return todo


def active(units, run=_run):
    return [u for u in units if (r := run(['systemctl', 'is-active', '--quiet', u])) and r.returncode == 0]


def plan(root, home, args, run=_run):
    """[(heading, [lines])] describing every change bootstrap.sh and install.sh would make."""
    home = Path(home)
    source = Path(getattr(args, 'source', None) or root)
    config = Path(getattr(args, 'config', None) or root)
    sections = []
    revision = getattr(args, 'revision', None)
    clone = getattr(args, 'clone', None)
    if revision or clone:
        lines = [f'Revision: {revision}'] if revision else []
        if clone:
            lines.append(f'Downloaded to {clone} (only this commit).')
        sections.append(('Source', lines))
    moved = moved_folders(source, config)
    sections.append(('Folders in ~/.config moved to ~/floral-backup-<date>/ and replaced by links into Floral',
                     moved or ['None: no folder Floral ships is in the way.']))
    missing = missing_packages(args.packages, run)
    if missing is None:
        lines = ['pacman is not available here, so the missing packages cannot be listed.']
    else:
        lines = ([f'{len(missing)} to install: ' + ' '.join(missing)] if missing else ['All are installed already.'])
    newer = upgrades(run)
    if newer:
        lines.append(f'{len(newer)} installed packages are upgraded in the same step: ' + ' '.join(newer))
    elif newer == []:
        lines.append('No installed package has an upgrade waiting.')
    else:
        lines.append('pacman -Syu also upgrades the packages you already have, in the same step '
                     '(install pacman-contrib to list them here).')
    sections.append(('Packages (sudo pacman -Syu --needed)', lines))
    if args.aur:
        aur = missing_packages(args.aur_packages, run) or []
        sections.append(('AUR packages (yay)', [' '.join(aur) if aur else 'All are installed already.']))
    else:
        sections.append(('AUR packages', ['Skipped (add --aur to install: ' + ' '.join(args.aur_packages) + ').']))

    seeded = new_settings_files(source, config)
    sections.append(('Settings files created from desktop/defaults/',
                     seeded or ['None: every one exists already, and existing files are never replaced.']))
    replaced = replaced_home_files(source, home)
    sections.append(('Files in your home folder replaced by links into ~/.config',
                     [f'~/{name} (saved first, and put back by floral uninstall)' for name in replaced] or ['None.']))
    adapted = ['hypr/hyprpaper.conf, waypaper/config.ini and hypr/settings/appearance.json get a wallpaper '
               'that exists on this machine, only where theirs is missing.',
               'uwsm/env-hyprland gets ~/.local/bin on PATH, a cursor theme and GPU variables if missing.',
               'waybar/config drops the CPU temperature module if this machine has no such sensor.']
    if args.keyboard:
        adapted.insert(0, f'Keyboard layout {args.keyboard} goes into hypr/custom/input.lua.')
    else:
        adapted.insert(0, 'The keyboard set in this Arch install (localectl, xorg.conf.d or vconsole.conf) goes into '
                          'hypr/custom/input.lua; the top bar clock follows your language (12 or 24 hours); a new '
                          'install in another language names its home folders in that language.')
    sections.append(('Settings adapted to this machine', adapted))
    sections.append(('Generated', ['design/apply.py writes the theme files (CSS, colors, lock screen) '
                                   'listed as "generated" in desktop/runtime-files.json.']))

    user_units = units_to_enable(args.units, run)
    sections.append(('User services enabled for your next login (none are started now)',
                     [' '.join(user_units)] if user_units else ['All are enabled already.']))
    system = []
    rivals = active(('systemd-networkd.service', 'dhcpcd.service', 'connman.service'), run)
    system.append(f'NetworkManager: not enabled, because {rivals[0]} is active.' if rivals
                  else 'NetworkManager: enabled and started.')
    system += ['Bluetooth: enabled and started.', 'paccache.timer: enabled (weekly pacman cache cleanup).']
    firewalls = active(('firewalld.service', 'nftables.service', 'iptables.service'), run)
    if not args.firewall:
        system.append('Firewall: left as it is (add --firewall to turn on ufw).')
    elif firewalls:
        system.append(f'Firewall: left alone, because {firewalls[0]} is active.')
    else:
        system.append('Firewall (ufw, --firewall): refuse incoming, allow outgoing; SSH stays reachable on '
                      'the port sshd uses, and nothing changes if that port cannot be confirmed. '
                      'Undo: floral firewall off.')
    system.append(login_line(args.login, args.display_manager))
    sections.append(('System services (sudo)', system))
    sections.append(('Backups', ['Every file Floral manages is copied first to ~/.local/state/dark-floral/install-*/, '
                                 'and the originals of home files to ~/.local/state/dark-floral/originals/. '
                                 'To undo it all later: floral uninstall.']))
    return sections


def login_line(login, manager=''):
    """How you will log in after the reboot, as install.sh sets it up."""
    if login == 'console':
        return ('Login: text console; Hyprland starts by itself after you log in on tty1 '
                '(added to ~/.config/bash/profile.local.sh).')
    if login == 'keep':
        return f'Login: {manager} stays your login screen; pick Hyprland (uwsm-managed) there.'
    return 'Login: SDDM enabled for the next boot, with you and Hyprland (uwsm-managed) preselected.'


def describe(sections):
    out = ['Dry run: nothing was changed. Installing Floral would do this:', '']
    for heading, lines in sections:
        out.append(heading)
        out += [f'  - {line}' for line in lines]
        out.append('')
    out.append('Run the same command again without --dry-run to do it.')
    return '\n'.join(out)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    parser.add_argument('--aur', action='store_true')
    parser.add_argument('--login', choices=('sddm', 'console', 'keep'), default='sddm')
    parser.add_argument('--display-manager', default='')
    parser.add_argument('--keyboard')
    parser.add_argument('--firewall', action='store_true')
    parser.add_argument('--source', help="Floral's tracked folder (<clone>/dotfiles/.config)")
    parser.add_argument('--config', help='The folder apps read (~/.config)')
    parser.add_argument('--revision', help='The commit that would be installed, as text for the plan')
    parser.add_argument('--clone', help='Where bootstrap.sh would put the clone')
    parser.add_argument('--packages', nargs='*', default=[])
    parser.add_argument('--aur-packages', nargs='*', default=[])
    parser.add_argument('--units', nargs='*', default=[])
    args = parser.parse_args(argv)
    print(describe(plan(ROOT, Path.home(), args)))


if __name__ == '__main__':
    sys.exit(main())
