"""Bring a Waybar config up to Floral's current defaults without undoing your own changes.

Each change only replaces a value that still equals what Floral shipped before, so a
module you customised stays as you set it. Used by migration 13 and by
`floral defaults` (for the CPU temperature sensor of this machine).
"""
import json
from pathlib import Path

import icons  # the shared glyphs (desktop/icons.py)

SETTINGS = '~/.config/desktop/floral settings'
QUICK = '/usr/bin/python @HOME@/.config/swaync/panel.py right'
HISTORY = '/usr/bin/python @HOME@/.config/swaync/panel.py calendar'
OLD_WIFI_TOGGLE = "sh -c '[ \"$(nmcli radio wifi)\" = enabled ] && nmcli radio wifi off || nmcli radio wifi on'"
NETWORK_HINT = '\n\nClick: Wi-Fi networks\nRight-click: quick settings (Wi-Fi on/off)'
OLD_NETWORK_HINT = '\n\nLeft-click: Wi-Fi on/off\nRight-click: select / connect to a network'
CORETEMP = '/sys/devices/platform/coretemp.0/hwmon'
CPU_SENSORS = ('coretemp', 'k10temp', 'zenpower', 'cpu_thermal', 'acpitz')  # most specific first

BATTERY = {
    'format-time': '{H} h {M} min',
    'tooltip-format': 'Battery {capacity}%: {timeTo}\nPower draw {power:.1f} W\n\nClick: Power & battery',
    'tooltip-format-charging': 'Charging {capacity}%: {timeTo}\n\nClick: Power & battery',
    'tooltip-format-full': 'Battery full\n\nClick: Power & battery',
    'on-click': SETTINGS + " 'Power & battery'",
}
POWER_PROFILE = {
    'format': '{icon}',
    'tooltip-format': 'Power profile: {profile}\n\nClick: next profile',
    'tooltip': True,
    'format-icons': {'default': '󰾅', 'performance': '󰓅', 'balanced': '󰾅', 'power-saver': '󰾆'},
}
GAMING = {
    'format': '{}',
    'return-type': 'json',
    'interval': 60,
    'signal': 10,
    'exec': '~/.config/hypr/scripts/gaming_mode.sh json',
    'on-click': '~/.config/hypr/scripts/gaming_mode.sh off',
}
NIGHT_LIGHT = {
    'format': '{}',
    'return-type': 'json',
    'interval': 60,
    'signal': 11,
    'exec': '~/.config/hypr/scripts/night_light.sh json',
    'on-click': '~/.config/hypr/scripts/night_light.sh off',
}
RECORDING = {
    'format': '{}',
    'return-type': 'json',
    'exec': '~/.config/hypr/scripts/screen_record.sh watch',
    'on-click': '~/.config/hypr/scripts/screen_record.sh stop',
}
AI = {
    'format': '{}',
    'return-type': 'json',
    'exec': '/usr/bin/python ~/.config/waybar/scripts/ai_status.py',
    'on-click': '~/.config/hypr/scripts/ai_cli.sh',
    'on-click-right': '~/.config/hypr/scripts/ai_cli.sh --last',
    'on-click-middle': '~/.config/hypr/scripts/ai_cli.sh --toggle-local',
    'tooltip': True,
}
KEYBOARD = {
    'format': '{}',
    'return-type': 'json',
    'exec': '/usr/bin/python ~/.config/waybar/scripts/keyboard-layout.py',
    'on-click': 'hyprctl switchxkblayout all next',
    'tooltip': True,
}


def cpu_sensor(sys_root=Path('/sys')):
    """(hwmon-path-abs, input-filename) for this machine's CPU temperature, or None."""
    found = {}
    for hwmon in sorted((Path(sys_root) / 'class/hwmon').glob('hwmon*')):
        try:
            name = (hwmon / 'name').read_text().strip()
        except OSError:
            continue
        if name in CPU_SENSORS and name not in found and (hwmon / 'temp1_input').exists():
            # hwmonN renumbers at boot; the device folder above it does not.
            found[name] = str(hwmon.resolve().parent / 'hwmon')
    for name in CPU_SENSORS:
        if name in found:
            return found[name], 'temp1_input'
    return None


