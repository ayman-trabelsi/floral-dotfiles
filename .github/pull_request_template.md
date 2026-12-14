## What changed

<!-- One or two sentences, in plain words. -->

## Checklist

- [ ] Targets `dev`, with a line under `## Unreleased` in `CHANGELOG.md`
      (a release into `main` renames that section to the new version and bumps `VERSION`:
      patch = fix only, minor = new feature or migration, major = manual steps)
- [ ] A change that would break someone's untracked personal file ships a migration in `desktop/migrate.py`, and that migration is safe to run twice
- [ ] New shortcuts are in `docs/GUIDE.md` (and the README table if they are headline ones)
- [ ] New packages are in `desktop/packages.txt`
- [ ] Tried on a real Hyprland session, or says below why not

## Notes for testing

<!-- What to click or run to see it working. -->
