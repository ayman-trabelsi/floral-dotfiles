#!/usr/bin/env bash
# Session menu (Super+Esc). Opens the Floral power menu; running it again closes it.
# Falls back to the rofi list below if the GTK menu cannot start.

menu="$HOME/.config/hypr/powermenu/powermenu.py"
if [ -f "$menu" ] && /usr/bin/python -c 'import gi; gi.require_version("Gtk", "3.0")' 2>/dev/null; then
    exec /usr/bin/python "$menu"
fi

# Toggle off if rofi is already running
if pidof rofi >/dev/null; then
    killall rofi
    exit 0
fi

# Options
SHUTDOWN="5. Power Off / Shutdown"
REBOOT="4. Reboot System"
SUSPEND="3. Suspend / Sleep"
LOCK="1. Lock Screen"
LOGOUT="2. Exit Hyprland Session"

OPTIONS="${LOCK}\n${LOGOUT}\n${SUSPEND}\n${REBOOT}\n${SHUTDOWN}"

THEME_FILE="$HOME/.config/rofi/powermenu.rasi"

if [ -f "$THEME_FILE" ]; then
    CHOICE=$(echo -e "$OPTIONS" | rofi -dmenu -i -theme "$THEME_FILE" -selected-row 0)
else
    CHOICE=$(echo -e "$OPTIONS" | rofi -dmenu -i -selected-row 0)
fi

confirm_action() {
    local answer
    answer=$(printf 'Cancel\nConfirm %s\n' "$1" | rofi -dmenu -i -p "$1?" -selected-row 0)
    [[ "$answer" == "Confirm $1" ]]
}

case "$CHOICE" in
    *"Power Off"*)
        confirm_action shutdown && systemctl poweroff
        ;;
    *"Reboot"*)
        confirm_action reboot && systemctl reboot
        ;;
    *"Suspend"*)
        "$HOME/.config/hypr/scripts/suspend.sh"
        ;;
    *"Lock"*)
        hyprlock
        ;;
    *"Exit"*)
        if uwsm check is-active hyprland.desktop; then
            uwsm stop || hyprctl dispatch 'hl.dsp.exit()'
        else
            hyprctl dispatch 'hl.dsp.exit()'
        fi
        ;;
esac
