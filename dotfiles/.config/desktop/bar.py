#!/usr/bin/env python3
"""The top bar's layout, and where it sits: screen edge, gap and which screens.

The choice is kept in hypr/settings/bar.json and written into your own waybar/config
(only the keys below change, every other edit stays):

    position, height or width, margin-*, output, the orientation of the module
    islands, the clock (hours over minutes on a side bar) and the media title
    (turned upright on a side bar).

Popovers that open from the bar (quick settings, notifications, the calendar) read
anchor() to open from the same edge.

    bar.py                         show the current choice
    bar.py layout islands|solid|pill|minimal|workstation|sidebar
    bar.py position top|bottom|left|right
    bar.py gap none|small|large
    bar.py screen all|NAME         one screen only, e.g. eDP-1
"""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from floral_paths import CONFIG  # noqa: E402

EDGES = ('top', 'bottom', 'left', 'right')
GAPS = {'none': 0, 'small': 10, 'large': 18}
THICKNESS = {'horizontal': 40, 'vertical': 54}
SIDE_MARGIN = 12  # along the bar's length, when it has a gap
SETTINGS = 'hypr/settings/bar.json'
DEFAULT = dict(edge='top', gap='small', output='', layout='islands')
# A side bar stacks the hours over the minutes.
VERTICAL_CLOCK = '<span size="125%" weight="bold">{0:%H}\n{0:%M}</span>'
STACKED = ('hyprland/workspaces', 'cpu', 'memory', 'disk', 'temperature', 'pulseaudio', 'backlight', 'battery',
           'network', 'bluetooth', 'custom/notification')
# Bar layouts: shape (CSS class floral-<name> on the bar, see design/templates/waybar.css)
# and, for some, which modules show. Islands is your own arrangement.
LAYOUTS = {
    'islands': dict(label='Islands', about='Separate rounded groups. Your own arrangement.'),
    'solid': dict(label='Solid', about='One edge-to-edge strip with no gaps: the most room for windows.', gap='none'),
    'pill': dict(label='Floating pill', about='Everything in one centred capsule.',
                 modules=dict(left=[], center=['hyprland/workspaces', 'clock', 'custom/playerctl', 'group/status',
                                                'group/tray-area'], right=[])),
    'minimal': dict(label='Minimal', about='Workspaces and the clock. The rest is in quick settings.',
                    modules=dict(left=['hyprland/workspaces'], center=[], right=['clock', 'group/tray-area'])),
    'workstation': dict(label='Workstation', about='Dense: window title, CPU, memory and temperature in view.',
                        modules=dict(left=['hyprland/workspaces', 'hyprland/window'], center=['clock'],
                                     right=['custom/ai', 'cpu', 'memory', 'temperature', 'group/controls', 'group/status',
                                            'group/tray-area'])),
    'sidebar': dict(label='Sidebar', about='A slim column on the left. Works on the right too.', edge='left'),
}
WINDOW_TITLE = {'format': '{title}', 'max-length': 48, 'separate-outputs': True}
OUTPUT = re.compile(r'[A-Za-z0-9_.-]{1,40}')


def stack(value):
    """A bar format for a narrow column: the value goes under its icon, and a plain
    word after the icon ("Muted", "Off") is dropped since the tooltip says it."""
    icon, space, rest = value.partition(' ')
    if not space:
        return value
    if '{' not in rest and not any(c.isdigit() for c in rest):
        return icon
    return f'{icon}\n<span size="85%">{rest}</span>'


def vertical(edge):
    return edge in ('left', 'right')


def load(root=CONFIG):
    try:
        data = json.loads((Path(root) / SETTINGS).read_text())
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    choice = dict(DEFAULT)
    if data.get('edge') in EDGES:
        choice['edge'] = data['edge']
    if data.get('gap') in GAPS:
        choice['gap'] = data['gap']
    if isinstance(data.get('output'), str) and (not data['output'] or OUTPUT.fullmatch(data['output'])):
        choice['output'] = data['output']
    if data.get('layout') in LAYOUTS:
        choice['layout'] = data['layout']
    if isinstance(data.get('island_modules'), dict):
        choice['island_modules'] = data['island_modules']
    if isinstance(data.get('horizontal_clock'), str):
        choice['horizontal_clock'] = data['horizontal_clock']
    if isinstance(data.get('horizontal_taskbar'), str):
        choice['horizontal_taskbar'] = data['horizontal_taskbar']
    if isinstance(data.get('horizontal_formats'), dict):
        choice['horizontal_formats'] = data['horizontal_formats']
    return choice


