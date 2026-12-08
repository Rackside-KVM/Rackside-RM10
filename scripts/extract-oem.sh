#!/bin/sh
# Extracts the OEM layer from the official vendor image, in a Linux container: the parts we cannot
# rebuild from published source. The OS build (scripts/build-os.sh) takes the output folder and uses
# only the Wi-Fi chip firmware and the U-Boot screens from it. The list and the reasons are in config/oem.txt.
# Usage: scripts/extract-oem.sh <official-image.img> <output-folder>
# Needs podman or docker. The container image is pinned by digest; the input must match config/base.env.
set -eu

CONTAINER="docker.io/library/debian:bookworm-slim@sha256:2c7d65beae867ab7d97e2dac88cd42dc17224fe1bc8e763c350bc2ce34962a1f"
PACKAGES="squashfs-tools=1:4.5.1-1 python3-minimal"

[ $# -eq 2 ] || { echo "usage: $0 <official-image.img> <output-folder>" >&2; exit 2; }
repo=$(cd "$(dirname "$0")/.." && pwd)
base=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
[ -f "$base" ] || { echo "not found: $base" >&2; exit 2; }
mkdir -p "$2"
out=$(cd "$2" && pwd)

if command -v podman >/dev/null 2>&1; then rt=podman
elif command -v docker >/dev/null 2>&1; then rt=docker
else echo "needs podman or docker" >&2; exit 2
fi

exec "$rt" run --rm \
    -v "$repo:/repo:ro" \
    -v "$base:/in/base.img:ro" \
    -v "$out:/out" \
    "$CONTAINER" \
    sh -c "apt-get -qq update && apt-get -qq install -y --no-install-recommends $PACKAGES >/dev/null && sh /repo/scripts/container/oem.sh"
