#!/usr/bin/env bash
# Prepare an installed Arch system; run as the desktop user, never with sudo bash.
set -euo pipefail

usage() {
  cat <<'HELP'
Usage: bash setup/install.sh [--dry-run] [--keyboard LAYOUT] [--profile laptop|desktop] [--aur] [--no-sddm] [--firewall]
  --keyboard LAYOUT  Set an XKB layout (for example us or fr); default: read from this Arch install (localectl, xorg.conf.d or vconsole.conf).
  --profile P        laptop or desktop; default: detected (a system battery means laptop).
  --aur              Install optional AUR packages using an already installed yay.
  --no-sddm          Log in on the text console instead of the SDDM login screen:
                     Hyprland then starts by itself after you log in on tty1.
  --firewall         Also turn on the ufw firewall (refuse incoming, allow outgoing), the
                     same as `floral firewall on`. SSH stays reachable on the port sshd
                     really uses; if that port can't be confirmed, the firewall is left as it is.
                     Without this option the firewall is not changed.
  --dry-run          List what would be installed, replaced and enabled, then stop.
                     Nothing is changed and sudo is never asked for.
  --help             Show this help without changing anything.
The default installs official packages, backs up/adapts config, enables services and
sets up login: the SDDM login screen with Hyprland preselected, or the display manager
this PC already uses. Reboot afterwards (it offers to) and you land in Floral.
It does not install Arch/drivers, build yay or switch an active session.
Run from any copy of Floral: if Floral is not set up in ~/.config yet, setup/bootstrap.sh
runs first (it puts Floral in ~/.local/share/floral-dotfiles and links it).
HELP
}

all_args=("$@")
use_aur=false
login=auto  # sddm, console, or keep (another display manager is in use)
dry_run=false
preflight_only=false
firewall=false
keyboard=()
profile=()
while (( $# )); do
  case "$1" in
    --help|-h) usage; exit 0 ;;
    --aur) use_aur=true; shift ;;
    --dry-run|-n) dry_run=true; shift ;;
    --preflight) preflight_only=true; shift ;;  # bootstrap.sh: check everything, change nothing
    --enable-sddm) login=sddm; shift ;;  # the default now; kept for old commands
    --no-sddm) login=console; shift ;;
    --firewall) firewall=true; shift ;;
    --keyboard)
      [[ $# -ge 2 && $2 =~ ^[a-zA-Z0-9_,+-]+$ ]] || { echo 'Supply an XKB layout after --keyboard.' >&2; exit 1; }
      keyboard=(--keyboard "$2"); shift 2 ;;
    --profile)
      [[ $# -ge 2 && $2 =~ ^(laptop|desktop)$ ]] || { echo 'Supply laptop or desktop after --profile.' >&2; exit 1; }
      profile=(--profile "$2"); shift 2 ;;
    *) echo "Unknown option: $1" >&2; usage >&2; exit 1 ;;
  esac
done

[[ $(id -u) != 0 ]] || { echo 'Run as your normal desktop user, not root.' >&2; exit 1; }
repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
src=$repo/dotfiles/.config
cfg=$HOME/.config
[[ ${XDG_CONFIG_HOME:-$HOME/.config} == "$HOME/.config" ]] || { echo 'This setup requires the default XDG_CONFIG_HOME (~/.config).' >&2; exit 1; }
[[ -f $src/desktop/floral ]] || { echo "$repo is not a Floral clone (no dotfiles/.config)." >&2; exit 1; }
linked=true
[[ $(realpath "$cfg/desktop" 2>/dev/null) == "$src/desktop" ]] || linked=false
if ! $linked && ! $preflight_only; then
  installed=$HOME/.local/share/floral-dotfiles
  if [[ $repo != "$(realpath -m "$installed")" && -f $installed/setup/install.sh \
        && $(realpath "$cfg/desktop" 2>/dev/null) == "$(realpath -m "$installed/dotfiles/.config/desktop")" ]]; then
    echo "Floral is installed in $installed; running the installer from there."
    exec bash "$installed/setup/install.sh" "${all_args[@]}"
  fi
  if ! $dry_run; then
    # A fresh copy (for example cloned to ~/floral-dotfiles): set Floral up first.
    # bootstrap.sh installs this copy's own commit, links it and comes back here.
    echo "Floral is not set up in $cfg yet; running setup/bootstrap.sh first."
    exec bash "$repo/setup/bootstrap.sh" "${all_args[@]}"
  fi
  # A dry run from a copy that isn't set up yet plans the whole install from this copy.
fi

# Preflight: everything below only reads. It runs before bootstrap.sh moves a single file
# (--preflight), before a dry run plans, and before the install changes anything.
for tool in sudo pacman git systemctl; do
  command -v "$tool" >/dev/null || { echo "Required command missing: $tool" >&2; exit 1; }
done
[[ $(git -C "$repo" rev-parse --show-toplevel 2>/dev/null) == "$repo" ]] || { echo "$repo must be a Git clone of Floral." >&2; exit 1; }
# Fail before package installation if the installed OS has no user service manager.
systemctl --user show-environment >/dev/null || {
  echo 'No systemd user service manager is running for you (systemctl --user failed).' >&2
  echo 'Run this from a normal login on the installed system, not from a chroot or the live installer.' >&2
  exit 1; }
if $use_aur && ! command -v yay >/dev/null; then
  echo '--aur requires yay. Review the AUR setup instructions in README.md first.' >&2
  exit 1
fi
# Login: a fresh Arch install has no login screen, so it would boot to a text console.
# Use SDDM unless the PC already has another display manager, which is kept.
manager=$(systemctl show display-manager.service --property=Id --value 2>/dev/null || true)
case "$manager" in
  ''|display-manager.service|sddm.service) ;;
  *)
    if [[ $login == sddm ]]; then
      echo "Another display manager is selected ($manager); switch it manually first." >&2; exit 1
    fi
    [[ $login == console ]] || login=keep ;;