def save(root, choice):
    path = Path(root) / SETTINGS
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name('.bar.json.tmp')
    temporary.write_text(json.dumps(choice, indent=2) + '\n')
    temporary.replace(path)


def shape(config, choice):
    """Apply a choice to a parsed waybar config in place. Returns True when it changed."""
    before = json.dumps(config, sort_keys=True)
    arrange(config, choice)
    edge, gap = choice['edge'], GAPS[choice['gap']]
    side = SIDE_MARGIN if gap else 0
    upright = vertical(edge)
    config['position'] = edge
    for key in [k for k in config if k.startswith('margin')]:
        del config[key]
    config[f'margin-{edge}'] = gap
    for along in (('top', 'bottom') if upright else ('left', 'right')):
        config[f'margin-{along}'] = side
    if upright:
        config.pop('height', None)
        config['width'] = THICKNESS['vertical']
    else:
        config.pop('width', None)
        config['height'] = THICKNESS['horizontal']
    if choice.get('output'):
        config['output'] = choice['output']
    else:
        config.pop('output', None)
    for name, module in config.items():
        if name.startswith('group/') and isinstance(module, dict) and module.get('orientation') in (
                'horizontal', 'vertical', 'inherit', 'orthogonal', None):
            module['orientation'] = 'vertical' if upright else 'horizontal'
    clock = config.get('clock')
    if isinstance(clock, dict) and isinstance(clock.get('format'), str):
        if upright and '\n' not in clock['format']:
            choice['horizontal_clock'] = clock['format']
            hours = '%I' if '%I' in clock['format'] else '%H'  # keeps a 12-hour clock
            clock['format'] = VERTICAL_CLOCK.replace('%H', hours)
        elif not upright and '\n' in clock['format'] and choice.get('horizontal_clock'):
            clock['format'] = choice.pop('horizontal_clock')
    # On a side bar each value goes under its icon ("12%" under the CPU chip) so the
    # column stays narrow, and workspaces show just their number.
    if upright:
        saved = choice.setdefault('horizontal_formats', {})
        for name in STACKED:
            module = config.get(name)
            if not isinstance(module, dict):
                continue
            for key, value in list(module.items()):
                if not key.startswith('format') or key in ('format-icons', 'format-time') or not isinstance(value, str):
                    continue
                if key in saved.get(name, {}):
                    continue  # already stacked
                text = '{name}' if name == 'hyprland/workspaces' else stack(value)
                if text != value:
                    saved.setdefault(name, {})[key] = value
                    module[key] = text
    else:
        for name, formats in (choice.pop('horizontal_formats', None) or {}).items():
            module = config.get(name)
            if isinstance(module, dict) and isinstance(formats, dict):
                module.update({k: v for k, v in formats.items() if isinstance(v, str)})
    # The workspace buttons' window icons line up under the number on a side bar.
    workspaces = config.get('hyprland/workspaces')
    taskbar = workspaces.get('workspace-taskbar') if isinstance(workspaces, dict) else None
    if isinstance(taskbar, dict):
        if upright and taskbar.get('orientation') != 'vertical':
            choice['horizontal_taskbar'] = taskbar.get('orientation', 'horizontal')
            taskbar['orientation'] = 'vertical'
        elif not upright and 'horizontal_taskbar' in choice:
            taskbar['orientation'] = choice.pop('horizontal_taskbar')
    media = config.get('custom/playerctl')
    if isinstance(media, dict):
        if upright:
            media['rotate'] = 90
            media.setdefault('max-length', 28)
        elif media.get('rotate') == 90:
            del media['rotate']
    return json.dumps(config, sort_keys=True) != before


def arrange(config, choice):
    """Set the layout's class and modules. Your own arrangement is kept in
    choice['island_modules'] while another layout picks the modules."""
    layout = LAYOUTS.get(choice.get('layout'), LAYOUTS['islands'])
    name = choice.get('layout', 'islands')
    if name != 'islands':
        config['name'] = 'floral-' + name
    elif str(config.get('name', '')).startswith('floral-'):
        del config['name']
    keys = ('modules-left', 'modules-center', 'modules-right')
    if 'modules' in layout:
        if 'island_modules' not in choice:
            choice['island_modules'] = {key: list(config.get(key, [])) for key in keys}
        for side in ('left', 'center', 'right'):
            config['modules-' + side] = list(layout['modules'][side])
        if 'hyprland/window' in layout['modules']['left']:
            config.setdefault('hyprland/window', dict(WINDOW_TITLE))
    elif choice.get('island_modules'):
        saved = choice.pop('island_modules')
        for key in keys:
            if isinstance(saved.get(key), list):
                config[key] = saved[key]
    # The window title Workstation added goes again when nothing shows it.
    shown = {m for key in keys for m in config.get(key, [])}
    if config.get('hyprland/window') == WINDOW_TITLE and 'hyprland/window' not in shown:
        del config['hyprland/window']


