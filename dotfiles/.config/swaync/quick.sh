#!/bin/sh
# Actions for the swaync quick-settings grid.
# Toggles: "quick.sh <name> status" prints true/false; "quick.sh <name>" flips using $SWAYNC_TOGGLE_STATE.
on() { [ "$SWAYNC_TOGGLE_STATE" = true ]; }
case "$1" in
  wifi)
    [ "$2" = status ] && { [ "$(nmcli radio wifi)" = enabled ] && echo true || echo false; exit; }
    if on; then nmcli radio wifi on; else nmcli radio wifi off; fi ;;
  bt)
    [ "$2" = status ] && { bluetoothctl show | grep -q "Powered: yes" && echo true || echo false; exit; }
    if on; then bluetoothctl power on; else bluetoothctl power off; fi ;;
  night)
    [ "$2" = status ] && { pgrep -x hyprsunset >/dev/null && echo true || echo false; exit; }
    if on; then "$HOME/.config/hypr/scripts/night_light.sh" on; else "$HOME/.config/hypr/scripts/night_light.sh" off; fi ;;
  dnd)  # Silent: Do Not Disturb, popups wait in the history
    [ "$2" = status ] && { swaync-client -D 2>/dev/null | grep -qx true && echo true || echo false; exit; }
    if on; then swaync-client -dn >/dev/null; else swaync-client -df >/dev/null; fi ;;
  awake)  # hypridle and logind honour systemd inhibitors: no dim/lock/screen-off/suspend, and closing the lid does nothing, while held
    INH="systemd-inhibit --what=idle:sleep:handle-lid-switch --who=stay-awake"
    [ "$2" = status ] && { pgrep -f "^$INH" >/dev/null && echo true || echo false; exit; }
    if [ "$2" = json ]; then  # Waybar custom/awake: icon only while on (empty text hides the module)
      pgrep -f "^$INH" >/dev/null \
        && echo '{"text":"󰅶","tooltip":"Stay awake: ON\nNo dim, lock, screen-off or suspend; closing the lid does not sleep\n\nLeft-click: turn off","class":"on"}' \
        || echo '{"text":"","class":"off"}'
      exit
    fi
    if on; then pgrep -f "^$INH" >/dev/null || setsid -f $INH --why="Quick settings: stay awake" sleep infinity >/dev/null 2>&1
    else pkill -f "^$INH"; fi
    pkill -RTMIN+9 waybar 2>/dev/null ;;  # refresh custom/awake now
  settings) swaync-client -cp; setsid -f "$HOME/.config/desktop/floral" settings >/dev/null 2>&1 ;;
  netmgr) swaync-client -cp; setsid -f "$HOME/.config/desktop/floral" settings Connections >/dev/null 2>&1 ;;
  btmgr) swaync-client -cp; setsid -f "$HOME/.config/desktop/floral" settings Bluetooth >/dev/null 2>&1 ;;
  shot)  swaync-client -cp; sleep 0.4; "$HOME/.config/hypr/scripts/screenshot.sh" area ;;
  lock)  swaync-client -cp; loginctl lock-session ;;
  power) swaync-client -cp; "$HOME/.config/hypr/scripts/wlogout.sh" ;;
esac
