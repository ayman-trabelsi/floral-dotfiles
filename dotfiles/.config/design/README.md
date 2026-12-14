# Shared desktop design

Shipped design tokens live in `~/.config/design/design.json`.

For personal changes that should survive upstream updates, put only the tokens
you want to override in `~/.config/dark-floral/design.json` instead. Color entries
merge with the shipped palette. Saved icon, GTK theme and font preferences for
the active theme also survive regeneration. Generated output is ignored by Git;
see [configuration layers](../desktop/README.md). Apply changes with:

```sh
python ~/.config/design/apply.py
```

Dark Floral follows the existing Waybar capsules and Super+Space app launcher:
charcoal surfaces, warm ivory text, dusty coral accents, Noto Sans labels,
CaskaydiaCove glyphs and terminal text, and Papirus-Dark application icons.
Windows, panels, cards and Waybar capsules use `panel_radius` / `capsule_radius`
(12px); buttons and launcher tiles use `control_radius` / `tile_radius` (8px).
Switches, slider handles and tracks use `round_radius` (999px), which GTK clamps
to a fully rounded shape. `small_radius` (6px) rounds pieces that sit inside
another control, such as segmented buttons and theme swatches. The lock screen card
and the launcher follow the same tokens. `corner_radius` remains the 8px fallback for
other controls. Launcher icons retain their larger size.

Coral marks active workspaces, selected navigation, enabled controls and keyboard
focus. Headings and idle indicators use ivory or muted text; panel outlines and
hover fills use soft neutral shades. Botanical artwork retains its floral palette.

The JSON controls colors, typography, icon theme, component sizes, rounding,
spacing, opacity and transitions. `templates/` contains the editable source
layouts; generated styles and toolkit configuration are written by `apply.py`.
The theme switcher reapplies this design after changing the wallpaper/theme.
The active theme's `themes/<name>/colors.conf` replaces the palette above, so
every component follows the chosen theme; personal overrides still win.
Theme-specific terminal ANSI colors remain in `kitty/current-theme.conf`.

`templates/garden.svg` provides a connected floral illustration with complete
blooms and inset margins. Launcher backgrounds show it at 28% group opacity,
softened further by their charcoal overlay. Rofi menus use 22% opacity.
Settings places a compact 22% variant in a flexible space below navigation and
above the footer. It scales down when the sidebar has less free space, keeping
labels and controls clear. Fine strokes preserve the quiet botanical signature.
Notifications, quick settings and native file sidebars have plain charcoal
surfaces, since their content can occupy the full panel. Floral colors and
wallpapers retain the Dark Floral palette.

Coverage: Waybar, Super+Space launcher, dock, SwayNC notifications and quick settings,
desktop settings, Rofi selectors and power menu, volume/brightness OSD,
GTK3/GTK4 application widgets and file dialogs, Qt5/Qt6 palettes and controls,
Kitty, and Hyprland window borders/rounding. Window borders are generated only
here: `window_border_width` (2px) with an `accent1` to `accent2` gradient on the
focused window and `overlay` on the others.

GTK and Qt applications may need to be reopened to pick up configuration.
Apps that draw their own interface, including Electron/web content and some
sandboxed apps, retain their own internal themes. The global desktop styles
do not replace those applications' themes.

The lock screen is generated into `design/hyprlock.conf` with the active theme's
colors and the wallpaper currently on the desktop (the `path` in
`hypr/hyprpaper.conf`, which theme-switch, Settings and Waypaper all keep up to
date; the theme wallpaper if that is missing). `hypr/hyprlock.conf` only sources
it, so your own additions there stay. Login/display-manager files are never written.

Original configurations are saved under `design/backups/`; `backup-path`
identifies this change's backup. `created-files.txt` lists generated files
which did not previously exist. `excluded-sha256.json` records the original
Hyprlock checksums. Backups preserve pre-existing uncommitted edits.

Waybar keeps the clock fixed in the center. Its time/date markup and click actions
live in `waybar/config`; capsule spacing lives in `templates/waybar.css`.
Notifications and the calendar use separate surfaces with matching top slide
rules in generated `hyprland.lua`, while sharing a single visual dropdown.

The dock launcher uses `nwg-dock-hyprland/menu-white.svg`, a white version of the
packaged grid icon. `nwg-dock-hyprland/launch.py` selects it with `-ico`, independently
of the application icon theme. Dock styling still comes from `templates/dock.css`.
Reload launcher changes with `systemctl --user restart nwg-dock.service`.

Settings search uses the same card surfaces, neutral labels and soft
borders as the settings pages. Coral identifies selected results and keyboard
focus, including switches and sliders. Edit these rules in
`templates/settings.css`; the generator writes both `design/settings.css` and
the scoped Settings rules in `design/gtk.css`. Search behavior and shortcuts are
documented in [the Settings guide](../hypr/settings/README.md).

