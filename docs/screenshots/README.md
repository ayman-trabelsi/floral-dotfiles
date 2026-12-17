# Screenshots

Pictures the main README shows. Only images in this folder (and in
`dotfiles/.config/wallpapers/`) pass the privacy check.

## Shot list

| File | What to show | How |
|---|---|---|
| `dark-floral.jpg` | The desktop in Dark Floral: top bar, dock, the desktop widgets and one tidy window (a terminal with Fastfetch looks good). Also the big picture at the top of the README. | `take.sh` |
| `sportcar.jpg` | The same desktop in Sportcar | `take.sh` |
| `matte-black.jpg` | The same desktop in Matte Black | `take.sh` |
| `hearth.jpg` | The same desktop in Hearth | `take.sh` |
| `settings-home.png` | Settings (<kbd>Super</kbd> + <kbd>,</kbd>) on the Home page | Shift + Print around the window |
| `settings.png` | Settings on the Appearance page | Shift + Print around the window |
| `gallery.png` | The theme gallery (<kbd>Super</kbd> + <kbd>Shift</kbd> + <kbd>T</kbd>) | Shift + Print around the gallery |
| `parts/*.png` | Each part by itself (launcher, calculator, emoji, notifications, quick settings, session menu, Floral menu, welcome, gallery tabs, volume popup, dock, shortcuts), cropped with about 24 px around it | `take-parts.sh`, then crop |
| `lockscreen.jpg` | The lock screen, with music playing so the cover shows | A phone photo, or `grim` from another session |

`bash docs/screenshots/take.sh` switches through the four themes and saves the first four
files for you (full screen, JPEG). Arrange the desktop once before running it; every theme
is taken with the same windows. Adaptive is left out because it depends on your wallpaper.
Set `FLORAL_SHOT_DIR` to save them outside the clone, so `floral update` still sees a clean
checkout.

`settings-home.png`, `settings.png` and `gallery.png` can also be rendered without a
desktop: run the Settings app (`hypr/settings/panel.py --page Home`) or the gallery
(`hypr/gallery/gallery.py themes`) under Xvfb with a throwaway `HOME` installed by
`.github/scripts/check-install.sh`'s steps, and a generic user and host name.

`bash docs/screenshots/take-parts.sh` takes the four themes and every part in one go (full
screens, cropped afterwards). It pauses notifications, hides the tray, shows Paris in the
weather widget and lists only the shipped wallpapers, then puts everything back. Clear your
notification history first if the notification center should be empty. `lockscreen.jpg` is
still to do.

## Before you commit

- Look at every picture: no real name, email, notification text, browser tabs or
  Wi-Fi names you don't want public.
- Keep each file under about 500 KB (JPEG for full screens, PNG for small UI shots).
- Use 16:9 full screens so the theme row lines up.
