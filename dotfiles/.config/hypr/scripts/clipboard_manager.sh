#!/usr/bin/env bash
# Clipboard history (Super+C). Opens the Floral picker; the rofi list below is the
# fallback when the GTK picker cannot start.

picker="$HOME/.config/hypr/clipboard/clipboard.py"
if [ -f "$picker" ] && /usr/bin/python -c 'import gi; gi.require_version("Gtk", "3.0")' 2>/dev/null; then
    exec /usr/bin/python "$picker"
fi

CLEAR_LABEL="🗑️ Clear Clipboard History (Wipe All)"

# Retrieve existing clipboard items from cliphist
clip_list=$(cliphist list)

if [ -n "$clip_list" ]; then
    # Default selection starts at row 1 (the most recent copied item)
    # Row 0 is the clear option, so pressing Enter directly still copies the last item
    chosen=$(printf '%s\n%s\n' "$CLEAR_LABEL" "$clip_list" | rofi -dmenu -p "Clipboard" -selected-row 1)
else
    chosen=$(printf '%s\n' "$CLEAR_LABEL" | rofi -dmenu -p "Clipboard")
fi

case "$chosen" in
    "")
        # Canceled / closed with Esc
        exit 0
        ;;
    "$CLEAR_LABEL")
        cliphist wipe && wl-copy --clear
        notify-send -u low -i edit-clear "Clipboard" "Clipboard history and active selection cleared."
        ;;
    *)
        printf '%s' "$chosen" | cliphist decode | wl-copy
        ;;
esac