Waybar status indicators normally use muted neutral text. Connected Bluetooth,
stay-awake and a running local model use ivory, keeping ordinary enabled states
free of coral. Muted audio uses coral; disconnected networking and a discharging
battery at 25% or below use amber. Critical battery at 10% or below retains its
red alert and blink. Charging or plugged-in batteries keep neutral colors. Battery
thresholds live in `waybar/config`, and indicator rules in `templates/waybar.css`.

After editing indicator colors, run `python ~/.config/design/apply.py` to regenerate
and reload Waybar. Hover feedback remains neutral, and group-specific selectors
keep mute and battery alerts visible inside their capsules. Workspace selection
and the centered clock retain their current styling.

Shared scales in `design.json` keep every surface in step. Text uses five sizes:
`text_caption` (11px, timestamps and group labels), `text_small` (12px, bar modules and
hints), `font_size` (13px body), `text_title` (15px, section and panel titles) and
`text_heading` (22px, page titles and the calendar date); `floral text-size` scales
them all. Neutral lines use `divider_opacity` (10%, separators inside a surface),
`border_opacity` (16%, the outline of a card, capsule or popup) and
`border_strong_opacity` (30%, hovered outlines); neutral hover fills use
`hover_opacity` (10%). Elevation uses `shadow_low` (Waybar capsules), `shadow_mid`
(tooltips, OSD, floating notifications, launcher tiles) and `shadow_high` (the
notification center and launcher window). Icon glyph sizes stay in their templates.

Keyboard focus draws one outline everywhere (bar, dock, app drawer, launcher,
notifications, quick settings and Settings): `focus_width` (2px) in coral at
`focus_opacity` (85%), inset so nothing moves. Mouse clicks don't show it. Every hover,
press and focus change animates over `transition_ms` (150ms) with `transition_easing`.
Three more motion roles cover the rest: `motion_emphasized_ms` (320ms, things that grow
or travel: the active workspace pill, quick settings toggles, the OSD icon),
`motion_exit_ms` (140ms, things leaving) and `motion_overshoot_ms` (380ms, a small spring
on arrival: the notification bell). Each has a matching `_easing` curve. Templates use
them as `${motion_emphasized}`, `${motion_exit}` and `${motion_overshoot}`, and
Hyprland gets the same curves from the generated `design/motion.lua` (windows open
with the overshoot, workspaces move with the emphasized curve). With Animations off in
Settings › Windows & workspaces, every duration becomes 0. Shared icon glyphs for
states (volume, headphones, Wi-Fi strength, battery) live in `desktop/icons.py`.
`.github/scripts/check-tokens.py` fails when a template hardcodes a corner, a speed or
a focus outline.

Transient surfaces share Noto Sans body text (13px in GTK/Qt, approximately 10pt
in Rofi), 1px neutral borders at 16% opacity and 12px panel corners. Tooltips and
menu rows use 8px vertical / 12px horizontal insets; menu frames use an 8px inset.
OSD popups use the same spacing, a neutral icon, a coral progress fill and a coral
mute label. Their existing fade and hide timings stay in `osd/osd-server.py`.

Edit `popup_padding_x`, `popup_padding_y`, `popup_spacing` and
`popup_border_opacity` in `design.json`. `templates/popups.css` styles GTK tooltips,
menus and popovers; `templates/osd.css` styles volume, brightness and microphone
popups. `apply.py` also generates equivalent Rofi and Qt tooltip/menu rules.
GTK4 draws the popover frame on its contents to avoid a doubled border. Launcher
artwork and selected/active coral accents remain. Restart the OSD, Waybar, dock
and launcher after regeneration; use `swaync-client -rs` to reload notification CSS
without clearing history. Existing native GTK/Qt applications may need reopening.

Generated popup rules are shared by the bar, dock, drawer, settings, calendar and
quick settings. Change the source templates or tokens instead of generated CSS.
To apply only these visual updates without restarting the notification daemon:

```sh
python ~/.config/design/apply.py --no-reload
systemctl --user restart waybar floral-launcher nwg-dock osd-server
swaync-client -rs
```

The calendar and quick settings reload their CSS when next opened.

The Super+Space app launcher reads `launcher_icon_size` (48), `launcher_columns`
(at most 6, fewer on narrow screens) and `launcher_spacing` (12) when it starts, so a
personal override in `dark-floral/design.json` applies after
`systemctl --user restart floral-launcher`. Hyprland pops the launcher in through the
`floral-launcher-popin` layer rule.

The dock uses a generated 3px neutral dot for running applications and a coral dot
for the focused application. `dock_dot_size` sets the baseline diameter at 32px
icons. Dot assets live under `nwg-dock-hyprland/indicators/`, generated from
`templates/dock-dot.svg`. Focus highlighting during auto-hide uses a small pinned
local dock patch; see [the dock guide](../nwg-dock-hyprland/README.md) for rebuilding
and fallback behavior. The old focused underline is removed; auto-hide, motion,
application actions and the white menu icon retain their existing behavior.
