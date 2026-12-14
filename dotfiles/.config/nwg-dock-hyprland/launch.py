#!/usr/bin/env python3
"""Launch the hover dock with the shared desktop's icon size and spacing."""
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def bar_offset():
    try:
        import sys
        sys.path.insert(0,str(ROOT.parent/'desktop'))
        import bar
        edge=bar.anchor()
        return edge['offset']-8 if edge['edge']=='bottom' else 0
    except Exception:
        return 0


def command():
    path=ROOT.parent/'design/design.json'
    tokens=json.loads(path.read_text()) if path.exists() else {}
    icon=max(16,min(48,int(tokens.get('dock_icon_size',32))))
    local=ROOT/'.local/bin/nwg-dock-hyprland'
    binary=str(local) if os.access(local,os.X_OK) else '/usr/bin/nwg-dock-hyprland'
    # The dock sits on the bottom edge; with the bar there too, it rises above the bar.
    lift=bar_offset()
    return [binary,'-p','bottom','-a','center','-l','overlay',
            '-d','-hd','100','-i',str(icon),'-mb',str(lift),
            '-ico',str(ROOT/'menu-white.svg'),
            '-c',str(ROOT.parent/'hypr/launcher/launcher.py')]

if __name__=='__main__':
    args=command()
    os.execv(args[0],args)
