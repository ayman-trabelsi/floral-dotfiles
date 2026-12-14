#!/usr/bin/env python3
"""Waybar music module: event-driven via `playerctl --follow` (no polling).

Follows playerctld, which tracks the most recently active player.
Prints one JSON line per change: player icon (or pause icon), title, dimmed artist.
"""
import html
import json
import subprocess
import sys
import time

SEP = "\x1f"
FMT = SEP.join(["{{status}}", "{{title}}", "{{artist}}", "{{mpris:trackid}}"])
ICONS = {"spotify": "", "firefox": "\U000f0239", "chromium": "", "zen": "\U000f0239"}
NOTE, PAUSE = "\U000f0386", "\U000f03e4"


def cut(s, n):
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def render(line):
    parts = line.rstrip("\n").split(SEP)
    if len(parts) < 4 or parts[0] not in ("Playing", "Paused"):
        return {"text": "", "class": "Stopped", "tooltip": ""}
    status, title, artist, trackid = parts[:4]
    player = next((k for k in ICONS if k in trackid.lower()), None)
    icon = ICONS.get(player, NOTE) if status == "Playing" else PAUSE
    t, a = html.escape(cut(title or "Unknown", 28)), html.escape(cut(artist, 18))
    text = f"{icon}  {t}" + (f"  <span alpha='60%'>{a}</span>" if a else "")
    tooltip = f"<b>{html.escape(title)}</b>\n{html.escape(artist)}\n\n" \
              "Click: play/pause · Scroll: next/previous · Right-click: open Spotify"
    return {"text": text, "class": status, "tooltip": tooltip}


def main():
    while True:
        proc = subprocess.Popen(
            ["playerctl", "-p", "playerctld", "metadata", "--follow", "--format", FMT],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        for line in proc.stdout:
            print(json.dumps(render(line)), flush=True)
        # playerctld went away: hide the module and retry
        print(json.dumps(render("")), flush=True)
        time.sleep(3)


if __name__ == "__main__":
    try:
        main()
    except (BrokenPipeError, KeyboardInterrupt):
        sys.exit(0)
