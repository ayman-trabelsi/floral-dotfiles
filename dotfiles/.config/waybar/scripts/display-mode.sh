#!/usr/bin/env bash
# Projector / second screen: choose mirror, extend, external only or laptop only.
#   status  one JSON line for Waybar (hidden when no external display)
#   menu    picker of modes (hypr/display/displaymode.py, Rofi as a fallback)
#   watch   Waybar's persistent mode: status now and on every display change, and the
#           menu pops up by itself when a display is plugged into a laptop
# Hyprland reads a Lua config here, so modes are set with `hyprctl eval 'hl.monitor(...)'`
# (hyprctl keyword does not apply to it). Settings › Displays keeps a layout for good.

monitors() { hyprctl monitors all -j 2>/dev/null; }

# Built-in laptop panel (eDP / LVDS / DSI), empty on a desktop
internal() {
    monitors | python3 -c '
import json, sys
print(next((m["name"] for m in json.load(sys.stdin) if m["name"].startswith(("eDP", "LVDS", "DSI"))), ""))' 2>/dev/null
}

# First connected display that is not the panel (and not a headless/virtual one)
external() {
    monitors | python3 -c '
import json, sys
panel = sys.argv[1]
print(next((m["name"] for m in json.load(sys.stdin)
            if m["name"] != panel and not m["name"].startswith("HEADLESS")), ""))' "$1" 2>/dev/null
}

scale_of() {  # keep each screen's current scale (e.g. 1.25 on a sharp laptop panel)
    monitors | python3 -c '
import json, sys
print(next((m.get("scale") or 1 for m in json.load(sys.stdin) if m["name"] == sys.argv[1]), 1))' "$1" 2>/dev/null || echo 1
}

mode_of() {  # mirror | extend | external | laptop
    monitors | python3 -c '
import json, sys
panel, ext = sys.argv[1], sys.argv[2]
state = {m["name"]: m for m in json.load(sys.stdin)}
p, e = state.get(panel, {}), state.get(ext, {})
if e.get("mirrorOf") not in (None, "", "none"): print("mirror")
elif p.get("disabled"): print("external")
elif e.get("disabled"): print("laptop")
else: print("extend")' "$1" "$2" 2>/dev/null
}

status() {
    local panel ext mode
    panel=$(internal); ext=$(external "$panel")
    if [[ -z $ext || -z $panel ]]; then
        printf '{"text":"","tooltip":"No external display","class":"hidden","alt":"hidden"}\n'
        return
    fi
    mode=$(mode_of "$panel" "$ext")
    local label=${mode/mirror/Mirror (same picture)}
    label=${label/extend/Extended desktop}; label=${label/external/External only}; label=${label/laptop/Laptop only}
    printf '{"text":"%s","tooltip":"Display %s: %s\\n\\nClick: mirror, extend or one screen","class":"%s","alt":"%s"}\n' \
        "$([[ $mode == mirror ]] && echo 󰍹 || echo 󰍺)" "$ext" "$label" "$mode" "$mode"
}

set_monitor() {  # hl.monitor fields as Lua, e.g. output = "HDMI-A-1", mode = "preferred"
    local result
    result=$(hyprctl eval "hl.monitor({ $1 })" 2>&1)
    if [[ $result == *rror* ]]; then
        notify-send -a Floral -u critical "Display mode" "$result"
        return 1
    fi
}

