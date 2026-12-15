#!/usr/bin/env bash
# Put Floral on this PC without touching other apps' settings, then run the installer.
# The repository is cloned to ~/.local/share/floral-dotfiles, and each folder in its
# dotfiles/.config is linked into ~/.config. Only folders Floral ships are replaced,
# and anything already there is moved to a backup first.
#
# Order: check the options, pick one commit, download exactly that commit, let its
# installer check this system (install.sh --preflight), and only then move folders.
# Each move is written to a journal in the backup folder first, so a run that stops
# halfway can be finished (run it again) or undone (--rollback).
set -euo pipefail

DEFAULT_URL=https://github.com/ayman-trabelsi/floral-dotfiles.git

usage() {
  cat <<'HELP'
Usage: bash bootstrap.sh [--dry-run] [--no-install] [--branch NAME] [--commit SHA] [--url URL] [install options]
  --dry-run      Download the commit it would install to a temporary folder and print the whole
                 plan (folders moved aside, packages, services, firewall, login); change nothing.
  --no-install   Only download and link Floral; do not run setup/install.sh afterwards.
  --branch NAME  Branch to install (default: main). Its newest commit is picked once and
                 that commit is what gets installed, even if the branch moves meanwhile.
  --commit SHA   Install exactly this commit (a release command pins one this way). The
                 clone still follows --branch (default main) for floral update.
  --url URL      Repository to download (default: the official Floral repository, or the
                 clone this script is run from, at the commit it has checked out).
  --rollback     Undo a bootstrap that stopped halfway: remove its links and move the
                 saved folders back into ~/.config.
Any other option (--keyboard fr, --profile laptop, --aur, --no-sddm, --firewall) goes to
install.sh, which checks it before anything is moved.
The older form `bash bootstrap.sh <repository-url> [branch]` still works.
HELP
}

dry_run=false
run_install=true
rollback=false
url=
branch=
commit=
install_args=()
positional=()
while (( $# )); do
  case "$1" in
    --help|-h) usage; exit 0 ;;
    --dry-run|-n) dry_run=true; shift ;;
    --no-install) run_install=false; shift ;;
    --rollback) rollback=true; shift ;;
    --branch|--url|--commit)
      [[ $# -ge 2 && -n $2 ]] || { echo "Supply a value after $1." >&2; exit 1; }
      case "$1" in --url) url=$2 ;; --branch) branch=$2 ;; --commit) commit=$2 ;; esac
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
[[ -z $commit || $commit =~ ^[0-9a-f]{40}$ ]] || { echo '--commit needs a full 40-character commit hash.' >&2; exit 1; }
[[ -z $branch || $branch =~ ^[A-Za-z0-9._/-]+$ ]] || { echo "Not a branch name: $branch" >&2; exit 1; }

[[ $(id -u) != 0 ]] || { echo 'Run as your normal desktop user, not root.' >&2; exit 1; }
cfg=${XDG_CONFIG_HOME:-$HOME/.config}
[[ $cfg == "$HOME/.config" ]] || { echo 'Floral requires the default XDG_CONFIG_HOME (~/.config).' >&2; exit 1; }
dest=$HOME/.local/share/floral-dotfiles
marker=$HOME/.floral-backup-path

# The backup folder of a bootstrap that stopped before it finished, if any.
unfinished_backup() {
  local folder
  [[ -f $marker ]] || return 1
  folder=$(head -n 1 "$marker")
  [[ -f $folder/.floral-moves ]] && ! grep -qx 'done' "$folder/.floral-moves" || return 1
  printf '%s\n' "$folder"
}

if $rollback; then
  backup=$(unfinished_backup) || { echo 'No unfinished bootstrap to roll back.' >&2; exit 1; }
  journal=$backup/.floral-moves
  while read -r step top; do
    [[ $step == linked && -L $cfg/$top ]] || continue
    [[ $(readlink "$cfg/$top") == "$dest/dotfiles/.config/$top" ]] && rm "$cfg/$top"
  done < "$journal"
  while read -r step top; do
    [[ $step == moved ]] || continue
    if [[ -e $cfg/$top || -L $cfg/$top ]]; then
      echo "Kept $cfg/$top; your saved one stays in $backup/$top" >&2
    elif [[ -e $backup/$top || -L $backup/$top ]]; then
      mv "$backup/$top" "$cfg/$top"
    fi
  done < "$journal"
  echo 'rolled-back' >> "$journal"
  rm -f "$marker"
  echo "Rolled back: your folders are back in $cfg. The download is still in $dest (delete it if you like)."
  exit 0
fi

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
  if [[ $(realpath "$cfg/desktop" 2>/dev/null) == "$(realpath "$dest/dotfiles/.config/desktop")" ]] \
     && ! unfinished_backup >/dev/null; then
    echo "Floral is already installed in $dest." >&2
    echo 'Update it with: floral update   (rerun the installer: bash ~/.local/share/floral-dotfiles/setup/install.sh)' >&2
    exit 1
  fi
  reuse=true
fi

# Pick the one commit to install, once. Everything after this uses that commit.
fetch_from=  # where the commit is downloaded from (the local clone when run from one)
if $reuse; then
  commit=$(git -C "$dest" rev-parse HEAD)
  source_note="the clone already in $dest"
