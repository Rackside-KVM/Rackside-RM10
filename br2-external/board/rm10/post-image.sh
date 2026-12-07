#!/bin/sh
# Buildroot post-image: the development boot image (FIT for the recovery partition) with our kernel,
# the device tree, a resource image holding only the device tree, and the initramfs.
set -eu
B=$BINARIES_DIR
H=$BR2_EXTERNAL_RM10_PATH/board/rm10
cd "$B"
python3 -I "$H/mkboot.py" resource rv1126bp-gl-rm10.dtb resource.img
python3 -I "$H/mkboot.py" cpio initramfs initramfs.cpio
cp "$H/boot-dev.its" .
"$HOST_DIR/bin/mkimage" -E -p 0x800 -f boot-dev.its boot-dev.img >/dev/null
sha256sum boot-dev.img rootfs.squashfs > SHA256SUMS
ls -l boot-dev.img rootfs.squashfs
