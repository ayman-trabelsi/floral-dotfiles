#!/usr/bin/env python3
"""Make your own Floral theme: a wallpaper, a dark palette and a few looks, saved as a
normal theme folder (themes/<slug>/) that Git ignores and updates never touch.

    theme_maker.py list
    floral theme new | floral theme edit SLUG   the step-by-step maker in the gallery
    theme_maker.py new NAME [--wallpaper IMG] [--accent #RRGGBB] [--layout L] [--corners C] [--apply]
    theme_maker.py export SLUG [FILE]      one .floraltheme file to share
    theme_maker.py import FILE [--apply]   only known files are read; nothing in it runs
    theme_maker.py delete SLUG             your own themes only

The palette comes from the wallpaper (the same code as the Adaptive theme) or is built
around an accent you pick, and always meets the contrast targets the shipped themes do.
"""
import argparse
import colorsys
import json
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'design'))
import adaptive  # noqa: E402

SHIPPED = ('dark-floral', 'sportcar', 'matte-black', 'hearth', 'adaptive')
KEYS = adaptive.KEYS
HEX = re.compile(r'#[0-9a-fA-F]{6}')
IMAGE_TYPES = ('png', 'jpg', 'jpeg', 'webp')
SUFFIX = '.floraltheme'
# What a theme may set besides colors: corners, font, the lock screen song, the terminal
# picture, which desktop widgets show and the bar layout. Each is optional.
CORNERS = {'sharp': (4, 6, 4), 'soft': (12, 10, 14), 'round': (18, 14, 22)}  # panel, control, tile
TERMINAL = {'logo': '', 'small': 'arch_small', 'wallpaper': 'wallpaper', 'none': 'none'}
TERMINAL_LABELS = {'logo': 'Arch logo', 'small': 'Small Arch logo', 'wallpaper': 'The wallpaper', 'none': 'No picture'}
WIDGETS = ('clock', 'weather', 'music', 'system', 'note')
FONT_NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9 ._-]{0,47}')
LIMIT = 40 * 1024 * 1024  # bytes: the largest wallpaper an imported theme may carry
# The same targets as .github/scripts/check-contrast.py.
RULES = [('fg', ('bg', 'surface', 'overlay'), 7.0), ('muted', ('bg', 'surface'), 4.5)] + [
    (name, ('bg', 'surface'), 3.0) for name in ('accent1', 'accent2', 'accent3', 'accent4', 'warn', 'error')]
LABELS = {'bg': 'Background', 'fg': 'Text', 'surface': 'Panels', 'overlay': 'Lines', 'muted': 'Quiet text',
          'accent1': 'Accent', 'accent2': 'Accent light', 'accent3': 'Second color', 'accent4': 'Accent deep',
          'warn': 'Warning', 'error': 'Error'}


class ThemeError(ValueError):
    pass


def slugify(name):
    slug = re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')[:40].strip('-')
    if not slug:
        raise ThemeError('Give the theme a name with at least one letter or number.')
    return slug


def from_wallpaper(image):
    """The palette the Adaptive theme would make from this picture."""
    return adaptive.palette(adaptive.load_pixels(str(image)) if image else [])


def from_accent(accent, second=None):
    """A dark palette built around a color you picked (and an optional second color)."""
    if not HEX.fullmatch(accent or ''):
        raise ThemeError('An accent is a color like #d98279.')
    hue, _, saturation = colorsys.rgb_to_hls(*adaptive.from_hex(accent))
    peaks = [(hue * 360, 1.0, saturation)]
    if second and HEX.fullmatch(second):
        h2, _, s2 = colorsys.rgb_to_hls(*adaptive.from_hex(second))
        peaks.append((h2 * 360, 0.5, s2))
    return adaptive.palette_from_peaks(peaks)


def problems(colors):
    """Contrast problems as readable sentences; an empty list means the palette passes."""
    found = []
    missing = [key for key in KEYS if not HEX.fullmatch(colors.get(key, ''))]
    if missing:
        return [f'{LABELS[key]} is not a color.' for key in missing]
    if adaptive.luminance(colors['bg']) > 0.05:
        found.append('Floral themes are dark: pick a darker background.')
    for name, backgrounds, minimum in RULES:
        for background in backgrounds:
            ratio = adaptive.contrast(colors[name], colors[background])
            if ratio < minimum:
                found.append(f'{LABELS[name]} is hard to read on {LABELS[background].lower()} '
                             f'({ratio:.1f}:1, needs {minimum:g}:1).')
    return found


