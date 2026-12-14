#!/usr/bin/env bash
# Idle steps with times you pick in Settings › Power & battery.
# hypridle.conf has a listener for every time on offer; each one calls this script with its
# step and its time, and only the one matching your choice does anything. So a new choice
# works straight away, without restarting hypridle.
#   idle_step.sh lock|screen-off|dim SECONDS   run by hypridle
#   idle_step.sh undim                         put the brightness back after a dim
#   idle_step.sh get battery|ac                the lock time in seconds (0 = never)
#   idle_step.sh set battery|ac SECONDS        choose it (one of the choices below)
#   idle_step.sh summary                       the schedule in words, for Settings
# Screen off follows the lock by 30 seconds; on battery the screen dims halfway to the lock.
set -u

here=$(dirname -- "$(readlink -f -- "$0")")
state=${XDG_STATE_HOME:-$HOME/.local/state}/floral
file=$state/idle
dimmed=${XDG_RUNTIME_DIR:-/tmp}/floral-idle-dimmed
BATTERY_CHOICES=(120 300 600 0)
AC_CHOICES=(300 600 900 1800 0)
declare -A DEFAULT=([battery]=300 [ac]=600)

offered() {  # offered battery|ac SECONDS
    local choice list
    if [[ $1 == battery ]]; then list=("${BATTERY_CHOICES[@]}"); else list=("${AC_CHOICES[@]}"); fi
    for choice in "${list[@]}"; do [[ $choice == "$2" ]] && return 0; done
    return 1
}

get() {
    local value
    value=$(sed -n "s/^$1=\([0-9]\+\)$/\1/p" "$file" 2>/dev/null | tail -n1)
    offered "$1" "$value" || value=${DEFAULT[$1]}
    printf '%s\n' "$value"
}

power() { if "$here/on_battery.sh"; then echo battery; else echo ac; fi; }

words() {  # 330 -> "5 min 30 s"
    local m=$(( $1 / 60 )) s=$(( $1 % 60 ))
    if (( m && s )); then echo "$m min $s s"; elif (( m )); then echo "$m min"; else echo "$s s"; fi
}

case ${1:-} in
    lock|screen-off|dim)
        [[ ${2:-} =~ ^[0-9]+$ ]] || exit 2
        source=$(power)
        lock=$(get "$source")
        (( lock )) || exit 0
        case $1 in
            lock) (( $2 == lock )) && loginctl lock-session ;;
            screen-off) (( $2 == lock + 30 )) && hyprctl dispatch 'hl.dsp.dpms("off")' >/dev/null ;;
            dim)
                if [[ $source == battery ]] && (( $2 == lock / 2 )); then
                    brightnessctl -s set 10% >/dev/null && : > "$dimmed"
                fi ;;
        esac
        exit 0 ;;
    undim)
        [[ -e $dimmed ]] && { rm -f "$dimmed"; brightnessctl -r >/dev/null; }
        exit 0 ;;
    get)
        [[ ${2:-} == battery || ${2:-} == ac ]] || exit 2
        get "$2" ;;
    set)
        [[ ${2:-} == battery || ${2:-} == ac ]] && offered "$2" "${3:-x}" \
            || { echo "idle_step.sh: set battery ${BATTERY_CHOICES[*]} | set ac ${AC_CHOICES[*]}" >&2; exit 2; }
        mkdir -p "$state"
        other=ac; [[ $2 == ac ]] && other=battery
        printf '%s=%s\n%s=%s\n' "$2" "$3" "$other" "$(get "$other")" > "$file.tmp" && mv "$file.tmp" "$file" ;;
    summary)
        text=""
        battery=$(get battery) ac=$(get ac)
        if [[ $(cat "$state/profile" 2>/dev/null) != desktop ]] && compgen -G "${POWER_SUPPLY_ROOT:-/sys/class/power_supply}/BAT*" >/dev/null; then
            if (( battery )); then
                text="On battery: dim $(words $((battery / 2))), lock $(words "$battery"), screen off $(words $((battery + 30))), sleep 15 min. "
            else
                text="On battery: never lock, sleep 15 min. "
            fi
            text+="Plugged in: "
        fi
        if (( ac )); then text+="lock $(words "$ac"), screen off $(words $((ac + 30)))."; else text+="never lock."; fi
        echo "${text^}" ;;
    *) echo "usage: ${0##*/} lock|screen-off|dim SECONDS | undim | get|set battery|ac [SECONDS] | summary" >&2; exit 2 ;;
esac
