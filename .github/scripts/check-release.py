#!/usr/bin/env python3
"""main only gets releases: CHANGELOG has no Unreleased section and its newest
version matches VERSION. Runs on pull requests into main and pushes to main."""
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
changelog = (ROOT / 'CHANGELOG.md').read_text()
version = (ROOT / 'VERSION').read_text().strip()
errors = []
if re.search(r'^## Unreleased', changelog, re.M | re.I):
    errors.append('CHANGELOG.md still has "## Unreleased": rename it to "## X.Y.Z - YYYY-MM-DD" for the release.')
newest = re.search(r'^## (\d+\.\d+\.\d+)', changelog, re.M)
if not newest or newest[1] != version:
    errors.append(f'VERSION is {version} but the newest CHANGELOG section is {newest[1] if newest else "missing"}.')
for error in errors:
    print('release check:', error, file=sys.stderr)
sys.exit(1 if errors else 0)
