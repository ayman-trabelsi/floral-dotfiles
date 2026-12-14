#!/usr/bin/env bash
# Battery for the lock screen's top-right corner: an icon and the level, "+" while
# charging. Prints nothing on computers without a battery.
for bat in /sys/class/power_supply/BAT*; do
    [ -r "$bat/capacity" ] || continue
    level=$(cat "$bat/capacity")
    status=$(cat "$bat/status" 2>/dev/null)
    icons=(󰂎 󰁺 󰁻 󰁼 󰁽 󰁾 󰁿 󰂀 󰂁 󰂂 󰁹)
    icon=${icons[$((level / 10))]}
    [ "$status" = Charging ] && icon=󰂄
    echo "$icon  $level%"
    exit 0
done
