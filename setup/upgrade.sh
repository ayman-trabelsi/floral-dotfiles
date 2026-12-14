#!/usr/bin/env bash
# One-time upgrade of an older Floral install, where ~/.config itself was the Git
# repository, to the current layout: the repository in
# ~/.local/share/floral-dotfiles with its folders linked into ~/.config.
# Your personal files move with it; the old folders are kept in ~/floral-old-layout-<time>/.
# Usage: bash <(git -C ~/.config show origin/main:setup/upgrade.sh) [--plan]
set -euo pipefail
[[ $(id -u) != 0 ]] || { echo 'Run as your normal desktop user, not root.' >&2; exit 1; }
cfg=${XDG_CONFIG_HOME:-$HOME/.config}
dest=$HOME/.local/share/floral-dotfiles
if [[ ! -d $cfg/.git ]]; then
  echo "Nothing to upgrade: $cfg is not an older Floral install."
  exit 0
fi
remote=$(git -C "$cfg" config --get branch.main.remote || echo origin)
url=$(git -C "$cfg" remote get-url "$remote")
if [[ -d $dest/.git ]]; then
  git -C "$dest" pull -q --ff-only
else
  mkdir -p "${dest%/*}"
  echo "Downloading Floral into $dest ..."
  git clone -q --branch main "$url" "$dest"
fi
exec python3 "$dest/setup/upgrade.py" --config "$cfg" --clone "$dest" "$@"