# 2026-12 top bar redesign: the eight-icon actions capsule splits into a status island and a
# tray + bell island, drawers open at twice the design speed, and tooltips become small cards.
OLD_ACTIONS = ['custom/gaming', 'custom/display-mode', 'network', 'custom/keyboard-layout', 'battery',
               'power-profiles-daemon', 'tray', 'custom/notification']
STATUS = ['custom/gaming', 'custom/display-mode', 'network', 'battery', 'power-profiles-daemon',
          'custom/keyboard-layout']
TRAY = ['tray', 'custom/notification']
OLD_RIGHT = ['group/hardware', 'group/controls', 'group/actions']
NEW_RIGHT = ['group/hardware', 'group/controls', 'group/status', 'group/tray-area']
DRAWER_MS = (200, 300)
# 2026-12 follow-up: the System and Sound & light islands show every module, with no hover drawer.
DRAWERS = {'group/hardware': 'hardware-detail', 'group/controls': 'controls-detail'}
CLOCK = '<span size="140%" weight="bold">{0:%H:%M}</span>\u2003\u2003<span weight="normal">{0:%a, %b %d}</span>'
FLOATING_CLOCK = ('<span size="125%" weight="bold">{0:%H:%M}</span>\u2003\u2003'
                  '<span weight="normal" alpha="65%">{0:%a, %b %d}</span>')
HINT = '\n\n<span size="small" alpha="70%">{}</span>'
WIFI_HINT = HINT.format('Click: Wi-Fi networks · Right-click: quick settings')
POWER_HINT = HINT.format('Click: Power &amp; battery')
TOOLTIPS = {
    ('cpu', 'tooltip-format'): ('CPU: {usage}%\nHover to expand RAM, temperature and AI controls',
                                '<b>System</b>\nCPU {usage}% · load {load}' + HINT.format('Hover: memory, temperature and AI')),
    ('memory', 'tooltip-format'): ('RAM: {used:0.1f}GiB / {total:0.1f}GiB ({percentage}%)',
                                   '<b>Memory {percentage}%</b>\n{used:0.1f} of {total:0.1f} GiB in use\nSwap {swapUsed:0.1f} GiB'),
    ('battery', 'tooltip-format'): ('Battery {capacity}%: {timeTo}\nPower draw {power:.1f} W\n\nClick: Power & battery',
                                    '<b>Battery {capacity}%</b>\n{timeTo}\nPower draw {power:.1f} W' + POWER_HINT),
    ('battery', 'tooltip-format-charging'): ('Charging {capacity}%: {timeTo}\n\nClick: Power & battery',
                                             '<b>Charging {capacity}%</b>\n{timeTo}' + POWER_HINT),
    ('battery', 'tooltip-format-full'): ('Battery full\n\nClick: Power & battery', '<b>Battery full</b>' + POWER_HINT),
    ('network', 'tooltip-format-wifi'): ('WiFi: {essid} ({signalStrength}%)\n⇣ {bandwidthDownBytes}  ⇡ {bandwidthUpBytes}' + NETWORK_HINT,
                                         '<b>{essid}</b>\nSignal {signalStrength}% · {ipaddr}\n⇣ {bandwidthDownBytes}  ⇡ {bandwidthUpBytes}' + WIFI_HINT),
    ('network', 'tooltip-format-ethernet'): ('Ethernet: {ifname}\n⇣ {bandwidthDownBytes}  ⇡ {bandwidthUpBytes}' + NETWORK_HINT,
                                             '<b>Ethernet</b>\n{ifname} · {ipaddr}\n⇣ {bandwidthDownBytes}  ⇡ {bandwidthUpBytes}' + WIFI_HINT),
    ('network', 'tooltip-format-disconnected'): ('Wi-Fi: off / not connected' + NETWORK_HINT, '<b>Offline</b>\nWi-Fi is off or not connected' + WIFI_HINT),
    ('network', 'tooltip-format-linked'): ('Wi-Fi: {essid} (no IP yet)' + NETWORK_HINT, '<b>{essid}</b>\nConnecting, no address yet' + WIFI_HINT),
    ('backlight', 'tooltip-format'): ('Brightness {percent}%\n\nScroll: adjust', '<b>Brightness {percent}%</b>' + HINT.format('Scroll: adjust')),
}
TEMPERATURE_TOOLTIP = '<b>CPU temperature</b>\n{temperatureC} °C'


