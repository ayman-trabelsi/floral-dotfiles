"""Settings › Home: a greeting with the wallpaper and theme, then one tile per page."""
import getpass
import json
from pathlib import Path
import re
import socket
import subprocess

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Gdk, GdkPixbuf, GLib, Pango
from backend import run
from system_pages import CONFIG, THEMES, current_theme, battery, palette
from floral_paths import REPO

IMAGE_TYPES = ('.jpg', '.jpeg', '.png', '.webp')


def _quiet(read, default=None):
    try:
        return read()
    except Exception:
        return default


def wallpaper(theme=None):
    """The image on the desktop now, else the theme's own wallpaper, else ''."""
    conf = CONFIG / 'hypr/hyprpaper.conf'
    text = _quiet(conf.read_text, '')
    match = re.search(r'(?m)^\s*(?:path\s*=|wallpaper\s*=\s*[^,]*,)\s*(.+?)\s*$', text)
    if match:
        path = Path(match[1].split(',')[0].strip()).expanduser()
        if path.is_file():
            return str(path)
    if theme:
        for suffix in IMAGE_TYPES:
            path = CONFIG / 'wallpapers' / (theme['slug'] + suffix)
            if path.is_file():
                return str(path)
    return ''


def greeting(hour):
    return 'Good morning' if 5 <= hour < 12 else 'Good afternoon' if 12 <= hour < 18 else 'Good evening'


def wifi_state():
    if _quiet(lambda: run('nmcli', 'radio', 'wifi'), '') != 'enabled':
        return 'Off'
    for line in _quiet(lambda: run('nmcli', '-t', '-f', 'IN-USE,SSID,SIGNAL,SECURITY', 'device', 'wifi', 'list'), '').splitlines():
        if line.startswith('*:'):
            return line.split(':')[1].replace('\\', '') or 'Connected'
    return 'Not connected'


def volume_state():
    output = _quiet(lambda: run('wpctl', 'get-volume', '@DEFAULT_AUDIO_SINK@'), '')
    match = re.search(r'Volume: ([\d.]+)', output)
    if not match:
        return 'No output'
    return 'Muted' if 'MUTED' in output else f'{round(float(match[1]) * 100)}%'


def display_state():
    monitors = _quiet(lambda: json.loads(run('hyprctl', 'monitors', '-j')), [])
    if not monitors:
        return 'Unknown'
    if len(monitors) > 1:
        return f'{len(monitors)} displays'
    m = monitors[0]
    return f"{m['width']}×{m['height']} · {round(m.get('refreshRate', 60))} Hz"


def version_state():
    version = _quiet(lambda: (REPO / 'VERSION').read_text().strip(), '')
    return ('Floral ' + version) if version else 'Floral'


def read_home(bt=None):
    theme = current_theme()
    data = dict(user=getpass.getuser().capitalize(), device=socket.gethostname(), theme=theme,
                wallpaper=wallpaper(theme), colors=palette(theme['slug']) if theme else {},
                hour=GLib.DateTime.new_now_local().get_hour())
    power = battery()
    profile = _quiet(lambda: run('powerprofilesctl', 'get'), '')
    data['tiles'] = [
        ('Wi-Fi & network', 'Wi-Fi', wifi_state()),
        ('Bluetooth', 'Bluetooth', _bluetooth_state(bt)),
        ('Sound', 'Volume', volume_state()),
        ('Displays', 'Display', display_state()),
        ('Power & battery', 'Battery' if power else 'Power mode',
         f"{power['level']} · {power['detail']}" if power else (profile.replace('-', ' ').capitalize() or 'Plugged in')),
        ('Notifications', 'Do not disturb',
         'On' if _quiet(lambda: run('swaync-client', '-D'), '') == 'true' else 'Off'),
        ('Appearance', 'Theme', theme['name'] if theme else 'Custom palette'),
        ('About & updates', 'Version', version_state()),
    ]
    return data


def _bluetooth_state(bt):
    if bt is None:
        return 'Unavailable'
    state = _quiet(bt.snapshot)
    if not state or not state.get('adapter'):
        return 'No adapter'
    if not state['adapter']['powered']:
        return 'Off'
    connected = [d['name'] for d in state['devices'] if d['connected']]
    if not connected:
        return 'On · nothing connected'
    return connected[0] if len(connected) == 1 else f'{len(connected)} devices'


