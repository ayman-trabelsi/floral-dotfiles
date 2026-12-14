#!/usr/bin/env bash

# Adaptive Fastfetch launcher for Kitty
# Dynamically adapts logo and layout to terminal window dimensions (cols & lines)

# Determine terminal dimensions
cols=$(tput cols 2>/dev/null)
lines=$(tput lines 2>/dev/null)

[[ -z "$cols" || "$cols" -le 0 ]] && cols=80
[[ -z "$lines" || "$lines" -le 0 ]] && lines=24

# Kitty shows the theme's terminal picture; other terminals use floral text.
# design/apply.py picks it (see "Terminal picture" in themes/README.md) and writes
# a picture path, or logo:<name> for a Fastfetch built-in logo, to
# design/terminal-image. FASTFETCH_IMAGE overrides it. Nothing set: the full Arch logo.
ROOT=$(CDPATH='' cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
MODE="${FASTFETCH_MODE:-${KITTY_WINDOW_ID:+image}}"
FLORAL_IMAGE="${FASTFETCH_IMAGE:-}"
if [ -z "$FLORAL_IMAGE" ]; then
    if [ -f "$ROOT/../design/terminal-image" ]; then
        IFS= read -r FLORAL_IMAGE < "$ROOT/../design/terminal-image"
    fi
    FLORAL_IMAGE="${FLORAL_IMAGE:-logo:arch}"
fi
floral=(--logo-type file --logo "$ROOT/dark-floral.txt"
        --logo-color-1 '#d9d9d9' --logo-color-2 '#929292' --logo-color-3 '#ededed')
if [ ! -f "$ROOT/dark-floral.txt" ]; then
    floral=(--logo auto)
fi
# A built-in logo (e.g. arch, arch_small) works in every terminal.
if [[ "$FLORAL_IMAGE" == logo:* ]]; then
    logo="${FLORAL_IMAGE#logo:}"
    if [ "$logo" = none ]; then floral=(--logo none); else floral=(--logo-type builtin --logo "$logo"); fi
    FLORAL_IMAGE=""
fi

if [ "$MODE" = "image" ] && [ -f "$FLORAL_IMAGE" ] && [ "$cols" -ge 70 ] && [ "$lines" -ge 16 ]; then
    # Dynamically scale image width based on terminal columns (clamped between 18 and 32)
    img_width=$(( cols * 22 / 100 ))
    (( img_width < 18 )) && img_width=18
    (( img_width > 32 )) && img_width=32

    if [ "$lines" -ge 24 ]; then
        fastfetch --logo-type kitty --logo "$FLORAL_IMAGE" --logo-width "$img_width" --disable-linewrap
    else
        fastfetch --logo-type kitty --logo "$FLORAL_IMAGE" --logo-width "$img_width" \
            -s Title:OS:Host:Kernel:Uptime:Packages:Shell:WM:CPU:GPU:Memory:Disk \
            --disable-linewrap
    fi
else
    # ASCII adaptive layout
    if [ "$cols" -ge 105 ] && [ "$lines" -ge 24 ]; then
        # Large window: Floral logo and full specs
        fastfetch "${floral[@]}" --disable-linewrap

    elif [ "$cols" -ge 70 ] && [ "$lines" -ge 16 ]; then
        # Medium window (splits, floating windows): Floral logo and concise specs
        fastfetch "${floral[@]}" \
            -s Title:OS:Host:Kernel:Uptime:Packages:Shell:WM:CPU:GPU:Memory:Disk \
            --disable-linewrap

    elif [ "$cols" -ge 45 ] && [ "$lines" -ge 18 ]; then
        # Narrow window: Floral logo on top
        fastfetch "${floral[@]}" --logo-position top \
            -s Title:OS:Kernel:Uptime:Memory:Disk \
            --disable-linewrap

    else
        # Small / compact window: Minimal specs, no logo to prevent scrolling or wrapping
        fastfetch -l none \
            -s Title:OS:Kernel:Uptime:Memory \
            --disable-linewrap
    fi
fi
