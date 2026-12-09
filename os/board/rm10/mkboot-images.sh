#!/bin/sh
# The two boot images (FIT) with our kernel, the device tree, a resource image and an initramfs, in
# $BINARIES_DIR:
#   boot.img      boot partition: the system from slot a or b in /userdata/system/os (initramfs-slots);
#                 its resource also carries the screens the vendor U-Boot shows while the reset button
#                 is held, our own (board/rm10/uboot-screens)
#   boot-dev.img  recovery partition: /userdata/system/rootfs.squashfs, the development path
# Run by post-build, before the system image is made: boot.img also goes into the image itself
# (/usr/share/rm10/boot.img), so an update brings its own kernel (os-boot).
set -eu
B=$BINARIES_DIR
H=$BR2_EXTERNAL_RM10_PATH/board/rm10
cd "$B"
python3 -I "$H/mkboot.py" resource rv1126bp-gl-rm10.dtb resource-dev.img
python3 -I "$H/mkboot.py" resource rv1126bp-gl-rm10.dtb resource.img "$H/uboot-screens"
python3 -I "$H/mkboot.py" cpio initramfs initramfs.cpio
python3 -I "$H/mkboot.py" cpio initramfs-slots initramfs-slots.cpio
sed -e 's/"resource.img"/"resource-dev.img"/' "$H/boot.its" > boot-dev.its
sed -e 's/"initramfs.cpio"/"initramfs-slots.cpio"/' -e 's/RM10 development boot/RM10 boot/' "$H/boot.its" > boot.its
"$HOST_DIR/bin/mkimage" -E -p 0x800 -f boot-dev.its boot-dev.img >/dev/null
"$HOST_DIR/bin/mkimage" -E -p 0x800 -f boot.its boot.img >/dev/null
