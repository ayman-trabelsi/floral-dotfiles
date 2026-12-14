# Floral Settings

Open from the Waybar gear, notification quick settings, or Super+Comma.
Run manually with `python ~/.config/hypr/settings/panel.py`; use `--page Bluetooth` to open the Bluetooth page, including when Settings is already running.

Settings opens on **Home**: a greeting with your wallpaper, theme colors and
shortcuts to Appearance and updates, then one tile per page (Wi-Fi, Bluetooth,
volume, display, battery or power mode, Do not disturb, theme and version) that
opens it. Every other page starts with its icon, title and a one-line
description, and its sections rise in one after another. The footer lists the
keys: Ctrl+F search, arrows move between pages, F5 refreshes, Esc closes.

Pages are grouped in the sidebar:

| Group | Pages |
| --- | --- |
| (top) | Home |
| Connect | Wi-Fi & network, Bluetooth |
| Device | Sound, Displays, Keyboard & mouse, Power & battery |
| Personalize | Appearance, Windows & workspaces, Notifications |
| System | Apps & startup, Security, About & updates |

`catalog.py` defines the groups, page icons and row icons. The older names
`Connections`, `Desktop` and `Power & notifications` still open their pages, so
existing keybinds and scripts keep working.

Settings follows the active theme live: it watches the generated
`design/settings.css`, `design/gtk.css` and `themes/.current`, and reloads its
styles when `theme-switch` or `design/apply.py` regenerates them.

Requires the system Python with PyGObject / GTK 3, already installed on this desktop.
No network listener, additional package installation, or root service is used.

The optional Security page reads system service status and recent journal events.
Its **Active SSH connections** card lists established connections to configured
SSH ports, grouped by source IP, with counts and matching terminal usernames,
session names and login times when reported by `who`. IPv4 and IPv6 are supported.
Use the header Refresh button to update the list. An IP address is not a verified
device identity; multiple devices can share an address. Connections without a
terminal entry can be pending authentication, commands or tunnels. Port detection
uses `sshd -G`; nonstandard daemon command-line overrides are not included.
Open it with `python ~/.config/hypr/settings/panel.py --page Security`.
It distinguishes failed logins, Fail2ban bans and UFW blocks; a firewall block is
not proof of an attack. Refresh reads the last 24 hours, limited to 3,000 matching
journal records and 60 displayed events. Permission warnings are shown explicitly.
It does not monitor all network attacks.

**SSH login notifications** controls `ssh-notifications.service`, a user service
started with the graphical session. It follows new root-owned OpenSSH journal
records and sends critical desktop notifications through SwayNC for accepted
logins, failed authentication and invalid user attempts. Notifications show the
authentication message, including account and source address when logged by SSH.
Invalid-user and password-failure records can produce two alerts for one login.
This works independently of Fail2ban and leaves SSH configuration unchanged.
It requires system journal read access and `notify-send` (libnotify). Journal
access failures stop the service and appear in its user journal. Events that
occur while the service is stopped are not replayed when it starts.
Enable manually with `systemctl --user enable --now ssh-notifications.service`;
inspect errors with `journalctl --user -u ssh-notifications.service`.
After editing its unit, run `systemctl --user daemon-reload`.

Use **Install protection** on that page to install the optional Fail2ban system
service in Kitty with normal sudo authentication. Alternatively run
`bash ~/.config/hypr/settings/setup-security.sh`. Setup installs Arch packages,
detects configured SSH ports, writes `/etc/fail2ban/jail.d/dark-floral.local`, tests
the configuration and enables Fail2ban. Five SSH failures within ten minutes
trigger a ten-minute ban. Existing firewall rules and SSH settings are preserved;
a differing existing Floral jail is never overwritten. Other Fail2ban
configuration can override these settings; the terminal shows the SSH jail status.
If SSH ports change, review the jail's `port` value too. To remove this setup,
remove that one jail file as administrator and reload Fail2ban. Keep Fail2ban
running if other configured jails use it. Setup errors appear in the terminal;
if validation fails, correct or remove this jail file before starting Fail2ban.