def fix(colors):
    """Lift each text and accent color just enough to pass; the background stays."""
    fixed = dict(colors)
    for name, backgrounds, minimum in RULES:
        hue, lightness, saturation = colorsys.rgb_to_hls(*adaptive.from_hex(fixed[name]))
        if min(adaptive.contrast(fixed[name], fixed[b]) for b in backgrounds) < minimum:
            fixed[name] = adaptive.readable(hue * 360, saturation, lightness,
                                            tuple(fixed[b] for b in backgrounds), minimum)
    return fixed


def colors_conf(name, colors, description=''):
    head = [f'# {name}: made with the Floral theme maker.']
    if description:
        head.append(f'# {description}')
    return '\n'.join(head + [''] + [f'{key}={colors[key]}' for key in KEYS]) + '\n'


def kitty_conf(name, colors):
    text = adaptive.kitty(colors)
    return text.replace('## name: Adaptive', f'## name: {name}').replace(
        '## blurb: Generated from the wallpaper by design/adaptive.py', '## blurb: Made with the Floral theme maker')


def read_colors(text):
    colors = {}
    for line in text.splitlines():
        key, sep, value = line.partition('=')
        if sep and key.strip() in KEYS and HEX.fullmatch(value.strip()):
            colors[key.strip()] = value.strip().lower()
    return colors


def theme_json(name, slug, colors, description='', layout=None, corners=None, font=None, lock_song=None,
               terminal=None, widgets=None, wallpaper_name=''):
    data = {'name': name, 'slug': slug, 'mode': 'dark', 'accent': colors['accent1'],
            'description': description or 'Made with the Floral theme maker.', 'personal': True}
    if layout:
        data['bar_layout'] = layout
    design = {}
    if corners:
        panel, control, tile = CORNERS[corners]
        design.update(panel_radius=panel, control_radius=control, tile_radius=tile)
    if font:
        design['font'] = font
    if lock_song is not None:
        design['lock_now_playing'] = bool(lock_song)
    if design:
        data['design'] = design
    if terminal and TERMINAL[terminal]:
        data['terminal_image'] = wallpaper_name if terminal == 'wallpaper' else TERMINAL[terminal]
    if widgets is not None:
        data['widgets'] = {name: bool(widgets.get(name)) for name in WIDGETS}
    return data


def options(meta):
    """The maker's choices read back from a theme.json (for editing and importing)."""
    design = meta.get('design') if isinstance(meta.get('design'), dict) else {}
    corners = next((key for key, (panel, _, _) in CORNERS.items() if design.get('panel_radius') == panel), None)
    font = design.get('font') if isinstance(design.get('font'), str) and FONT_NAME.fullmatch(design['font']) else None
    lock_song = design.get('lock_now_playing') if type(design.get('lock_now_playing')) is bool else None
    image = meta.get('terminal_image')
    terminal = None
    if isinstance(image, str):
        terminal = next((key for key, value in TERMINAL.items() if value and value == image), None)
        if terminal is None and image.startswith('wallpaper.'):
            terminal = 'wallpaper'
    widgets = meta.get('widgets') if isinstance(meta.get('widgets'), dict) else None
    if widgets is not None:
        widgets = {name: bool(widgets.get(name)) for name in WIDGETS}
    layout = meta.get('bar_layout') if isinstance(meta.get('bar_layout'), str) else None
    return dict(corners=corners, font=font, lock_song=lock_song, terminal=terminal, widgets=widgets, layout=layout)


def load(root, slug):
    """One of your themes as the maker sees it, to change it."""
    if slug in SHIPPED or slug not in personal(root):
        raise ThemeError(f'{slug} is not one of your own themes.')
    folder = Path(root) / 'themes' / slug
    try:
        meta = json.loads((folder / 'theme.json').read_text())
    except ValueError:
        raise ThemeError('theme.json is not valid.')
    colors = read_colors((folder / 'colors.conf').read_text())
    wallpaper = next((folder / f'wallpaper.{s}' for s in IMAGE_TYPES if (folder / f'wallpaper.{s}').is_file()), None)
    return dict(slug=slug, name=str(meta.get('name') or slug), description=str(meta.get('description') or ''),
                colors=colors, wallpaper=str(wallpaper) if wallpaper else None, **options(meta))


def personal(root):
    """Your own themes: every folder that is not shipped."""
    folder = Path(root) / 'themes'
    if not folder.is_dir():
        return []
    return sorted(path.name for path in folder.iterdir()
                  if path.is_dir() and path.name not in SHIPPED and (path / 'theme.json').is_file())