else
  if [[ -z $url && -n $self && -z $branch && -z $commit ]]; then
    # Run from a clone: install the commit that clone has checked out, and keep
    # following the same repository for updates.
    url=$(git -C "$self" remote get-url origin 2>/dev/null) || url=
    commit=$(git -C "$self" rev-parse HEAD)
    current=$(git -C "$self" symbolic-ref --short -q HEAD) || current=
    branch=${current:-main}
    fetch_from=file://$self
    source_note="the commit checked out in $self"
  elif [[ -z $url && -n $self ]]; then
    url=$(git -C "$self" remote get-url origin 2>/dev/null) || url=
  fi
  url=${url:-$DEFAULT_URL}
  branch=${branch:-main}
  fetch_from=${fetch_from:-$url}
  if [[ -z $commit ]]; then
    commit=$(git ls-remote "$url" "refs/heads/$branch" | awk 'NR == 1 { print $1 }')
    [[ $commit =~ ^[0-9a-f]{40}$ ]] || { echo "Branch $branch was not found in $url." >&2; exit 1; }
    source_note="branch $branch of $url"
  else
    source_note=${source_note:-"commit pinned with --commit, from $url"}
  fi
fi
revision="$commit ($source_note)"

# Download exactly that commit (only that commit: old history is not needed to run
# Floral; git -C ~/.local/share/floral-dotfiles fetch --unshallow gets it later).
download() {  # download TARGET
  local target=$1
  git init -q "$target"
  git -C "$target" remote add -t "$branch" origin "$url"
  git -C "$target" fetch -q --depth 1 "$fetch_from" "$commit"
  [[ $(git -C "$target" rev-parse FETCH_HEAD) == "$commit" ]] || { echo "Downloaded the wrong commit." >&2; return 1; }
  git -C "$target" checkout -q -B "$branch" "$commit"
  git -C "$target" update-ref "refs/remotes/origin/$branch" "$commit"
  git -C "$target" branch -q --set-upstream-to="origin/$branch" "$branch"
}

if $dry_run; then
  if $reuse; then
    repo=$dest
  else
    tmp=$(mktemp -d)
    trap 'rm -rf "$tmp"' EXIT
    download "$tmp/repo"
    repo=$tmp/repo
  fi
  if [[ -f $repo/setup/install.sh ]]; then
    FLORAL_PLAN_REVISION=$revision FLORAL_PLAN_CLONE=$dest \
      bash "$repo/setup/install.sh" --dry-run "${install_args[@]}"
    exit $?
  fi
  # A repository without the installer: list what linking it would move.
  echo 'Dry run: nothing was changed.'
  echo "Revision: $revision"
  echo "bootstrap.sh would download it to $dest and link its folders into $cfg."
  while IFS= read -r top; do
    [[ $top == .gitignore ]] && continue
    if [[ (-e $cfg/$top || -L $cfg/$top) && $(readlink -f "$cfg/$top") != "$(readlink -f "$repo/dotfiles/.config/$top")" ]]; then
      echo "  - $top (moved to ~/floral-backup-<date> first)"
    fi
  done < <(git -C "$repo" ls-tree --name-only HEAD dotfiles/.config/ | sed 's#^dotfiles/.config/##')
  exit 0
fi

stage=
if $reuse; then
  echo "Using the Floral clone already in $dest ($revision)."
  repo=$dest
else
  echo "Downloading Floral $revision…"
  stage=$(mktemp -d)  # nothing is written to your home folder until the checks pass
  trap '[[ -z $stage ]] || rm -rf "$stage"' EXIT
  download "$stage/repo"
  repo=$stage/repo
  [[ -f $repo/dotfiles/.config/desktop/floral ]] || { echo "$url is not a Floral repository (no dotfiles/.config)." >&2; exit 1; }
fi

# Preflight with the installer that will run: options and system checks, no changes.
if $run_install && [[ -f $repo/setup/install.sh ]]; then
  bash "$repo/setup/install.sh" --preflight "${install_args[@]}" || {
    echo 'Nothing was moved or linked; fix the problem above and run this again.' >&2; exit 1; }
fi

mkdir -p "$cfg" "${dest%/*}"
if [[ -n $stage ]]; then
  mv "$stage/repo" "$dest"
  rm -rf "$stage"; stage=
fi
src=$dest/dotfiles/.config

# Link Floral's folders, moving what is in the way to the backup. The journal records
# each step before it happens, so a rerun (resume) or --rollback knows where things are.
backup=$(unfinished_backup) || backup=$HOME/floral-backup-$(date +%Y%m%d-%H%M%S)
journal=$backup/.floral-moves
started=false
start_journal() {
  $started && return
  mkdir -p "$backup"
  [[ -f $journal ]] || printf 'source %s\n' "$src" > "$journal"
  printf '%s\n' "$backup" > "$marker"
  started=true
}
[[ ! -f $journal ]] || { start_journal; echo "Finishing the bootstrap that stopped earlier (backup: $backup)."; }
while IFS= read -r top; do
  [[ $top == .gitignore ]] && continue
  if [[ -L $cfg/$top && $(readlink -f "$cfg/$top") == "$(readlink -f "$src/$top")" ]]; then
    continue
  fi
  start_journal
  if [[ -e $cfg/$top || -L $cfg/$top ]]; then
    if [[ -e $backup/$top || -L $backup/$top ]]; then
      echo "Both $cfg/$top and $backup/$top exist; move one of them away and run this again." >&2; exit 1
    fi
    printf 'moving %s\n' "$top" >> "$journal"
    mv "$cfg/$top" "$backup/$top"
    printf 'moved %s\n' "$top" >> "$journal"
  fi
  ln -s "$src/$top" "$cfg/$top"
  printf 'linked %s\n' "$top" >> "$journal"
done < <(git -C "$src" ls-tree --name-only HEAD)
if $started; then
  echo 'done' >> "$journal"
  if grep -q '^moved ' "$journal"; then
    echo "Replaced folders were moved to $backup"
  else
    rm -f "$marker" "$journal"; rmdir "$backup" 2>/dev/null || true
  fi
fi
echo "Floral $(git -C "$dest" rev-parse --short HEAD) is in $dest, linked into $cfg."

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
