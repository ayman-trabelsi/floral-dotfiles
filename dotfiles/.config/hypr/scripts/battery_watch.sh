#!/usr/bin/env bash
# Low-battery guard, run every 2 min by battery-watch.timer.
# Discharging: warn once at <=15%, warn again (critical) at <=8%, suspend at <=5%.
# Suspend (or hibernate, see suspend.sh) ignores the stay-awake inhibitor on purpose: losing the session is worse than sleeping.
WARN=${BATTERY_WARN:-15} CRIT=${BATTERY_CRIT:-8} SLEEP=${BATTERY_SLEEP:-5}
STATE="${XDG_RUNTIME_DIR:-/tmp}/battery-watch.level"   # last level we notified for

bat=${BATTERY_PATH:-$(ls -d /sys/class/power_supply/BAT* 2>/dev/null | head -1)}  # override for testing
[ -n "$bat" ] || exit 0
cap=$(cat "$bat/capacity") status=$(cat "$bat/status")

# Time left from the battery's own rate, like "1 h 10 min"; "a little while" when unknown.
remaining() {
    local now rate
    now=$(cat "$bat/energy_now" 2>/dev/null || cat "$bat/charge_now" 2>/dev/null)
    rate=$(cat "$bat/power_now" 2>/dev/null || cat "$bat/current_now" 2>/dev/null)
    if [ -n "$now" ] && [ -n "$rate" ] && [ "$rate" -gt 0 ] 2>/dev/null; then
        local minutes=$(( now * 60 / rate ))
        if [ "$minutes" -ge 60 ]; then echo "$((minutes / 60)) h $((minutes % 60)) min"; else echo "$minutes min"; fi
    else
        echo "a little while"
    fi
}

HERE=$(dirname -- "$(readlink -f -- "$0")")

# One popup at a time: each warning replaces the last instead of stacking up.
note() {  # note URGENCY ICON TITLE BODY [ACTION=Label ...]
    local urgency=$1 icon=$2 title=$3 body=$4
    shift 4
    notify-send -a Battery -u "$urgency" -i "$icon" -h string:x-canonical-private-synchronous:floral-battery \
        "$@" "$title" "$body" 2>/dev/null
}

# Warnings offer the battery saver when it is not already on (its own popup confirms it).
# The script waits for the answer itself: systemd ends a oneshot unit's leftover
# processes, and the timer does not start it again while it waits (at most 90 s).
warn() {  # warn URGENCY ICON TITLE BODY
    local action
    if "$HERE/power_mode.sh" status 2>/dev/null | grep -q 'active=no'; then
        action=$(timeout 90 notify-send -a Battery -u "$1" -i "$2" \
            -h string:x-canonical-private-synchronous:floral-battery \
            -A saver="Turn on battery saver" "$3" "$4" 2>/dev/null)
        [ "$action" = saver ] && "$HERE/power_mode.sh" on
    else
        note "$@"
    fi
    return 0
}

if [ "$status" != Discharging ]; then rm -f "$STATE"; exit 0; fi
last=$(cat "$STATE" 2>/dev/null || echo none)

if [ "$cap" -le "$SLEEP" ]; then
    note critical battery-empty "Battery ${cap}%" "Suspending in 5 seconds to protect your session. Plug in to stay awake."
    sleep 5
    # With `floral hibernate on`, hibernate straight away: a suspended laptop at 5% may die and lose the session.
    [ "$(cat "$bat/status")" = Discharging ] && "$HOME/.config/hypr/scripts/suspend.sh" --now --check-inhibitors=no
elif [ "$cap" -le "$CRIT" ] && [ "$last" != crit ]; then
    echo crit > "$STATE"
    warn critical battery-caution "Battery critical: ${cap}%" "Plug in now. The laptop suspends at ${SLEEP}%."
elif [ "$cap" -le "$WARN" ] && [ "$last" = none ]; then
    echo warn > "$STATE"
    warn normal battery-low "Battery low: ${cap}%" "Plug in soon. About $(remaining) left."
fi
