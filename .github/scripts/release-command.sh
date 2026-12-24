#!/usr/bin/env bash
# Print the pinned one-command installer for a release, for its GitHub release notes.
# The script is downloaded from that exact commit and installs that exact commit, so
# nothing pushed later (to main or to the tag) changes what the command runs.
# Usage: .github/scripts/release-command.sh vX.Y.Z   (the tag must exist in this clone)
set -euo pipefail
tag=${1:?Usage: release-command.sh vX.Y.Z}
commit=$(git rev-parse --verify --quiet "refs/tags/$tag^{commit}") || { echo "No tag $tag here (git fetch --tags)." >&2; exit 1; }
repo=${FLORAL_REPO:-ayman-trabelsi/floral-dotfiles}
echo "bash <(curl -fsSL https://raw.githubusercontent.com/$repo/$commit/setup/bootstrap.sh) --commit $commit"
