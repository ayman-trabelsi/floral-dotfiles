#!/usr/bin/env bash
# Screen recorder (Super + Alt + R).
#   screen_record.sh [toggle]   stop a running recording, or start one: drag a region, or
#                               click a screen to record all of it (Esc cancels)
#   screen_record.sh stop       stop and save
#   screen_record.sh status     one JSON line for Waybar: a red dot and the time while recording
#   screen_record.sh watch      Waybar's persistent mode: status once a second while recording
# Recordings go to ~/Videos/Recordings. The finished notification offers Play and Open folder.
# wf-recorder is used when installed, else wl-screenrec.

SAVE_DIR="${FLORAL_RECORD_DIR:-$HOME/Videos/Recordings}"
STATE="${XDG_RUNTIME_DIR:-/tmp}/floral-recording"

# pid start-epoch file, or nothing when no recording of ours is running
read_state() {
    [[ -f $STATE ]] || return 1
    read -r pid start file < "$STATE" || return 1
    if [[ -z $pid ]] || ! kill -0 "$pid" 2>/dev/null; then
        rm -f "$STATE"
        return 1
    fi
}

elapsed() {  # m:ss or h:mm:ss since $1
    local now seconds
    printf -v now '%(%s)T' -1
    seconds=$(( now - $1 ))
    (( seconds < 0 )) && seconds=0
    if (( seconds >= 3600 )); then
        printf '%d:%02d:%02d' $(( seconds / 3600 )) $(( seconds % 3600 / 60 )) $(( seconds % 60 ))
    else
        printf '%d:%02d' $(( seconds / 60 )) $(( seconds % 60 ))
    fi
}

# A bar on the left or right edge is a narrow column: keep labels short there.
side_bar() {
    grep -Eqs '"edge": *"(left|right)"' "${XDG_CONFIG_HOME:-$HOME/.config}/hypr/settings/bar.json"
}

status() {
    if read_state; then
        local gap=' '
        side_bar && gap='\n'
        printf '{"text":"󰑊%s%s","tooltip":"Recording to %s\\n\\nClick: stop and save","class":"recording","alt":"recording"}\n' \
            "$gap" "$(elapsed "$start")" "${file##*/}"
    else
        printf '{"text":"","tooltip":"","class":"idle","alt":"idle"}\n'
    fi
}

watch() {
    local last=''
    while true; do
        local line
        line=$(status)
        [[ $line != "$last" ]] && printf '%s\n' "$line"
        last=$line
        sleep 1
    done
}

finished() {  # notification with actions, in the background so the caller returns at once
    local file=$1
    (
        if [[ ! -s $file ]]; then
            notify-send -a "Screen recorder" -u critical -i dialog-error "Recording failed" "Nothing was saved."
            exit 0
        fi
        local action
        action=$(notify-send -a "Screen recorder" -i video-x-generic -t 8000 \
            -A play=Play -A folder="Open folder" "Recording saved" "${file##*/}" 2>/dev/null)
        case $action in
            play) xdg-open "$file" >/dev/null 2>&1 ;;
            folder) xdg-open "${file%/*}" >/dev/null 2>&1 ;;
        esac
    ) &
    disown
}

stop() {
    read_state || return 0
    kill -INT "$pid" 2>/dev/null
    for _ in $(seq 50); do  # let the encoder finish the file (up to 5 s)
        kill -0 "$pid" 2>/dev/null || break
        sleep 0.1
    done
    kill -0 "$pid" 2>/dev/null && kill -TERM "$pid" 2>/dev/null  # stuck encoder
    rm -f "$STATE"
    finished "$file"
}

start() {
    local tool region file now
    if command -v wf-recorder >/dev/null; then
        tool=wf-recorder
    elif command -v wl-screenrec >/dev/null; then
        tool=wl-screenrec
    else
        notify-send -a "Screen recorder" -u critical "Screen recorder" "Install wf-recorder: sudo pacman -S wf-recorder slurp"
        return 1
    fi
    if command -v slurp >/dev/null; then
        # -o: clicking a screen selects all of it; dragging selects a region.
        region=$(slurp -o -d 2>/dev/null) || return 0  # Esc
        [[ -n $region ]] || return 0
    fi
    mkdir -p "$SAVE_DIR"
    file="$SAVE_DIR/recording_$(date +'%Y-%m-%d_%H-%M-%S').mp4"
    if [[ -n $region ]]; then
        "$tool" -g "$region" -f "$file" >/dev/null 2>&1 &
    else
        "$tool" -f "$file" >/dev/null 2>&1 &
    fi
    local pid=$!
    printf -v now '%(%s)T' -1
    printf '%s %s %s\n' "$pid" "$now" "$file" > "$STATE"
    notify-send -a "Screen recorder" -i media-record -t 2500 "Recording" \
        "Super + Alt + R or the red dot in the bar stops it."
}

case "${1:-toggle}" in
    toggle) if read_state; then stop; else start; fi ;;
    start) read_state || start ;;
    stop) stop ;;
    status) status ;;
    watch) watch ;;
    *) echo "Usage: $0 [toggle|start|stop|status|watch]" >&2; exit 2 ;;
esac
