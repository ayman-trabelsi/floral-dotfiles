#!/usr/bin/env bash
# Take every README picture from your running Floral desktop in one go.
#
#   FLORAL_SHOT_DIR=~/Pictures/floral bash docs/screenshots/take-parts.sh
#
# 1. The four themes, full screen, on the wallpaper each theme ships with (your own
#    wallpaper comes back at the end).
# 2. In Dark Floral, each part opened by itself: launcher, calculator, emoji picker,
#    notification center, quick settings, power menu, Floral menu, shortcuts, gallery,
#    welcome screen and the volume popup. Each one is closed again afterwards.
# 3. Two parts that need your hand: the dock (move the mouse to the bottom edge) and
#    Alt+Tab (hold Alt and tap Tab). The script counts down before each.
#
# It moves to an empty workspace first and comes back at the end.
# While it runs, notifications are paused, the weather widget shows Paris and the top bar
# runs without its tray, so your own city and apps stay out of the pictures. Your theme,
# wallpaper, city, bar and notifications come back at the end. Files are full screens
# (PNG); crop them afterwards. Look at every picture before sharing it: it shows whatever
# is on screen.
set -euo pipefail

out=${FLORAL_SHOT_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)}
mkdir -p "$out"
cfg=$HOME/.config
switch=$(command -v theme-switch || echo "$cfg/themes/theme-switch")
floral=$cfg/desktop/floral
wait_s=${FLORAL_SHOT_WAIT:-2}

for tool in grim waybar; do
  command -v "$tool" >/dev/null || { echo "$tool is missing: sudo pacman -S $tool" >&2; exit 1; }
done
[[ -n ${HYPRLAND_INSTANCE_SIGNATURE:-} ]] || { echo 'Run this inside your Hyprland session.' >&2; exit 1; }

before=$(cat "$cfg/themes/.current" 2>/dev/null || true)
dnd=$(swaync-client -D 2>/dev/null || echo false)
weather=$(python3 -c 'import json,sys; w=json.load(open(sys.argv[1])).get("weather", {}); print("on" if w.get("on", True) else "off"); print(w.get("city", ""))' \
  "$cfg/hypr/custom/widgets.json" 2>/dev/null || printf 'on\n\n')
city=$(sed -n 2p <<<"$weather")
peek=$cfg/hypr/scripts/peek_desktop.sh
bar=$(mktemp) bare=$(mktemp -d)
restore() {
  pkill -f "waybar -c $bar" >/dev/null 2>&1 || true
  systemctl --user start waybar.service >/dev/null 2>&1 || true
  rm -rf -- "$bar" "$bare"
  "$peek" >/dev/null 2>&1 || true  # back to the workspace you started on
  "$floral" widgets city "$city" >/dev/null 2>&1 || true
  "$floral" widgets weather "$(head -1 <<<"$weather")" >/dev/null 2>&1 || true
  [[ $dnd == true ]] || swaync-client -df >/dev/null 2>&1 || true
  if [[ -n $before ]]; then "$switch" --no-transition "$before" >/dev/null 2>&1 || true; fi
}
trap restore EXIT
swaync-client -dn >/dev/null 2>&1 || true
grep -v '^ *"tray",$' "$cfg/waybar/config" >"$bar"
trayless() {  # the bar minus its tray (your own apps); a theme switch restarts the real one
  pkill -f "waybar -c $bar" >/dev/null 2>&1 || true
  systemctl --user stop waybar.service >/dev/null 2>&1 || pkill -x waybar || true
  waybar -c "$bar" >/dev/null 2>&1 &
  sleep 1
}
rm -f -- "${XDG_RUNTIME_DIR:-/tmp}/floral-peek"
"$peek"  # an empty workspace, so the widgets show and this terminal doesn't
"$floral" widgets city Paris >/dev/null 2>&1 || true

