#!/usr/bin/env bash
# Night light: warmer screen colors through hyprsunset, with a popup when it changes.
#   night_light.sh toggle|on|off      Turn it on or off (Super + Shift + N, quick settings, Settings)
#   night_light.sh status             Prints true or false
#   night_light.sh json               The top bar's moon icon (custom/night-light), shown only while on
#   night_light.sh temperature [K]    Prints the warmth, or sets it (2500-6000 K) and applies it now
# The warmth is kept in ~/.local/state/floral/night-light so every way of turning it on uses it.
set -u

STATE="${XDG_STATE_HOME:-$HOME/.local/state}/floral/night-light"
DEFAULT=4500 LOW=2500 HIGH=6000

temperature() {
    local value
    value=$(sed -n 's/^temperature=\([0-9]\+\)$/\1/p' "$STATE" 2>/dev/null | head -n1)
    [[ $value =~ ^[0-9]+$ ]] && (( value >= LOW && value <= HIGH )) || value=$DEFAULT
    printf '%s\n' "$value"
}

running() { pgrep -x hyprsunset >/dev/null; }

bar() { pkill -RTMIN+11 waybar 2>/dev/null; return 0; }  # refresh custom/night-light now

popup() {  # popup on|off: the OSD capsule shows the new state
    local osd="$HOME/.config/osd/osd-ctl"
    [[ -x $osd ]] && "$osd" night "$1" "$(temperature)"
    return 0
}

start() {
    local temp
    temp=$(temperature)
    if command -v uwsm >/dev/null; then
        setsid -f uwsm app -- hyprsunset -t "$temp" >/dev/null 2>&1
    else
        setsid -f hyprsunset -t "$temp" >/dev/null 2>&1
    fi
}

stop() {
    pkill -x hyprsunset
    for _ in 1 2 3 4 5 6 7 8 9 10; do running || return 0; sleep 0.1; done
}

case "${1:-toggle}" in
    on) running || start; popup on; bar ;;
    off) stop; popup off; bar ;;
    toggle) if running; then stop; popup off; else start; popup on; fi; bar ;;
    status) running && echo true || echo false ;;
    json)
        if running; then
            printf '{"text":"󰖔","tooltip":"Night light: on · %s K\\nWarmth: Settings › Power & battery\\n\\nClick: turn off","class":"on"}\n' "$(temperature)"
        else
            echo '{"text":"","class":"off"}'
        fi ;;
    temperature)
        if [[ -z ${2:-} ]]; then temperature; exit 0; fi
        [[ $2 =~ ^[0-9]+$ ]] && (( $2 >= LOW && $2 <= HIGH )) \
            || { echo "night_light.sh: warmth must be $LOW-$HIGH K" >&2; exit 2; }
        mkdir -p "${STATE%/*}" && printf 'temperature=%s\n' "$2" > "$STATE"
        if running; then
            # hyprsunset takes a new warmth over IPC; older versions need a restart.
            hyprctl hyprsunset temperature "$2" >/dev/null 2>&1 || { stop; start; }
            bar
        fi
        ;;
    *) echo "usage: ${0##*/} [toggle|on|off|status|json|temperature [K]]" >&2; exit 2 ;;
esac