Reference: [Fail2ban upstream jail configuration](https://github.com/fail2ban/fail2ban/blob/master/config/jail.conf).

- Wi-Fi & network reads NetworkManager networks and can connect and toggle Wi-Fi. Wi-Fi passwords are supplied over stdin, never command arguments or saved by this panel. NetworkManager manages saved credentials. Enterprise networks use the connection editor.
- Bluetooth is a native BlueZ page: power, temporary visibility, adapter selection, 20-second discovery, pairing, connection, trust, blocking and forgetting. PIN/passkey confirmation and service authorization stay in GTK dialogs inside the panel. Its application pairing agent leaves the system default agent in place. Discovery releases only this panel's own scan session. Saved devices and their state refresh while this page is visible. Waybar Bluetooth right-click and notification device settings open this page.
- Sound controls the default PipeWire output and microphone. The mixer handles individual devices and applications.
- Displays edits resolution, refresh rate, scale, rotation, enable state and position directly. Multi-monitor layouts include relative placement and mirroring. Preview changes first: a separate guard process restores the previous live configuration after 20 seconds, on Cancel, or if the panel exits. Only Keep changes writes hypr/monitors.lua. At least one display must stay enabled.
- Appearance starts with a theme picker: one card per dark theme in `themes/`, previewed in that theme's own palette. Choosing one runs `theme-switch`, which restyles every panel, bar and app, including Settings. Below it are an image chooser/preview, wallpaper fit, installed dark GTK themes, icons, cursor theme/size and application font. It writes GTK 3/4 settings, GSettings and UWSM environment values, and updates Hyprpaper directly. appearance.json stores preferences for the active theme; theme-switch reapplies them after its base palette so they survive login. Some apps need reopening to adopt their new GTK base theme.
- Windows & workspaces covers animations, blur, shadows, inactive window opacity, the tiling layout (dwindle or master), gaps, borders, rounding and focus follows mouse. Keyboard & mouse covers keyboard layout, key repeat, pointer speed and acceleration, natural scrolling, tap to click and disable-while-typing. Both apply through the compositor's Lua API. Options this Hyprland build does not report are hidden. Validated values are saved to desktop.json and desktop.lua in this directory; the latter loads after the main configuration's defaults. To undo all panel desktop preferences, remove both generated files and reload Hyprland.
- Power & battery controls brightness and the existing night-light / stay-awake actions, shows the battery level, switches power-profiles-daemon modes when `powerprofilesctl` is installed, and summarizes the idle schedule from hypridle.conf in plain language. The schedule itself stays in hypridle.conf; the page opens it for editing.
- Notifications holds Do not disturb, history, popup duration and grouping. Duration and grouping are written to `swaync/config.json` and SwayNC reloads it.
- Apps & startup sets default applications (browser, file manager, text editor, image viewer, video player, PDF viewer) through GIO, which writes `mimeapps.list`. It toggles the desktop's optional user services (clipboard history, network tray icon, low battery alerts, dock) with `systemctl --user`, and lists the apps in `~/.config/autostart`.
- About & updates shows the device, OS, processor, memory, Hyprland and dotfiles version, runs the `floral doctor` checks and lists anything failing, and opens `floral update` (plan only), `floral doctor` and `floral recovery` in Kitty.

Use the refresh button to read changes made elsewhere. Backend work runs off the UI thread; failures are displayed at the bottom. Device and account tools may ask for normal system authorization.


The layout groups related controls into cards with consistent spacing. Each row
has an icon tile, title, description and control; short exclusive choices use
segmented buttons. Panels use 12px corners, buttons 8px, and switches and sliders
fully rounded ends. Headings stay neutral; the theme accent marks the active page,
selected and enabled controls. A slim header shows where you are, and subtle floral
artwork fills only the unused sidebar space above the theme footer. Edit `design/templates/settings.css` and regenerate with
`python ~/.config/design/apply.py` for shared style changes.

Search all twelve pages from the field at the top of the sidebar, or press Ctrl+F. Search
matches control names, page names and common terms such as “wifi”, “speaker”,
“wallpaper” and “brightness”; multiple words must all match. Typing searches a
local index without querying devices or changing preferences. Enter opens the
first result; Down enters the results, then arrows and Enter choose another.
A result opens its page and focuses the matching control when it is available.
Display and Bluetooth controls depend on connected hardware.

Tab / Shift+Tab move through native controls; their standard arrow and Space keys
remain available. In the sidebar, Up / Down switch pages, wrapping at the ends;
Home / End jump to the first / last page. Escape clears a search and returns focus
to the sidebar; when search is empty it closes Settings. Accent outlines mark
keyboard focus without changing the active theme's palette or floral sidebar.

Search implementation: `settings_search.py` contains the local control-name and
keyword index; update it when adding or renaming settings. `navigation.py` owns
the results list, focus handling and keyboard shortcuts. Keep index titles equal
to the labels passed to `row()` so results focus the intended control. Searching
alone leaves the current page and its draft controls intact; activating a result
navigates using the same page-loading path as the sidebar.
