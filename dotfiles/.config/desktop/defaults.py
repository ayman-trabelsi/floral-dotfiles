"""Seed live application settings without replacing existing personal files."""
from pathlib import Path
import struct
import zlib

from floral_paths import floral_link


def seed_defaults(root):
    root = Path(root).resolve()
    source = root / 'desktop/defaults'
    created = []
    for template in sorted(source.rglob('*')):
        if not template.is_file():
            continue
        relative = template.relative_to(source)
        target = root / relative
        if any(parent.is_symlink() and not floral_link(parent, root) for parent in (target, *target.parents)
               if parent != root and root in parent.parents):
            raise ValueError(f'Refusing a symlink in defaults destination: {relative}')
        if target.exists():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        # Exclusive creation preserves a file created by another process meanwhile.
        try:
            with target.open('xb') as stream, template.open('rb') as original:
                data = original.read()
                if b'@HOME@' in data:
                    data = data.replace(b'@HOME@', str(root.parent).encode())
                stream.write(data)
        except FileExistsError:
            continue
        created.append(str(relative))
    if 'waybar/config' in created:
        import waybar_config
        waybar_config.update_file(root)  # this machine's CPU temperature sensor
    # Generate a plain, non-personal wallpaper locally; never replace existing art.
    wallpaper = root / 'themes/default/wallpaper.png'
    if not wallpaper.exists():
        if wallpaper.is_symlink() or any(p.is_symlink() and not floral_link(p, root)
                                         for p in wallpaper.parents if p != root and root in p.parents):
            raise ValueError('Refusing a symlink in default wallpaper destination')
        wallpaper.parent.mkdir(parents=True, exist_ok=True)
        def chunk(kind, data):
            return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))
        png = b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 1, 1, 8, 2, 0, 0, 0))
        png += chunk(b'IDAT', zlib.compress(b'\x00\x1a\x14\x14')) + chunk(b'IEND', b'')
        try:
            with wallpaper.open('xb') as stream:
                stream.write(png)
        except FileExistsError:
            pass
    return created
