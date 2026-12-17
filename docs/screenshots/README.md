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
| `launcher.png` | The app launcher (<kbd>Super</kbd> + <kbd>Space</kbd>) | Shift + Print around the launcher |
| `notifications.png` | The notification center with quick settings, opened from the bar | Shift + Print, pick the area |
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

When `launcher.png`, `notifications.png` and `lockscreen.jpg` exist, remove the comment
markers around the "More of the desktop" table in the main README so they show up.

## Before you commit

- Look at every picture: no real name, email, notification text, browser tabs or
  Wi-Fi names you don't want public.
- Keep each file under about 500 KB (JPEG for full screens, PNG for small UI shots).
- Use 16:9 full screens so the theme row lines up.
