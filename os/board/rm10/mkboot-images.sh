#!/bin/sh
# The two boot images (FIT) with our kernel, the device tree, a resource image and an initramfs, in
# $BINARIES_DIR:
#   boot.img      boot partition: the system from slot a or b in /userdata/system/os (initramfs-slots);
#                 its resource also carries the screens the vendor U-Boot shows, our own
#                 (board/rm10/uboot-screens): the logo at every start, which it hands to Linux
#                 (logo.bmp, logo_kernel.bmp), and the guide while the reset button is held
#   boot-dev.img  /userdata/system/rootfs.squashfs, the development path (still built, no longer started:
#                 docs/dev/system.md); no screens in its resource
# Run by post-build, before the system image is made: boot.img also goes into the image itself
# (/usr/share/rm10/boot.img), so an update brings its own kernel (os-boot).
set -eu
B=$BINARIES_DIR
H=$BR2_EXTERNAL_RM10_PATH/board/rm10
# The board's device tree, from the defconfig: rockchip/<name>
DTB=$(sed -n 's#^BR2_LINUX_KERNEL_INTREE_DTS_NAME="rockchip/\(.*\)"$#\1#p' "$BR2_CONFIG").dtb
cd "$B"
[ -f "$DTB" ] || { echo "no device tree $DTB" >&2; exit 1; }
python3 -I "$H/mkboot.py" resource "$DTB" resource-dev.img
python3 -I "$H/mkboot.py" resource "$DTB" resource.img "$H/uboot-screens"
python3 -I "$H/mkboot.py" cpio initramfs initramfs.cpio
python3 -I "$H/mkboot.py" cpio initramfs-slots initramfs-slots.cpio
sed -e "s/rv1126bp-gl-rm10.dtb/$DTB/" -e 's/"resource.img"/"resource-dev.img"/' "$H/boot.its" > boot-dev.its
sed -e "s/rv1126bp-gl-rm10.dtb/$DTB/" -e 's/"initramfs.cpio"/"initramfs-slots.cpio"/' -e 's/RM10 development boot/RM10 boot/' "$H/boot.its" > boot.its
# -B 0x200: every part starts on a 512-byte block, as in the stock boot image. The vendor U-Boot reads the
# resource (the device tree it drives the screen with, and its pictures) from the partition by block, and
# with the resource at an unaligned offset it found none: no picture at any start, and the reset-button
# hold with nothing on the screen to time it by (issue #36). The system itself still started.
"$HOST_DIR/bin/mkimage" -E -p 0x800 -B 0x200 -f boot-dev.its boot-dev.img >/dev/null
"$HOST_DIR/bin/mkimage" -E -p 0x800 -B 0x200 -f boot.its boot.img >/dev/null