# Ask how to use the screen: the themed picker, or a Rofi list where it can't run.
# Prints mirror | right | left | external | laptop, or nothing when dismissed.
pick() {
    local picker="${XDG_CONFIG_HOME:-$HOME/.config}/hypr/display/displaymode.py"
    local line
    if [[ -z ${FLORAL_DISPLAY_ROFI:-} && -f $picker ]]; then
        pkill -f "hypr/display/displaymode.py" 2>/dev/null
        # Exits 0 when answered or dismissed; any other status means it could not start.
        if line=$(python3 "$picker" --output "$1" --current "$2"); then
            echo "$line"
            return 0
        fi
    fi
    line=$(printf '%s\n' "󰍹  Mirror: same picture on both" "󰍺  Extend: projector to the right" \
        "󰍺  Extend: projector to the left" "󰍹  Projector only" "󰌢  Laptop only" \
        | rofi -dmenu -i -p "$1" -theme-str 'window {width: 360px;}' 2>/dev/null)
    case "$line" in
        *Mirror*) echo mirror ;;
        *right*) echo right ;;
        *left*) echo left ;;
        *"Projector only"*) echo external ;;
        *"Laptop only"*) echo laptop ;;
    esac
}

menu() {
    local panel ext choice
    panel=$(internal); ext=$(external "$panel")
    if [[ -z $ext ]]; then
        notify-send -a Floral -i display "Display mode" "No external display or projector found." -t 3000
        return
    fi
    if [[ -z $panel ]]; then
        notify-send -a Floral -i display "Display mode" "No laptop screen to mirror; arrange displays in Settings › Displays." -t 4000
        return
    fi
    choice=$(pick "$ext" "$(mode_of "$panel" "$ext")")
    local base laptop
    base="output = \"$ext\", mode = \"preferred\", scale = $(scale_of "$ext")"
    laptop="output = \"$panel\", mode = \"preferred\", scale = $(scale_of "$panel"), disabled = false"
    case "$choice" in
        mirror)   set_monitor "$laptop, position = \"0x0\"" && set_monitor "$base, position = \"auto\", mirror = \"$panel\"" ;;
        right)    set_monitor "$laptop, position = \"0x0\"" && set_monitor "$base, position = \"auto-right\", mirror = \"\"" ;;
        left)     set_monitor "$laptop, position = \"auto\"" && set_monitor "$base, position = \"auto-left\", mirror = \"\"" ;;
        external) set_monitor "$base, position = \"0x0\", mirror = \"\"" && set_monitor "output = \"$panel\", disabled = true" ;;
        laptop)   set_monitor "$laptop, position = \"0x0\"" && set_monitor "output = \"$ext\", disabled = true" ;;
        *) return ;;
    esac
}

watch() {
    status
    local socket="${XDG_RUNTIME_DIR:-/run/user/$UID}/hypr/$HYPRLAND_INSTANCE_SIGNATURE/.socket2.sock"
    [[ -S $socket ]] || exit 0
    python3 -u -c '
import socket, sys
with socket.socket(socket.AF_UNIX) as s:
    s.connect(sys.argv[1]); rest = b""
    while data := s.recv(4096):
        *lines, rest = (rest + data).split(b"\n")
        for line in lines:
            if line.startswith((b"monitoradded>>", b"monitorremoved>>", b"configreloaded>>")):
                print(line.decode(errors="replace"), flush=True)' "$socket" | while true; do
        # Events as they come; otherwise refresh every 5 s (a mode chosen from the bar's click).
        read -r -t 5 event
        case $? in
            0) ;;
            1) break ;;  # the event stream ended (Hyprland exited)
            *) status; continue ;;  # timeout
        esac
        sleep 1  # let Hyprland finish setting the output up
        local panel
        panel=$(internal)
        if [[ $event == monitorremoved\>\>* && -n $panel && -z $(external "$panel") ]]; then
            # Projector unplugged while the laptop screen was off: never leave the laptop dark.
            set_monitor "output = \"$panel\", mode = \"preferred\", position = \"0x0\", scale = 1, disabled = false"
        fi
        status
        if [[ $event == monitoradded\>\>* && ${event#*>>} != HEADLESS* && -n $panel ]]; then
            { menu; status; } &  # a projector or screen was just plugged in: ask how to use it
        fi
    done
}

case "${1:-status}" in
    menu|toggle) menu ;;
    watch) watch ;;
    *) status ;;
esac