def regroup(config):
    """The 2026-12 top bar layout, applied only where the config still has Floral's old values."""
    before = json.dumps(config, sort_keys=True)
    actions = config.get('group/actions')
    right = config.get('modules-right')
    if (isinstance(actions, dict) and actions.get('modules') == OLD_ACTIONS and right == OLD_RIGHT
            and 'group/status' not in config and 'group/tray-area' not in config):
        del config['group/actions']
        config['group/status'] = {'orientation': 'horizontal', 'modules': list(STATUS)}
        config['group/tray-area'] = {'orientation': 'horizontal', 'modules': list(TRAY)}
        config['modules-right'] = list(NEW_RIGHT)
    for group, children in DRAWERS.items():
        # Everything shows all the time now: drop a drawer that is still exactly Floral's.
        settings = config.get(group)
        drawer = settings.get('drawer') if isinstance(settings, dict) else None
        if drawer in [{'transition-duration': ms, 'children-class': children, 'transition-left-to-right': False}
                      for ms in DRAWER_MS]:
            del settings['drawer']
    clock = config.get('clock')
    if isinstance(clock, dict) and clock.get('format') == FLOATING_CLOCK:
        clock['format'] = CLOCK  # a short-lived dev-branch look goes back to the shipped clock
    for (module, key), (old, new) in TOOLTIPS.items():
        settings = config.get(module)
        if isinstance(settings, dict) and settings.get(key) == old:
            settings[key] = new
    temperature = config.get('temperature')
    if isinstance(temperature, dict) and 'tooltip-format' not in temperature:
        temperature['tooltip-format'] = TEMPERATURE_TOOLTIP
    return json.dumps(config, sort_keys=True) != before


