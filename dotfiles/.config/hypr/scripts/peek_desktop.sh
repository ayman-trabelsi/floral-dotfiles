#!/usr/bin/env bash
# Peek at the desktop (Super + D): move to an empty workspace so your desktop widgets
# show, and press again to go back to the workspace you were on.
# The workspace to return to is kept in $XDG_RUNTIME_DIR/floral-peek until you go back.
set -u

FLAG="${XDG_RUNTIME_DIR:-/tmp}/floral-peek"

current() { hyprctl -j activeworkspace 2>/dev/null | python3 -c 'import json, sys; print(json.load(sys.stdin)["id"])' 2>/dev/null; }

focus() { hyprctl dispatch "hl.dsp.focus({ workspace = $1 })" >/dev/null; }

if [[ -f $FLAG ]]; then
    back=$(cat "$FLAG")
    rm -f -- "$FLAG"
    if [[ $back =~ ^-?[0-9]+$ ]]; then
        focus "$back"
        exit 0
    fi
fi

here=$(current)
[[ $here =~ ^-?[0-9]+$ ]] || exit 1
printf '%s\n' "$here" >"$FLAG"
focus '"emptym"'
