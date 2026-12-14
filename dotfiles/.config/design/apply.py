#!/usr/bin/env python3
"""Apply the shared desktop design.

The lock screen look is generated into design/hyprlock.conf; a personal
hypr/hyprlock.conf is only switched over to it while unedited. Login screens
are never written.
"""
import argparse
import configparser
import hashlib
import json
from pathlib import Path
import re
import subprocess
from string import Template

import sys as _sys
_sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'desktop'))
from floral_paths import CONFIG as ROOT  # ~/.config, where apps read the generated files  # noqa: E402
MARKER = "/* Shared desktop design */"
# sha256[:16] of every hyprlock.conf Floral ever shipped (defaults and themes),
# stripped, with the home folder written as ~/. A file matching one was never
# edited, so it can safely start following the active theme.
SHIPPED_HYPRLOCK = frozenset("""
0371873c6d8b8592 07fd299a53875246 0cc22c0fb85dc210 1588888748c55f23 19aeaba4eab2a837
1d42066c53afc834 26aa457f011d932d 2bd50b73707aee2f 2e3fa3b6238118eb 2eb5f9811fabedbf
332e30cb3a004185 392d741f69f2f9ad 3d3ba140e60cfc33 41f4ccac953760bd 4a6d5d579700dfd0
4dbdd6231f3430cc 5ccca6e38987cefd 66d485d6a305ddc0 73dc7b805886e8a4 7489621adac9a516
79bce6d90f20b326 82897314fbe07f7a 831ad69bf34ac22b 83c9dddb9af3ba50 8c36bbd14d485993
905c572f436fdbea 9fa7d59675584289 a2ee09cc83bb4d4d a7739e20b4ffff55 c2715216a3ec72b9
c54886dc71430b74 f2005cd0b7091725 fe5a0ff04ea579f6
""".split())
LOCK_SOURCE = 'source = ~/.config/design/hyprlock.conf'
WALLPAPER_TYPES = ('png', 'jpg', 'jpeg', 'webp')
TERMINAL_IMAGE_TYPES = WALLPAPER_TYPES + ('gif',)
DEFAULT_TERMINAL_IMAGE = 'logo:arch'  # Fastfetch's full Arch logo, in every terminal


def animations_off(root):
    """True when Settings › Windows & workspaces has switched animations off."""
    try:
        return json.loads((root / 'hypr/settings/desktop.json').read_text()).get('animations.enabled') is False
    except (OSError, ValueError, AttributeError):
        return False


THEME_DESIGN_KEYS = ('panel_radius', 'control_radius', 'tile_radius', 'capsule_radius', 'corner_radius')
FONT_NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9 ._-]{0,47}')


def theme_design(root, theme):
    """The design keys a theme's theme.json may set (corners, font, lock screen song), checked."""
    if not theme or not re.fullmatch(r'[a-z0-9-]+', theme):
        return {}
    try:
        design = json.loads((root / 'themes' / theme / 'theme.json').read_text()).get('design', {})
    except (OSError, ValueError, AttributeError):
        return {}
    if not isinstance(design, dict):
        return {}
    found = {key: value for key, value in design.items()
             if key in THEME_DESIGN_KEYS and type(value) is int and 0 <= value <= 32}
    if isinstance(design.get('font'), str) and FONT_NAME.fullmatch(design['font']):
        found['font'] = design['font']
    if type(design.get('lock_now_playing')) is bool:
        found['lock_now_playing'] = design['lock_now_playing']
    return found


def lock_avatar(face, values):
    """Your picture above the name on the lock screen; Settings › Appearance saves it as ~/.face."""
    if not face.is_file():
        return '# Your picture goes here: choose one in Settings › Appearance (saved as ~/.face).'
    return f"""# Your picture (~/.face, set in Settings › Appearance)
image {{
    monitor =
    path = {face}
    size = 96
    rounding = -1
    border_size = 2
    border_color = rgba({values['rgb_accent1']}, 0.85)
    position = 0, 20
    halign = center
    valign = center
}}"""


def lock_media(values, script, blank):
    """What is playing, at the bottom of the lock screen: cover art, title and artist.

    hypr/scripts/lock_media.sh prints nothing (and a transparent picture) when no player
    is playing or paused, so the lock stays clean. Off with "lock_now_playing": false."""
    if not values.get('lock_now_playing', True):
        return '# Now playing is off ("lock_now_playing": false in your design.json).'
    return f"""# Now playing (hypr/scripts/lock_media.sh); media keys work while locked
image {{
    monitor =
    path = {blank}
    size = 84
    rounding = {values['control_radius']}
    border_size = 0
    reload_time = 2
    reload_cmd = {script} art
    position = 0, 150
    halign = center
    valign = bottom
}}

label {{
    monitor =
    text = cmd[update:2000] {script} title
    color = rgba({values['rgb_fg']}, 0.95)
    font_size = {values['text_title']}
    font_family = {values['font']} SemiBold
    position = 0, 112
    halign = center
    valign = bottom
}}

label {{
    monitor =
    text = cmd[update:2000] {script} artist
    color = rgba({values['rgb_muted']}, 1.0)
    font_size = {values['text_small']}
    font_family = {values['font']}
    position = 0, 86
    halign = center
    valign = bottom
}}"""