def theme_files(root):
    """Every file that makes up your own themes, relative to root: metadata, palette, terminal
    colors and a supported wallpaper. Themes in a linked folder are left out (backups never
    follow links). Recovery archives use this so a restore brings each theme back whole."""
    names = []
    for slug in personal(root):
        folder = Path(root) / 'themes' / slug
        if folder.is_symlink():
            continue
        for name in ('theme.json', 'colors.conf', 'kitty.conf'):
            if (folder / name).is_file() or (folder / name).is_symlink():
                names.append(f'themes/{slug}/{name}')
        names += [f'themes/{slug}/{p.name}' for p in sorted(folder.glob('wallpaper.*'))
                  if p.suffix.lower().lstrip('.') in IMAGE_TYPES and (p.is_file() or p.is_symlink())]
    return names


def free_slug(root, slug):
    """slug, or slug-2, slug-3... when a theme (shipped or yours) already has it."""
    themes = Path(root) / 'themes'
    candidate, number = slug, 2
    while candidate in SHIPPED or (themes / candidate).exists():
        candidate, number = f'{slug}-{number}', number + 1
    return candidate


def create(root, name, colors, wallpaper=None, description='', layout=None, corners=None, replace=False,
           font=None, lock_song=None, terminal=None, widgets=None, slug=None):
    """Write themes/<slug>/ and return its slug. With slug (one of your themes), change it."""
    issues = problems(colors)
    if issues:
        raise ThemeError(' '.join(issues))
    if layout is not None:
        sys.path.insert(0, str(HERE))
        import bar
        if layout not in bar.LAYOUTS:
            raise ThemeError(f'Bar layout must be one of: {", ".join(bar.LAYOUTS)}')
    if corners is not None and corners not in CORNERS:
        raise ThemeError(f'Corners must be one of: {", ".join(CORNERS)}')
    if font is not None and not FONT_NAME.fullmatch(font):
        raise ThemeError('A font is a name like Inter or Noto Sans.')
    if terminal is not None and terminal not in TERMINAL:
        raise ThemeError(f'Terminal picture must be one of: {", ".join(TERMINAL)}')
    if slug is not None:
        if slug in SHIPPED or slug not in personal(root):
            raise ThemeError(f'{slug} is not one of your own themes.')
        folder = Path(root) / 'themes' / slug
    else:
        slug = slugify(name)
        if slug in SHIPPED:
            raise ThemeError(f'“{name}” is the name of a shipped theme; pick another.')
        folder = Path(root) / 'themes' / slug
        if folder.exists() and not replace:
            slug = free_slug(root, slug)
            folder = folder.with_name(slug)
    folder.mkdir(parents=True, exist_ok=True)
    if wallpaper:
        source = Path(wallpaper).expanduser()
        suffix = source.suffix.lower().lstrip('.')
        if suffix not in IMAGE_TYPES or not source.is_file():
            raise ThemeError('The wallpaper must be a PNG, JPEG or WebP picture.')
        target = folder / f'wallpaper.{suffix}'
        if source.resolve() != target.resolve():
            for old in folder.glob('wallpaper.*'):
                old.unlink()
            shutil.copyfile(source, target)
    picture = next((p.name for p in sorted(folder.glob('wallpaper.*')) if p.suffix.lstrip('.') in IMAGE_TYPES), '')
    if terminal == 'wallpaper' and not picture:
        terminal = None  # nothing to show yet
    (folder / 'theme.json').write_text(json.dumps(
        theme_json(name, slug, colors, description, layout, corners, font, lock_song, terminal, widgets, picture),
        indent=2, ensure_ascii=False) + '\n')
    (folder / 'colors.conf').write_text(colors_conf(name, colors, description))
    (folder / 'kitty.conf').write_text(kitty_conf(name, colors))
    return slug


def delete(root, slug):
    if slug in SHIPPED or slug not in personal(root):
        raise ThemeError(f'{slug} is not one of your own themes.')
    current = Path(root) / 'themes/.current'
    if current.is_file() and current.read_text().strip() == slug:
        raise ThemeError('Switch to another theme before deleting this one.')
    shutil.rmtree(Path(root) / 'themes' / slug)


def export(root, slug, target=None):
    """Pack a theme into one .floraltheme file (a zip of its known files)."""
    folder = Path(root) / 'themes' / slug
    if not (folder / 'theme.json').is_file():
        raise ThemeError(f'No theme called {slug}.')
    target = Path(target).expanduser() if target else Path.home() / f'{slug}{SUFFIX}'
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as archive:
        for name in ('theme.json', 'colors.conf', 'kitty.conf'):
            if (folder / name).is_file():
                archive.write(folder / name, name)
        for suffix in IMAGE_TYPES:
            picture = folder / f'wallpaper.{suffix}'
            if picture.is_file():
                archive.write(picture, picture.name, zipfile.ZIP_STORED)
                break
    return target


