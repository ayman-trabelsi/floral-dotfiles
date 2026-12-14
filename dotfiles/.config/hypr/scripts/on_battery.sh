#!/usr/bin/env bash
# Exit 0 only when this machine is running on its own battery right now.
# Used by hypridle's battery-only listeners and battery saver mode.
# A desktop profile (floral profile desktop) never counts as on battery, so a
# UPS or a wireless mouse reporting a "battery" can't dim or lock a desktop.
# The charger decides, not the battery status: plugged in at a charge limit, or
# under heavy load, many batteries flip between "Not charging" and "Discharging"
# every few seconds, which used to switch battery saver on and off over and over.
state=${XDG_STATE_HOME:-$HOME/.local/state}/floral
supplies=${POWER_SUPPLY_ROOT:-/sys/class/power_supply}  # override for testing
[[ $(cat "$state/profile" 2>/dev/null) == desktop ]] && exit 1
for supply in "$supplies"/*; do
  case $(cat "$supply/type" 2>/dev/null) in
    Mains|USB|USB_C|USB_PD|USB_PD_DRP|Wireless)
      [[ $(cat "$supply/online" 2>/dev/null) == 1 ]] && exit 1 ;;
  esac
done
for bat in "$supplies"/*; do
  [[ $(cat "$bat/type" 2>/dev/null) == Battery && $(cat "$bat/scope" 2>/dev/null) != Device ]] || continue
  [[ $(cat "$bat/status" 2>/dev/null) == Discharging ]] && exit 0
done
exit 1