esac
[[ $login != auto ]] || login=sddm
if $preflight_only; then
  echo 'Preflight passed: the options are valid and this system can run the installer.'
  exit 0
fi

# Everything below goes through ~/.config, so personal and generated files land where apps read them.
if $linked; then root=$cfg; else root=$src; fi
cd "$root"
trap 'echo "Installation stopped at line $LINENO. Fix the reported error before rerunning; existing backups are retained." >&2' ERR

# One list for install.sh and floral update: desktop/packages.txt ([core] and [extras]).
# Other sections are opt-in modules, installed by `floral module enable NAME`.
mapfile -t PKGS < <(sed -e 's/#.*//' "$src/desktop/packages.txt" \
  | awk '/^\[/ { keep = ($0 == "[core]" || $0 == "[extras]"); next } keep' | tr -s ' \t' '\n' | grep .)
AUR_PKGS=(wl-screenrec xdg-desktop-portal-luminous blesh zen-browser-bin)

# Enabled for the next login; Wayland surfaces are never started from a TTY.
USER_UNITS=(waybar.service swaync.service hyprpaper.service floral-launcher.service
  nwg-dock.service hypridle.service osd-server.service floral-widgets.service battery-watch.timer
  cliphist-text.service cliphist-image.service playerctld.service hyprpolkitagent.service
  power-saver.service udiskie.service gnome-keyring-daemon.socket gcr-ssh-agent.socket
  pipewire.socket pipewire-pulse.socket wireplumber.service)

if $dry_run; then
  plan_args=("${keyboard[@]}")
  $use_aur && plan_args+=(--aur)
  $firewall && plan_args+=(--firewall)
  plan_args+=(--login "$login" --display-manager "$manager" --source "$src" --config "$cfg")
  revision="$(git -C "$repo" rev-parse HEAD) ($(git -C "$repo" rev-parse --abbrev-ref HEAD) of $(git -C "$repo" remote get-url origin 2>/dev/null || echo "$repo"))"
  plan_args+=(--revision "${FLORAL_PLAN_REVISION:-$revision}")
  [[ -z ${FLORAL_PLAN_CLONE:-} ]] || plan_args+=(--clone "$FLORAL_PLAN_CLONE")
  if ! command -v python >/dev/null; then
    echo 'Dry run: nothing was changed. Python is not installed yet, so only the folder list is shown.'
    echo 'For the full plan (packages, services, firewall, login): sudo pacman -S --needed python'
    exit 0
  fi
  exec python "$src/desktop/install_plan.py" "${plan_args[@]}" --packages "${PKGS[@]}" \
    --aur-packages "${AUR_PKGS[@]}" --units "${USER_UNITS[@]}"
fi

