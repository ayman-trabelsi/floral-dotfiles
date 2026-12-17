# Floral — full guide

Everything about installing, using, customizing and removing Floral.
For the short version, see the [README](../README.md).

## Contents

- [Requirements and compatibility](#requirements-and-compatibility)
- [Fresh-machine installation](#fresh-machine-installation)
- [First-login checks](#first-login-checks)
- [Desktop controls and shortcuts](#desktop-controls-and-shortcuts)
- [Services](#services)
- [Text size and readability](#text-size-and-readability)
- [Versions and development](#versions-and-development)
- [Optional features](#optional-features)
- [Customization and file map](#customization-and-file-map)
- [Updates and maintenance](#updates-and-maintenance)
- [Troubleshooting](#troubleshooting)
- [Recovery and removal](#recovery-and-removal)

## Requirements and compatibility

| Item | Requirement |
| --- | --- |
| Base system | Bootable, fully updated Arch Linux with systemd, a normal user, sudo access and working internet |
| Compositor | Hyprland **0.57+**, using `hypr/hyprland.lua` (which loads `hypr/floral.lua` and `hypr/modules/`); older configuration APIs are not supported by this guide |
| Session | UWSM; several services and environment settings depend on the managed graphical session |
| Graphics | Working Wayland-capable GPU driver appropriate to your GPU and kernel |
| Installation path | `$HOME/.config`; scripts assume this location and the default XDG configuration directory |
| Python | Arch's system Python, PyGObject, Pycairo, GTK 3 and gtk-layer-shell |
| Defaults to review | Keyboard layout (read from `localectl`, xorg.conf.d or `/etc/vconsole.conf`, else US), laptop monitor layout, Intel temperature sensor, personal paths and dock pins |

Other distributions need their own package names and service setup. Bootstrap and install are
tested in a clean Arch container; no minimum RAM/VRAM benchmark is recorded. The optional
local AI models have separate memory requirements and are unnecessary for the desktop.

For base OS installation, use the [Arch installation guide](https://wiki.archlinux.org/title/Installation_guide).
For session behavior, see the [upstream UWSM guide](https://wiki.hypr.land/useful-utilities/uwsm/).
This setup uses UWSM deliberately; upstream documents additional session quirks.

## Fresh-machine installation

Run these commands **as your normal user**, using sudo only where shown. Work from
a text console with the graphical session logged out while bootstrap replaces desktop folders.
On an existing desktop, switch to a TTY with Ctrl+Alt+F3 and log in first.

### 1. Prepare Arch and internet access

Install Arch, create your normal sudo-enabled user and install the GPU driver
appropriate to your GPU/kernel before continuing. Consult the
[Hyprland NVIDIA guide](https://wiki.hypr.land/nvidia/) for NVIDIA hardware;
this repository does not install drivers, kernel modules or GPU udev rules.
Connect to the internet using the tools already available on your base system.

Install the tools needed to clone the repository (base-devel and less also
support the optional reviewed AUR workflow below):

```bash
sudo pacman -Syu --needed git base-devel less
```

The installer handles the remaining desktop packages, networking, Bluetooth,
audio and GTK/Qt libraries. Review package replacement prompts if adapting an
existing audio installation. Arch is rolling release; resolve unavailable
package names against current repositories before continuing.

### 2. Bootstrap: download Floral and link it into ~/.config

Floral is cloned to `~/.local/share/floral-dotfiles`. Everything it puts in your
home folder lives in that clone's `dotfiles/.config/`, and `bootstrap.sh` links each
of those folders into `~/.config` (`~/.config/hypr` → `…/dotfiles/.config/hypr`). Other apps' settings (browsers,
editors…) stay where they are and are never in the repository. A folder Floral replaces
(for example `hypr/`, `waybar/`) moves to `~/floral-backup-<date>` first, and that path is
recorded in `~/.floral-backup-path`:

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/ayman-trabelsi/floral-dotfiles/main/setup/bootstrap.sh) --dry-run  # list what would move
bash <(curl -fsSL https://raw.githubusercontent.com/ayman-trabelsi/floral-dotfiles/main/setup/bootstrap.sh)
```

The second command does steps 2 and 3 in one go: after linking it runs the installer
(step 3) itself. Options for the installer (`--keyboard fr`, `--aur`…) can be added after
it. To read the script first, download it with `curl -fsSLO` and open it in `less`.
`--no-install` stops after linking, `--branch NAME` picks a branch, `--url URL` a fork and
`--commit HASH` one exact commit. Nothing else needs typing: without `--url` it downloads
the official repository.

Bootstrap picks one commit at the start (the newest of the branch, or the one you name),
shows it, and installs exactly that commit even if the branch moves while it runs. Each
release's notes carry a pinned command that downloads `bootstrap.sh` from the release
commit too (maintainers: `.github/scripts/release-command.sh vX.Y.Z` prints it).

Before it moves anything, bootstrap runs the downloaded installer's checks
(`install.sh --preflight`): your options, the required commands, a running systemd user
manager, yay for `--aur` and the display manager. If one fails, nothing in your home folder
has changed. Each folder it then moves is written to a journal
(`~/floral-backup-<date>/.floral-moves`) before the move, so if a run stops halfway, running
the same command again finishes it with the same backup, and `bootstrap.sh --rollback`
removes its links and puts your folders back.

From a clone you made yourself, run `bash floral-dotfiles/setup/install.sh`: it runs
bootstrap first, installing the commit that clone has checked out (updates later come
from the same place you cloned from), then continues with the install. A clone made
straight into `~/.local/share/floral-dotfiles` is used as it is.

`--dry-run` downloads that commit to a temporary folder and runs its installer's own
planner, the same one as `install.sh --dry-run`: the commit, the folders in `~/.config`
moved to the backup, the packages installed and upgraded, the settings files created,
the home files replaced (and where they are saved), the user and system services, the
firewall choice and the login screen. Nothing is changed and sudo is never asked for.

It downloads only the latest version, not the whole Git history, which keeps the
download small. Run `git -C ~/.local/share/floral-dotfiles fetch --unshallow` if you ever
want the full history. It refuses to run again once Floral is installed (use `floral update`). The installer in
the next step backs up `.bashrc` and other files outside `~/.config` itself.

Your personal files (`hypr/custom/`, `hypr/monitors.lua`, `waybar/config`…) are written
through those links, so they sit in the clone next to Floral's own files, and Git ignores
them. Floral-only folders that hold nothing shipped (`dark-floral/`, `kitty/`, `rofi/`,
`gtk-3.0/`…) stay ordinary folders in `~/.config`.


### 3. Run the installer

Bootstrap already ran this for you; run it yourself to rerun the install or to change
options. Review `setup/install.sh` before running it. To see exactly what it would do on this
machine first, without changing anything or asking for sudo:

```bash
bash ~/.local/share/floral-dotfiles/setup/install.sh --dry-run
```

It lists the commit, the packages still missing and the ones `pacman -Syu` would upgrade
(with `pacman-contrib` installed), the settings files it would create, the files in your
home folder it would replace with links (each one is saved first), the user and system
services it would enable, the firewall choice, the login screen and where the backup goes. Add the same options
you plan to use (`--aur`, `--keyboard fr`, `--no-sddm`) to see their effect. Then,
for the official-repository desktop:

```bash
bash ~/.local/share/floral-dotfiles/setup/install.sh
```

To undo an install later, `floral uninstall` shows what it would restore, and
`floral uninstall --apply` does it.

Run it from the installed OS as your normal user, not through `sudo bash`, in
the live installer or in a chroot. Before it changes anything, the script checks
for pacman, the Floral clone in `~/.local/share/floral-dotfiles`, the default XDG
config directory and a running systemd user manager (`install.sh --preflight` runs
only these checks). It performs a full pacman upgrade and installs all
required desktop packages, including PyGObject/Pycairo, GTK 3/layer-shell,
NetworkManager, BlueZ, PipeWire, fonts, Qt integration and Firefox.

It then automatically:

- Saves managed configuration and replaced shell/launcher files in a unique private backup directory.
- Expands portable home paths only when creating missing default files.
- Seeds a portable preferred-mode monitor rule only when no local layout exists.
- Repairs missing wallpaper paths using a locally generated solid-color image and removes unavailable icon-theme preferences.
- Adds the theme command to the managed session PATH and supplies Adwaita cursor defaults.
- Uses Firefox for the shipped browser bindings/defaults if Zen is unavailable.
- Removes the Luminous portal override if that package is absent, and hides the temperature widget if its configured sensor does not exist.
- Links Bash configuration, `theme-switch` and desktop overrides, creates screenshot/wallpaper folders, and initializes missing theme state and a private random AI key.
- Generates desktop styles without restarting the active desktop.
- Enables all desktop user units, including the dock, idle daemon, OSD, battery timer and audio units for the next session.
- Enables/starts NetworkManager unless another supported network manager is active; enables/starts Bluetooth.
- Sets up login, so a fresh minimal Arch install boots into Floral: SDDM is enabled with you
  and **Hyprland (uwsm-managed)** preselected (an existing `/var/lib/sddm/state.conf`, your
  last choice, is kept). If another display manager is already selected it stays, and you
  pick the Hyprland session there. With `--no-sddm`, `~/.config/bash/profile.local.sh`
  starts Hyprland after a text login on tty1 instead.
- With SDDM, installs Floral's own login screen (`floral login-theme install`): a big clock,
  your picture and a rounded password field over your wallpaper, in your theme's colors.
  It follows every theme and wallpaper change by itself. Already installed? Run
  `floral login-theme install` once; `floral login-theme status` shows its state and
  `floral login-theme remove` goes back to SDDM's default.
- Offers to reboot when it runs in a terminal outside a desktop session.

Backups are under `${XDG_STATE_HOME:-~/.local/state}/dark-floral/install-*`;
`last-install-backup` in that directory records the latest snapshot. Each snapshot
contains `config/` for tracked/generated state, `home/` for replaced external
files and `absent.json` for files that did not previously exist. Older snapshots
are retained. These cover managed files, not a full home-directory backup;
keep the bootstrap backup (`~/floral-backup-<date>`) from step 2 to roll back replaced folders.

Reruns retain saved monitor layouts, valid wallpaper preferences, existing theme
state and the AI key. They regenerate shared styles and update packages. If a
command fails, setup stops with its line number; fix the error before rerunning.

Options:

| Option | Behavior |
| --- | --- |
| `--keyboard us` | Set an XKB layout explicitly; omit it to use the PC's layout from the Arch install on a fresh install (or `us`), and keep an existing layout on reruns |
| `--aur` | Install optional AUR features using an already installed yay; missing yay stops setup before package changes |
| `--no-sddm` | Skip the login screen: Hyprland starts after a text login on tty1 |
| `--firewall` | Also turn on ufw (`floral firewall on`); without it the firewall is not changed |
| `--help` | Show usage without changing the system |

To include all optional desktop features, use this
instead of the default command, after setting up yay as described below:

```bash
bash ~/.local/share/floral-dotfiles/setup/install.sh --keyboard us --aur
```

The running session is never switched; the installer asks before rebooting. If it reports an
active alternative network manager, NetworkManager is left disabled: choose one
manager before relying on the native network settings page.

### 4. Optional AUR setup

Official packages supply the usable desktop. Faster recording,
ble.sh, Zen and the Luminous remote-desktop portal use optional
packages: `wl-screenrec`, `blesh`, `zen-browser-bin` and
`xdg-desktop-portal-luminous`. They are skipped unless `--aur` is supplied.

Install yay using its [upstream build instructions](https://github.com/Jguer/yay#installation).
Review the PKGBUILD and build files before `makepkg`; build as your normal user:

```bash
mkdir -p "$HOME/Downloads"
git clone https://aur.archlinux.org/yay.git "$HOME/Downloads/yay-build"
cd "$HOME/Downloads/yay-build"
less PKGBUILD
makepkg -si
bash ~/.local/share/floral-dotfiles/setup/install.sh --aur
```

AUR packages are third-party build recipes. The installer does not download or
build an AUR helper automatically. If using a different helper, install the
optional packages with that workflow and rerun the ordinary installer to detect
the installed browser/portal. Existing custom browser choices are preserved.

### 5. Review keyboard, displays and hardware

Do this before the first graphical login:

- **Keyboard:** the installer uses the layout set during Arch install (`localectl`, then
  `/etc/X11/xorg.conf.d`, then the console keymap in `/etc/vconsole.conf`); override with `--keyboard us`, Settings → Keyboard & mouse, or `kb_layout` in
  `hypr/custom/input.lua`. Workspace shortcuts use physical keycodes 10–19 for the
  number row; review them and the punctuation shortcuts for your keyboard.
- **Displays:** the installer seeds a portable layout only when no local layout exists; it retains existing layouts and
  with a generic preferred-mode rule on first setup. Existing edited layouts
  are kept; review them for your hardware. Settings → Displays can configure the final layout after login;
  changes revert after 20 seconds unless confirmed.
- **Machine profile:** a system battery means *laptop* (battery-only idle steps and battery
  saver apply); otherwise *desktop*. Override with `install.sh --profile desktop` or
  `floral profile desktop|laptop|auto`, for example when a UPS shows up as a battery.
- **GPU selection:** on an NVIDIA-only machine the installer adds the NVIDIA
  variables (`LIBVA_DRIVER_NAME`, `__GLX_VENDOR_LIBRARY_NAME`, `NVD_BACKEND`) to
  `uwsm/env-hyprland`; hybrid laptops are left on the integrated GPU. `floral profile`
  lists the detected GPUs. `uwsm/env-hyprland` only sets its Intel/NVIDIA
  `AQ_DRM_DEVICES` order when two custom `/dev/dri` symlinks exist. Leave it
  inactive unless you have configured those devices deliberately; do not copy
  another laptop's GPU rules.
- **Sensors:** `waybar/config` includes an Intel `coretemp.0` sensor. The
  installer removes its widget when that path is absent. To restore it, configure
  your own sensor and add `temperature` back to the hardware group module list.
  Use `brightnessctl --list` to check available backlights. Desktop monitors may
  not expose a laptop-style brightness control.
- **Apps:** the installer supplies Firefox when Zen is absent; review the browser binding if using another app;
  review `mimeapps.list`, GTK bookmarks and `nwg-dock-hyprland/pinned` for your
  installed apps. Spotify, Discord and VS Code are not installed by this guide.
- **Portals:** the installer detects whether Luminous is installed and adjusts
  its RemoteDesktop override. Review `xdg-desktop-portal/hyprland-portals.conf`
  if you use a different provider; keep the Hyprland/GTK defaults.

Generic replacement for the contents of `hypr/monitors.lua`:

```lua
hl.monitor({ output = "", mode = "preferred", position = "auto", scale = 1.0 })
```

Use your editor to replace the file; no fixed output name or refresh rate is
needed. The main compositor config also supplies a hotplug fallback.

### 6. Choose a session and log in

The installer has enabled the desktop/audio user units for next login; it does
not start Wayland surfaces from a TTY. Hyprpaper, Hypridle and SwayNC use their
package units. SwayNC starts the calendar companion automatically.

Reboot (the installer offers to). SDDM opens with you and **Hyprland (uwsm-managed)**
selected, so you only type your password. If you kept another display manager, choose
**Hyprland (uwsm-managed)** in its session selector. With `--no-sddm`, log in on tty1
and Hyprland starts by itself. To start it by hand from a text console:

```bash
uwsm start hyprland.desktop
```

Hyprland re-applies your theme (`theme-switch --restore`) on every start, so there is
nothing to run on first login.

Some units intentionally require Hyprland session variables. Do not diagnose a
skipped GUI unit from a TTY as a failed desktop install. Changes in
`uwsm/env-hyprland` require a full logout/login to reach all applications.

## First-login checks

Run these inside the new desktop:

```bash
hyprctl version
hyprctl configerrors
hyprctl monitors
systemctl --user --failed
systemctl --user status waybar swaync floral-calendar hyprpaper floral-launcher \
  nwg-dock hypridle osd-server --no-pager
wpctl status
nmcli device status
notify-send 'Floral' 'Notifications are working'
theme-switch --current
```

Expect no compositor configuration errors, working audio/network devices, and
active desktop units. Move the pointer to the bottom edge for the dock; click the
clock (or the bell) for notifications and calendar, and right-click it for quick settings.
In the bar, click the network icon for Wi-Fi networks (right-click: quick settings), the
battery for Power & battery and the power-profile icon to switch profiles; a keyboard-layout
indicator appears when you set more than one layout.

**Projector or second screen:** plug it in and a picker asks how to use it, with a small drawing
of the two screens for each choice: Mirror (the same picture on both, for presenting), Extend to
the right or left, Projector only, or Laptop only. Arrows or 1-5 pick, Esc keeps things as they are.
The screen icon in the bar (shown while a display is connected) and the Floral menu
(Super+Alt+Space › Projector or second screen) open the same menu later. Unplugging while the
laptop screen is off turns it back on. These modes last until you change them or log out;
Settings › Displays saves a layout for good. To share your screen in a video call, the app's
share dialog (xdg-desktop-portal-hyprland) lets you pick a whole screen, one window or a region.
The first login shows a welcome screen with the first keys to know; `floral welcome` opens it
again. Open Super+Comma for Settings. Test a screenshot, volume/brightness keys, and
clipboard history. Copy text first, then use Super+C.

**Test locking before relying on idle/suspend:** run `hyprlock`, confirm you can
unlock with your account password, then test suspend and resume. Settings'
stay-awake toggle inhibits idle/sleep and lid handling while enabled. Hypridle
locks after 5 minutes on battery or 10 minutes on AC, and suspends after 15 idle minutes on battery (see Hibernate after sleep for laptops).
Pick other lock times (or Never) in Settings › Power & battery, or with
`~/.config/hypr/scripts/idle_step.sh set battery|ac SECONDS`; they apply straight away.

**Lock screen look:** the lock screen uses the active theme's colors and the wallpaper you have
on the desktop, whether you chose it with a theme, in Settings › Appearance or in the gallery (Super+Shift+W).
Put your own lock additions in `~/.config/hypr/hyprlock.conf` below the `source` line.

**Your picture on the lock screen:** Settings › Appearance › Your picture. Floral crops the
image to a square, saves it as `~/.face` and shows it in a circle above your name. `~/.face.icon`
points at it too, for login screens that read that name; SDDM can only show it after you give it
access to your home (`setfacl -m u:sddm:x ~ && setfacl -m u:sddm:r ~/.face`).

**Battery saver** turns off blur, shadows and animations (and selects the
`power-saver` profile when power-profiles-daemon is installed) while it is active.
`floral power auto` (default) activates it on battery only; `floral power on|off`
forces it; the Super+Alt+Space menu has the same choices. The battery watcher warns at 15% and 8%
and suspends at 5%; review `hypr/scripts/battery_watch.sh` before changing thresholds.

**Gaming mode** (Super+Alt+G, `floral gaming`, Settings › Power & battery or the
Super+Alt+Space menu) turns off blur, shadows, animations, gaps and rounded corners, keeps the
screen from dimming, locking or sleeping, and picks the `performance` profile when
power-profiles-daemon is installed. A gamepad icon in the bar shows it is on; click it or press
Super+Alt+G again to put everything back, including the power profile you had (unless you picked
another one meanwhile). It lasts until you turn it off or log out.

## Desktop controls and shortcuts

Super means the Windows/Meta key. To change a shortcut, turn one off or add your own that
runs a command, open **Settings › Keys** (Super+, then Keys). It saves your choices in
`hypr/custom/keys.json` and `keys.lua`, applies them at once, and updates never undo them.
Super+/ lists every active shortcut. The shipped bindings live in `hypr/modules/keybinds.lua`
(`key(...)` lines can be changed in Settings; `hl.bind` lines are fixed), and hand-written
binds can go in `hypr/custom/keybinds.lua` (see [Your own Hyprland changes](#your-own-hyprland-changes)).

| Shortcut | Action |
| --- | --- |
| Super+Return / Super+Shift+Return | Kitty / floating centered Kitty |
| Super+Space | App launcher: search, categories, favorites; type a sum for its answer, or part of a file name to find recent files and files in Documents, Downloads, Pictures and the like |
| Super+Shift+Space | Search apps, calculator, emoji, files and commands |
| Super+A | Open an AI assistant: Claude Code, Codex or Gemini CLI, on your account or on the local model |
| Super+Alt+C / Super+Alt+X / Super+Alt+I | Claude Code / Codex / Gemini CLI on your account |
| Super+Alt+Shift+C / Super+Alt+Shift+X | Claude Code / Codex on the local model |
| Super+Equal / Super+Period | Calculator (live answer, units, currencies, history) / emoji picker (groups, search, recently used) |
| Super+Comma | Native desktop settings |
| Super+E / Super+B | Thunar / configured browser |
| Super+Q / Super+V / Super+F | Close / toggle floating / fullscreen |
| Super+T / Super+Y | Toggle split direction / pseudo-tile |
| Super+arrows or H/J/K | Focus a window (Super+L locks the screen) |
| Super+Shift+arrows or H/J/K/L | Move a window |
| Super+Ctrl+arrows or H/J/K/L | Resize a window |
| Super+mouse drag left / right | Move / resize a window |
| Super+number row / Super+Shift+number row | Switch workspace / move window there |
| Super+Ctrl+number row | Move window to a workspace without following it |
| Super+Tab / Super+U | Previous workspace / urgent or last window |
| Super+G / Super+Alt+left/right | Toggle a tab group / previous or next tab |
| Super+Shift+P | Pin a floating window to every workspace |
| Three-finger horizontal swipe | Switch workspace (touchpad) |
| Super+S / Super+Shift+S | Show scratchpad / move window to scratchpad |
| Alt+Tab / Alt+Shift+Tab | Window switcher with previews, forwards / backwards (release Alt to switch, Q closes the selected window) |
| Super+L | Lock the screen |
| Super+Escape / Super+Shift+M | Power menu / exit Hyprland |
| Super+N / Super+C | Xpad notes / clipboard history (type to search, Tab filters, Enter pastes, Shift+Enter copies, Ctrl+P pins, Del removes) |
| Super+P | Appearance settings |
| Super+Shift+T / Super+Shift+W | Gallery: pick a theme / a wallpaper (wallpapers preview on the desktop as you move; Esc puts the old one back) |
| Super+Shift+B | Gallery: pick a top bar layout (Islands, Solid, Floating pill, Minimal, Workstation, Sidebar) |
| Super+D | Peek at the desktop: move to an empty workspace so the widgets show; again to go back |
| Super+Shift+C / Super+Shift+N | Copy picked color / night light on or off (warmth in Settings › Power & battery or `floral night-light warmth 4000`) |
| Super+Alt+G | Gaming mode on or off |
| Super+/ / Super+Alt+Space | Keybinding cheatsheet / system menu |
| Super+Alt+R / Super+Alt+D | Toggle recording / remove ghost virtual displays |
| Print / Shift+Print / Alt+Print | Screenshot of the screen / an area / a window, saved (and copied) |
| Super+Print / Ctrl+Print | Screenshot of the screen / an area, copied only |
| Super+Shift+A | Select region and annotate in Satty |

Screenshots go to `~/Pictures/Screenshots` via `HYPRSHOT_DIR` in UWSM's environment.
The power menu (Super+Esc) is a centred panel with Lock, Sleep, Log out, Restart and
Shut down; press L, S, O, R or P, or use the arrows and Enter. Log out, Restart and Shut
down count down for 3 seconds on their tile first: press again to go now, Esc to cancel.
The countdown length is `COUNTDOWN` in `hypr/powermenu/session.py`. Calendar date
selection is local; it does not integrate online calendars or event accounts.

## Services

| Unit | Purpose / activation |
| --- | --- |
| `waybar.service` | Status bar; graphical session |
| `floral-launcher.service` | Resident app launcher (Super+Space); graphical session |
| `nwg-dock.service` | Auto-hiding dock; enabled by the installer |
| `floral-widgets.service` | Desktop widgets on the wallpaper (`floral widgets`) |
| `udiskie.service` | Mounts USB drives and SD cards, with a tray icon for safe removal |
| `swaync.service` | Notifications; starts the shared calendar companion |
| `floral-calendar.service` | Calendar and quick settings; pulled in by SwayNC |
| `hyprpaper.service` / `hypridle.service` | Package wallpaper and idle daemons |
| `osd-server.service` | Volume, microphone and brightness popups |
| `cliphist-text.service` / `cliphist-image.service` | Clipboard history (last 250 items; password-manager copies skipped). Pinned items live in `~/.local/state/floral/clipboard` |
| `nm-applet.service` / `playerctld.service` | Optional network tray icon (off by default; Settings › Apps & startup) / media-key player tracking |
| `hyprpolkitagent.service` | Password prompts for admin actions (package unit) |
| `power-saver.service` | Battery saver: lighter effects while on battery (`floral power`) |
| `battery-watch.timer` | Battery check every two minutes |
| `localsearch-*.service` | Tracked masks to disable background file indexing |
| `ssh-notifications.service` | Optional: a popup for SSH logins to this machine; off until you turn it on in Settings › Security |
| `nwg-drawer.service` | The old app drawer; off by default, kept for people who pick it in `hypr/custom/apps.lua` |

`autostart/` contains XDG tray and Xpad entries. The arch-update tray entry only does
something when the separately installed `arch-update` app is present.

## Privacy check

`install.sh` enables `.githooks/pre-commit`, which blocks commits containing
private keys, API tokens, `/home/<name>` paths, real email addresses, images
outside `wallpapers/` and `docs/screenshots/`, secret-like files, or a non-anonymous author email.
Add your real name, hostname or other private words to `.private-words`
(one per line; never tracked). CI runs the same check on every push.

## Text size and readability

`floral text-size 115` makes all desktop text 15% larger (bar, launcher, menus,
notifications, GTK and Qt apps and the terminal); any value from 75 to 200 works and
`floral text-size 100` goes back to normal. The Super+Alt+Space menu offers 90, 100,
115 and 130%. It is stored as `text_scale` in `~/.config/dark-floral/design.json`.
To scale everything (not only text) on a high-resolution screen, set the display
scale in Settings → Displays instead.

Every theme's colors are checked in CI against WCAG 2.1 contrast: body text 7:1,
secondary text 4.5:1, accents and status colors 3:1 (`.github/scripts/check-contrast.py`).

## Versions and development

`floral --version` prints the installed release and `floral changelog --since X.Y.Z`
lists what changed after it; `floral update --apply` prints the new entries itself.
See [CHANGELOG.md](../CHANGELOG.md). Releases use semantic versions: minor releases may
run an automatic migration (`desktop/migrate.py`), major releases need manual steps.

Before committing a change, run the same checks as CI:

```bash
.github/scripts/check-docs.py        # shortcut tables match hypr/modules/keybinds.lua
.github/scripts/check-contrast.py    # theme colors meet WCAG contrast targets
.github/scripts/check-install.sh     # file-level install in a throwaway HOME
```

The repository layout: `dotfiles/.config/` holds what is linked into
`~/.config`, `setup/` the install scripts, and `docs/`, `tests/` and `.github/` the rest.
Paths in this guide such as `hypr/modules/` are relative to `dotfiles/.config/` in the
repository, and to `~/.config` on your PC. Code finds both through
`desktop/floral_paths.py`: `CONFIG` is `~/.config`, `SOURCE` is the tracked folder Git
runs in, and `REPO` is the clone.

Branches: changes go into `dev` through pull requests, and every change notes itself
under `## Unreleased` in `CHANGELOG.md`. `main` only moves when a release is merged,
so `floral update` (which follows `main`) never installs half-finished work.

To release: open a pull request from `dev` into `main` that renames `## Unreleased` to
`## X.Y.Z - YYYY-MM-DD` and sets `VERSION` to match (CI checks both), merge it, then
tag `vX.Y.Z` on the merge commit.

## Optional features

### Patched dock indicators

The packaged dock works immediately. To get the custom neutral running dots,
coral focused dot and matching behavior, build the local binary:

```bash
bash "$HOME/.config/nwg-dock-hyprland/build-local.sh"
systemctl --user restart nwg-dock.service
```

This needs curl, tar, patch, a C compiler, pkg-config, GTK 3 and gtk-layer-shell.
The build script uses installed Go or downloads a pinned, checksum-verified Go
toolchain on Linux x86_64. Source and toolchain downloads require internet.
See the [dock build guide](../dotfiles/.config/nwg-dock-hyprland/README.md) for supported build details.
The launcher prefers the local binary and falls back to the system package.

### Local AI

The Waybar model controller needs a separately installed llama.cpp server and
Qwen model files. Open WebUI additionally needs Docker and an existing
`open-webui` container. Neither Docker nor model downloads are part of desktop
installation. Follow the [local AI guide](../dotfiles/.config/llama/README.md) for paths, resource
settings, template setup and diagnostics. Keep `~/.config/llama.env` private
(`chmod 600`); never commit it.

Local AI is an opt-in module: it is on when `~/llama.cpp/llama-server` exists at
install, or when you run `floral module enable local-ai`. `floral module disable
local-ai` hides the Waybar button; `floral module` lists modules and their state.

Super+A (or Super+Alt+Shift+C for Claude Code, Super+Alt+Shift+X for Codex) opens a
coding assistant on the local model. If the server is off, you pick a model first and the
terminal opens once it is ready. Claude Code talks to the server's Anthropic API and Codex
to its Responses API (Codex 0.134 or newer, with a recent llama.cpp build). Gemini CLI only works with Google's
API, so it opens on your account.

### Printing and Bluetooth audio

Two more opt-in modules stay off until you want them. `floral module enable NAME`
installs their packages and enables their services after you confirm (`--yes` skips the
question); `floral doctor` lists what an enabled module still misses and `--fix` finishes it.

- **printing**: CUPS, `cups-pdf` (Print to PDF), `system-config-printer` (the Printers
  app) and Avahi, which finds network and Wi-Fi printers. Most recent printers work
  driverless; older ones may need a driver package such as `gutenprint` or `hplip`.
  Disabling stops CUPS; the packages stay installed.
- **bluetooth-audio**: LDAC, aptX and LC3 codec libraries, plus a WirePlumber drop-in
  (`~/.config/wireplumber/wireplumber.conf.d/51-floral-bluetooth.conf`) that turns on
  SBC-XQ, mSBC for clearer calls and volume synced with the headphones. Headphones pick the
  best codec both sides support; switch it in pavucontrol › Configuration. Disabling removes
  the drop-in.

### Remote desktop and other apps

Luminous is the optional RemoteDesktop portal selected in the portal config;
Hyprland provides ScreenCast and Screenshot. Installing a portal does not set up
a complete remote-access service.

**Screen recording:** Super+Alt+R, then drag a region or click a screen to record all of it
(Esc cancels). A red dot with the running time sits in the top bar; click it or press
Super+Alt+R again to stop. The "Recording saved" notification offers Play and Open folder.
Videos go to `~/Videos/Recordings`. It uses `wf-recorder`, or `wl-screenrec` when that is
the one installed (`hypr/scripts/screen_record.sh`).

## Customization and file map

### Your own Hyprland changes

Floral's Hyprland setup is split into tracked modules in `hypr/modules/`:
`monitors`, `input`, `look`, `animations`, `windowrules`, `keybinds` and `autostart`.
`floral update` keeps them current, so don't edit them. Instead, make a file with the
same name in `hypr/custom/`. It loads right after its module, Git ignores it, and
`floral export` takes it along.

```lua
-- ~/.config/hypr/custom/keybinds.lua
hl.bind("SUPER + Z", hl.dsp.exec_cmd("drawio"))

-- ~/.config/hypr/custom/look.lua
hl.config({ general = { gaps_in = 4, gaps_out = 8 } })

-- ~/.config/hypr/custom/windowrules.lua
hl.window_rule({ name = "obsidianAtWP9", match = { class = "obsidian" }, workspace = "9 silent" })
```

`hypr/custom/apps.lua` is special: it loads before every module and picks the apps the
shortcuts open, for example `floral.browser = "firefox"` or `floral.terminal = "foot"`
(also `floral.file_manager`, `floral.menu` and `floral.mod`).

Options set again in a custom file replace the shipped value. Binds, rules and
autostarts add to the shipped ones. Settings choices (`hypr/settings/desktop.lua`) and
the theme still load after all of this, and an error in one custom file is logged and
skipped so the rest of the desktop still starts. `hypr/local.lua` from older versions
still loads last.

**Older installs.** `floral update` moves an unchanged `hypr/hyprland.lua` to this layout
by itself (migration 19) and keeps the old file as `hypr/hyprland.lua.before-modules`.
If you had edited it, it stays as it is and `floral doctor` shows how to move your
changes into `hypr/custom/` and switch.

| Path | What to change |
| --- | --- |
| `hypr/custom/<module>.lua` | Your Hyprland keys, rules, options and autostarts (see above) |
| `hypr/modules/`, `hypr/floral.lua` | Floral's shipped Hyprland setup; updated by `floral update` |
| `hypr/monitors.lua` | Monitor layout; also written by Settings or nwg-displays |
| `hypr/hyprlock.conf`, `hypr/hypridle.conf` | Lock additions on top of the themed lock screen, and idle policy |
| `uwsm/env-hyprland` | Session-wide environment for compositor and systemd apps |
| `design/design.json`, `design/templates/` | Shared colors, fonts, spacing, shapes and styles |
| `waybar/config` | Modules, actions, clock markup and hardware sensors |
| `swaync/right.json` | Persistent notification preferences; `config.json` is generated |
| `nwg-dock-hyprland/pinned` | Pinned application desktop IDs |
| `mimeapps.list`, `desktop-overrides/` | Default applications and launcher overrides |
| `bash/`, `starship.toml`, `kitty/` | Shell, prompt and terminal |
| `themes/`, `hypr/gallery/` | Theme definitions and the theme and wallpaper gallery |
| `hypr/settings/` | Native settings and saved desktop/appearance preferences |

Dark Floral uses charcoal, warm ivory, muted neutrals and coral accents, Noto
Sans labels, Nerd Font glyphs and Papirus-Dark icons. Change source tokens and
templates, then apply the shared design:

```bash
python "$HOME/.config/design/apply.py"
```

Use `--no-reload` when preparing files outside a running desktop. Generated CSS
can be overwritten; GTK/Qt apps may need reopening after changes. Lock and login
configuration are outside the shared design generator. For detailed behavior,
see the [design guide](../dotfiles/.config/design/README.md), [Settings guide](../dotfiles/.config/hypr/settings/README.md),
[notification guide](../dotfiles/.config/swaync/README.md) and [theme reference](../dotfiles/.config/themes/README.md).

```bash
theme-switch --list
theme-switch --menu
theme-switch dark-floral
theme-switch adaptive      # dark palette from the current wallpaper; follows wallpaper changes
theme-switch --restore
```

Theme state (`themes/.current`, `kitty/current-theme.conf`), compiled dock binaries,
private AI settings and personal notes are not tracked. Wallpapers for the four
shipped themes live in `wallpapers/`. The gallery (Super+Shift+W) also shows your own images
from `~/Pictures/Wallpapers`.

`bash/bashrc` holds the shared shell setup and a local AI helper (`claude-local`).
Put your own SDK and toolchain paths in `~/.config/bash/local.sh`, which is not
tracked; `bash/local.sh.example` shows the format. Login-only setup goes in
`~/.config/bash/profile.local.sh`. Personal autostart entries in
`autostart/` and launcher overrides in `desktop-overrides/` can stay untracked too.

The terminal welcome (`fastfetch/adaptive.sh`) shows a picture beside the system info
in Kitty. Each theme can have its own: drop `terminal.png` (or .jpg, .webp, .gif) into
`~/.config/themes/<theme>/`, or set one picture for every theme with
`"terminal_image": "~/Pictures/me.png"` in `~/.config/dark-floral/design.json`.
That value can also be a Fastfetch built-in logo name such as `"arch"` or
`"arch_small"` (`fastfetch --list-logos`), or `"none"`. Then run `python ~/.config/design/apply.py` or switch theme;
new Kitty windows show it. Without one, every theme shows the full Arch logo. See "Terminal picture" in `themes/README.md`.
Personal artwork is ignored by Git and included in private maintenance backups.

## Updates and maintenance

Personal settings and generated output are kept outside Git tracking. Shipped
preference seeds live in `desktop/defaults/`; existing live files are preserved.
Use `floral doctor` for checks: each problem it finds comes with a `Fix:` command,
and `floral doctor --fix` lists those commands and runs them after you confirm
(missing core packages, failed, missing or disabled services; services that are
enabled but not started yet are shown as waiting for your next login).
The package list lives in `desktop/packages.txt`: `floral update --apply` installs
any missing `[core]` package, never an `[extras]` one you removed. Use `floral settings` for desktop
controls. See [desktop configuration layers](../dotfiles/.config/desktop/README.md) for personal
design overrides, Hyprland overrides, the runtime file manifest and backups.

### Moving to another machine

Personal files are not in Git, so carry them with an export:

```bash
floral export                       # ~/floral-settings-DATE.tar.gz
floral import floral-settings-2026-12-02.tar.gz          # shows new/changed/same
floral import floral-settings-2026-12-02.tar.gz --apply  # writes, backs up what it replaces
```

It holds the runtime manifest's personal files, `hypr/local.lua`, `dark-floral/`
overrides, `bash/local.sh`, untracked autostart and launcher overrides, opt-in
module choices, the battery saver mode and the wallpapers `hyprpaper.conf` uses.
Home paths are stored as `@HOME@`, so a different user name works. Monitor layouts
stay behind unless you add `--displays`, and the machine profile and `llama.env`
are never included. Replaced files go to `~/.local/state/floral/import-backups/`.
Keep the file private: it can contain paths and personal notes.

### Notifications and NVIDIA laptops

- Long `floral` commands tell you when they end: update, `doctor --fix`, prune, export,
  import, hibernate and module changes show a popup when they finish, and a critical one
  (it stays until dismissed) when they fail. They show for terminal runs too, since the
  terminal is often hidden by then; nothing pops up when you answer no to a question.
  `floral notify off` turns them off (`on` back on), or set `FLORAL_NOTIFY=0` for one run.
- `floral notify-test` sends test popups and tells you if another program (mako, dunst)
  took notifications over; `floral doctor --fix` hands them back to SwayNC.
- On a laptop with Intel or AMD graphics plus NVIDIA, doctor checks that the NVIDIA GPU
  sleeps when unused and offers the fix. Start a game or heavy app on it from the Floral
  menu ("Run an app on the NVIDIA GPU", needs `nvidia-prime`) or with `prime-run app`.

### Hibernate after sleep

A laptop that sleeps in a bag for a weekend can run flat and lose what was open.
`floral hibernate on` makes sleeping on battery (idle, lid close, the power menu)
suspend-then-hibernate: the laptop sleeps as usual and, after 3 hours still asleep on
battery, saves the session to disk and powers off. On AC it stays suspended. The
low-battery guard hibernates at 5% instead of suspending.

- It needs swap at least as large as RAM (zram does not count) and an initramfs that can
  resume. Arch's default systemd initramfs on a UEFI machine resumes by itself; otherwise
  add the `resume` hook and `resume=` on the kernel command line.
- `floral hibernate status` checks all of this and prints the commands for a swap file
  of the right size. Floral never creates swap or edits fstab or the bootloader for you.
- `on` writes `/etc/systemd/sleep.conf.d/floral-hibernate.conf` (delay) and
  `/etc/systemd/logind.conf.d/floral-hibernate.conf` (lid) with sudo; `off` removes them.
  `floral doctor` checks it while it is on.
- Test once after turning it on: `systemctl hibernate`, then power on and check your
  windows came back.

### Firewall

`floral firewall on` (or `install.sh --firewall`) turns on ufw: incoming connections are
refused and outgoing ones allowed, so a service you start by accident (a dev server, file
sharing) is not reachable from café or hotel Wi-Fi. The installer leaves the firewall as it
is unless you add `--firewall`. When SSH runs or is enabled, it stays reachable
(rate-limited) on the port it really uses: Floral reads it from `sshd -T` or from an ssh
socket unit (socket activation) and checks with `ss` that something listens there. If the
port can't be confirmed, nothing changes; name it with `floral firewall on --ssh-port 2222`.
`floral firewall status`
shows the state, `floral firewall on|off` changes it, and `floral doctor` warns while no
firewall is on. To let something in: `sudo ufw allow 1714:1764/udp` (KDE Connect) or
`sudo ufw allow 53317` (LocalSend). If firewalld or nftables already runs, Floral leaves it alone.

### Passwords, drives and upkeep

- **Keyring.** gnome-keyring keeps app, browser and Wi-Fi passwords, and its SSH agent
  holds keys you add with `ssh-add` (`SSH_AUTH_SOCK` comes from `environment.d/ssh-agent.conf`).
  It unlocks with your login password when PAM is set up for it; Arch's SDDM does this
  already. For a TTY login, add `auth optional pam_gnome_keyring.so` and
  `session optional pam_gnome_keyring.so auto_start` to `/etc/pam.d/login`.
  `floral doctor` checks the file for your login manager. Use seahorse to browse it.
- **Drives.** `udiskie.service` mounts USB drives and SD cards and shows a tray icon
  while one is mounted, for safe removal. gvfs gives Thunar its Trash, phones and network
  shares; tumbler makes thumbnails.
- **Compress.** Right-click files or a folder in Thunar and pick Compress to get a `.zip`
  next to them (`Name.zip`, or `Archive.zip` for several; an existing archive is never
  replaced). Floral adds it to Thunar's custom actions once, so you can rename or remove it
  in Edit › Configure custom actions. If it doesn't show yet, close Thunar with `thunar -q`.
- **Upkeep.** `paccache.timer` keeps the last three versions of each package and runs
  weekly. Firmware: `fwupdmgr refresh && fwupdmgr update`. Faster mirrors:
  `sudo reflector --latest 20 --sort rate --save /etc/pacman.d/mirrorlist`.

### Faster, smaller snapshots

Every `floral update --apply` takes a system snapshot first so a bad package update can be
rolled back. To spend less time and space on it:

- `floral prune` keeps the newest three Floral recovery points and their snapshots and deletes
  older ones after you confirm (`--keep N` to change the number). Only snapshots made by
  `floral update` are listed.
- On a Btrfs root, set up Snapper once (`sudo pacman -S snapper && sudo snapper -c root
  create-config /`): its snapshots take seconds and almost no space, and auto mode uses it.
- For a small update you are comfortable redoing by hand, `floral update --apply --no-snapshot`
  skips the system snapshot but still saves configs, /boot and the package list.
  `--snapshot auto|timeshift|snapper|none` picks one for a single run;
  `{"snapshot": ...}` in `dark-floral/update.json` changes the default.

Use `floral update` for a read-only update plan and `floral recovery` to inspect
existing snapshots and paired recovery points. Only
`floral update --apply` starts the backup-first system/desktop update. It requires
clean Git state and preserves personal files. The system snapshot uses whichever
tool is set up: **Timeshift** (RSYNC with a backup SSD), **Snapper** (root config on
Btrfs), or **none** (config, `/boot` and package-list archives only, with a warning).
Force one with `{"snapshot": "timeshift"|"snapper"|"none"}` in
`~/.config/dark-floral/update.json`. The [update and recovery guide](../dotfiles/.config/desktop/README.md#updates-and-system-recovery)
explains the separate boot/configuration archives, failure handling and live-USB
recovery. The manual commands below are useful for inspection and maintenance;
direct Git/package updates bypass that paired backup workflow.

Review local hardware/path adaptations before updating; themes and settings can
modify tracked files too. Back up the current configuration and private files
before pulling. Floral's Git clone is `~/.local/share/floral-dotfiles` (`~/.config`
only holds links into it). The commands below inspect upstream without overwriting files:

```bash
cd ~/.local/share/floral-dotfiles
git status --short
git diff --stat
git fetch origin main
git log --oneline HEAD..origin/main
```

Releases come only from `main`; `floral update` never fetches other branches.

Preserve your changes in a local commit or an external backup before merging.
With a clean working tree, `git pull --ff-only` accepts only a fast-forward;
if it refuses, inspect the divergence and merge deliberately. Never use a hard
reset to update a customized desktop. Review installer/package changes rather
than rerunning the fresh-install path replacement or backup steps blindly.

After relevant changes, regenerate styles, reload user units if changed, and
reload the compositor. Restart only the affected services:

```bash
python "$HOME/.config/design/apply.py"
systemctl --user daemon-reload
hyprctl reload
hyprctl configerrors
```

Rebuild the local dock when its pinned source/patch changes. After changes,
always test login, lock/unlock, suspend/resume, displays, audio and screen
sharing on your hardware.

## Troubleshooting

| Symptom | Check / fix |
| --- | --- |
| Login returns to greeter / config error | Confirm Hyprland 0.57+ and run `hyprctl configerrors`; an error in a module or in a `hypr/custom/` file is logged as `Floral <file>: …` and that file is skipped. From a TTY, inspect `journalctl --user -b -p warning --no-pager`; use recovery below if needed. |
| GUI unit skipped | Inside the managed session, inspect `systemctl --user show-environment` for `WAYLAND_DISPLAY`, `HYPRLAND_INSTANCE_SIGNATURE` and `XDG_CURRENT_DESKTOP=Hyprland`; log out/in after changing UWSM env. |
| Settings/calendar/OSD will not open | Check system `python-gobject`, `python-cairo`, `gtk3`, `gtk-layer-shell`; run the Python entry point in Kitty and read its traceback. Avoid a venv for desktop daemons. |
| Clock actions or calendar fail | Recheck rebased paths in `waybar/config`, `floral-calendar.service` and SwayNC's `views.conf`; daemon-reload after unit edits. |
| Blank wallpaper or missing floral images | Check your local wallpaper exists, rerun design generation and `theme-switch --restore`; replace missing personal paths in Settings › Appearance. |
| `theme-switch` command missing | Check `~/.local/bin/theme-switch` and PATH in `uwsm/env-hyprland`; log out/in after fixes. |
| Dock absent / original running dots | Enable/start `nwg-dock.service`; custom indicators require the optional local build. |
| Missing glyphs or wrong icons | Check Noto and Nerd Fonts plus Papirus packages; regenerate styles and reopen applications. |
| No Wi-Fi / Bluetooth / sound | Inspect NetworkManager, Bluetooth and PipeWire/WirePlumber status; use `nmcli`, `bluetoothctl show`, `wpctl status` and the device settings pages. |
| Brightness or temperature missing | Adapt backlight/sensor configuration; desktop monitors and non-Intel CPUs need different controls. |
| Screen sharing fails | Check the selected portal packages and managed session environment; inspect portal logs and restart the sharing app after fixing them. |
| Clipboard menu empty | Copy text in a Wayland app; inspect `systemctl --user status cliphist-text cliphist-image` and `cliphist list`. Copies marked sensitive by password managers are skipped on purpose. |
| Browser / recording missing | Install the corresponding AUR app or change the binding to your preferred installed tool. |

Useful targeted logs (run in the desktop, or from a TTY for failed startup):

```bash
journalctl --user -b -u waybar -u swaync -u floral-calendar -n 80 --no-pager
journalctl --user -b -u nwg-dock -u hypridle -u osd-server -n 80 --no-pager
journalctl --user -b -u xdg-desktop-portal -u xdg-desktop-portal-hyprland -n 80 --no-pager
```

Restart the calendar/quick-settings helper with
`systemctl --user restart floral-calendar.service`; this preserves SwayNC history.
Reload notification styling with `swaync-client -rs`.

When reporting a problem, include your Hyprland version, GPU/driver, chosen
session, affected component and the relevant short journal excerpt. Review logs
and configuration for passwords, API keys and personal information before sharing.

## Recovery and removal

If the desktop cannot start or unlock, switch to Ctrl+Alt+F3, log in as your user,
and inspect logs. To restore the original configuration, log out of Hyprland
first. If it is unresponsive, `uwsm stop` from the TTY ends the managed session
and may discard unsaved application work.

`floral uninstall` shows what removal would do without changing anything. From a
TTY with Hyprland logged out, `floral uninstall --apply` (it asks you to type
"remove floral") disables Floral's user units, removes Floral's links from `~/.config`,
moves the clone `~/.local/share/floral-dotfiles` (with your personal files in it) to
`~/floral-removed-<time>/` (nothing is deleted), restores the
folders bootstrap replaced and your original `.bashrc`/`.bash_profile`, and removes
Floral's command links. The originals come from the first install, even after you
reinstalled (`~/.local/state/dark-floral/originals/` keeps them). A file you changed
after installing is never overwritten: the plan lists it as a conflict, your version
stays, and the saved original stays where the plan says. Audio units stay enabled. It does not uninstall packages
or change networking or the display manager. `desktop/uninstall.py` documents
each step if you prefer to do it by hand.

Missing-unit errors are expected if installation stopped before enabling them;
inspect other errors before continuing. After restoration, re-enable your old
desktop's services as needed and select its login session. On a fresh machine
without a previous desktop, use the TTY to repair the configuration or install
another desktop. If SDDM was added only for this setup, disable it with
`sudo systemctl disable sddm.service` when you want console login instead.
Remove packages separately after checking which are shared with other desktops;
there is no automatic package uninstaller.
