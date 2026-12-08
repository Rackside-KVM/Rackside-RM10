#!/bin/sh
# Runs inside the arm64 container (see build.sh): builds our own programs that go into the image
# and runs their tests. Output goes to $1.
#   /repo  repository, read-only
set -eu

REPO=/repo
OUT=$1
T=$(mktemp -d)
CFLAGS="-O2 -Wall -Wextra -Werror -ffile-prefix-map=$REPO=."

echo "== lt86102d (HDMI splitter)"
# The test includes the whole program and uses only part of it: no unused-function warning.
gcc-12 $CFLAGS -Wno-unused-function -o "$T/edid_test" "$REPO/src/lt86102d/test/edid_test.c"
d=$REPO/src/lt86102d/test
"$T/edid_test" "$d/edid-capture.hex" "$d/edid-monitor-4k.hex" "$d/edid-4k-expected.hex" > "$T/edid_test.log" ||
    { cat "$T/edid_test.log"; echo "EDID test failed" >&2; exit 1; }
tail -1 "$T/edid_test.log"
gcc-12 $CFLAGS -o "$OUT/lt86102d" "$REPO/src/lt86102d/lt86102d.c"
strip "$OUT/lt86102d"
sha256sum "$OUT/lt86102d"