git -C "$repo" config core.hooksPath .githooks  # privacy check on every commit
# Refresh and upgrade in the same transaction to avoid partial Arch upgrades.
sudo pacman -Syu --needed "${PKGS[@]}"
if $use_aur; then
  yay -S --needed "${AUR_PKGS[@]}"
else
  echo "Optional AUR features skipped. Use --aur with yay installed: ${AUR_PKGS[*]}"
fi

setup_args=("${keyboard[@]}" "${profile[@]}")
if pacman -Qq xdg-desktop-portal-luminous >/dev/null 2>&1; then
  setup_args+=(--luminous)
fi
# A folder added since bootstrap (or a rerun after an update) gets its link too.
python "$src/desktop/links.py" "$src" "$cfg" --backup "$HOME/floral-backup-$(date +%Y%m%d-%H%M%S)"
python "$root/hypr/scripts/setup_desktop.py" "${setup_args[@]}"
python "$root/design/apply.py" --no-reload
xdg-user-dirs-update
mkdir -p "$HOME/Pictures/Screenshots" "$HOME/.backgrounds"
update-desktop-database "$HOME/.local/share/applications"

systemctl --user daemon-reload
# Enable GUI units for next login; do not start Wayland surfaces from a TTY.
systemctl --user enable "${USER_UNITS[@]}"

if systemctl is-active --quiet systemd-networkd.service dhcpcd.service connman.service; then
  echo 'Another network manager is active. NetworkManager was installed but not enabled; review networking before login.'
else
  sudo systemctl enable --now NetworkManager.service
fi
sudo systemctl enable --now bluetooth.service
# Weekly pacman cache cleanup (keeps the last 3 versions of each package).
sudo systemctl enable paccache.timer
# Firewall only when asked (--firewall), through the same command as `floral firewall on`:
# it confirms the SSH port first and changes nothing if it can't.
if $firewall; then
  python "$root/desktop/floral" firewall on --yes \
    || echo 'The firewall was left as it is (see above). Turn it on later with: floral firewall on'
fi
case "$login" in
  sddm)
    sudo systemctl enable sddm.service
    # Floral's own login screen, in your theme's colors and wallpaper from now on.
    python "$root/desktop/floral" login-theme install --yes || echo 'The Floral login screen was not installed; run: floral login-theme install'
    # Preselect you and the uwsm-managed Hyprland session on the first boot. SDDM keeps
    # this file itself afterwards, so an existing one (your last choice) is left alone.
    state=/var/lib/sddm/state.conf
    if ! sudo test -s "$state"; then
      sudo mkdir -p "${state%/*}"
      sudo tee "$state" >/dev/null <<EOF
[Last]
Session=/usr/share/wayland-sessions/hyprland-uwsm.desktop
User=$(id -un)
EOF
    fi ;;
  console)
    # Start Hyprland right after a text login on tty1 (machine-specific, so it goes in
    # the untracked bash/profile.local.sh that ~/.bash_profile reads).
    login_file=$cfg/bash/profile.local.sh
    if ! grep -qs 'uwsm start hyprland.desktop' "$login_file"; then
      printf '%s\n' '# Floral: start Hyprland after logging in on tty1 (install.sh --no-sddm).' \
        'if uwsm check may-start >/dev/null 2>&1; then' \
        '  exec uwsm start hyprland.desktop' 'fi' >>"$login_file"
    fi ;;
esac

echo "Setup complete. Backups: ${XDG_STATE_HOME:-$HOME/.local/state}/dark-floral"
case "$login" in
  sddm) echo 'After a reboot, the SDDM login screen opens with Hyprland (uwsm-managed) selected.' ;;
  console) echo 'After a reboot, log in on tty1 and Hyprland starts by itself.' ;;
  keep) echo "After a reboot, pick Hyprland (uwsm-managed) on your login screen ($manager)." ;;
esac
echo 'Review GPU drivers, keyboard, display layout, dock pins and default apps in README.md.'
# Offer the reboot only to a person at the keyboard outside a running desktop.
if [[ -t 0 && -t 1 && -z ${WAYLAND_DISPLAY:-}${DISPLAY:-} ]]; then
  read -r -p 'Reboot now to start Floral? [Y/n] ' answer || answer=n
  [[ $answer =~ ^[Nn] ]] || exec sudo systemctl reboot
fi
