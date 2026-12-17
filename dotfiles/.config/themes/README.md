# Floral themes

One command recolors the whole desktop: wallpaper, terminal, Waybar, swaync,
dock, launcher, rofi, GTK/Qt, OSD, lock screen, login screen and window borders.

```bash
theme-switch --list          # installed themes, active one marked
theme-switch matte-black     # apply a theme
theme-switch --menu          # pick in the gallery (also Super + Shift + T)
theme-switch --random
theme-switch --current
theme-switch --restore       # reapply the saved theme (runs on login)
```

## Shipped themes

| Theme | Accent | Look |
|---|---|---|
| **Dark Floral** (`dark-floral`) | `#d98279` | Charcoal with dusty rose blossoms (default) |
| **Sportcar** (`sportcar`) | `#caa466` | Honey amber and brass light trails on a night road |
| **Matte Black** (`matte-black`) | `#bdbdbd` | Quiet black with soft greys and silver |
| **Hearth** (`hearth`) | `#b86862` | Hearth embers and spruce green on near-black |
| **Adaptive** (`adaptive`) | from your wallpaper | Dark palette made from the wallpaper on screen |

## Adaptive

`theme-switch adaptive` keeps the wallpaper you have and builds a dark palette
from it: the strongest color becomes the accent, a second color (if the picture
has one) becomes `accent3`, and the background is a near-black tinted toward the
accent. Text and accents are lightened until they pass the same contrast checks
as the shipped themes, so it stays readable on any picture, and black-and-white
wallpapers get quiet greys. It is always dark.

While Adaptive is active, picking a wallpaper in Settings › Appearance or in
Waypaper repaints the whole desktop from it (bar, dock, terminal, GTK apps, lock
screen). `design/adaptive.py` does the work; its output goes to
`themes/adaptive/colors.conf` and `kitty.conf`, which Git ignores. To preview a
palette without switching: `python3 ~/.config/design/adaptive.py IMAGE --print`.

Any other folder in `themes/` is yours alone: Git ignores it, so personal or
copyrighted themes never reach the repository.

## Your own themes

The last card in the theme gallery, **New theme** (or `floral theme new`), builds one
in four steps: a wallpaper, the palette it gives (each color can be changed; contrast
is checked against the same targets as the shipped themes, and only dark backgrounds
are allowed), corners and an optional top bar layout, then a name. It is saved as a
normal theme folder:

```
themes/<name>/theme.json    name, accent, "design" (corners, font, lock_now_playing),
                            optional "bar_layout", "terminal_image" and "widgets"
themes/<name>/colors.conf   the palette
themes/<name>/kitty.conf    terminal colors made from it
themes/<name>/wallpaper.*   the picture
```

`floral theme new NAME --wallpaper IMG` (or `--accent #RRGGBB`) does the same without
the window. `floral theme export NAME` writes `NAME.floraltheme` (a zip of those files)
and `floral theme import FILE` adds one: it reads only those file names, checks every
color and never runs anything from the file. `floral theme delete NAME` removes one of
your own themes, and `floral theme edit NAME` (or E on its card in the gallery) opens
it in the maker to change it. Anything a theme leaves unset keeps your own choice.

## How it works

`theme-switch <name>` sets the wallpaper, terminal colors and window borders,
saves the name in `themes/.current`, then runs `design/apply.py`.
`apply.py` regenerates every shared component from `design/design.json`
(fonts, sizes, rounding) with the active theme's `colors.conf` palette on top,
so one palette drives the whole desktop. Personal overrides in
`~/.config/dark-floral/design.json` still win. The Floral login screen
(`floral login-theme install`) follows the theme and wallpaper; other login screens
are never changed.

## Terminal picture

The picture Fastfetch shows beside the system info when a Kitty window opens is
a setting. `design/apply.py` picks it each time it runs (on every theme switch)
and the first match wins:

1. `"terminal_image"` in your `~/.config/dark-floral/design.json`: one choice
   for every theme. It can be a picture (`"~/Pictures/me.png"`), the name of a
   Fastfetch built-in logo like the ones in most dotfiles (`"arch"`,
   `"arch_small"`, `"arch2"`; `fastfetch --list-logos` shows them all), or
   `"none"` for no logo.
2. `themes/<theme>/terminal.png` (or `.jpg`, `.jpeg`, `.webp`, `.gif`): a
   personal picture for that theme only. Git ignores it.
3. `"terminal_image"` in the theme's `theme.json` (a picture relative to the
   theme folder, or a logo name): for themes you make yourself.

With none of these, every theme shows the full Arch logo (`"arch"`). The older
`fastfetch/dark-floral.png` is no longer picked on its own; to keep it, set
`"terminal_image": "~/.config/fastfetch/dark-floral.png"`. The choice
is written to `design/terminal-image`; new Kitty windows read it, so open a new
window to see a change. `FASTFETCH_IMAGE=/path/to/pic.png` overrides it for one
shell. Pictures need Kitty and a window of at least 70×16; logo names work in
any terminal.

## Switching animation

Before anything changes, `theme-switch` snapshots every monitor with `grim` and
`themes/theme-transition` lays that snapshot over the screen. The wallpaper,
Waybar, dock, terminals and apps all switch underneath it, then the snapshot
cross-fades away (about 0.65 s) to reveal the new theme in one smooth step. A
small card names the theme and shows its palette, turns to "Theme applied" with
a check, and fades out.

- Waybar reloads its style in place (SIGUSR2), so the bar never blinks away.
- With Hyprland animations off (battery saver) or without `grim`, only the card
  is shown. `theme-switch --restore` (login) switches instantly with neither.
- `theme-switch <name> --no-transition` switches instantly too.

## Lock screen

Hyprlock follows the active theme: `apply.py` writes `design/hyprlock.conf`
(accent colors, card and input colors, your design font and the theme's
wallpaper, blurred) and `hypr/hyprlock.conf` sources it. Changes show the next
time you lock. Add your own widgets below the `source =` line in
`hypr/hyprlock.conf`.

When music or a video is playing (or paused), the bottom of the lock screen shows
its cover art, title and artist, from `hypr/scripts/lock_media.sh` through
`playerctl`. Web covers (Spotify, browsers) are cached in `~/.cache/floral/lock-cover/`.
With nothing playing it shows nothing. The media keys keep working while locked. To
turn it off, put `"lock_now_playing": false` in `~/.config/dark-floral/design.json`.

A `hypr/hyprlock.conf` that is still exactly as Floral shipped it switches over
on its own. One you edited is left alone; to opt in, put
`source = ~/.config/design/hyprlock.conf` at its top and remove the blocks you
no longer want.

## Wallpapers

Lookup order:
1. `themes/<name>/wallpaper.{png,jpg,jpeg,webp}` (personal, never committed)
2. `wallpapers/<name>.{png,jpg,jpeg,webp}` (shipped)

To change a wallpaper for yourself, drop an image at
`themes/<name>/wallpaper.png`. Only images you have the right to share go in
`wallpapers/`; the privacy hook rejects images anywhere else.

## Add a theme

Copy a shipped theme and edit it:

```bash
cp -r ~/.config/themes/matte-black ~/.config/themes/my-theme
```

| File | Purpose |
|---|---|
| `theme.json` | Name, slug, mode, accent, description |
| `colors.conf` | Palette: `bg fg surface overlay muted accent1-4 warn error` |
| `kitty.conf` | Terminal colors, including the 16 ANSI colors |

Then run `theme-switch my-theme`. To share it, add the folder name to the
`!/themes/...` lines in `.gitignore`.
