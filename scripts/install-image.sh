#!/bin/sh
# Builds the install image: one file that the vendor's U-Boot web recovery takes (hold reset while
# powering on, then upload it), both to install over the vendor firmware and to bring back a device that
# does not start.
#
# Usage: scripts/install-image.sh <boot.img> <rootfs.squashfs> <vendor-firmware.img> [<out-folder>]
#   <vendor-firmware.img> is the vendor's official update image (the one config/base.env names), which
#   lends the Rockchip package around our parts: header, loader, partition table.
#   Writes <file>-X.Y.Z-install.img (version from the os-release in the image) in <out-folder> (default:
#   next to the rootfs).
#
# What the vendor's recovery does with it: it writes each part of the package to the device partition of
# the same name and skips every partition the package does not carry. This package carries
#   boot       our boot.img (kernel, device tree, initramfs)
#   rootfs     our system image; on the first start the initramfs copies it into a slot of /userdata
# and, unchanged from the vendor image, the Rockchip package's own loader (in its header), the partition
# table (parameter) and the bootloader part: closed Rockchip and GL.iNet binaries, the same bytes the
# device already runs (whether the recovery needs them is checked in docs/dev/device-tests.md).
# It never carries uboot, recovery, misc, oem or userdata: U-Boot and the recovery mode stay the vendor's, so
# the official firmware can always be flashed back the same way. U-Boot only checks the format and the
# model (rm10); the image is not signed by the vendor, and does not need to be on this path.
set -eu

[ $# -ge 3 ] || { echo "usage: $0 <boot.img> <rootfs.squashfs> <vendor-firmware.img> [<out-folder>]" >&2; exit 2; }
repo=$(cd "$(dirname "$0")/.." && pwd)
boot=$1
rootfs=$2
base=$3
out=${4:-$(dirname "$rootfs")}
. "$repo/config/brand.env"
. "$repo/config/base.env"

[ "$(head -c 4 "$rootfs")" = hsqs ] || { echo "$rootfs is not squashfs" >&2; exit 1; }
echo "$BASE_SHA256  $base" | shasum -a 256 -c --quiet - \
	|| { echo "$base is not the vendor image named in config/base.env" >&2; exit 1; }
version=$(unsquashfs -cat "$rootfs" usr/lib/os-release | sed -n 's/^VERSION_ID="\{0,1\}\([^"]*\)"\{0,1\}$/\1/p')
[ -n "$version" ] || { echo "no VERSION_ID in $rootfs" >&2; exit 1; }
unsquashfs -l "$rootfs" | grep -q 'usr/libexec/rm10/os-slot$' \
	|| { echo "$rootfs has no os-slot: the first start would not take it" >&2; exit 1; }

file="$out/$BRAND_FILE-$version-install.img"
python3 "$repo/scripts/rkfw.py" pack --base "$base" \
	--replace "boot=$boot" --replace "rootfs=$rootfs" \
	--drop uboot --drop recovery --drop misc --drop oem --drop userdata \
	--out "$file"
python3 "$repo/scripts/rkfw.py" info "$file"