# A 1x1 transparent PNG: what the cover shows when nothing is playing.
BLANK_PNG = bytes.fromhex(
    '89504e470d0a1a0a0000000d4948445200000001000000010806000000'
    '1f15c4890000000d49444154789c636000020000050001e9fadcd80000'
    '000049454e44ae426082')


def shipped_lock(text, home):
    """True when text is an unedited hyprlock.conf that Floral once shipped."""
    normal = text.replace(f'{home}/', '~/').strip()
    return hashlib.sha256(normal.encode()).hexdigest()[:16] in SHIPPED_HYPRLOCK


def theme_wallpaper(root, theme):
    """The wallpaper theme-switch uses: a personal one in the theme folder wins."""
    if not theme:
        return None
    folders = ((root / 'themes' / theme, 'wallpaper'), (root / 'wallpapers', theme))
    return next((folder / f'{stem}.{ext}' for folder, stem in folders for ext in WALLPAPER_TYPES
                 if (folder / f'{stem}.{ext}').is_file()), None)


def terminal_image(root, theme, setting=''):
    """What Fastfetch shows beside the system info when a Kitty window opens.

    First match wins: the `terminal_image` token in your personal design.json, a
    personal themes/<theme>/terminal.<ext>, the theme's own `terminal_image` in
    theme.json, else the full Arch logo. A value is a picture path
    (relative to ~/.config for the token, to the theme folder for theme.json), the
    name of a Fastfetch built-in logo such as "arch" or "arch_small" (see
    `fastfetch --list-logos`), or "none" for no logo.
    Returns an absolute picture path, "logo:<name>" or "logo:none"."""
    def pick(value, base):
        value = str(value or '').strip()
        if not value:
            return None
        if value.lower() == 'none':
            return 'logo:none'
        path = Path(value).expanduser()
        path = path if path.is_absolute() else base / path
        if path.is_file():
            return str(path.resolve())
        if re.fullmatch(r'[A-Za-z0-9_-]+', value):
            return f'logo:{value}'
        print(f'Terminal picture not found, skipped: {value}')
        return None

    chosen = pick(setting, root)
    if chosen:
        return chosen
    if theme:
        folder = root / 'themes' / theme
        personal = next((folder / f'terminal.{ext}' for ext in TERMINAL_IMAGE_TYPES
                         if (folder / f'terminal.{ext}').is_file()), None)
        if personal:
            return str(personal.resolve())
        meta = folder / 'theme.json'
        try:
            shipped = json.loads(meta.read_text()).get('terminal_image', '') if meta.is_file() else ''
        except ValueError:
            shipped = ''
        chosen = pick(shipped, folder)
        if chosen:
            return chosen
    return DEFAULT_TERMINAL_IMAGE


def desktop_wallpaper(root, theme):
    """The wallpaper on the desktop now: hyprpaper.conf, which theme-switch, Settings and the
    wallpaper picker (hypr/scripts/wallpaper_picked.py) all write. Falls back to the theme's."""
    paper = root / 'hypr/hyprpaper.conf'
    if paper.is_file():
        for match in re.finditer(r'^\s*path\s*=\s*(.+?)\s*$', paper.read_text(), re.M):
            path = Path(match[1]).expanduser()
            if path.is_file():
                return path
    return theme_wallpaper(root, theme)


def command(*args):
    try:
        result = subprocess.run(args, capture_output=True, text=True, timeout=10)
        if result.returncode:
            print(f"Reload skipped ({' '.join(args)}): {result.stderr.strip()[:180]}")
        return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"Reload skipped ({args[0]}): {exc}")
        return False


