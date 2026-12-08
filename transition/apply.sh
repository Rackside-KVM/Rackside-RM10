#!/bin/sh
# Applies the changes to an already unpacked rootfs.
# Usage: apply.sh <rootfs-root> <repository-dir>
# Stops at the first problem: missing path, text that does not match, key already present.
set -eu

ROOT=$1
REPO=$2
. "$REPO/config/brand.env"
. "$REPO/config/base.env"
: "${SOURCE_DATE_EPOCH:?set SOURCE_DATE_EPOCH so the build is reproducible}"

touched=""
mark() { touched="$touched $1"; }

# 1. Removals from the list.
grep -v -e '^[[:space:]]*#' -e '^[[:space:]]*$' "$REPO/transition/remove.txt" | while read -r p; do
    case "$p" in /*|*..*) echo "invalid path in the list: $p" >&2; exit 1;; esac
    if [ ! -e "$ROOT/$p" ] && [ ! -L "$ROOT/$p" ]; then
        echo "not present in the base image: $p" >&2
        exit 1
    fi
    rm -rf "$ROOT/$p"
    echo "removed: $p"
done
for p in $(grep -v -e '^[[:space:]]*#' -e '^[[:space:]]*$' "$REPO/transition/remove.txt"); do
    mark "$(dirname "$p")"
done

# 2. Init scripts that other programs call become stubs.
#    The front screen runs S99gl-cloud start|stop|restart e S99rtty stop.
for service in S99gl-cloud S99rtty; do
    target="$ROOT/etc/init.d/$service"
    [ -f "$target" ] || { echo "not present: etc/init.d/$service" >&2; exit 1; }
    cat > "$target" <<EOF
#!/bin/sh
# $service was removed from this firmware ($BRAND_NAME, $BRAND_URL).
# The script stays here, with no effect, because other programs on the system call it.
logger -t firmware "$service \$1 ignored: service removed" 2>/dev/null || true
exit 0
EOF
    chmod 0755 "$target"
    mark "etc/init.d/$service"
done

# 3. Cloud off by default, so the front screen shows the right state.
conf="$ROOT/etc/glinet/gl-cloud.conf"
[ "$(grep -c '"enable": true' "$conf")" = 1 ] || { echo "gl-cloud.conf does not have the expected format" >&2; exit 1; }
sed -i 's/"enable": true/"enable": false/' "$conf"
mark etc/glinet/gl-cloud.conf

# 4. connman without a connectivity check against an external server.
mc="$ROOT/etc/connman/main.conf"
grep -q '^\[General\]$' "$mc" || { echo "main.conf has no [General]" >&2; exit 1; }
if grep -q 'EnableOnlineCheck' "$mc"; then echo "main.conf already defines EnableOnlineCheck" >&2; exit 1; fi
sed -i 's/^\[General\]$/[General]\nEnableOnlineCheck = false/' "$mc"
mark etc/connman/main.conf

# 5. HDMI splitter: the open program (src/lt86102d, built by compile.sh into /obj) in place of the
#    closed lt86102sxe_setup. The old name stays as a link, because init (S52lt86102_setup), kvmd
#    (main.yaml) and webrtc_client call the program and send signals to it by that name.
bin=${OBJ:-/obj}/lt86102d
[ -x "$bin" ] || { echo "$bin not found (build.sh compiles it first)" >&2; exit 1; }
[ -f "$ROOT/usr/sbin/lt86102sxe_setup" ] || { echo "not present: usr/sbin/lt86102sxe_setup" >&2; exit 1; }
install -o 0 -g 0 -m 0755 "$bin" "$ROOT/usr/sbin/lt86102d"
rm "$ROOT/usr/sbin/lt86102sxe_setup"
ln -s lt86102d "$ROOT/usr/sbin/lt86102sxe_setup"
mark usr/sbin/lt86102d
mark usr/sbin/lt86102sxe_setup

# 6. Build identification on the device.
cat > "$ROOT/etc/firmware-build" <<EOF
NAME=$BRAND_NAME
URL=$BRAND_URL
BASE=$BASE_FILE
BASE_SHA256=$BASE_SHA256
EOF
chmod 0644 "$ROOT/etc/firmware-build"
mark etc/firmware-build

# 7. Fixed timestamps on everything created or touched, so the result is reproducible.
for p in $touched; do
    while [ -n "$p" ] && [ "$p" != "." ]; do
        [ -e "$ROOT/$p" ] && touch -h -d "@$SOURCE_DATE_EPOCH" "$ROOT/$p"
        p=$(dirname "$p")
    done
done
touch -h -d "@$SOURCE_DATE_EPOCH" "$ROOT"
echo "changes applied"