def import_theme(root, path):
    """Read a .floraltheme: only theme.json, colors.conf and one wallpaper are used, every
    value is checked, and nothing in the file is run. Returns the new slug."""
    try:
        archive = zipfile.ZipFile(path)
    except (OSError, zipfile.BadZipFile) as error:
        raise ThemeError(f'Not a theme file: {error}')
    with archive:
        names = {info.filename: info for info in archive.infolist()}
        if 'theme.json' not in names or 'colors.conf' not in names:
            raise ThemeError('The file has no theme.json and colors.conf.')
        for small in ('theme.json', 'colors.conf'):
            if names[small].file_size > 64 * 1024:
                raise ThemeError(f'{small} is too large.')
        try:
            meta = json.loads(archive.read('theme.json'))
        except ValueError:
            raise ThemeError('theme.json is not valid.')
        colors = read_colors(archive.read('colors.conf').decode('utf-8', 'replace'))
        picture = next((names[f'wallpaper.{s}'] for s in IMAGE_TYPES if f'wallpaper.{s}' in names), None)
        if picture and picture.file_size > LIMIT:
            raise ThemeError('The wallpaper is larger than 40 MB.')
        if not isinstance(meta, dict) or meta.get('mode', 'dark') != 'dark':
            raise ThemeError('Floral themes are dark only.')
        name = str(meta.get('name') or 'Imported theme')[:60]
        description = str(meta.get('description') or '')[:200]
        chosen = options(meta)
        layout = chosen['layout']
        staged = None
        if picture:
            import tempfile
            staged = Path(tempfile.mkdtemp()) / picture.filename
            with archive.open(picture) as source, open(staged, 'wb') as out:
                shutil.copyfileobj(source, out)
        try:
            if layout:
                sys.path.insert(0, str(HERE))
                import bar
                layout = layout if layout in bar.LAYOUTS else None
            return create(root, name if slugify(name) not in SHIPPED else name + ' (imported)', colors,
                          staged, description, layout, chosen['corners'], font=chosen['font'],
                          lock_song=chosen['lock_song'], terminal=chosen['terminal'], widgets=chosen['widgets'])
        finally:
            if staged:
                shutil.rmtree(staged.parent, ignore_errors=True)


def switch(root, slug):
    """Apply the theme with the normal theme switch (veil, card and all)."""
    subprocess.run([str(Path(root) / 'themes/theme-switch'), slug], check=False)


def main(argv):
    root = HERE.parent
    parser = argparse.ArgumentParser(prog='floral theme', description=__doc__.split('\n\n')[0])
    commands = parser.add_subparsers(dest='command')
    commands.add_parser('list')
    new = commands.add_parser('new')
    new.add_argument('name')
    new.add_argument('--wallpaper')
    new.add_argument('--accent')
    new.add_argument('--description', default='')
    new.add_argument('--layout')
    new.add_argument('--corners', choices=tuple(CORNERS))
    new.add_argument('--apply', action='store_true')
    out = commands.add_parser('export')
    out.add_argument('slug')
    out.add_argument('file', nargs='?')
    imported = commands.add_parser('import')
    imported.add_argument('file')
    imported.add_argument('--apply', action='store_true')
    gone = commands.add_parser('delete')
    gone.add_argument('slug')
    args = parser.parse_args(argv)
    try:
        if args.command in (None, 'list'):
            mine = personal(root)
            print('Your themes:', ', '.join(mine) if mine else 'none yet (floral theme new NAME, or the gallery)')
        elif args.command == 'new':
            colors = from_accent(args.accent) if args.accent else from_wallpaper(args.wallpaper)
            slug = create(root, args.name, fix(colors), args.wallpaper, args.description, args.layout, args.corners)
            print(f'Theme saved: themes/{slug}')
            if args.apply:
                switch(root, slug)
        elif args.command == 'export':
            print('Saved', export(root, args.slug, args.file))
        elif args.command == 'import':
            slug = import_theme(root, args.file)
            print(f'Theme added: themes/{slug}')
            if args.apply:
                switch(root, slug)
        elif args.command == 'delete':
            delete(root, args.slug)
            print('Deleted', args.slug)
    except ThemeError as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
