#!/usr/bin/env bash
# Battery saver: turns off blur, shadows and animations (and asks power-profiles-daemon
# for power-saver when installed) while it is active.
#   power_mode.sh [auto|on|off]  set the mode (auto = active only on battery), then apply
#   power_mode.sh status         print the mode and whether saver is active
#   power_mode.sh watch          follow power-supply events and apply on change (systemd unit)
set -uo pipefail
state=${XDG_STATE_HOME:-$HOME/.local/state}/floral
here=$(dirname -- "$(readlink -f -- "$0")")
mkdir -p "$state"

mode() { local m; m=$(cat "$state/power-mode" 2>/dev/null); [[ $m == on || $m == off ]] && echo "$m" || echo auto; }
active() {
  case $(mode) in
    on) return 0 ;; off) return 1 ;;
    *) "$here/on_battery.sh" ;;
  esac
}

apply() {  # reload only when the result flips; Hyprland re-reads hypr/power.lua on reload
  local now last
  active && now=on || now=off
  last=$(cat "${XDG_RUNTIME_DIR:-/tmp}/floral-power-saver" 2>/dev/null)
  [[ $now == "$last" && ${1:-} != force ]] && return 0
  echo "$now" > "${XDG_RUNTIME_DIR:-/tmp}/floral-power-saver"
  [[ -n ${HYPRLAND_INSTANCE_SIGNATURE:-} ]] && hyprctl reload >/dev/null
  if command -v powerprofilesctl >/dev/null; then
    # Going back to balanced only undoes our own power-saver: a profile you picked
    # yourself (performance from the bar, for example) stays.
    if [[ $now == on ]]; then powerprofilesctl set power-saver
    elif [[ $(powerprofilesctl get) == power-saver ]]; then powerprofilesctl set balanced; fi 2>/dev/null
  fi
}

case ${1:-status} in
  auto|on|off)
    # Notify only when something really changes: picking the mode you already
    # have (again and again from a menu or script) stays quiet.
    before=$(mode); active && was=on || was=off
    echo "$1" > "$state/power-mode"
    apply force
    active && is=on || is=off
    [[ $1 == "$before" && $is == "$was" ]] && exit 0
    command -v notify-send >/dev/null && notify-send -a Floral -u low \
      -h string:x-canonical-private-synchronous:floral-battery-saver "Battery saver: $1" \
      "$([[ $is == on ]] && echo 'Active: blur, shadows and animations are off.' || echo 'Not active: full effects.')"
    ;;
  status)
    active && echo "mode=$(mode) active=yes" || echo "mode=$(mode) active=no" ;;
  watch)
    # The config already matched the power state at login; just remember it.
    active && echo on > "${XDG_RUNTIME_DIR:-/tmp}/floral-power-saver" || echo off > "${XDG_RUNTIME_DIR:-/tmp}/floral-power-saver"
    # udev emits power_supply events on plug/unplug and on every battery level update,
    # often several at once. Wait until they settle for 2 s, then check once.
    udevadm monitor --udev --subsystem-match=power_supply | while read -r _; do
      while read -r -t 2 _; do :; done
      apply
    done ;;
  *) echo "Usage: $0 [auto|on|off|status|watch]" >&2; exit 2 ;;
esac
