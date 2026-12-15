"""Floral's entries in the Files (Thunar) right-click menu.

Thunar keeps custom actions in Thunar/uca.xml. Floral adds its own once (on install and
through a `floral update` migration) and leaves the rest of the file alone, so actions
you made yourself stay, and one you remove in Edit › Configure custom actions stays
removed. When there is no uca.xml yet, Thunar's own default file is copied first so its
"Open Terminal Here" is kept.
"""
from pathlib import Path
import shlex
from xml.sax.saxutils import escape

SYSTEM_DEFAULTS = Path('/etc/xdg/Thunar/uca.xml')
EMPTY = '<?xml version="1.0" encoding="UTF-8"?>\n<actions>\n</actions>\n'
TYPES = ('directories', 'audio-files', 'image-files', 'other-files', 'text-files', 'video-files')


def compress_action(root):
    script = Path(root) / 'desktop/compress.py'
    command = f'python3 {shlex.quote(str(script))} %F'
    types = ''.join(f'\t<{kind}/>\n' for kind in TYPES)
    return ('<action>\n'
            '\t<icon>package-x-generic</icon>\n'
            '\t<name>Compress</name>\n'
            '\t<submenu></submenu>\n'
            '\t<unique-id>floral-compress</unique-id>\n'
            f'\t<command>{escape(command)}</command>\n'
            '\t<description>Make a .zip of the selected files and folders</description>\n'
            '\t<range></range>\n'
            '\t<patterns>*</patterns>\n'
            f'{types}'
            '</action>\n')


def add(root, system_defaults=SYSTEM_DEFAULTS):
    """Add the Compress action to <root>/Thunar/uca.xml unless it is there. True if added."""
    path = Path(root) / 'Thunar/uca.xml'
    if path.is_symlink():
        raise ValueError(f'Refusing to write through a symlink: {path}')
    if path.is_file():
        text = path.read_text()
    else:
        try:
            text = Path(system_defaults).read_text()
        except OSError:
            text = EMPTY
    if '<unique-id>floral-compress</unique-id>' in text:
        return False
    end = text.rfind('</actions>')
    if end < 0:
        if text.strip():
            return False  # not a file we understand; leave it as it is
        text, end = EMPTY, EMPTY.rfind('</actions>')
    text = text[:end] + compress_action(root) + text[end:]
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name('.uca.xml.floral')
    temporary.write_text(text)
    temporary.replace(path)
    return True
