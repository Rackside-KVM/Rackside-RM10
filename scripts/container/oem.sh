#!/bin/sh
# Extracts the OEM layer (config/oem.txt) from the official image. Runs inside the container (see
# scripts/extract-oem.sh).
#   /repo         the repository, read-only
#   /in/base.img  the official image, read-only
#   /out          output: partitions/, rootfs/, MANIFEST.sha256, LIST.txt and SOURCE.txt
set -eu

REPO=/repo
. "$REPO/config/base.env"
W=/work
mkdir -p "$W" /out

echo "== checking the base image"
echo "$BASE_SHA256  /in/base.img" | sha256sum -c -
rm -rf /out/partitions /out/rootfs
mkdir -p /out/partitions /out/rootfs

echo "== unpacking the rootfs"
python3 "$REPO/scripts/rkfw.py" extract /in/base.img rootfs "$W/rootfs.sqfs"
unsquashfs -q -n -d "$W/root" "$W/rootfs.sqfs"

echo "== copying the OEM layer"
: > /out/LIST.txt
grep -v -e '^\s*#' -e '^\s*$' "$REPO/config/oem.txt" | while read -r category path; do
    case "$path" in
        */../*|../*|/*) echo "invalid path: $path" >&2; exit 1 ;;
        part:*)
            name=${path#part:}
            python3 "$REPO/scripts/rkfw.py" extract /in/base.img "$name" "/out/partitions/$name.img" >/dev/null
            echo "$category partitions/$name.img" >> /out/LIST.txt ;;
        *)
            found=0
            for p in $(cd "$W/root" && ls -d $path 2>/dev/null); do
                (cd "$W/root" && cp -a --parents "$p" /out/rootfs/)
                echo "$category rootfs/$p" >> /out/LIST.txt
                found=1
            done
            [ "$found" = 1 ] || { echo "not in the rootfs: $path" >&2; exit 1; } ;;
    esac
done

echo "== manifest"
cd /out
{ find partitions rootfs -type f | LC_ALL=C sort | xargs sha256sum
  find rootfs -type l | LC_ALL=C sort | while read -r l; do echo "link $l -> $(readlink "$l")"; done
} > MANIFEST.sha256
echo "$BASE_FILE $BASE_SHA256" > SOURCE.txt
echo "files: $(grep -vc '^link ' MANIFEST.sha256)  links: $(grep -c '^link ' MANIFEST.sha256 || true)  size: $(du -sh partitions rootfs | awk '{print $1}' | tr '\n' ' ')"
echo "== done"
