"""Hide system autostart entries that duplicate Floral's systemd user units.

uwsm runs /etc/xdg/autostart at login. nm-applet and several polkit agents ship
entries there, so they started a second copy next to nm-applet.service and
hyprpolkitagent.service (the agent that registers first wins; the other crashes).
A same-named file with Hidden=true in ~/.config/autostart hides an entry for this
user only. Existing user files are never replaced.
"""
from pathlib import Path

DUPLICATES = ('nm-applet.desktop', 'polkit-kde-authentication-agent-1.desktop',
              'polkit-gnome-authentication-agent-1.desktop', 'polkit-mate-authentication-agent-1.desktop',
              'lxqt-policykit-agent.desktop', 'lxpolkit.desktop', 'xfce-polkit.desktop')
HIDDEN = ('[Desktop Entry]\n'
          '# Hidden by Floral: a systemd user unit runs this instead (see desktop/autostart.py).\n'
          'Hidden=true\n')


def hide_duplicates(config, system=Path('/etc/xdg/autostart')):
    created = []
    folder = Path(config) / 'autostart'
    for name in DUPLICATES:
        target = folder / name
        if not (Path(system) / name).is_file() or target.exists() or target.is_symlink():
            continue
        folder.mkdir(parents=True, exist_ok=True)
        target.write_text(HIDDEN)
        created.append(name)
    return created