theme() {  # switch theme and show the wallpaper it ships with
  "$switch" --no-transition "$1" >/dev/null
  local pic
  for pic in "$cfg/wallpapers/$1".{jpg,png,webp}; do
    if [[ -f $pic ]]; then
      # Per monitor: theme-switch sets a personal theme wallpaper that way, and it beats ",pic".
      hyprctl monitors -j | python3 -c 'import json,sys; print(*(m["name"] for m in json.load(sys.stdin)), sep="\n")' |
        while read -r mon; do hyprctl hyprpaper wallpaper "$mon,$pic,cover" >/dev/null 2>&1 || true; done
      break
    fi
  done
  trayless
  sleep 3
}

grab() { grim "$out/$1.png"; echo "  saved $1.png"; }

part() {  # part NAME CLOSE-COMMAND OPEN-COMMAND...
  local name=$1 close=$2; shift 2
  echo "Taking $name..."
  "$@" >/dev/null 2>&1 &
  sleep "$wait_s"
  grab "$name"
  hyprctl dispatch sendshortcut ',Escape,' >/dev/null 2>&1 || true
  sleep 0.6
  [[ -z $close ]] || bash -c "$close" >/dev/null 2>&1 || true
  sleep 0.6
}

countdown() {  # countdown NAME "what to do"
  echo "$1: $2"
  local i
  for i in 5 4 3 2 1; do printf '  %s...\r' "$i"; sleep 1; done
  grab "$1"
}

for t in sportcar matte-black hearth dark-floral; do
  echo "Taking $t..."
  theme "$t"
  grim -t jpeg -q 85 "$out/$t.jpg"
done

# Dark Floral is on screen now.
part launcher "$cfg/hypr/launcher/launcher.py hide" "$cfg/hypr/launcher/launcher.py" show
part calculator "pkill -f hypr/calculator" "$cfg/hypr/scripts/launcher_tools.sh" calc
part emoji "pkill -f hypr/emoji" "$cfg/hypr/scripts/launcher_tools.sh" emoji
part notifications "swaync-client -cp" /usr/bin/python "$cfg/swaync/panel.py" calendar
part quick-settings "/usr/bin/python $cfg/swaync/quick_panel.py --close" /usr/bin/python "$cfg/swaync/panel.py" right
part power-menu "pkill -f hypr/powermenu" "$cfg/hypr/scripts/wlogout.sh"
# Close the menu and the shortcuts' launchers before their overlays: a killed overlay
# makes them fall back to a rofi list.
part floral-menu "pkill -f 'floral menu\$'; pkill -f hypr/menu/menu.py" "$floral" menu
part shortcuts "pkill -f 'keybinds_cheatsheet.sh\$'; pkill -f hypr/cheatsheet/cheatsheet.py" \
  "$cfg/hypr/scripts/keybinds_cheatsheet.sh"
part gallery-themes "pkill -f hypr/gallery" /usr/bin/python "$cfg/hypr/gallery/gallery.py" themes
# An empty HOME: the gallery then lists only the shipped wallpapers, not ~/Pictures/Wallpapers.
part gallery-wallpapers "pkill -f hypr/gallery" env HOME="$bare" XDG_CONFIG_HOME="$cfg" \
  XDG_CACHE_HOME="${XDG_CACHE_HOME:-$HOME/.cache}" /usr/bin/python "$cfg/hypr/gallery/gallery.py" wallpapers
part gallery-bars "pkill -f hypr/gallery" /usr/bin/python "$cfg/hypr/gallery/gallery.py" bars
part welcome "pkill -f hypr/welcome" "$floral" welcome
echo 'Taking volume popup...'
"$cfg/osd/osd-ctl" volume-up >/dev/null 2>&1 || true
sleep 0.4
grab volume-popup
"$cfg/osd/osd-ctl" volume-down >/dev/null 2>&1 || true
sleep 2

countdown dock 'move the mouse to the bottom edge of the screen and keep it there'
countdown window-switcher 'open two or three windows, then hold Alt and tap Tab once (keep holding Alt)'
echo "Done. Saved in $out. Check each picture before sharing it."
