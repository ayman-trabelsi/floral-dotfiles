#!/usr/bin/env bash
# Put Floral on this PC without touching other apps' settings, then run the installer.
# The repository is cloned to ~/.local/share/floral-dotfiles, and each folder in its
# dotfiles/.config is linked into ~/.config. Only folders Floral ships are replaced,
# and anything already there is moved to a backup first.
#
# Nothing has to be typed after the script name: it downloads Floral from the
# official repository, or from the same place as the copy it is run from.
set -euo pipefail

DEFAULT_URL=https://github.com/ayman-trabelsi/floral-dotfiles.git

usage() {
  cat <<'HELP'
Usage: bash bootstrap.sh [--dry-run] [--no-install] [--branch NAME] [--url URL] [install options]
  --dry-run      Download to a temporary folder, list what would be moved to the backup, change nothing.
  --no-install   Only download and link Floral; do not run setup/install.sh afterwards.
  --branch NAME  Branch to install (default: main).
  --url URL      Repository to download (default: the official Floral repository,
                 or the origin of the clone this script is run from).
Any other option (--keyboard fr, --profile laptop, --aur, --no-sddm) goes to install.sh.
The older form `bash bootstrap.sh <repository-url> [branch]` still works.
HELP
}

dry_run=false
run_install=true
url=
branch=
install_args=()
positional=()
while (( $# )); do
  case "$1" in
    --help|-h) usage; exit 0 ;;
    --dry-run|-n) dry_run=true; shift ;;
    --no-install) run_install=false; shift ;;
    --branch|--url)
      [[ $# -ge 2 && -n $2 ]] || { echo "Supply a value after $1." >&2; exit 1; }
      if [[ $1 == --url ]]; then url=$2; else branch=$2; fi
      shift 2 ;;
    --keyboard|--profile)
      [[ $# -ge 2 ]] || { echo "Supply a value after $1." >&2; exit 1; }
      install_args+=("$1" "$2"); shift 2 ;;
    -*) install_args+=("$1"); shift ;;
    *) positional+=("$1"); shift ;;
  esac
done
(( ${#positional[@]} <= 2 )) || { usage >&2; exit 1; }
[[ -n $url || ${#positional[@]} == 0 ]] || url=${positional[0]}
[[ -n $branch || ${#positional[@]} -lt 2 ]] || branch=${positional[1]}
branch=${branch:-main}

[[ $(id -u) != 0 ]] || { echo 'Run as your normal desktop user, not root.' >&2; exit 1; }
cfg=${XDG_CONFIG_HOME:-$HOME/.config}
[[ $cfg == "$HOME/.config" ]] || { echo 'Floral requires the default XDG_CONFIG_HOME (~/.config).' >&2; exit 1; }
if [[ -e $cfg/.git ]]; then
  echo "$cfg is an older Floral install (one Git repository). Upgrade it once with:" >&2
  echo "  bash <(git -C ~/.config show origin/main:setup/upgrade.sh)" >&2
  exit 1
fi
if ! command -v git >/dev/null; then
  if ! $dry_run && command -v pacman >/dev/null; then
    echo 'Git is needed to download Floral; installing it now.'
    sudo pacman -S --needed git
  else
    echo 'Install git first: sudo pacman -S git' >&2; exit 1
  fi
fi
dest=$HOME/.local/share/floral-dotfiles

# The Floral clone this script lives in, if any (empty when run through curl).
self=
here=${BASH_SOURCE[0]:-}
if [[ -f $here ]]; then
  here=$(cd -- "$(dirname -- "$here")/.." 2>/dev/null && pwd -P) || here=
  if [[ -n $here && -f $here/dotfiles/.config/desktop/floral && -e $here/.git ]]; then
    self=$here
  fi
fi
dest_real=$(realpath -m "$dest")

# Reuse an existing clone at the install location (cloned there by hand, or left
# by a bootstrap that stopped); otherwise download.
reuse=false
if [[ -e $dest ]]; then
  if [[ ! -f $dest/dotfiles/.config/desktop/floral ]]; then
    echo "$dest already exists but is not a Floral clone; move it away first." >&2; exit 1
  fi
  if [[ $(realpath "$cfg/desktop" 2>/dev/null) == "$(realpath "$dest/dotfiles/.config/desktop")" ]]; then
    echo "Floral is already installed in $dest." >&2
    echo 'Update it with: floral update   (rerun the installer: bash ~/.local/share/floral-dotfiles/setup/install.sh)' >&2
    exit 1
  fi
  reuse=true
fi
if ! $reuse && [[ -z $url ]]; then
  if [[ -n $self ]]; then
    url=$(git -C "$self" remote get-url origin 2>/dev/null) || url=
  fi
  url=${url:-$DEFAULT_URL}
fi

if $dry_run; then
  if $reuse; then
    repo=$dest rev=HEAD
  else
    tmp=$(mktemp -d)
    trap 'rm -rf "$tmp"' EXIT
    git clone -q --depth 1 --no-checkout --branch "$branch" "$url" "$tmp/repo"
    repo=$tmp/repo rev=$branch
  fi
  echo "Dry run: nothing was changed. bootstrap.sh would download Floral to $dest"
  echo "and link its folders into $cfg."
  found=0
  while IFS= read -r top; do
    [[ $top == .gitignore ]] && continue
    if [[ -e $cfg/$top || -L $cfg/$top ]]; then
      (( found )) || echo 'These are moved to ~/floral-backup-<date> first (everything else in ~/.config stays):'
      echo "  - $top"
      found=1
    fi
  done < <(git -C "$repo" ls-tree --name-only "$rev" dotfiles/.config/ | sed 's#^dotfiles/.config/##')
  (( found )) || echo 'Nothing in ~/.config would be moved: none of its folders are ones Floral ships.'
  echo 'Then it runs setup/install.sh; add --dry-run to it to list what the install would change.'
  exit 0
fi

mkdir -p "$cfg" "${dest%/*}"

if $reuse; then
  echo "Using the Floral clone already in $dest."
else
  echo "Downloading Floral from $url ($branch)…"
  # Only the latest commit: old history (and old images) is not needed to run Floral.
  # For the full history later: git -C ~/.local/share/floral-dotfiles fetch --unshallow
  git clone -q --depth 1 --branch "$branch" "$url" "$dest"
fi
src=$dest/dotfiles/.config
[[ -f $src/desktop/floral ]] || { rm -rf "$dest"; echo "$url is not a Floral repository (no dotfiles/.config)." >&2; exit 1; }

backup=$HOME/floral-backup-$(date +%Y%m%d-%H%M%S)
moved=0
while IFS= read -r top; do
  [[ $top == .gitignore ]] && continue
  if [[ -L $cfg/$top && $(readlink -f "$cfg/$top") == "$(readlink -f "$src/$top")" ]]; then
    continue
  fi
  if [[ -e $cfg/$top || -L $cfg/$top ]]; then
    mkdir -p "$backup"
    mv "$cfg/$top" "$backup/$top"
    moved=1
  fi
  ln -s "$src/$top" "$cfg/$top"
done < <(git -C "$src" ls-tree --name-only HEAD)

if (( moved )); then
  printf '%s\n' "$backup" > "$HOME/.floral-backup-path"
  echo "Replaced folders were moved to $backup"
fi
echo "Floral is in $dest, linked into $cfg."

leftover=
[[ -z $self || $self == "$dest_real" ]] || leftover=$self
if ! $run_install; then
  echo "Next: bash ~/.local/share/floral-dotfiles/setup/install.sh"
  [[ -z $leftover ]] || echo "The copy in $leftover is no longer needed; you can delete it."
  exit 0
fi
echo 'Running the installer…'
bash "$dest/setup/install.sh" "${install_args[@]}"
[[ -z $leftover ]] || echo "The copy in $leftover is no longer needed; you can delete it: rm -rf $leftover"