def apply(root=ROOT, live=False):
    design = root / 'design'
    tokens = json.loads((design / 'design.json').read_text())
    shipped_colors = dict(tokens['colors'])
    appearance = {}
    prefs = root / 'hypr/settings/appearance.json'
    current = root / 'themes/.current'
    theme = current.read_text().strip() if current.exists() else ''
    # The Adaptive theme takes its palette from the wallpaper; make sure it has one.
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location('floral_adaptive', design / 'adaptive.py')
        adaptive = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(adaptive)
        adaptive.ensure(root)
    except Exception as exc:  # never block the rest of the design on it
        print(f'Adaptive palette skipped: {exc}')
    # The active theme's palette recolors every shared component.
    palette = root / 'themes' / theme / 'colors.conf'
    if re.fullmatch(r'[a-z0-9-]+', theme) and palette.is_file():
        for line in palette.read_text().splitlines():
            key, _, value = line.partition('=')
            if key.strip() in tokens['colors']:
                tokens['colors'][key.strip()] = value.strip()
    # A theme made with the theme maker can bring its corners, font and lock screen song;
    # a font you picked in Settings › Appearance and your design.json still win.
    tokens.update(theme_design(root, theme))
    if prefs.exists() and theme:
        saved = json.loads(prefs.read_text())
        if saved.get('theme') == theme:
            appearance = saved
    if appearance.get('icon_theme'):
        tokens['icon_theme'] = appearance['icon_theme']
    font = re.fullmatch(r'(.+) (\d+(?:\.\d+)?)', appearance.get('font', ''))
    if font:
        tokens.update(font=font[1], font_points=font[2])
    # Keep personal design choices outside the shipped token file.
    overrides = root / 'dark-floral/design.json'
    if overrides.exists():
        personal = json.loads(overrides.read_text())
        colors = {**tokens['colors'], **personal.get('colors', {})}
        tokens.update(personal)
        tokens['colors'] = colors
    # Animations off (Settings › Windows & workspaces) stills the panels and the bar as well as Hyprland.
    if animations_off(root):
        tokens.update({key: 0 for key in ('transition_ms', 'motion_emphasized_ms', 'motion_exit_ms', 'motion_overshoot_ms')})
    # Type scale: caption < small < body (font_size) < title < heading. Older personal
    # token files may lack these, so derive them from the body size.
    body = float(tokens['font_size'])
    for key, offset in {'text_caption': -2, 'text_small': -1, 'text_title': 2, 'text_heading': 9}.items():
        tokens.setdefault(key, int(body + offset))
    # Line and elevation scales shared by every surface.
    for key, default in {'divider_opacity': 0.10, 'border_opacity': 0.16, 'border_strong_opacity': 0.30,
                         'hover_opacity': 0.10, 'focus_width': 2, 'focus_opacity': 0.85,
                         'transition_ms': 150, 'transition_easing': 'cubic-bezier(0.4, 0, 0.2, 1)',
                         'shadow_low': '0 3px 12px rgba(0, 0, 0, 0.18)',
                         'shadow_mid': '0 6px 20px rgba(0, 0, 0, 0.25)',
                         'shadow_high': '0 16px 40px rgba(0, 0, 0, 0.4)'}.items():
        tokens.setdefault(key, default)
    tokens.setdefault('popup_border_opacity', tokens['border_opacity'])
    # Text size (floral text-size): one factor for UI, GTK/Qt and terminal fonts.
    scale = float(tokens.get('text_scale', 1))
    if not 0.75 <= scale <= 2:
        raise ValueError(f'text_scale must be between 0.75 and 2, not {scale}')
    if scale != 1:
        points = round(float(tokens['font_points']) * scale * 2) / 2  # half-point steps
        tokens['font_points'] = int(points) if points.is_integer() else points
        tokens['font_size'] = round(float(tokens['font_size']) * scale)
        for key in ('text_caption', 'text_small', 'text_title', 'text_heading'):
            tokens[key] = round(float(tokens[key]) * scale)
        tokens['terminal_font_size'] = round(float(tokens['terminal_font_size']) * scale * 2) / 2
    values = {**tokens, **tokens['colors']}
    for role in ('panel_radius', 'control_radius', 'capsule_radius', 'tile_radius'):
        values[role] = tokens.get(role, tokens['corner_radius'])
    values['round_radius'] = tokens.get('round_radius', 999)
    # Nested or tiny pieces (a swatch inside a tile, a segment inside a control).
    values['small_radius'] = tokens.get('small_radius', min(6, values['control_radius']))
    # Keyboard focus: one accent outline, drawn inside the widget so nothing shifts.
    values['focus_ring'] = f"{tokens['focus_width']}px solid alpha({tokens['colors']['accent1']}, {tokens['focus_opacity']})"
    values['focus_offset'] = f"-{tokens['focus_width']}px"
    # One speed and curve for every hover, press and focus change.
    values['transition'] = f"all {tokens['transition_ms']}ms {tokens['transition_easing']}"
    # Entrances (the launcher's tiles) run a little slower, one short step per row.
    values['motion_slow'] = round(float(tokens['transition_ms']) * 1.6)
    for row in range(1, 6):
        values['motion_step' + ('' if row == 1 else f'_{row}')] = round(float(tokens['transition_ms']) / 5 * row)
    # The other three motion roles: emphasized (things that grow or travel), exit
    # (things leaving, a little quicker) and overshoot (a small spring on arrival).
    import motion
    values.update(motion.css(tokens))
    for key, default in {'popup_padding_x': 12, 'popup_padding_y': 8,
                         'popup_spacing': 8, 'popup_border_opacity': 0.16}.items():
        values[key] = tokens.get(key, default)
    import region  # the lock screen clock follows the language's 12 or 24 hours
    values['lock_time'] = region.lock_time_format(root)
    values['dock_shape_uri'] = (design / 'dock-shape.svg').as_uri()
    values['floral_uri'] = (design / 'flowers.svg').as_uri()
    values['floral_wide_uri'] = (design / 'flowers-wide.svg').as_uri()
    values['floral_sidebar_uri'] = (design / 'flowers-sidebar.svg').as_uri()
    values['floral_panel_uri'] = (design / 'flowers-panel.svg').as_uri()
    values['floral_compact_uri'] = (design / 'flowers-compact.svg').as_uri()
    for key, value in tokens['colors'].items():
        values['rgb_' + key] = ', '.join(str(int(value[i:i+2], 16)) for i in (1, 3, 5))
    for color in tokens['colors'].values():
        if not re.fullmatch(r'#[0-9a-fA-F]{6}', color):
            raise ValueError(f'Invalid design color: {color}')

    def write(name, content):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists() and path.read_text() == content:
            return
        backup_file = design / 'backup-path'
        if backup_file.exists():
            backup = Path(backup_file.read_text().strip())
            target = backup / name
            if path.exists() and not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(path.read_bytes())
            elif not path.exists():
                absent = backup / 'created-files.txt'
                with absent.open('a') as stream:
                    stream.write(name + '\n')
        path.write_text(content)

    def render(name):
        return Template((design / 'templates' / name).read_text()).substitute(values)

    def attach(name, generated):
        path = root / name
        content = path.read_text().split(MARKER)[0].rstrip() if path.exists() else ''
        # OSD loads CSS from data, so relative imports have no source-file base.
        terminator = '' if path.suffix == '.rasi' else ';'
        write(name, content + f'\n\n{MARKER}\n@import "{design / generated}"{terminator}\n')

    write('design/dock-shape.svg', render('dock-shape.svg'))
    dot_template = Template((design / 'templates/dock-dot.svg').read_text())
    # Running apps get a dot; the focused app's dot stretches into a short accent pill.
    size = max(2, min(4, float(tokens.get('dock_dot_size', 3))))
    for state, color in (('running', values['muted']), ('focused', values['accent1'])):
        length = size * 4 if state == 'focused' else size
        for vertical in (False, True):
            w, h = (size, length) if vertical else (length, size)
            dot = {'dot_width': 4 if vertical else 32,
                   'dot_height': 32 if vertical else 4,
                   'dot_x': f'{(4 - w) / 2 if vertical else (32 - w) / 2:g}',
                   'dot_y': f'{(32 - h) / 2 if vertical else (4 - h) / 2:g}',
                   'dot_w': f'{w:g}', 'dot_h': f'{h:g}',
                   'dot_radius': f'{size / 2:g}',
                   'dot_color': color}
            suffix = '-vertical' if vertical else ''
            write(f'nwg-dock-hyprland/indicators/{state}{suffix}.svg', dot_template.substitute(dot))

    flowers = (design / 'templates/flowers.svg').read_text()
    # Complete connected illustration, with an inset canvas and no clipped blooms.
    wide_flowers = (design / 'templates/garden.svg').read_text()
    # The botanical art is drawn in Dark Floral's rose tones; other palettes tint it.
    if tokens['colors'] != shipped_colors:
        c = tokens['colors']
        tint = {'#c9857c': c['accent1'], '#b57980': c['accent1'], '#c28d86': c['accent2'],
                '#d09c8b': c['accent2'], '#b78a81': c['accent2'], '#806770': c['muted']}
        recolor = lambda svg: re.sub('|'.join(tint), lambda m: tint[m[0]], svg)
        flowers, wide_flowers = recolor(flowers), recolor(wide_flowers)
    write('design/flowers.svg', flowers)
    write('design/flowers-wide.svg', wide_flowers)
    # Keep decorative lines quiet; empty sidebar art uses a softer compact variant.
    write('design/flowers-sidebar.svg', flowers)
    write('design/flowers-panel.svg', wide_flowers)
    compact_flowers = re.sub(r'stroke-width="([.\d]+)"', lambda m: f'stroke-width="{float(m.group(1)) * 1.6:g}"', wide_flowers)
    compact_flowers = compact_flowers.replace('<g opacity="0.28">', '<g opacity="0.22">', 1)
    write('design/flowers-compact.svg', compact_flowers)
    menu_flowers = wide_flowers.replace('<g opacity="0.28">', '<g opacity="0.22">', 1)
    write('design/menu-flowers.svg', menu_flowers)
    popup_styles = render('popups.css')
    controls = render('controls.css') + popup_styles
    definitions = ''.join(f'@define-color design_{key} {value};\n' for key, value in tokens['colors'].items())
    # Both GTK generations use the same color roles and native widget geometry.
    roles = {'window': 'bg', 'view': 'surface', 'headerbar': 'surface', 'card': 'surface',
             'popover': 'surface', 'dialog': 'surface', 'sidebar': 'surface'}
    for role, color in roles.items():
        definitions += f'@define-color {role}_bg_color {values[color]};\n@define-color {role}_fg_color {values["fg"]};\n'
    for role, color in {'accent': 'accent1', 'destructive': 'error', 'error': 'error', 'warning': 'warn', 'success': 'accent4'}.items():
        definitions += f'@define-color {role}_color {values[color]};\n@define-color {role}_bg_color {values[color]};\n@define-color {role}_fg_color {values["bg"]};\n'
    for role, color in {'theme_bg_color': 'bg', 'theme_fg_color': 'fg', 'theme_base_color': 'surface', 'theme_text_color': 'fg', 'theme_selected_bg_color': 'accent1', 'theme_selected_fg_color': 'bg', 'borders': 'overlay'}.items():
        definitions += f'@define-color {role} {values[color]};\n'
    # User-level GTK rules outrank application styles even at lower specificity.
    # Keep Settings' contextual styles at that same level, scoped to its window.
    def scope_settings(match):
        selectors = match.group(1).strip().split(',')
        selectors = ['window#dark-floral-settings' if selector.strip() == 'window'
                     else '#dark-floral-settings ' + selector.strip() for selector in selectors]
        return '\n' + ', '.join(selectors) + ' {' + match.group(2) + '}\n'

    scoped_settings = re.sub(r'([^{}]+)\{([^{}]*)\}', scope_settings, render('settings.css'))
    write('design/gtk.css', definitions + render('native.css') + popup_styles + scoped_settings)
    write('design/gtk4.css', f'@import "{design / "gtk.css"}";\n' + render('gtk4.css'))
    # Settings sections rise one after another, half a hover apart.
    values['settings_rise'] = '\n'.join(
        f'.settings-page .rise-{index} {{ animation: settings-rise {values["motion_slow"]}ms {tokens["transition_easing"]} '
        f'{index * (int(tokens["transition_ms"]) // 2)}ms both; }}\n'
        f'.settings-page label.section.rise-{index} {{ animation-name: settings-rise-heading; }}' for index in range(6))
    values['heading_rise_bottom'] = int(tokens['spacing']) - 10
    write('design/settings.css', controls + render('settings.css') + render('settings-motion.css'))
    # Notification cards and groups move a little slower than a hover, on the same curve.
    values['notification_motion'] = f"{int(tokens['transition_ms']) * 2}ms {tokens['transition_easing']}"
    write('design/swaync.css', controls + render('swaync.css'))
    # Power menu tiles rise one after another, each a third of a hover later.
    step = int(tokens['transition_ms']) // 3
    values['power_rise'] = '\n'.join(
        f'.rise-{index} {{ animation: power-rise {int(tokens["transition_ms"]) * 2}ms {tokens["transition_easing"]} '
        f'{index * step}ms backwards; }}' for index in range(5))
    write('design/powermenu.css', controls + render('powermenu.css'))
    write('design/switcher.css', controls + render('switcher.css'))
    write('design/clipboard.css', controls + render('clipboard.css'))
    write('design/menu.css', controls + render('menu.css'))
    write('design/emoji.css', controls + render('emoji.css'))
    write('design/calculator.css', controls + render('calculator.css'))
    write('design/cheatsheet.css', controls + render('cheatsheet.css'))
    write('design/welcome.css', controls + render('welcome.css'))
    # Desktop widgets: a display-size clock, and each widget rising 80ms after the last.
    values['widget_time_size'] = int(tokens['text_heading']) * 4
    values['widget_date_size'] = int(tokens['text_title']) + 4
    values['widget_weather_icon'] = int(tokens['text_heading']) * 2 + 4
    values['widget_weather_temp'] = int(tokens['text_heading']) * 2 - 4
    values['widget_rise'] = '\n'.join(
        f'.rise-{index} {{ animation: widget-rise {values["motion_emphasized"]} {index * 80}ms backwards; }}'
        for index in range(len(('clock', 'weather', 'music', 'system', 'note'))))
    write('design/widgets.css', render('widgets.css'))
    write('design/displaymode.css', controls + render('displaymode.css'))
    write('design/gallery.css', controls + render('gallery.css'))
    write('design/quicksettings.css', controls + render('quicksettings.css'))
    write('design/calendar.css', controls + render('calendar.css'))
    for version in ('3.0', '4.0'):
        attach(f'gtk-{version}/gtk.css', 'gtk4.css' if version == '4.0' else 'gtk.css')
        path = root / f'gtk-{version}/settings.ini'
        ini = configparser.ConfigParser(interpolation=None)
        ini.read(path)
        if not ini.has_section('Settings'):
            ini.add_section('Settings')
        ini['Settings'].update({'gtk-font-name': f'{values["font"]} {values["font_points"]}',
                                'gtk-icon-theme-name': values['icon_theme'],
                                'gtk-theme-name': appearance.get('gtk_theme', 'adw-gtk3-dark'),
                                'gtk-application-prefer-dark-theme': '1'})
        from io import StringIO
        stream = StringIO(); ini.write(stream, space_around_delimiters=False)
        write(f'gtk-{version}/settings.ini', stream.getvalue())
    attach('hypr/settings/style.css', 'settings.css')
    # One authoritative stylesheet avoids legacy selectors overriding shared styles.
    write('swaync/style.css', f'{MARKER}\n@import "{design / "swaync.css"}";\n')

    # Keep the reference layouts; unify their fonts and colors through a final layer.
    shell = f'* {{ font-family: "{values["font"]}", "{values["icon_font"]}", sans-serif; }}\n'
    write('design/shell.css', shell + popup_styles)
    for name, template in [('waybar/style.css', 'waybar.css'), ('nwg-drawer/drawer.css', 'drawer.css'), ('nwg-dock-hyprland/style.css', 'dock.css')]:
        write(name, render(template))
        attach(name, 'shell.css')
    write('design/launcher.css', render('launcher.css'))
    osd = render('osd.css')
    write('design/osd.css', osd)
    attach('osd/osd.css', 'osd.css')

    rofi_colors = '\n'.join(f'    {key}: {values[value]};' for key, value in {
        'bg': 'bg', 'surface': 'surface', 'fg': 'fg', 'muted': 'muted', 'accent': 'accent1',
        'accent-alt': 'accent2', 'urgent': 'error'}.items())
    rgb = ', '.join(str(int(values['bg'][i:i+2], 16)) for i in (1, 3, 5))
    write('rofi/colors.rasi', f'* {{\n{rofi_colors}\n    border-color: rgba({values['rgb_muted']}, {values['popup_border_opacity']});\n    bg-trans: rgba({rgb}, {values["panel_opacity"]});\n    surface-trans: {values["surface"]};\n}}\n')
    focus_rasi = f"rgba({values['rgb_accent1']}, {values['focus_opacity']})"
    write('design/rofi.rasi', f'''configuration {{ font: "{values['font']} {values['font_points']}"; icon-theme: "{values['icon_theme']}"; }}
* {{ font: "{values['font']} {values['font_points']}"; background-color: transparent; text-color: @fg; }}
window {{ border: {values['border_width']}px; border-radius: {values['panel_radius']}px; padding: {values['panel_padding']}px; border-color: @border-color; background-image: url("{design / 'menu-flowers.svg'}", both); }}
entry {{ background-color: transparent; text-color: @fg; placeholder-color: @muted; }}
prompt {{ background-color: transparent; text-color: @fg; }}
mainbox, listview {{ spacing: {values['popup_spacing']}px; }}
inputbar {{ padding: {values['popup_padding_y']}px {values['popup_padding_x']}px; spacing: {values['popup_spacing']}px; border-radius: {values['control_radius']}px; }}
entry, prompt, element-text {{ font: "{values['font']} {values['font_points']}"; }}
listview {{ fixed-height: false; }}
element {{ border-radius: {values['control_radius']}px; padding: {values['popup_padding_y']}px {values['popup_padding_x']}px; spacing: {values['popup_spacing']}px; border: {values['focus_width']}px solid; border-color: transparent; }}
element selected.normal {{ background-color: @surface; text-color: @accent; border-color: {focus_rasi}; }}
element-icon {{ size: {values['icon_size']}px; }}
mode-switcher {{ spacing: {values['popup_spacing']}px; }}
button {{ padding: {values['popup_padding_y']}px {values['popup_padding_x']}px; border-radius: {values['control_radius']}px; text-color: @muted; border: {values['focus_width']}px solid; border-color: transparent; }}
button selected {{ background-color: @surface; text-color: @accent; border-color: {focus_rasi}; }}
''')
    for name in ('rofi/config.rasi', 'rofi/powermenu.rasi'):
        attach(name, 'rofi.rasi')

    write('design/qt.qss', f'''QPushButton, QToolButton, QLineEdit, QComboBox, QSpinBox {{
background-color: {values['surface']}; color: {values['fg']};
border: {values['border_width']}px solid {values['overlay']}; border-radius: {values['control_radius']}px; padding: 6px 10px;
}}
QPushButton:hover, QToolButton:hover {{ border-color: {values['muted']}; }}
QPushButton:focus, QToolButton:focus, QLineEdit:focus {{ border-color: {values['accent1']}; }}
QPushButton:checked, QToolButton:checked {{ background-color: {values['accent1']}; color: {values['bg']}; }}
QPushButton:disabled, QToolButton:disabled {{ color: {values['muted']}; }}
QToolTip, QMenu {{ background-color: {values['bg']}; color: {values['fg']}; border: {values['border_width']}px solid rgba({values['rgb_muted']}, {round(values['popup_border_opacity'] * 255)}); font-family: '{values['font']}'; font-size: {values['font_size']}px; font-weight: 400; }}
QToolTip {{ padding: {values['popup_padding_y']}px {values['popup_padding_x']}px; }}
QMenu {{ padding: {values['popup_spacing']}px; }}
QMenu::item {{ padding: {values['popup_padding_y']}px {values['popup_padding_x']}px; border-radius: {values['control_radius']}px; }}
QMenu::item:selected {{ background-color: {values['overlay']}; color: {values['accent1']}; }}
QMenu::item:disabled {{ color: {values['muted']}; }}
QMenu::separator {{ height: 1px; background: {values['overlay']}; margin: {values['popup_spacing']}px 0; }}
QMenu, QToolTip, QGroupBox {{ border-radius: {values['panel_radius']}px; }}
''')
    # qt5ct and qt6ct use the same QPalette role order.
    palette = [values[k] for k in ('fg', 'surface', 'overlay', 'muted', 'overlay', 'bg', 'fg', 'fg', 'fg', 'bg', 'bg', 'overlay', 'accent1', 'bg', 'accent2', 'accent3', 'surface', 'muted', 'bg', 'fg', 'bg')]
    color_line = ', '.join(palette)
    disabled = list(palette)
    for index in (0, 6, 7, 8):
        disabled[index] = values['muted']
    for version in ('5', '6'):
        base = f'qt{version}ct'
        write(f'{base}/colors/dark-floral.conf', '[ColorScheme]\nactive_colors=' + color_line + '\ninactive_colors=' + color_line + '\ndisabled_colors=' + ', '.join(disabled) + '\n')
        ini = configparser.ConfigParser(interpolation=None)
        ini.optionxform = str
        ini.read(root / base / f'{base}.conf')
        for section in ('Appearance', 'Fonts', 'Interface'):
            if not ini.has_section(section):
                ini.add_section(section)
        ini['Appearance'].update({'color_scheme_path': str(root / base / 'colors/dark-floral.conf'),
            'custom_palette': 'true', 'icon_theme': values['icon_theme'], 'style': 'Fusion'})
        ini['Interface']['stylesheets'] = str(design / 'qt.qss')
        ini['Fonts'].update({'general': f'"{values["font"]},{values["font_points"]},-1,5,50,0,0,0,0,0"',
                             'fixed': f'"{values["terminal_font"]},{values["font_points"]},-1,5,50,0,0,0,0,0"'})
        stream = StringIO(); ini.write(stream, space_around_delimiters=False)
        write(f'{base}/{base}.conf', stream.getvalue())

    # Terminal welcome picture or logo: fastfetch/adaptive.sh reads this when Kitty opens.
    picture = terminal_image(root, theme if re.fullmatch(r'[a-z0-9-]+', theme) else '',
                             tokens.get('terminal_image', ''))
    write('design/terminal-image', f'{picture or ""}\n')

    write('design/kitty.conf', f'''# Generated from design.json
background {values['bg']}
foreground {values['fg']}
cursor {values['accent1']}
selection_background {values['accent1']}
selection_foreground {values['bg']}
active_border_color {values['accent1']}
inactive_border_color {values['overlay']}
active_tab_background {values['accent1']}
active_tab_foreground {values['bg']}
inactive_tab_background {values['surface']}
inactive_tab_foreground {values['muted']}
font_family {values['terminal_font']}
font_size {values['terminal_font_size']}
''')
    kitty = root / 'kitty/kitty.conf'
    if kitty.exists():
        marker = '# Shared desktop design'
        write('kitty/kitty.conf', kitty.read_text().split(marker)[0].rstrip() + '\n\n' + marker + '\ninclude ../design/kitty.conf\n')

    # Qt6ct also accepts the qt5ct plugin key; this covers both Qt generations.
    env = root / 'uwsm/env-hyprland'
    if env.exists():
        text = re.sub(r'(?m)^export QT_QPA_PLATFORMTHEME=.*$', 'export QT_QPA_PLATFORMTHEME=qt5ct', env.read_text())
        write('uwsm/env-hyprland', text)
    # Lock screen: generated from the theme, sourced by the personal hyprlock.conf.
    wallpaper = desktop_wallpaper(root, theme if re.fullmatch(r'[a-z0-9-]+', theme) else '')
    # hyprlock speeds count tenths of a second; the fade takes two hovers like other entrances.
    curve = re.findall(r'[-\d.]+', tokens['transition_easing'])
    lock_values = {**values, 'muted_hex': values['muted'][1:], 'error_hex': values['error'][1:],
                   'lock_bezier': ', '.join(curve) if len(curve) == 4 else '0.4, 0, 0.2, 1',
                   'lock_fade': f"{max(1.0, int(tokens['transition_ms']) * 2 / 100):g}",
                   'lock_field': f"{max(1.0, int(tokens['transition_ms']) / 100):g}",
                   'lock_status': root / 'hypr/scripts/lock_status.sh',
                   'lock_background': f'    path = {wallpaper.resolve()}' if wallpaper else '    # no theme wallpaper: plain color',
                   'lock_avatar': lock_avatar(root.parent / '.face', values),
                   'lock_media': lock_media(values, root / 'hypr/scripts/lock_media.sh', design / 'lock-blank.png')}
    blank = design / 'lock-blank.png'
    if not blank.is_file() or blank.read_bytes() != BLANK_PNG:
        blank.write_bytes(BLANK_PNG)
    write('design/hyprlock.conf', Template((design / 'templates/hyprlock.conf').read_text()).substitute(lock_values))
    # Login screen: the Floral SDDM theme follows the same colors and wallpaper once
    # `floral login-theme install` has given you its user/ folder (otherwise a no-op).
    try:
        import login_theme
        login_theme.sync(values, wallpaper.resolve() if wallpaper else None)
    except Exception as error:  # never let the login screen stop the desktop design
        print('Login screen not updated:', error)
    lock = root / 'hypr/hyprlock.conf'
    stub = root / 'desktop/defaults/hypr/hyprlock.conf'
    if lock.is_file() and not lock.is_symlink() and stub.is_file() and LOCK_SOURCE not in lock.read_text() \
            and shipped_lock(lock.read_text(), root.parent):
        write('hypr/hyprlock.conf', stub.read_text())

    # Window borders come only from here: a soft accent1 -> accent2 gradient on the
    # focused window and the overlay shade on the rest, sized by window_border_width.
    active = f'{{ colors = {{ "rgba({values["accent1"][1:]}ff)", "rgba({values["accent2"][1:]}ff)" }}, angle = 45 }}'
    inactive = f'"rgba({values["overlay"][1:]}ff)"'
    # Hyprland's curves and speeds come from the same tokens (hypr/modules/animations.lua loads this).
    write('design/motion.lua', motion.lua(tokens, motion.load(root)))
    import bar  # the bar slides in from its own edge; its dropdowns open from that edge
    edge = bar.anchor(root)
    write('design/hyprland.lua', f'''-- Generated from design.json
hl.config({{ general = {{ border_size = {values.get('window_border_width', 2)}, col = {{ active_border = {active}, inactive_border = {inactive} }} }}, decoration = {{ rounding = {values['panel_radius']} }} }})
hl.layer_rule({{ name = "shared-floral-notification-blur", match = {{ namespace = "swaync-.*" }}, blur = true }})
hl.layer_rule({{ name = "floral-popup-motion", match = {{ namespace = "^swaync-notification-window$" }}, animation = "slide {edge['horizontal']}" }})
hl.layer_rule({{ name = "floral-calendar-motion", match = {{ namespace = "^swaync-control-center$" }}, animation = "slide {edge['vertical']}" }})
hl.layer_rule({{ name = "floral-calendar-column-motion", match = {{ namespace = "^dark-floral-calendar-pane$" }}, animation = "slide {edge['vertical']}" }})
hl.layer_rule({{ name = "floral-quick-settings-motion", match = {{ namespace = "^dark-floral-quick-settings$" }}, animation = "slide {edge['horizontal']}" }})
hl.layer_rule({{ name = "floral-bar-motion", match = {{ namespace = "^waybar$" }}, animation = "slide {edge['edge']}" }})
hl.layer_rule({{ name = "floral-quick-settings-blur", match = {{ namespace = "^dark-floral-quick-settings$" }}, blur = true, ignore_alpha = 0.5 }})
hl.layer_rule({{ name = "floral-quick-settings-backdrop", match = {{ namespace = "^dark-floral-quick-settings-backdrop$" }}, no_anim = true }})
hl.layer_rule({{ name = "floral-theme-veil", match = {{ namespace = "^floral-theme-veil$" }}, no_anim = true }})
hl.layer_rule({{ name = "floral-power-menu-blur", match = {{ namespace = "^floral-power-menu$" }}, blur = true }})
hl.layer_rule({{ name = "floral-power-menu-motion", match = {{ namespace = "^floral-power-menu$" }}, animation = "fade" }})
hl.layer_rule({{ name = "floral-switcher-blur", match = {{ namespace = "^floral-switcher$" }}, blur = true }})
hl.layer_rule({{ name = "floral-switcher-motion", match = {{ namespace = "^floral-switcher$" }}, animation = "popin 94%" }})
hl.layer_rule({{ name = "floral-clipboard-blur", match = {{ namespace = "^floral-clipboard$" }}, blur = true }})
hl.layer_rule({{ name = "floral-clipboard-motion", match = {{ namespace = "^floral-clipboard$" }}, animation = "popin 94%" }})
hl.layer_rule({{ name = "floral-welcome-blur", match = {{ namespace = "^floral-welcome$" }}, blur = true }})
hl.layer_rule({{ name = "floral-welcome-motion", match = {{ namespace = "^floral-welcome$" }}, animation = "popin 90%" }})
hl.layer_rule({{ name = "floral-emoji-blur", match = {{ namespace = "^floral-emoji$" }}, blur = true }})
hl.layer_rule({{ name = "floral-emoji-motion", match = {{ namespace = "^floral-emoji$" }}, animation = "popin 94%" }})
hl.layer_rule({{ name = "floral-calculator-blur", match = {{ namespace = "^floral-calculator$" }}, blur = true }})
hl.layer_rule({{ name = "floral-calculator-motion", match = {{ namespace = "^floral-calculator$" }}, animation = "popin 94%" }})
hl.layer_rule({{ name = "floral-theme-card", match = {{ namespace = "^floral-theme-card$" }}, animation = "popin 90%" }})
''')
    # Only the old single-file hyprland.lua carries this tail; the modular layout
    # (hypr/floral.lua) loads the design file itself.
    hypr = root / 'hypr/hyprland.lua'
    marker = '-- Shared desktop design'
    if hypr.is_file() and marker in hypr.read_text():
        personal = '''
-- Personal overrides run last and are never generated or tracked.
local personal_file = home .. "/.config/hypr/local.lua"
local personal_handle = io.open(personal_file, "r")
if personal_handle then
    personal_handle:close()
    local ok, err = pcall(dofile, personal_file)
    if not ok then io.stderr:write("Floral personal overrides: " .. tostring(err) .. "\\n") end
end

-- Battery saver (tracked, see hypr/power.lua) goes last so it can switch effects off.
local power_ok, power_err = pcall(dofile, home .. "/.config/hypr/power.lua")
if not power_ok then io.stderr:write("Floral battery saver: " .. tostring(power_err) .. "\\n") end
'''
        write('hypr/hyprland.lua', hypr.read_text().split(marker)[0].rstrip() + '\n\n' + marker + '\ndofile(' + json.dumps(str(design / 'hyprland.lua')) + ')\n' + personal)

    if live:
        for key, value in [('font-name', f'{values["font"]} {values["font_points"]}'), ('icon-theme', values['icon_theme']), ('color-scheme', 'prefer-dark')]:
            command('gsettings', 'set', 'org.gnome.desktop.interface', key, value)
        command('gsettings', 'set', 'org.gnome.desktop.interface', 'gtk-theme', 'adw-gtk3')
        command('gsettings', 'set', 'org.gnome.desktop.interface', 'gtk-theme', 'adw-gtk3-dark')
        command('systemctl', '--user', 'set-environment', 'QT_QPA_PLATFORMTHEME=qt5ct')
        command('hyprctl', 'eval', 'hl.env("QT_QPA_PLATFORMTHEME", "qt5ct"); dofile(' + json.dumps(str(design / 'hyprland.lua')) + ')')
        command('swaync-client', '-rs')
        # Waybar reloads its style in place (SIGUSR2) so the bar never blinks away.
        command('systemctl', '--user', 'reload-or-restart', 'waybar')
        command('systemctl', '--user', 'restart', 'osd-server')
        command('systemctl', '--user', 'try-restart', 'floral-widgets')  # new colors; the widgets rise again
        # The launcher reloads its colors itself; a restart picks up new sizes and speeds.
        command('systemctl', '--user', 'try-restart', 'floral-launcher', 'nwg-drawer')
        command('systemctl', '--user', 'try-restart', 'nwg-dock.service')
        command('pkill', '-USR1', '-x', 'kitty')
    print('Applied shared design:', theme or tokens['name'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--no-reload', action='store_true', help='Write configuration without restarting desktop components')
    args = parser.parse_args()
    apply(live=not args.no_reload)
