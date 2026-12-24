# Changelog

All notable changes to Floral. Versions follow [Semantic Versioning](https://semver.org):
a **major** release needs manual steps, a **minor** release adds features (and may run
an automatic migration through `floral update`), a **patch** release only fixes things.

Run `floral --version` to see what you have and `floral changelog --since 1.0.0`
to see what changed after a given version. `floral update --apply` prints the new
entries itself.

## Unreleased
- Real pictures of every part of the desktop in `docs/SCREENSHOTS.md` and the README;
  `take-parts.sh` now hides the tray, lists only the shipped wallpapers and closes each part cleanly.
- Docs checked for going public: new Settings and gallery pictures in the README, every
  `floral` command listed (welcome, bar, region, login-theme, widget weather settings),
  a note on the one online service (the weather widget), and the guide's update, uninstall,
  services and troubleshooting parts now match the clone in `~/.local/share/floral-dotfiles`.
  `docs/screenshots/take.sh` can save outside the clone with `FLORAL_SHOT_DIR`.
- The Super+/ shortcuts list names its Screenshots group plainly (it showed a file path)
  and writes keypad keys as "Keypad -" instead of "Kp_subtract".
- New `docs/SCREENSHOTS.md` shows the gallery and Settings pages up close;
  `docs/screenshots/take-parts.sh` takes every part from a running desktop.
- Settings: the Weather, Quote or note, City, Units, Show, Bluetooth adapter and lock
  screen picture rows have their icons again (a test now checks every row), Desktop
  widgets opens with an "On the desktop" card, and Security says plainly when no SSH
  server is installed instead of showing a file error.
- Uninstall puts back what was there before the first install, even after a reinstall:
  the installer now keeps each home file's original (or notes that there was none) once,
  in `~/.local/state/dark-floral/originals/`. Older installs are recovered from their
  first backup, and a saved link that would point into the removed Floral is reported
  instead of restored.
- Uninstall no longer overwrites settings you changed after installing. It plans every
  restore first; where a newer file is in the way it stays, and the preview names the
  saved original next to it.
- `floral update`'s recovery point now keeps your own themes whole: each theme's
  `theme.json`, palette, terminal colors and wallpaper go into `config.tar`, so a theme
  extracted from it loads with its own settings again. Older recovery points still work.
- The installer no longer changes the firewall unless you add `--firewall`, which runs
  `floral firewall on`. Turning it on now keeps SSH reachable on the port sshd really
  uses (also with socket activation, or `--ssh-port PORT`), not only port 22, and changes
  nothing when that port can't be confirmed.
- `--dry-run` shows the whole plan for a fresh PC too: bootstrap runs the downloaded
  installer's own planner, so both list the commit, folders moved aside, packages to
  install and upgrade, replaced files and where they are saved, services, firewall
  choice and login screen.
- Bootstrap checks everything before it moves a folder: the installer options, required
  commands and the user service manager (`install.sh --preflight`). Each move is written
  to a journal first; rerunning finishes a run that stopped, `--rollback` undoes it, and
  `floral uninstall` finds every backup folder.
- The one-command installer installs exactly the commit it showed, even if the branch
  moves meanwhile. `--commit HASH` pins one commit (each release gets such a pinned
  command), and running `install.sh` from your own clone installs the commit you have
  checked out instead of downloading the newest one.

## 1.1.2 - 2026-12-14
- README: shorter footer.

## 1.1.1 - 2026-12-14
- Docs: the guide's links to the per-folder READMEs work again, the README lists all 16
  Settings pages, and the emoji list and local AI template ship with their license notices.

## 1.1.0 - 2026-12-13

### Added
- Make your own theme: a New theme card at the end of the theme gallery (also Settings ›
  Appearance and `floral theme new`) walks through four steps: pick a wallpaper, adjust
  the palette it gives (every color can be changed, contrast is checked as you go and
  Fix contrast lifts what is too faint), choose corners and optionally a top bar layout,
  then name it and save or switch to it. Themes are saved in `themes/<name>/`, which Git
  ignores. `floral theme export NAME` packs one into a `.floraltheme` file and `floral
  theme import FILE` adds one; importing reads only the colors, settings and wallpaper.
  A theme can also bring its font, the terminal picture, whether the lock screen shows the
  song playing and which desktop widgets show; anything left unset keeps your own choice.
  Press E on one of your themes in the gallery (or `floral theme edit NAME`) to change it.
- Desktop widgets on the wallpaper, under your windows: a greeting, a large clock and date
  in your language, the weather for your city (Open-Meteo, no account; `floral widgets city
  NAME`, units in °C or °F), a Now playing card with the cover, controls and sound bars (it
  rises in when music starts and goes away when it stops), processor, memory and battery
  rings, and a quote of the day or a note of your own. Super+D peeks at the desktop and
  goes back. Turn each widget on or off in Settings › Desktop widgets or with `floral widgets`, and drag them where you like
  with `floral widgets edit`, or right-click the empty desktop and pick Edit widgets (the
  same menu changes the wallpaper or theme). They pause in gaming mode and battery saver.
- Motion that feels like one desktop: workspaces now slide (or move up and down, or fade)
  and new windows pop in with a small spring, set in Settings › Windows & workspaces or
  with `floral motion`. The active workspace pill stretches, bar modules lift a little on
  hover, the bell rings when a notification arrives, quick settings toggles ease between
  states and the volume popup's icon rises in when it changes. The Wi-Fi icon shows the
  signal strength, and the volume popup shows headphones for a headset. Turning
  Animations off now stills the panels and the bar too.
- An AI button in the top bar: a sparkle island that opens the AI assistant picker on
  click, reopens the last assistant on right click and switches between cloud and local
  models on middle click. It shows which assistant is running in a terminal, breathes
  while it works and shows a chip when a local model is loaded. The picker lists Claude
  Code, Codex and Gemini CLI on your account, then Claude Code and Codex on the local
  model; the llama button's menu can open them on the running model too, and llama-server
  is also found in `~/llama.cpp/build/bin`, on PATH or at `LLAMA_SERVER_BIN`.
- Six top bar layouts to switch between: Islands (your own bar), Solid, Floating pill,
  Minimal, Workstation (window title, CPU, memory and temperature) and Sidebar. Pick one in
  the gallery's new Bars tab (Super+Shift+B), in Settings › Top bar or with `floral bar
  layout NAME`. A layout changes the bar's shape and which modules show; your module
  settings stay, and Islands brings your own arrangement back.
- The top bar can sit on any edge: Settings › Top bar (or `floral bar position
  top|bottom|left|right`) moves it, and it slides in from its new edge. On the left or
  right it becomes a slim column with values under their icons, the clock as hours over
  minutes and the song title upright. Quick settings, notifications and the calendar open
  from the bar's edge, and the dock rises above a bottom bar. `floral bar gap
  none|small|large` sets the space from the edge, `floral bar screen NAME` keeps it on one
  screen. Your other bar edits stay.
- Language & region read from your Arch install: the keyboard comes from localectl, then
  xorg.conf.d, then the console keymap in /etc/vconsole.conf (so an AZERTY install no longer
  starts on "us"), and the top bar and lock screen clock follow your language's 12 or 24
  hours. A new Settings › Language & region page shows the keyboard, language, time zone and
  home folder names and lets you pick the clock; `floral region` prints the same. A new
  install in another language names its home folders in that language. On update, the
  keyboard is only filled in where no layout was chosen yet. Waypaper, if you use it, follows the
  language too.
- AI assistants on keys: Super+A picks Claude Code, Codex or Gemini CLI, on your account or
  on the local llama.cpp model, and opens it in a terminal. Super+Alt+C, X and I open each one
  directly; add Shift for Claude Code or Codex on the local model, which starts the server
  first when it is off. Missing tools show the npm command that installs them.
- `theme-switch --menu` opens the theme gallery on the desktop; rofi, wofi or fzf are only
  used from a plain terminal, and their list no longer tags every theme "[dark]".
- The launcher's file results now also find files in Desktop, Documents, Downloads, Music,
  Pictures and Videos, not only recently opened ones (hidden and build folders are skipped).
  The footer points to the emoji picker (Super+.) instead of the old search.
- The local AI server menus (start, switch model, stop, logs) open in the themed Floral
  picker instead of rofi. Scripts can use it too: `menu.py --pick --prompt TEXT` reads one
  choice per line (optionally `ICON<Tab>LABEL`) and prints the picked label.
- A welcome screen at the first login of a new install: six cards with the first keys to
  know (apps, every shortcut, Settings, themes, the Floral menu and the session menu), as
  they are set in Settings › Keys. `floral welcome` shows it again; desktops that are
  already set up skip it.
- Settings › Power & battery lets you pick when the screen locks: on battery (2, 5 or 10 min,
  or never) and plugged in (5, 10, 15 or 30 min, or never). The screen dims halfway there on
  battery and turns off 30 s after the lock, and a new choice works at once. The idle
  schedule line now tells battery and plugged-in steps apart, and the "edit hypridle.conf"
  button is gone.
- A moon in the top bar shows while night light is on (its tooltip has the warmth); click it
  to turn night light off. Existing bars get it through a migration.
- Low-battery popups now say about how long is left, offer a "Turn on battery saver"
  button when it is off, and replace each other instead of stacking up. The last one
  says the laptop suspends in 5 seconds unless you plug in.
- `floral` on its own (or `floral --help`) lists the commands under headings: Desktop, Modes,
  System, Updates and backups, Setup. New `floral night-light` (on, off, status, warmth 4000).
  The Floral menu gained Night light, Screenshot of an area and Annotate an area.
- The app launcher (Super + Space) answers sums: typing "20% of 350" or "5 km to mi" shows
  the answer in a card above the apps, and Enter or a click copies it (it lands in the
  calculator's history too). It also finds recently used files by name and opens them.
- Screenshots get a notification with the picture and Annotate, Open and Open folder
  buttons, and files are named by date and time. Alt + Print takes a screenshot of one
  window. Copy-only shots (Ctrl or Super + Print) show what was copied, and Esc while
  choosing an area now stays quiet.
- Night light shows a popup when it turns on or off (Super + Shift + N, quick settings or
  Settings), with the warmth on a slim bar. Settings › Power & battery has a new warmth
  slider (2500-6000 K) that changes the screen straight away, and every way of turning
  night light on now uses it instead of a fixed 4500 K.
- The calculator (Super + = or the Calculator key) is now a themed window instead of a rofi
  list: the answer shows in big accent digits as you type, with units, currencies and
  "12% of 80" understood (libqalculate, now in the extras), and a history of earlier answers.
  Enter copies the answer, Shift+Enter keeps it and clears the field for the next sum, and
  the arrows pick an earlier answer. Rofi stays as a fallback.
- The emoji picker (Super + .) is now a themed grid instead of a rofi list: tabs for each
  group, recently used emoji first, a search that understands words like "party" or "cat",
  and a big preview with the emoji's name. Enter types the emoji into the app you were in
  (it is copied too), Shift+Enter only copies it. Rofi stays as a fallback.
- Screen recording (Super + Alt + R) shows a pulsing red dot with the running time in the top
  bar; click it to stop. Clicking a screen records all of it, dragging records a region, and the
  saved notification offers Play and Open folder. Existing bars get the dot through a migration.
- The projector menu that pops up when a screen is plugged in is now a themed picker with a
  drawing of both screens per mode (mirror, extend right or left, one screen only); the current
  mode is marked, and 1-5 or the arrows choose. Rofi stays as a fallback.
- The Floral menu (Super + Alt + Space) is now a themed, searchable list instead of a
  plain rofi menu: modes, tools and system actions first, then every Settings page,
  each with its icon, grouped under headings. Type to filter, arrows and Enter to run.
- Super + / opens a new shortcuts overlay instead of a plain list: every shortcut in
  grouped cards with key caps, a search field that filters as you type, and Enter to
  change keys in Settings › Keys. Keys you changed or added there show as they are now.
- A Floral login screen for SDDM: the same big clock and date as the lock screen, your
  picture (or initial) and name above a rounded password field that shakes on a wrong
  password and warns about Caps Lock, a session switcher and Sleep / Restart / Shut down
  pills, all over your wallpaper in your theme's colors. It follows every theme and
  wallpaper change. New installs get it; on this PC run `floral login-theme install` once.
- A new gallery for themes and wallpapers: Super + Shift + T opens Themes, where each
  theme is a small desktop drawn in its colors over its own wallpaper, and Super + Shift + W
  opens Wallpapers (Floral's and ~/Pictures/Wallpapers). Moving over a wallpaper shows it
  on the desktop straight away; Enter keeps it, Esc puts the old one back. Tab switches
  between the two. It replaces the plain theme list (`theme-switch --menu` still works).
- Volume, brightness and microphone popups are now a capsule at the bottom centre: an
  icon tile, the device's own name (like "Speakers" or your headphones) with the level,
  and a slim accent slider that glides to the new value. Muted turns the tile red, and
  the popup slides up from the bottom edge and back down.
- Lock screen redesign: a big clock with the date in the accent color, your picture and
  name above a rounded password field with the accent gradient (amber while Caps Lock is
  on), battery and keyboard layout in the top corner, and a smooth fade in and out on the
  design's speed and curve. Empty Enter presses are ignored.
- Settings opens on a new Home page: a greeting with your wallpaper and theme colors,
  and tiles for Wi-Fi, Bluetooth, volume, display, battery, Do not disturb, theme and
  version that open their page. The window gets a split header (the sidebar runs to the
  top edge), every page starts with an icon and description, sections rise in one after
  another, the selected page has an accent bar, and a footer shows the keys (F5 is new
  and refreshes the page).
- A new app launcher on Super + Space: search across every app, a category sidebar
  (Internet, Office, Development, Graphics, Media, Games, Settings, System, Utilities),
  a Frequently used row, Favorites and hiding apps from the right-click menu, and a key
  hint footer. Tiles rise in when it opens, categories crossfade, and everything follows
  the theme's colors, corners and speed in all five themes. Typing something no app
  matches and pressing Enter opens the files, sums and emoji search with that text.
  `floral update` switches to it; nwg-drawer stays installed and the dock's menu button
  opens the new launcher too.

### Changed
- Quick settings look like the other overlays: each toggle is a tile with its icon in a round
  badge and On or Off under its name, the volume and brightness sliders show their level in
  percent, the shortcuts along the bottom are labelled (Screenshot, Settings, Lock, Power),
  and the panel has the same soft shadow and blur as the launcher and menus. On a PC without
  a screen backlight the brightness row is hidden instead of leaving the sliders empty.
- The clock dropdown matches: the chosen day sits on a tile with the weekday in the accent
  color, the month arrows and today's date are round, and Today and Clear all are tinted
  pills. The dropdown lets the blur behind it show through like quick settings.
- One look across the desktop: icon badges are round everywhere (Floral menu, clipboard,
  Settings sidebar, rows and page headers, welcome cards); chosen rows in the menu,
  clipboard and calculator get a thin accent outline; the clipboard's active filter, the
  welcome screen's "Let's go" and the dropdown's quick toggles use the same tinted accent
  as quick settings instead of a solid fill; and Settings sliders show their value at the
  right instead of above the handle.
- Icons line up: the volume and brightness icons in quick settings sit on the same axis as
  the toggle badges above them, and three icons that the Papirus theme does not have
  (Themes on the welcome screen and in Settings, Window shadows, Text size: normal) now use
  ones it has, instead of showing a blank or a stray picture.
- Overlays look alike: the power menu and clipboard history show key caps in their footers like
  the other overlays, the clipboard's search and selected row match the Floral menu, and an empty
  clipboard says what to do in the middle of the list. The login screen names the session plainly.
  Group labels in the Floral menu, shortcuts, Settings sidebar, launcher and clipboard are
  quiet sentence case instead of spaced capitals.
- Dock: a floating capsule in the theme's panel color with a soft shadow, lifted off the
  screen edge like the top bar's islands. Icons grow a little on hover, pressing tints
  them with the accent instead of a solid block, the focused app's dot becomes a short
  accent pill, and tooltips match the other hover cards.
- Top bar: the System and Sound & light islands now show CPU, memory, temperature,
  volume, brightness and Bluetooth all the time instead of hiding them in hover drawers.
  Migrations 24 and 25 remove the drawers only where they are still Floral's own.
- Top bar: the right side is regrouped into System, Sound & light, Status and Tray + bell
  islands, tooltips are themed hover cards with a bold title and a dimmer hint, the active
  workspace pill stretches, drawers open at the design speed and the bell glows when
  something new arrives. Migration 23 updates your bar only where it still has the old
  shipped values.
- Clipboard history (Super+C): a searchable picker with All / Text / Images / Links /
  Pinned filters, image thumbnails and a large preview. Enter pastes into the app you
  were using (Shift+Enter only copies), Ctrl+P pins items so they survive clearing and
  restarts, Del removes one and Ctrl+Shift+Del clears the rest.
- Alt+Tab: a Floral window switcher replaces the rofi list and hyprswitch. Hold Alt and
  tap Tab for a strip of window previews, most recent first, with app icon, title and
  workspace; release Alt to switch, Q closes the selected window. The strip scrolls
  smoothly and follows the theme. `hyprswitch` is no longer an optional AUR package.
- Power menu: Super+Esc opens a centred panel over a dimmed, blurred screen with Lock,
  Sleep, Log out, Restart and Shut down tiles, single-key shortcuts (L S O R P) and a
  short countdown ring instead of a second confirm window. It follows the active theme.
- Notification center: the clock dropdown now has a media card while something plays,
  and quick settings gains a Silent toggle next to Wi-Fi, Bluetooth and Night light. Notifications from the same
  app fold into a stack you can fan out or clear together, and popups glide in from the
  right edge. Silent replaces the Do Not Disturb switch.
- `docs/screenshots/take.sh` retakes the README's theme pictures from your running desktop,
  and `docs/screenshots/README.md` lists every shot the README uses and what to check
  before committing one.
- Corners, keyboard focus and animations follow the design tokens everywhere: the lock
  screen card, launcher and small Settings tiles use the theme's rounding, the bar,
  dock, app drawer, launcher, notifications and quick settings show the same coral
  outline when you move with the keyboard, and the bar and dock animate at one shared
  speed. The clock no longer flashes a bright border on hover.
- Installing is one command: `bash <(curl -fsSL …/setup/bootstrap.sh)` downloads Floral,
  links it and runs the installer, with no repository address to type. `setup/install.sh`
  run from any clone sets Floral up first instead of asking for `bootstrap.sh`.
- The installer sets up login, so a fresh minimal Arch install boots straight into Floral:
  it enables the SDDM login screen with Hyprland preselected and offers to reboot. An
  existing display manager is kept; `--no-sddm` starts Hyprland after a tty1 login instead.
  `--enable-sddm` is no longer needed.
- Development now happens on the `dev` branch, and `main` only gets releases, so
  `floral update` installs finished releases instead of every small change.

### Fixed
- Quick settings: a Wi-Fi, Bluetooth or Do Not Disturb toggle that failed to turn on no
  longer flips the switch off instead. The plain-terminal theme menu (`theme-switch --menu`
  with rofi, wofi or fzf) matches the theme you pick exactly and is safe with any theme name.
  The design notes name the Super+Space launcher instead of the old app drawer, and the
  notification panel test no longer depends on test order.
- Settings › About and updates: each health problem now has a working button. "Review"
  was only a label; it is now Fix… (opens `floral doctor --fix`, which asks first) or
  Details (opens the full health report).
- A bar on the left or right edge stays a clean narrow column: values sit small under
  their icons, plain words ("Muted", "Off") move to the tooltip, workspace window icons
  stack under the number, and the keyboard layout, AI server and recording timer use
  short labels there instead of spilling over each other.
- `floral doctor` no longer asks for waypaper (the Floral gallery picks wallpapers now, and
  `install.sh --aur` stops installing it); it mentions libqalculate and satty instead, which
  the calculator and screenshot annotation use.
- The volume and brightness popups no longer crash and restart after every theme or design
  change (a reload signal reached the freshly restarted popup service before it was ready).
- Picking a theme in the gallery (Super + Shift + T) plays the cross-fade and theme card again:
  the gallery now leaves the screen before the switch photographs it. Moving across themes
  previews each theme's wallpaper; Esc puts yours back.
- Wine apps open again from the launcher. uwsm refused their shortcuts (`wine C:\\...`) as
  badly quoted, and names with spaces (`Safe Exam Browser`) as invalid ids, so those now start
  with the command line GLib would use, from their own folder.
- Shut down, Restart, Log out, Lock and Sleep in the power menu (Super + Esc) did nothing: the
  menu ended before running the action. A refused shutdown now says why in a notification.
- Enter in the clipboard history now pastes into the app again (same cause).
- Gaming mode sometimes left the power profile on balanced: reading the profile list
  through `grep -q` could fail the pipe and skip switching to performance.
- `floral settings Home` opens the new Settings home page.

## 1.0.1 - 2026-12-06

### Added
- A contributing guide: how to report bugs and security problems, run the checks and
  send a change.

## 1.0.0 - 2026-12-06

The first public release of Floral: a ready-to-use Hyprland desktop for Arch Linux.

### Desktop
- Top bar with a centered clock, workspaces, media, network, battery and power profile,
  keyboard layout and quick toggles; an auto-hiding dock; a full-screen app launcher.
- Notifications with a calendar pane, and slim side popups for volume, brightness and mic.
- One rofi window for apps, files, sums, unit and currency conversions, and emoji.
- Themed lock screen with your picture, now-playing info and safe idle, sleep and hibernate.
- Gaming mode, a projector menu, screenshots with annotation, and a firewall in one command.

### Themes
- Dark Floral, Sportcar, Matte Black and Hearth, plus Adaptive, which builds a dark palette
  from your wallpaper. Switching recolors everything with one cross-fade.
- Original wallpapers, shared under CC0 1.0.

### Settings and your own changes
- A native Settings app with 13 pages, including a Keys page to change or add shortcuts.
- Your own Hyprland keys, rules and options live in `hypr/custom/` and are never touched by updates.

### Install and updates
- `bootstrap.sh` and `install.sh`, both with `--dry-run`.
- `floral update`: backup-first updates with Timeshift or Snapper recovery, automatic
  migrations, `floral doctor` health checks and opt-in modules.
