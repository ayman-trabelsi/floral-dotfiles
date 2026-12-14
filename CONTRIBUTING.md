# Contributing to Floral

Thanks for wanting to help. Bug reports, fixes, new themes and docs improvements are all welcome.

## Reporting a bug or asking for a feature

Open an issue with the bug or feature form. For a bug, include `floral --version`,
the output of `floral doctor`, and what you did right before it went wrong.
Please search the open issues first.

For a security problem, don't open a public issue: use **Report a vulnerability** on the
repository's Security tab instead.

## Making a change

1. Fork the repository and make a branch from `dev`. `main` only holds releases, and
   `floral update` installs from it.
2. Work in `dotfiles/.config/` (what gets linked into `~/.config`), `setup/`, `docs/` or `tests/`.
   [docs/GUIDE.md](docs/GUIDE.md#versions-and-development) explains the layout.
3. Keep the privacy hook on, so nothing personal slips in:
   ```bash
   git config core.hooksPath .githooks
   ```
   Put your real name, hostname or other private words in `.private-words` (one per line, never tracked).
4. Run the checks CI runs:
   ```bash
   python3 tests/run.py
   .github/scripts/check-docs.py
   .github/scripts/check-contrast.py
   .github/scripts/check-install.sh
   ```
5. Open a pull request **into `dev`** and fill in the template.

## A few rules

- **Your files come first.** A change that would break someone's own copy of a personal file
  (monitors, bar layout, `hypr/custom/`) needs a migration in `desktop/migrate.py`, and it
  must be safe to run twice.
- **Shipped Hyprland changes go in `hypr/modules/`.** New shortcuts are `key(...)` lines in
  `hypr/modules/keybinds.lua`, and headline ones go in the README table too.
- **New packages** go in `desktop/packages.txt`, in the right section.
- **Themes are dark.** A new theme needs its own folder in `themes/`, colors that pass
  `check-contrast.py`, and a wallpaper you have the right to share (CC0, CC BY or your own work),
  with a row in `wallpapers/README.md`.
- **Changelog:** add a line under `## Unreleased` at the top of `CHANGELOG.md`. Leave
  `VERSION` alone: the release picks the number (patch for fixes only, minor for a feature
  or a migration, major for manual steps).

By contributing, you agree that your work is shared under the [GPL-3.0](LICENSE), like the rest of Floral.
