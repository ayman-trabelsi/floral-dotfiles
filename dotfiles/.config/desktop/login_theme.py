"""Floral's SDDM login screen (`floral login-theme`): install it once, then it follows the theme.

The theme's QML lives in desktop/sddm/floral and is copied (with sudo) to
/usr/share/sddm/themes/floral. Its theme.conf.user is a link into a `user/` folder you
own, so design/apply.py can rewrite the colors and copy the wallpaper there on every
theme or wallpaper change without asking for a password. The greeter runs as the sddm
user and cannot read your home, which is why the wallpaper is copied rather than linked.
"""
from pathlib import Path
import filecmp
import os
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
SOURCE = HERE / 'sddm/floral'
THEME = Path('/usr/share/sddm/themes/floral')
CONF = Path('/etc/sddm.conf.d/10-floral-theme.conf')
KEYS = ('bg', 'surface', 'overlay', 'fg', 'muted', 'accent1', 'accent2', 'error', 'warn')
IMAGE_TYPES = ('.jpg', '.jpeg', '.png', '.webp')


def user_conf(values, background=''):
    """theme.conf.user text for the active palette, font, corners and wallpaper."""
    lines = ['# Written by design/apply.py from your active Floral theme. Do not edit.', '[General]',
             f'background={background}']
    lines += [f'{key}={values[key]}' for key in KEYS if key in values]
    lines += [f"font={values.get('font', 'Noto Sans')}", f"radius={values.get('panel_radius', 12)}"]
    return '\n'.join(lines) + '\n'


def installed(theme=THEME):
    return (theme / 'Main.qml').is_file() and os.access(theme / 'user', os.W_OK)


def sync(values, wallpaper=None, theme=THEME):
    """Follow the desktop: write colors and copy the wallpaper. False when not installed."""
    if not installed(theme):
        return False
    folder = theme / 'user'
    background = ''
    if wallpaper and Path(wallpaper).is_file() and Path(wallpaper).suffix.lower() in IMAGE_TYPES:
        target = folder / ('background' + Path(wallpaper).suffix.lower())
        if not target.is_file() or not filecmp.cmp(wallpaper, target, shallow=False):
            for old in folder.glob('background.*'):
                old.unlink()
            shutil.copyfile(wallpaper, target)
            target.chmod(0o644)
        background = 'user/' + target.name
    text = user_conf(values, background)
    conf = folder / 'theme.conf.user'
    if not conf.is_file() or conf.read_text() != text:
        conf.write_text(text)
        conf.chmod(0o644)
    return True


def install_steps(user=None, source=SOURCE, theme=THEME, conf=CONF):
    """The sudo commands that install the theme and make SDDM use it."""
    user = user or os.environ.get('USER') or subprocess.run(['id', '-un'], capture_output=True, text=True).stdout.strip()
    files = ' '.join(f'"{source / name}"' for name in ('Main.qml', 'metadata.desktop', 'theme.conf'))
    return [f'sudo install -d -m 755 "{theme}"',
            f'sudo install -m 644 {files} "{theme}/"',
            f'sudo install -d -m 755 -o "{user}" "{theme}/user"',
            f'sudo ln -sfn user/theme.conf.user "{theme}/theme.conf.user"',
            f'sudo install -d -m 755 "{conf.parent}"',
            f"printf '[Theme]\\nCurrent=floral\\n' | sudo install -m 644 /dev/stdin \"{conf}\""]


def remove_steps(theme=THEME, conf=CONF):
    return [f'sudo rm -f "{conf}"', f'sudo rm -rf "{theme}"']


def status(theme=THEME, conf=CONF):
    if not (theme / 'Main.qml').is_file():
        return 'not installed (run: floral login-theme install)'
    if not conf.is_file():
        return 'installed, but SDDM uses another theme'
    if not os.access(theme / 'user', os.W_OK):
        return 'installed, but its colors cannot follow your theme (run: floral login-theme install)'
    if not filecmp.cmp(SOURCE / 'Main.qml', theme / 'Main.qml', shallow=False):
        return 'installed; a newer version is ready (run: floral login-theme install)'
    return 'installed and following your theme'
