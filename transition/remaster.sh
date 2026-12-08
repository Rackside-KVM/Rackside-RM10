#!/bin/sh
# Runs inside the Linux container (see transition/build.sh). Needs root in the container to keep the
# owner, group and permissions of the rootfs files.
#   /repo         the repository, read-only
#   /in/base.img  the official image, read-only
#   /out          output
set -eu

REPO=/repo
. "$REPO/config/brand.env"
. "$REPO/config/base.env"
W=/work
mkdir -p "$W" /out

echo "== checking the base image"
echo "$BASE_SHA256  /in/base.img" | sha256sum -c -
python3 "$REPO/scripts/rkfw.py" info /in/base.img

echo "== unpacking the rootfs"
python3 "$REPO/scripts/rkfw.py" extract /in/base.img rootfs "$W/rootfs.orig"
SOURCE_DATE_EPOCH=$(unsquashfs -fstime "$W/rootfs.orig")
export SOURCE_DATE_EPOCH
unsquashfs -q -n -d "$W/root" "$W/rootfs.orig"
unsquashfs -lln "$W/rootfs.orig" | sed 's#^\(\S*\s*\S*\s*\S*\s*\S*\s*\S*\s*\)squashfs-root#\1#' > "$W/list.orig"

echo "== applying the changes"
sh "$REPO/transition/apply.sh" "$W/root" "$REPO"

echo "== repacking the rootfs (gzip, 128 KiB blocks, like the original)"
# No SOURCE_DATE_EPOCH in the environment: with it mksquashfs would stamp the same date on every file.
# The original dates stay; only the filesystem's date is fixed.
env -u SOURCE_DATE_EPOCH mksquashfs "$W/root" "$W/rootfs.new" -comp gzip -b 131072 \
    -noappend -no-xattrs -mkfs-time "$SOURCE_DATE_EPOCH" -quiet
unsquashfs -lln "$W/rootfs.new" | sed 's#^\(\S*\s*\S*\s*\S*\s*\S*\s*\S*\s*\)squashfs-root#\1#' > "$W/list.new"

name="$BRAND_FILE-base-$BASE_VERSION"
echo "== building $name.img"
python3 "$REPO/scripts/rkfw.py" pack --base /in/base.img --replace "rootfs=$W/rootfs.new" --out "/out/$name.img"
python3 "$REPO/scripts/rkfw.py" info "/out/$name.img"

# What changed in the rootfs, for a human review before flashing.
diff -u "$W/list.orig" "$W/list.new" > "/out/$name.diff" || true
cd /out
sha256sum "$name.img" > "$name.img.sha256"
echo "== done"
cat "$name.img.sha256"
echo "lines in the file diff: $(grep -c '^[-+][^-+]' "$name.diff" || true)"