def update(config, home, sys_root=Path('/sys')):
    """Apply the current defaults to a parsed config in place. Returns True when it changed."""
    before = json.dumps(config, sort_keys=True)
    quick, history = QUICK.replace('@HOME@', str(home)), HISTORY.replace('@HOME@', str(home))

    bell = config.get('custom/notification')
    if isinstance(bell, dict) and bell.get('on-click') == quick:
        bell['on-click'] = history  # the bell opens notification history
        bell['tooltip'] = True  # swaync-client supplies the text: how many notifications

    network = config.get('network')
    if isinstance(network, dict) and network.get('on-click') == OLD_WIFI_TOGGLE:
        network['on-click'] = SETTINGS + " 'Wi-Fi & network'"
        network['on-click-right'] = quick
        for key, value in list(network.items()):
            if key.startswith('tooltip-format') and isinstance(value, str):
                network[key] = value.replace(OLD_NETWORK_HINT, NETWORK_HINT)

    if isinstance(network, dict) and network.get('format-wifi') == icons.WIFI[-1]:
        network['format-wifi'] = '{icon}'  # the Wi-Fi icon shows the signal strength
        network['format-icons'] = list(icons.WIFI)

    temperature = config.get('temperature')
    if isinstance(temperature, dict) and temperature.get('hwmon-path-abs') == CORETEMP:
        sensor = cpu_sensor(sys_root)
        if sensor and sensor[0] != CORETEMP:
            temperature['hwmon-path-abs'], temperature['input-filename'] = sensor

    battery = config.get('battery')
    if isinstance(battery, dict) and 'on-click' not in battery:
        battery.update(BATTERY)

    backlight = config.get('backlight')
    if isinstance(backlight, dict) and backlight.get('on-click') == 'brightnessctl set 50%':
        del backlight['on-click']
        backlight['tooltip-format'] = 'Brightness {percent}%\n\nScroll: adjust'

    player = config.get('custom/playerctl')
    if isinstance(player, dict) and player.get('on-click-right') == 'spotify':
        del player['on-click-right']

    used = {name for key, value in config.items() if key.startswith(('modules-', 'group/')) or key == 'modules'
            for name in (value if isinstance(value, list) else value.get('modules', []) if isinstance(value, dict) else [])}
    for unused in ('custom/power', 'custom/settings'):
        if unused in config and unused not in used:
            del config[unused]

    display = config.get('custom/display-mode')
    if isinstance(display, dict) and display.get('exec') == '~/.config/waybar/scripts/display-mode.sh status':
        # One long-running watcher: instant updates, and the menu pops up when a projector is plugged in.
        display['exec'] = '~/.config/waybar/scripts/display-mode.sh watch'
        display.pop('interval', None)
        controls = config.get('group/controls', {}).get('modules') if isinstance(config.get('group/controls'), dict) else None
        group = config.get('group/actions', {}).get('modules') if isinstance(config.get('group/actions'), dict) else None
        if isinstance(controls, list) and isinstance(group, list) and 'custom/display-mode' in controls:
            controls.remove('custom/display-mode')  # out of the hover drawer: visible whenever a display is plugged in
            group.insert(0, 'custom/display-mode')

    actions = config.get('group/actions', {}).get('modules') if isinstance(config.get('group/actions'), dict) else None
    if isinstance(actions, list) and 'battery' in actions:
        for name, block in (('power-profiles-daemon', POWER_PROFILE), ('custom/keyboard-layout', KEYBOARD)):
            if name not in actions and name not in config:
                actions.insert(actions.index('battery') + (name == 'power-profiles-daemon'), name)
                config[name] = block
    if isinstance(actions, list) and 'custom/gaming' not in actions and 'custom/gaming' not in config:
        actions.insert(0, 'custom/gaming')  # gamepad icon, shown only while gaming mode is on
        config['custom/gaming'] = dict(GAMING)
    regroup(config)
    if 'custom/recording' not in config:
        # Red dot and timer while the screen recorder runs, hidden otherwise.
        for group in ('group/status', 'group/actions'):
            modules = config.get(group, {}).get('modules') if isinstance(config.get(group), dict) else None
            if isinstance(modules, list):
                modules.insert(0, 'custom/recording')
                config['custom/recording'] = dict(RECORDING)
                break
    if 'custom/night-light' not in config:
        # Moon icon while night light is on, hidden otherwise; next to the gamepad.
        for group in ('group/status', 'group/actions'):
            modules = config.get(group, {}).get('modules') if isinstance(config.get(group), dict) else None
            if isinstance(modules, list):
                at = modules.index('custom/gaming') + 1 if 'custom/gaming' in modules else 0
                modules.insert(at, 'custom/night-light')
                config['custom/night-light'] = dict(NIGHT_LIGHT)
                break
    if 'custom/ai' not in config and isinstance(config.get('modules-right'), list):
        # The AI assistants island (Super+A picker), first on the right; hidden with none installed.
        config['modules-right'].insert(0, 'custom/ai')
        config['custom/ai'] = dict(AI)
    return json.dumps(config, sort_keys=True) != before


def update_file(root, sys_root=Path('/sys')):
    """Update ~/.config/waybar/config; returns True when it was rewritten."""
    path = Path(root) / 'waybar/config'
    if not path.is_file() or path.is_symlink():
        return False
    try:
        config = json.loads(path.read_text())
    except ValueError:
        return False  # floral doctor reports broken JSON; never overwrite it
    if not isinstance(config, dict) or not update(config, Path(root).parent, sys_root):
        return False
    path.write_text(json.dumps(config, indent=2, ensure_ascii=False) + '\n')
    return True
