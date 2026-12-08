#!/bin/sh
# Buildroot post-image: two boot images (FIT) with our kernel, the device tree, a resource image and an
# initramfs:
#   boot.img      boot partition: the system from slot a or b in /userdata/system/os (initramfs-slots);
#                 its resource also carries the vendor U-Boot's screens, from the OEM layer
#   boot-dev.img  recovery partition: /userdata/system/rootfs.squashfs, the development path
set -eu
B=$BINARIES_DIR
H=$BR2_EXTERNAL_RM10_PATH/board/rm10
: "${OEM_DIR:?set OEM_DIR to the output of scripts/extract-oem.sh (it holds the U-Boot screens)}"
cd "$B"
python3 -I "$H/mkboot.py" resource rv1126bp-gl-rm10.dtb resource-dev.img
python3 -I "$H/mkboot.py" resource rv1126bp-gl-rm10.dtb resource.img "$OEM_DIR/partitions/boot.img"
python3 -I "$H/mkboot.py" cpio initramfs initramfs.cpio
python3 -I "$H/mkboot.py" cpio initramfs-slots initramfs-slots.cpio
sed -e 's/"resource.img"/"resource-dev.img"/' "$H/boot.its" > boot-dev.its
sed -e 's/"initramfs.cpio"/"initramfs-slots.cpio"/' -e 's/RM10 development boot/RM10 boot/' "$H/boot.its" > boot.its
"$HOST_DIR/bin/mkimage" -E -p 0x800 -f boot-dev.its boot-dev.img >/dev/null
"$HOST_DIR/bin/mkimage" -E -p 0x800 -f boot.its boot.img >/dev/null
sha256sum boot.img boot-dev.img rootfs.squashfs > SHA256SUMS
ls -l boot.img boot-dev.img rootfs.squashfs
