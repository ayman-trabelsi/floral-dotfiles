# Screenshots

Pictures the main README shows. Only images in this folder (and in
`dotfiles/.config/wallpapers/`) pass the privacy check.

## Shot list

| File | What to show | How |
|---|---|---|
| `dark-floral.jpg` | The desktop in Dark Floral: bar, dock and one or two tidy windows (a terminal with Fastfetch looks good). Also the big picture at the top of the README. | `take.sh` |
| `sportcar.jpg` | The same desktop in Sportcar | `take.sh` |
| `matte-black.jpg` | The same desktop in Matte Black | `take.sh` |
| `hearth.jpg` | The same desktop in Hearth | `take.sh` |
| `settings.png` | Settings (<kbd>Super</kbd> + <kbd>,</kbd>) on the Appearance page | <kbd>Shift</kbd> + <kbd>Print</kbd>, drag around the window |
| `launcher.png` | The app drawer (<kbd>Super</kbd> + <kbd>Space</kbd>) with a few letters typed | <kbd>Shift</kbd> + <kbd>Print</kbd>, drag around the drawer |
| `notifications.png` | The notification center and quick settings, opened from the bar | <kbd>Shift</kbd> + <kbd>Print</kbd>, pick the area |
| `lockscreen.jpg` | The lock screen, with music playing so the cover shows | Lock, then take a phone photo or `grim` from a tty |

`bash docs/screenshots/take.sh` switches through the four themes and saves the first four
files for you (full screen, JPEG). Arrange the desktop once before running it; every theme
is taken with the same windows. Adaptive is left out because it depends on your wallpaper.

When `launcher.png`, `notifications.png` and `lockscreen.jpg` exist, remove the comment
markers around the "More of the desktop" table in the main README so they show up.

## Before you commit

- Look at every picture: no real name, email, notification text, browser tabs or
  Wi-Fi names you don't want public.
- Keep each file under about 500 KB (JPEG for full screens, PNG for small UI shots).
- Use 16:9 full screens so the theme row lines up.
