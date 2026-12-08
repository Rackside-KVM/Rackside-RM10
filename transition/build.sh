#!/bin/sh
# Builds the transition image: the official vendor firmware with the cloud removed (phase 1), in a
# Linux container. Same input, same sha256.
# Usage: transition/build.sh <official-image.img> [output-folder]
# Needs podman or docker. The container image is pinned by digest; the input must match config/base.env.
set -eu

CONTAINER="docker.io/library/debian:bookworm-slim@sha256:2c7d65beae867ab7d97e2dac88cd42dc17224fe1bc8e763c350bc2ce34962a1f"
PACKAGES="squashfs-tools=1:4.5.1-1 python3-minimal"
# Our programs are compiled in the same container, in its arm64 variant (the device's), on any machine:
# the binary comes out the same on an ARM Mac or a PC (the latter with qemu-user-static).
COMPILER="gcc-12=12.2.0-14+deb12u1 libc6-dev=2.36-9+deb12u14"

[ $# -ge 1 ] || { echo "usage: $0 <official-image.img> [output-folder]" >&2; exit 2; }
repo=$(cd "$(dirname "$0")/.." && pwd)
base=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
out=${2:-$repo/out}
mkdir -p "$out"
out=$(cd "$out" && pwd)
[ -f "$base" ] || { echo "not found: $base" >&2; exit 2; }

if command -v podman >/dev/null 2>&1; then rt=podman
elif command -v docker >/dev/null 2>&1; then rt=docker
else echo "needs podman or docker" >&2; exit 2
fi

obj="$out/.obj"
rm -rf "$obj"; mkdir -p "$obj"
"$rt" run --rm --platform linux/arm64 \
    -v "$repo:/repo:ro" \
    -v "$obj:/obj" \
    "$CONTAINER" \
    sh -c "apt-get -qq update && apt-get -qq install -y --no-install-recommends $COMPILER >/dev/null && sh /repo/transition/compile.sh /obj"

exec "$rt" run --rm \
    -v "$repo:/repo:ro" \
    -v "$obj:/obj:ro" \
    -v "$base:/in/base.img:ro" \
    -v "$out:/out" \
    "$CONTAINER" \
    sh -c "apt-get -qq update && apt-get -qq install -y --no-install-recommends $PACKAGES >/dev/null && sh /repo/transition/remaster.sh"
