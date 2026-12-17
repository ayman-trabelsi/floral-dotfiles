#!/usr/bin/env bash
# Install the repo into a throwaway $HOME the way a fresh install would, then ask
# the installed Hyprland to parse the resulting config without starting it.
# Run as a normal user (Hyprland refuses root).
set -euo pipefail
src=$(git -C "$(dirname -- "$0")" rev-parse --show-toplevel)
export HOME XDG_RUNTIME_DIR
unset XDG_CONFIG_HOME  # Floral uses the default ~/.config; CI runners may set it elsewhere
HOME=$(mktemp -d)
# Hyprland refuses to start, even just to verify, without a runtime dir.
XDG_RUNTIME_DIR="$HOME/.run"
mkdir -m 700 "$XDG_RUNTIME_DIR"
trap 'rm -rf "$HOME"' EXIT
# The clone in ~/.local/share and its folders linked into ~/.config, as setup/bootstrap.sh leaves them.
clone=$HOME/.local/share/floral-dotfiles
mkdir -p "${clone%/*}" "$HOME/.config"
cp -R -- "$src" "$clone"
python3 "$clone/dotfiles/.config/desktop/links.py" "$clone/dotfiles/.config" "$HOME/.config"
cd "$HOME/.config"

# Seed shipped templates and generate the design files hyprland.lua dofile()s.
python3 -c 'import sys; sys.path.insert(0, "desktop"); from defaults import seed_defaults; seed_defaults(".")'
echo dark-floral > themes/.current
python3 design/apply.py --no-reload

Hyprland --version | head -n1
# Modules and custom files load under pcall at login; strict mode lets errors through.
export FLORAL_STRICT=1
verify() {
    local out
    out=$(Hyprland --verify-config -c "$HOME/.config/hypr/hyprland.lua" 2>&1) || { echo "$out"; exit 1; }
    echo "$out"
    # --verify-config exits 0 even on errors; success is the literal "config ok".
    grep -qx 'config ok' <<<"$out" || { echo "hyprland: $1 has errors (see above)" >&2; exit 1; }
}
verify 'the shipped config'

# hypr/custom/: an override file loads after its module and can change options and add binds.
mkdir -p hypr/custom
cat > hypr/custom/look.lua <<'LUA'
hl.config({ general = { gaps_in = 3, gaps_out = 6 } })
LUA
cat > hypr/custom/keybinds.lua <<'LUA'
hl.bind("SUPER + ALT + T", hl.dsp.exec_cmd("kitty"))
LUA
verify 'the config with hypr/custom/ overrides'

# Settings › Keys: a changed, a turned-off and an added shortcut, written as Settings writes them.
python3 - <<'PY'
import sys
sys.path.insert(0, 'hypr/settings')
import keys
state = keys.empty()
state['change'] = {'terminal': 'SUPER + ALT + RETURN'}
state['off'] = ['notes']
state['add'] = [{'keys': 'SUPER + ALT + Z', 'command': 'notify-send "hi"', 'label': 'Hello'}]
keys.save('.', state, reload=False)
PY
verify 'the config with Settings › Keys choices'

# Battery saver and gaming mode both on: hypr/power.lua sets their lighter look last.
mkdir -p "$HOME/.local/state/floral"
echo on > "$HOME/.local/state/floral/power-mode"
echo none > "$XDG_RUNTIME_DIR/floral-gaming"
verify 'the config with battery saver and gaming mode on'
rm -f "$XDG_RUNTIME_DIR/floral-gaming" "$HOME/.local/state/floral/power-mode"
# A broken custom file must be caught (strict here; skipped with a log line at login).
echo 'this is not lua' > hypr/custom/input.lua
if grep -qx 'config ok' <<<"$(Hyprland --verify-config -c "$HOME/.config/hypr/hyprland.lua" 2>&1)"; then
    echo 'hyprland: a broken hypr/custom/ file was not reported' >&2; exit 1
fi
echo 'broken custom file reported: ok'
