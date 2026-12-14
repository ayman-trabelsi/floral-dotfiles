#!/usr/bin/env bash
# Gaming mode: one key (Super+Alt+G) turns off blur, shadows, animations, gaps and rounded
# corners, keeps the screen from dimming, locking or sleeping, and picks the performance
# power profile when power-profiles-daemon is installed. Pressing it again puts it all back.
#   gaming_mode.sh [toggle|on|off]  change it (toggle is the default)
#   gaming_mode.sh status           print on or off
#   gaming_mode.sh json             Waybar custom/gaming: an icon while on, hidden while off
# It lasts until you turn it off or log out: the state file lives in XDG_RUNTIME_DIR.
# Hyprland re-reads hypr/power.lua on reload, which applies the lighter look while the
# state file exists, so turning it off is a plain reload with nothing to restore by hand.
set -uo pipefail
flag=${XDG_RUNTIME_DIR:-/tmp}/floral-gaming
INH="systemd-inhibit --what=idle --who=floral-gaming"

active() { [[ -f $flag ]]; }

reload() {
  [[ -n ${HYPRLAND_INSTANCE_SIGNATURE:-} ]] && command -v hyprctl >/dev/null && hyprctl reload >/dev/null
  pkill -RTMIN+10 waybar 2>/dev/null || true  # refresh custom/gaming now
}

notify() {
  command -v notify-send >/dev/null || return 0
  notify-send -a Floral -u low -h string:x-canonical-private-synchronous:floral-gaming "$@"
}

turn_on() {
  active && return 0
  local before=""
  command -v powerprofilesctl >/dev/null && before=$(powerprofilesctl get 2>/dev/null)
  # The first line remembers the profile you had, so off can give it back.
  echo "${before:-none}" > "$flag"
  reload
  # hypridle and logind honour idle inhibitors: no dim, lock or screen-off while it is held.
  pgrep -f "^$INH" >/dev/null || setsid -f $INH --why="Gaming mode" sleep infinity >/dev/null 2>&1
  # Read the whole list first: with pipefail, grep -q quitting early can fail the pipe.
  if [[ -n $before ]] && [[ $(powerprofilesctl list 2>/dev/null) =~ (^|$'\n')\*?[[:space:]]*performance: ]]; then
    powerprofilesctl set performance 2>/dev/null
  fi
  notify "Gaming mode: on" "No blur, shadows, animations or gaps; the screen stays awake. Super+Alt+G turns it off."
}

turn_off() {
  active || return 0
  local before
  before=$(head -n1 "$flag" 2>/dev/null)
  rm -f "$flag"
  reload
  pkill -f "^$INH" 2>/dev/null
  # Give back your profile only if gaming mode's choice is still in place: a profile you
  # picked yourself meanwhile (or the battery saver's) stays.
  if command -v powerprofilesctl >/dev/null && [[ -n $before && $before != none ]] \
     && [[ $(powerprofilesctl get 2>/dev/null) == performance ]]; then
    powerprofilesctl set "$before" 2>/dev/null
  fi
  notify "Gaming mode: off" "Full effects are back."
}

case ${1:-toggle} in
  toggle) if active; then turn_off; else turn_on; fi ;;
  on) turn_on ;;
  off) turn_off ;;
  status) active && echo on || echo off ;;
  json)
    if active; then
      echo '{"text":"󰊴","tooltip":"Gaming mode: ON\nNo blur, shadows, animations or gaps; the screen stays awake\n\nClick or Super+Alt+G: turn off","class":"on"}'
    else
      echo '{"text":"","class":"off"}'
    fi ;;
  *) echo "Usage: $0 [toggle|on|off|status|json]" >&2; exit 2 ;;
esac