class HomePage:
    def build_home(self, d):
        hero = Gtk.Box(spacing=20)
        hero.get_style_context().add_class('home-hero')
        hero.get_style_context().add_class('rise-0')
        picture = Gtk.DrawingArea()
        picture.set_size_request(232, 132)
        picture.get_style_context().add_class('home-wallpaper')
        pixbuf = _quiet(lambda: GdkPixbuf.Pixbuf.new_from_file_at_scale(d['wallpaper'], 464, -1, True)) if d['wallpaper'] else None
        picture.connect('draw', self.draw_wallpaper, pixbuf)
        hero.pack_start(picture, False, False, 0)
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        text.set_valign(Gtk.Align.CENTER)
        hello = Gtk.Label(label=f"{greeting(d['hour'])}, {d['user']}", xalign=0)
        hello.set_ellipsize(Pango.EllipsizeMode.END)
        hello.get_style_context().add_class('home-greeting')
        text.pack_start(hello, False, False, 0)
        theme = d['theme']['name'] if d['theme'] else 'Custom palette'
        about = Gtk.Label(label=f"{d['device']} · {theme} theme", xalign=0)
        about.get_style_context().add_class('muted')
        text.pack_start(about, False, False, 0)
        swatches = Gtk.Box(spacing=6)
        swatches.get_style_context().add_class('home-swatches')
        for key in ('bg', 'surface', 'overlay', 'accent1', 'accent2', 'accent3'):
            if d['colors'].get(key):
                swatch = Gtk.DrawingArea()
                swatch.set_size_request(18, 18)
                swatch.set_tooltip_text(f"{key} {d['colors'][key]}")
                swatch.connect('draw', self.draw_swatch, d['colors'][key])
                swatches.pack_start(swatch, False, False, 0)
        text.pack_start(swatches, False, False, 4)
        actions = Gtk.Box(spacing=8)
        change = Gtk.Button(label='Change theme')
        change.get_style_context().add_class('suggested-action')
        change.connect('clicked', lambda *_: self.select('Appearance'))
        actions.pack_start(change, False, False, 0)
        updates = Gtk.Button(label='Updates')
        updates.connect('clicked', lambda *_: self.select('About & updates'))
        actions.pack_start(updates, False, False, 0)
        text.pack_start(actions, False, False, 0)
        hero.pack_start(text, True, True, 0)
        self.content.pack_start(hero, False, False, 0)

        heading = Gtk.Label(label='At a glance', xalign=0)
        heading.get_style_context().add_class('section')
        heading.get_style_context().add_class('rise-1')
        self.content.pack_start(heading, False, False, 0)
        grid = Gtk.FlowBox()
        grid.set_selection_mode(Gtk.SelectionMode.NONE)
        grid.set_homogeneous(True)
        grid.set_min_children_per_line(2)
        grid.set_max_children_per_line(4)
        grid.set_column_spacing(12)
        grid.set_row_spacing(12)
        grid.get_style_context().add_class('home-tiles')
        from catalog import PAGE_ICONS
        for index, (page, title, value) in enumerate(d['tiles']):
            tile = Gtk.Button()
            tile.get_style_context().add_class('home-tile')
            tile.get_style_context().add_class(f'rise-{min(index // 4 + 1, 5)}')
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            icon = Gtk.Box()
            icon.set_halign(Gtk.Align.START)
            icon.get_style_context().add_class('home-tile-icon')
            image = Gtk.Image.new_from_icon_name(PAGE_ICONS[page], Gtk.IconSize.MENU)
            image.set_pixel_size(16)
            icon.pack_start(image, True, True, 0)
            box.pack_start(icon, False, False, 0)
            caption = Gtk.Label(label=title, xalign=0)
            caption.get_style_context().add_class('muted')
            box.pack_start(caption, False, False, 0)
            label = Gtk.Label(label=value, xalign=0)
            label.set_ellipsize(Pango.EllipsizeMode.END)
            label.get_style_context().add_class('home-tile-value')
            box.pack_start(label, False, False, 0)
            tile.add(box)
            tile.set_tooltip_text('Open ' + page)
            tile.get_accessible().set_name(f'{title}: {value}. Open {page}')
            tile.connect('clicked', lambda _, p=page: self.select(p))
            grid.add(tile)
        self.content.pack_start(grid, False, False, 0)
        self.row_controls.setdefault('Home', grid)

    @staticmethod
    def rounded(cr, width, height, radius):
        from math import pi
        cr.new_sub_path()
        cr.arc(width - radius, radius, radius, -pi / 2, 0)
        cr.arc(width - radius, height - radius, radius, 0, pi / 2)
        cr.arc(radius, height - radius, radius, pi / 2, pi)
        cr.arc(radius, radius, radius, pi, 3 * pi / 2)
        cr.close_path()

    def draw_wallpaper(self, area, cr, pixbuf):
        width, height = area.get_allocated_width(), area.get_allocated_height()
        radius = area.get_style_context().get_property('border-radius', Gtk.StateFlags.NORMAL) or 12
        self.rounded(cr, width, height, radius)
        cr.clip()
        if pixbuf is None:
            color = area.get_style_context().get_background_color(Gtk.StateFlags.NORMAL)
            cr.set_source_rgba(color.red, color.green, color.blue, max(color.alpha, 1))
            cr.paint()
            return
        scale = max(width / pixbuf.get_width(), height / pixbuf.get_height())
        cr.translate((width - pixbuf.get_width() * scale) / 2, (height - pixbuf.get_height() * scale) / 2)
        cr.scale(scale, scale)
        Gdk.cairo_set_source_pixbuf(cr, pixbuf, 0, 0)
        cr.paint()

    def draw_swatch(self, area, cr, color):
        rgba = Gdk.RGBA()
        rgba.parse(color)
        size = min(area.get_allocated_width(), area.get_allocated_height())
        self.rounded(cr, size, size, size / 2)
        cr.set_source_rgba(rgba.red, rgba.green, rgba.blue, 1)
        cr.fill_preserve()
        cr.set_source_rgba(1, 1, 1, 0.18)
        cr.set_line_width(1)
        cr.stroke()
