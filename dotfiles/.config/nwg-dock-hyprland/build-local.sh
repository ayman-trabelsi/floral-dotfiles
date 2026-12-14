#!/usr/bin/env bash
# Rebuild the isolated dock; never replace /usr/bin/nwg-dock-hyprland.
set -euo pipefail
dock_root=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
build_cache="${TMPDIR:-/tmp}/dark-floral-dock-build-${UID}"
upstream_revision=30a333c6e4cb629b3d84d4dec51028e3a8e3be94
upstream_sha=c3c8b094efbfb3109bc88761422e61f4ccb04e7850fc2fa46ae84e81ec67b114
go_sha=cb2396bae64183cdccf81a9a6df0aea3bce9511fc21469fb89a0c00470088073
mkdir -p "$build_cache"
fetch_verified() {
    local url=$1 target=$2 checksum=$3
    if [[ ! -f "$target" ]] || ! printf '%s  %s\n' "$checksum" "$target" | sha256sum -c --status; then
        curl --fail --location --silent --show-error --connect-timeout 20 --max-time 600 "$url" -o "$target.new"
        printf '%s  %s\n' "$checksum" "$target.new" | sha256sum -c --status
        mv "$target.new" "$target"
    fi
}
fetch_verified "https://codeload.github.com/nwg-piotr/nwg-dock-hyprland/tar.gz/$upstream_revision" "$build_cache/upstream.tar.gz" "$upstream_sha"
if command -v go >/dev/null 2>&1; then
    go_bin=$(command -v go)
else
    [[ $(uname -sm) == 'Linux x86_64' ]] || { echo 'Install Go 1.24.1 or newer for this architecture.' >&2; exit 1; }
    fetch_verified 'https://go.dev/dl/go1.24.1.linux-amd64.tar.gz' "$build_cache/go.tar.gz" "$go_sha"
    if [[ ! -x "$build_cache/go/bin/go" ]]; then
        tar -xzf "$build_cache/go.tar.gz" -C "$build_cache"
    fi
    go_bin="$build_cache/go/bin/go"
fi
work=$(mktemp -d "$build_cache/source.XXXXXX")
trap 'rm -rf "$work"' EXIT
tar -xzf "$build_cache/upstream.tar.gz" -C "$work" --strip-components=1
cd "$work"
patch --batch --fuzz=0 -p1 < "$dock_root/patches/auto-hide-focus.patch"
cp "$dock_root/patches/floral_indicators.go" .
# Clang processes cgo's large metadata probes much faster on current GTK headers.
if [[ -z "${CC:-}" ]] && command -v clang >/dev/null 2>&1; then
    CC=$(command -v clang)
    export CC
fi
export GOTOOLCHAIN=local GOMAXPROCS=2 GOGC=50
export GOCACHE="$build_cache/go-build" GOMODCACHE="$build_cache/go-mod"
mkdir -p "$dock_root/.local/bin"
echo 'Building the GTK dock (first build can take several minutes)…'
"$go_bin" build -p 2 -trimpath -ldflags='-s -w' -o "$dock_root/.local/bin/nwg-dock-hyprland.new" .
mv "$dock_root/.local/bin/nwg-dock-hyprland.new" "$dock_root/.local/bin/nwg-dock-hyprland"
cp LICENSE "$dock_root/.local/LICENSE.upstream"
printf '%s\n' "$upstream_revision" > "$dock_root/.local/upstream-revision"
echo "Built $dock_root/.local/bin/nwg-dock-hyprland"
