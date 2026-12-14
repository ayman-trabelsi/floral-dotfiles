#!/usr/bin/env bash
# Smart playerctl controller for media key & Waybar actions

ACTION="${1:-play-pause}"

# If playerctld daemon is running, use it
if pgrep -x "playerctld" >/dev/null 2>&1; then
    playerctl -p playerctld "$ACTION" 2>/dev/null && exit 0
fi

# Otherwise, check if any player is actively Playing
PLAYING_PLAYER=$(playerctl -a metadata --format "{{playerName}};;;{{status}}" 2>/dev/null | grep ";;;Playing" | head -n1 | cut -d';' -f1)

if [ -n "$PLAYING_PLAYER" ]; then
    playerctl -p "$PLAYING_PLAYER" "$ACTION"
else
    # Fallback: send action to default player
    playerctl "$ACTION"
fi
