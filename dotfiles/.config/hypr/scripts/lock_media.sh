#!/usr/bin/env bash
# What is playing, for the lock screen (design/hyprlock.conf runs this every second or two).
#   lock_media.sh title    the track title, or nothing when no player is playing or paused
#   lock_media.sh artist   "Artist" (and "· Paused" when paused), or nothing
#   lock_media.sh art      a path to the cover art: the player's own file, a cached copy of
#                          a web cover, or a transparent picture when there is none
# The media keys keep working on the lock screen, so this is all the lock needs to show.
set -u
mode=${1:-title}
cache=${XDG_CACHE_HOME:-$HOME/.cache}/floral/lock-cover
blank=${FLORAL_LOCK_BLANK:-$HOME/.config/design/lock-blank.png}

# The player to show: playerctld follows the one used last; else the first that is playing.
player() {
    if playerctl -p playerctld status >/dev/null 2>&1; then
        echo playerctld
        return
    fi
    playerctl -a metadata --format '{{playerName}} {{status}}' 2>/dev/null \
        | awk '$2 == "Playing" { print $1; exit }'
}

# Pango markup: the lock screen would read & and < as markup.
escape() { sed -e 's/&/\&amp;/g' -e 's/</\&lt;/g' -e 's/>/\&gt;/g'; }

# At most this many characters, with an ellipsis.
clip() { awk -v n="$1" '{ if (length($0) > n) print substr($0, 1, n - 1) "…"; else print }'; }

name=$(player)
status=$([ -n "$name" ] && playerctl -p "$name" status 2>/dev/null)
if [ "$status" != Playing ] && [ "$status" != Paused ]; then
    [ "$mode" = art ] && echo "$blank"
    exit 0
fi

case $mode in
    title)
        playerctl -p "$name" metadata --format '{{title}}' 2>/dev/null | clip 48 | escape ;;
    artist)
        artist=$(playerctl -p "$name" metadata --format '{{artist}}' 2>/dev/null | clip 40 | escape)
        [ "$status" = Paused ] && artist="${artist:+$artist · }Paused"
        printf '%s\n' "$artist" ;;
    art)
        url=$(playerctl -p "$name" metadata mpris:artUrl 2>/dev/null)
        case $url in
            file://*)
                path=$(python3 -c 'import sys, urllib.parse; print(urllib.parse.unquote(sys.argv[1][7:]))' "$url")
                [ -f "$path" ] && echo "$path" || echo "$blank" ;;
            http://*|https://*)
                mkdir -p "$cache"
                base="$cache/$(printf '%s' "$url" | sha1sum | cut -c1-16)"
                file=$(ls "$base".* 2>/dev/null | head -n1)
                if [ -z "$file" ]; then
                    # Short timeout: the lock screen waits for this. The lock reads the picture
                    # type from its extension, so name it after the file's first bytes.
                    if curl -fsL --max-time 3 -o "$base.part" "$url"; then
                        case $(head -c 12 "$base.part" | od -An -tx1 | tr -d ' \n') in
                            89504e47*) file="$base.png" ;;
                            ffd8*) file="$base.jpg" ;;
                            52494646????????57454250) file="$base.webp" ;;
                        esac
                        [ -n "$file" ] && mv "$base.part" "$file"
                    fi
                    rm -f "$base.part"
                    # Keep the 8 newest covers.
                    ls -1t "$cache" 2>/dev/null | tail -n +9 | sed "s|^|$cache/|" | xargs -r rm -f
                fi
                [ -n "$file" ] && [ -s "$file" ] && echo "$file" || echo "$blank" ;;
            *) echo "$blank" ;;
        esac ;;
    *) echo "usage: lock_media.sh title|artist|art" >&2; exit 2 ;;
esac
