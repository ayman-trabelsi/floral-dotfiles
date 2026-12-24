#!/usr/bin/env bash
# Retake the README theme pictures from your running Floral desktop.
#
#   bash docs/screenshots/take.sh                 # all four themes
#   bash docs/screenshots/take.sh hearth sportcar # only these
#   FLORAL_SHOT_DIR=~/Pictures/floral bash docs/screenshots/take.sh  # save somewhere else
#
# Each theme is applied without the cross-fade, the desktop settles for a few seconds,
# then the whole screen is saved as docs/screenshots/<theme>.jpg (what the README shows),
# or in $FLORAL_SHOT_DIR when set.
# Notifications are paused while it runs and your theme comes back at the end.
# Look at every picture before committing: it shows whatever is on screen.
set -euo pipefail

here=${FLORAL_SHOT_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)}
mkdir -p "$here"
switch=$(command -v theme-switch || echo "$HOME/.config/themes/theme-switch")
themes=("$@")
(( ${#themes[@]} )) || themes=(dark-floral sportcar matte-black hearth)
wait_s=${FLORAL_SHOT_WAIT:-4}

command -v grim >/dev/null || { echo 'grim is missing: sudo pacman -S grim' >&2; exit 1; }
[[ -n ${HYPRLAND_INSTANCE_SIGNATURE:-} ]] || { echo 'Run this inside your Hyprland session.' >&2; exit 1; }

before=$(cat "$HOME/.config/themes/.current" 2>/dev/null || true)
dnd=$(swaync-client -D 2>/dev/null || echo false)
swaync-client -dn >/dev/null 2>&1 || true
restore() {
  [[ $dnd == true ]] || swaync-client -df >/dev/null 2>&1 || true
  if [[ -n $before ]]; then "$switch" --no-transition "$before" >/dev/null 2>&1 || true; fi
}
trap restore EXIT

for theme in "${themes[@]}"; do
  echo "Taking $theme..."
  "$switch" --no-transition "$theme" >/dev/null
  sleep "$wait_s"
  grim -t jpeg -q 85 "$here/$theme.jpg"
done
echo "Saved in $here. Check each picture, then commit them."
