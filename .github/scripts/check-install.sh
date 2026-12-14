#!/usr/bin/env bash
# Installer smoke test: run the file-level install steps (no packages, no services)
# against a throwaway $HOME twice, then check every runtime file exists and
# that a second run and the update migrations change nothing.
set -euo pipefail
src=$(git -C "$(dirname -- "$0")" rev-parse --show-toplevel)
export HOME XDG_STATE_HOME PYTHONDONTWRITEBYTECODE=1
unset XDG_CONFIG_HOME  # Floral uses the default ~/.config; CI runners may set it elsewhere
HOME=$(mktemp -d)
trap 'rm -rf "$HOME"' EXIT
XDG_STATE_HOME="$HOME/.local/state"
# The clone in ~/.local/share and its folders linked into ~/.config, as setup/bootstrap.sh leaves them.
clone=$HOME/.local/share/floral-dotfiles
git clone -q --no-hardlinks -- "$src" "$clone"
# Include uncommitted work when run locally; CI checkouts are clean.
git -C "$src" ls-files -z --cached --modified --others --exclude-standard \
  | sort -zu | (cd "$src" && xargs -0r cp -P --parents -t "$clone" --)
python3 "$clone/dotfiles/.config/desktop/links.py" "$clone/dotfiles/.config" "$HOME/.config" >/dev/null
cd "$HOME/.config"

install_files() {
  python3 hypr/scripts/setup_desktop.py --keyboard us >/dev/null
  python3 design/apply.py --no-reload >/dev/null
}

install_files
fail=0
missing=$(python3 - <<'PY'
import json, pathlib
files = json.loads(pathlib.Path('desktop/runtime-files.json').read_text())
for kind in ('personal', 'generated'):
    for name in files[kind]:
        if not pathlib.Path(name).is_file():
            print(f'{kind}: {name}')
PY
)
[[ -z $missing ]] || { printf 'Missing after install:\n%s\n' "$missing" >&2; fail=1; }
for link in .bashrc .bash_profile .local/bin/theme-switch .local/bin/floral; do
  [[ -L $HOME/$link && -e $HOME/$link ]] || { echo "Broken or missing link: ~/$link" >&2; fail=1; }
done

# Snapshot everything except install backups and the per-install secret.
# Floral's folders in ~/.config are links into the clone, so both are listed.
state() { find . "$clone" -path "$clone/.git" -prune -o -type f ! -name llama.env -print0 | sort -z | xargs -0 sha256sum; }
before=$(state)
install_files
python3 -c 'import sys; sys.path.insert(0, "desktop"); from migrate import apply_migrations; apply_migrations(".")' >/dev/null
after=$(state)
changed=$(diff <(echo "$before") <(echo "$after") | grep '^>' | grep -v ' ./dark-floral/migrations.json$' || true)
[[ -z $changed ]] || { printf 'Rerun or migrations changed files:\n%s\n' "$changed" >&2; fail=1; }

(( fail == 0 )) && echo 'install smoke test ok'
exit $fail
