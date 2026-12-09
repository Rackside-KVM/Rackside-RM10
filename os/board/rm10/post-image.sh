#!/bin/sh
# Buildroot post-image. The boot images were made by post-build (mkboot-images.sh), before the system
# image, which carries boot.img too: the release's boot.img and the one inside its system image are the
# same file.
set -eu
cd "$BINARIES_DIR"
cmp -s boot.img "$TARGET_DIR/usr/share/rm10/boot.img" || { echo "boot.img differs from the one in the system image" >&2; exit 1; }
sha256sum boot.img boot-dev.img rootfs.squashfs > SHA256SUMS
ls -l boot.img boot-dev.img rootfs.squashfs