def update_file(root, choice):
    """Shape ~/.config/waybar/config for a choice. True when it was rewritten."""
    path = Path(root) / 'waybar/config'
    if not path.is_file() or path.is_symlink():
        return False
    try:
        config = json.loads(path.read_text())
    except ValueError:
        return False  # floral doctor reports broken JSON; never overwrite it
    if not isinstance(config, dict) or not shape(config, choice):
        return False
    path.write_text(json.dumps(config, indent=2, ensure_ascii=False) + '\n')
    return True


def anchor(root=CONFIG):
    """Where popovers open: dict(vertical='top'|'bottom', horizontal='left'|'right',
    offset=distance from the bar's edge past the bar, edge=the bar's edge)."""
    choice = load(root)
    edge = choice['edge']
    thickness = THICKNESS['vertical' if vertical(edge) else 'horizontal']
    return dict(edge=edge, vertical='bottom' if edge == 'bottom' else 'top',
                horizontal='left' if edge == 'left' else 'right',
                offset=GAPS[choice['gap']] + thickness + 8)


def set_choice(root, **changes):
    """Save a change, reshape the bar and refresh the pieces that follow it."""
    choice = load(root)
    for key, value in changes.items():
        if key == 'edge' and value not in EDGES or key == 'gap' and value not in GAPS:
            raise ValueError(f'Unknown {key}: {value}')
        if key == 'layout':
            if value not in LAYOUTS:
                raise ValueError(f'Unknown layout: {value}')
            # Solid sits flush on its edge; Sidebar moves a horizontal bar to the left.
            if 'gap' in LAYOUTS[value] and 'gap' not in changes:
                choice['gap'] = LAYOUTS[value]['gap']
            elif choice.get('layout') == 'solid' and choice['gap'] == 'none' and 'gap' not in changes:
                choice['gap'] = DEFAULT['gap']
            if 'edge' in LAYOUTS[value] and not vertical(choice['edge']) and 'edge' not in changes:
                choice['edge'] = LAYOUTS[value]['edge']
            elif choice.get('layout') == 'sidebar' and vertical(choice['edge']) and 'edge' not in changes:
                choice['edge'] = DEFAULT['edge']
        if key == 'output':
            value = '' if value in ('', 'all') else value
            if value and not OUTPUT.fullmatch(value):
                raise ValueError('Unknown screen name')
        choice[key] = value
    changed = update_file(root, choice)
    save(root, choice)
    return changed


def refresh(root=CONFIG, run=subprocess.run):
    """Restart the bar (its layer slides in from the new edge) and regenerate the
    pieces that follow it: the layer animation and the notification placement."""
    quiet = dict(stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    run([sys.executable, str(Path(root) / 'design/apply.py'), '--no-reload'], **quiet)
    if os.environ.get('HYPRLAND_INSTANCE_SIGNATURE'):
        run(['hyprctl', 'reload'], **quiet)  # the bar's layer animation, before the bar restarts
    for command in (['systemctl', '--user', 'restart', 'waybar.service'],
                    ['systemctl', '--user', 'try-restart', 'nwg-dock.service']):
        run(command, **quiet)
    panel = Path(root) / 'swaync/panel.py'
    if panel.is_file():  # notifications follow the bar's edge
        run([sys.executable, str(panel), 'prepare'], **quiet)
        run(['swaync-client', '--reload-config'], **quiet)


def describe(choice):
    return (f"Layout: {LAYOUTS[choice['layout']]['label']}\nEdge: {choice['edge']}\nGap: {choice['gap']}\n"
            f"Screens: {choice['output'] or 'all'}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('setting', nargs='?', choices=('layout', 'position', 'gap', 'screen'))
    parser.add_argument('value', nargs='?')
    args = parser.parse_args(argv)
    if not args.setting:
        print(describe(load()))
        return 0
    if not args.value:
        parser.error(f'{args.setting} needs a value')
    key = dict(layout='layout', position='edge', gap='gap', screen='output')[args.setting]
    try:
        set_choice(CONFIG, **{key: args.value})
    except ValueError as error:
        parser.error(str(error))
    refresh()
    print(describe(load()))
    return 0


if __name__ == '__main__':
    sys.exit(main())
