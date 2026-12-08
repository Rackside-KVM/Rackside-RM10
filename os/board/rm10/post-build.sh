#!/bin/sh
# Buildroot post-build: brand from config/brand.env and the OEM layer (Wi-Fi firmware).
# $1 = target directory. OEM_DIR = output of scripts/extract-oem.sh (from the vendor image each person downloads).
set -eu
TARGET=$1
REPO=$BR2_EXTERNAL_RM10_PATH/..
. "$REPO/config/brand.env"

echo "$BRAND_HOST" > "$TARGET/etc/hostname"
cat > "$TARGET/usr/lib/os-release" <<OS
NAME="$BRAND_NAME"
PRETTY_NAME="$BRAND_NAME ${OS_VERSION:-0.0.0-dev}"
ID=$BRAND_HOST
VERSION="${OS_VERSION:-0.0.0-dev}"
VERSION_ID=${OS_VERSION:-0.0.0-dev}
ID_LIKE=buildroot
HOME_URL="$BRAND_URL"
BUILD_ID=${OS_BUILD:-unknown}
${OS_VARIANT:+VARIANT_ID=$OS_VARIANT}
OS
ln -sf ../usr/lib/os-release "$TARGET/etc/os-release"
printf '%s, %s\n' "$BRAND_NAME" "$BRAND_URL" > "$TARGET/etc/motd"
# Login prompt of the consoles (agetty): name, hostname (\n) and the console's own name (\l).
printf '%s \\n (\\l)\n\n' "$BRAND_NAME" > "$TARGET/etc/issue"

# OpenSSH from Buildroot does not read sshd_config.d: our settings (keys only, keys on userdata) live there.
grep -q '^Include /etc/ssh/sshd_config.d/\*.conf' "$TARGET/etc/ssh/sshd_config" ||
	sed -i '1i Include /etc/ssh/sshd_config.d/*.conf' "$TARGET/etc/ssh/sshd_config"

# Virtual media (kvmd msd): the eMMC media partition, read-only until kvmd's helper remounts it. exFAT has
# no owners, so uid/gid give it to kvmd. nofail: a missing or damaged partition must not stop the boot.
mkdir -p "$TARGET/var/lib/kvmd/msd"
grep -q ' /var/lib/kvmd/msd ' "$TARGET/etc/fstab" ||
	echo '/dev/disk/by-partlabel/media /var/lib/kvmd/msd exfat ro,nodev,nosuid,noexec,uid=kvmd,gid=kvmd,fmask=0002,dmask=0002,nofail,X-kvmd.otgmsd-user=kvmd 0 0' >> "$TARGET/etc/fstab"
# sudoers.d files must not be writable by group or others; git keeps only the exec bit.
chmod 0440 "$TARGET/etc/sudoers.d/kvmd"

: "${OEM_DIR:?set OEM_DIR to the output of scripts/extract-oem.sh (it holds the Wi-Fi firmware)}"
fw=$OEM_DIR/rootfs/vendor/etc/firmware
[ -f "$fw/fmacfw_8800d80_u02.bin" ] || { echo "Wi-Fi firmware not found in $fw" >&2; exit 1; }
rm -rf "$TARGET/lib/firmware/aic8800D80"
mkdir -p "$TARGET/lib/firmware/aic8800D80"
cp -p "$fw"/* "$TARGET/lib/firmware/aic8800D80/"

# Credits for the front screen and the web page /legal: every third-party package of the image with its
# version, license texts and source, from Buildroot's own data (show-info reads the configuration, it builds
# nothing).
mkdir -p "$TARGET/usr/share/rm10-screen"
rm -rf "$TARGET/usr/share/kvmd/web/legal"
info=$(mktemp)
brmake() { env -u MAKEFLAGS -u MAKELEVEL -u MFLAGS make -s -C "$BASE_DIR" "$@"; }
brmake show-info > "$info"
BUILDROOT_DIR=$(brmake printvars VARS=TOPDIR RAW_VARS=1 | sed -n 's/^TOPDIR=//p') \
BRAND_NAME="$BRAND_NAME" BRAND_URL="$BRAND_URL" OWN_LICENSE="$REPO/LICENSES/LicenseRef-PolyForm-Shield-1.0.0.md" \
"$HOST_DIR/bin/python3" "$BR2_EXTERNAL_RM10_PATH/board/rm10/credits.py" "$info" \
	"$(brmake print-version)" \
	"$(cat "$BUILD_DIR"/linux-custom/include/config/kernel.release)" "$BUILD_DIR" \
	"$TARGET/usr/share/rm10-screen/credits.tsv" "$TARGET/usr/share/kvmd/web/legal"
rm -f "$info"

# PiKVM's pages name the device after the system, not after PiKVM (a trademark of its authors).
kvmd_web=$(ls -d "$BUILD_DIR"/kvmd-*/web | head -n 1)
BRAND_NAME="$BRAND_NAME" BRAND_URL="$BRAND_URL" "$HOST_DIR/bin/python3" "$BR2_EXTERNAL_RM10_PATH/board/rm10/web_brand.py" \
	"$TARGET/usr/share/kvmd/web" "$kvmd_web"
