#!/usr/bin/env bash
# Screenshots (Print keys): hyprshot takes the picture, this script names it and shows a
# notification with the picture and what to do next.
#   screenshot.sh screen|area|window       Save to $HYPRSHOT_DIR (and copy it)
#   screenshot.sh screen|area|window copy  Copy only, nothing is saved
#   screenshot.sh annotate                 Mark up an area in satty, then save or copy from there
# Esc while choosing an area or window cancels quietly.
set -u

DIR="${HYPRSHOT_DIR:-$HOME/Pictures/Screenshots}"
APP=Screenshot

mode_flags() {
    case $1 in
        screen) echo "-m output -m active" ;;
        area) echo "-m region" ;;
        window) echo "-m window" ;;
        *) return 1 ;;
    esac
}

need() {
    command -v "$1" >/dev/null && return 0
    notify-send -a "$APP" -u critical -i dialog-error "$APP" "Install $1: sudo pacman -S $1" 2>/dev/null
    exit 1
}

saved() {  # notification with actions, in the background so the key returns at once
    local file=$1
    (
        local action
        action=$(notify-send -a "$APP" -i "$file" -h "string:image-path:$file" -t 8000 \
            -A edit=Annotate -A open=Open -A folder="Open folder" \
            "Screenshot saved" "${file##*/} · also copied" 2>/dev/null)
        case $action in
            edit) satty --filename "$file" --output-filename "$file" >/dev/null 2>&1 ;;
            open) xdg-open "$file" >/dev/null 2>&1 ;;
            folder) xdg-open "${file%/*}" >/dev/null 2>&1 ;;
        esac
    ) >/dev/null 2>&1 &
    disown
}

what=${1:-area}
if [[ $what == annotate ]]; then
    need hyprshot
    need satty
    mkdir -p "$DIR"
    hyprshot -m region --raw 2>/dev/null \
        | satty --filename - --output-filename "$DIR/annotated-$(date +%F_%H-%M-%S).png"
    exit 0
fi

flags=$(mode_flags "$what") || { echo "usage: ${0##*/} screen|area|window [copy] | annotate" >&2; exit 2; }
need hyprshot
if [[ ${2:-} == copy ]]; then
    tmp=$(mktemp --suffix=.png "${XDG_RUNTIME_DIR:-/tmp}/floral-shot-XXXXXX")
    # shellcheck disable=SC2086  # flags are separate words on purpose
    hyprshot $flags --raw > "$tmp" 2>/dev/null
    if [[ -s $tmp ]]; then  # empty when Esc cancelled the choice
        wl-copy --type image/png < "$tmp"
        notify-send -a "$APP" -i "$tmp" -h "string:image-path:$tmp" -t 2500 \
            "Copied to the clipboard" "Paste it anywhere with Ctrl+V" 2>/dev/null
    fi
    # The notification has read the picture by now; keep the copy in memory only.
    (sleep 5; rm -f "$tmp") >/dev/null 2>&1 &
    exit 0
fi

mkdir -p "$DIR"
name="screenshot-$(date +%F_%H-%M-%S).png"
# shellcheck disable=SC2086
hyprshot $flags --silent -o "$DIR" -f "$name" 2>/dev/null
[[ -s $DIR/$name ]] && saved "$DIR/$name"
exit 0
