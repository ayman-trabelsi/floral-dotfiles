#!/usr/bin/env bash
# Rofi launcher tools, themed like every other Floral rofi menu (rofi/config.rasi + design/rofi.rasi).
#   launcher_tools.sh calc    Calculator (Super + =): the Floral calculator (hypr/calculator), or
#                             rofi-calc when the GTK window cannot start. Enter copies the answer.
#   launcher_tools.sh emoji   Emoji picker (Super + .): the Floral grid (hypr/emoji/emoji.py), or
#                             rofi-emoji when the GTK picker cannot start.
#   launcher_tools.sh search [TEXT]
#                             Search: apps, calculator, emoji, files and commands in one window
#                             (Super + Shift + Space). Ctrl+Tab or the buttons at the bottom switch.
#                             TEXT starts the search (the app launcher passes what you typed).
# The calculator and emoji modes come from the rofi-calc and rofi-emoji packages ([extras]).
set -u

plugin_dir() {
    local dir
    for dir in /usr/lib/rofi /usr/lib64/rofi /usr/local/lib/rofi; do
        [ -d "$dir" ] && { printf '%s\n' "$dir"; return; }
    done
}

have_mode() {
    local dir
    dir=$(plugin_dir)
    [ -n "$dir" ] && [ -e "$dir/$1.so" ]
}

missing() {
    notify-send -a Floral -i dialog-information "$1 is not installed" \
        "Install it with: sudo pacman -S $2" 2>/dev/null
    exit 1
}

# Copy a calculator result (rofi-calc fills in {result}).
COPY_RESULT="printf '%s' '{result}' | wl-copy && notify-send -a Floral -i accessories-calculator -t 2000 'Copied' '{result}'"
CALC_OPTS=(-no-show-match -calc-command "$COPY_RESULT"
           -hint-welcome "Type a sum, 12% of 80, 5 km to mi, 20 USD to EUR…"
           -hint-result "= ")

case "${1:-search}" in
    calc)
        window="$HOME/.config/hypr/calculator/calculator.py"
        if [ -f "$window" ] && /usr/bin/python -c 'import gi; gi.require_version("Gtk", "3.0")' 2>/dev/null; then
            exec /usr/bin/python "$window"
        fi
        have_mode calc || missing "The calculator" rofi-calc
        exec rofi -show calc -modi calc -display-calc "Calc" -no-sort "${CALC_OPTS[@]}"
        ;;
    emoji)
        picker="$HOME/.config/hypr/emoji/emoji.py"
        if [ -f "$picker" ] && /usr/bin/python -c 'import gi; gi.require_version("Gtk", "3.0")' 2>/dev/null; then
            exec /usr/bin/python "$picker"
        fi
        have_mode emoji || missing "The emoji picker" rofi-emoji
        exec rofi -show emoji -modi emoji -display-emoji "Emoji"
        ;;
    search)
        modes=drun
        have_mode calc && modes+=",calc"
        have_mode emoji && modes+=",emoji"
        modes+=",filebrowser,run"
        filter=()
        [ -n "${2:-}" ] && filter=(-filter "$2")
        exec rofi -show drun -modi "$modes" "${CALC_OPTS[@]}" \
            -display-drun "Apps" -display-calc "Calc" -display-emoji "Emoji" \
            -display-filebrowser "Files" -display-run "Run" \
            -theme-str 'mainbox { children: [ "inputbar", "listview", "mode-switcher" ]; }' \
            "${filter[@]}"
        ;;
    *)
        echo "usage: ${0##*/} [search|calc|emoji]" >&2
        exit 2
        ;;
esac
