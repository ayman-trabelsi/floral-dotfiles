#!/usr/bin/env bash
# Super+/ : every active shortcut, including the ones changed or added in Settings › Keys,
# in the themed overlay (hypr/cheatsheet/cheatsheet.py). Falls back to a rofi list when
# the overlay cannot start (for example without GTK layer shell).
overlay="$HOME/.config/hypr/cheatsheet/cheatsheet.py"
pkill -f "$overlay" && exit 0   # a second Super+/ closes it
/usr/bin/python3 "$overlay" && exit 0
list=$(python3 "$HOME/.config/hypr/settings/keys.py" --list 2>&1) || {
    notify-send "Shortcuts" "Could not read the shortcuts: ${list:0:200}"
    exit 1
}
choice=$(printf '%s\n' "$list" | rofi -dmenu -i -p "Shortcuts" \
    -mesg "Change them in Settings › Keys (Super + , then Keys)" \
    -theme-str 'window { width: 900px; } listview { lines: 15; } * { font: "CaskaydiaCove Nerd Font Mono 11"; }')
# Picking a line opens the Keys page, where it can be changed.
[ -n "$choice" ] && exec "$HOME/.config/desktop/floral" settings Keys
exit 0
