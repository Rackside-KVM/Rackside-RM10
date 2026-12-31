#!/bin/sh
# Buildroot post-build: brand from config/brand.env, the web pages' brand and the credits.
# $1 = target directory. Nothing comes from the vendor image.
set -eu
TARGET=$1
REPO=$BR2_EXTERNAL_RM10_PATH/..
. "$REPO/config/brand.env"

# The device the image is for, from the defconfig's device tree: rm10 (Comet Pro) or rm1pe (Comet PoE).
BOARD=$(sed -n 's#^BR2_LINUX_KERNEL_INTREE_DTS_NAME="rockchip/rv1126bp-gl-\(.*\)"$#\1#p' "$BR2_CONFIG")
[ -n "$BOARD" ] || { echo "the configuration names no board" >&2; exit 1; }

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
BOARD=$BOARD
# Access policy level, for sys-apply rollback: the web does not go back to an image with a lower (or no) level.
# 1: no USB identity or serial console switch on the web.
# 2: adding an SSH key, or installing an image that is not signed, from the web needs the code on the front screen.
#    Raise it when a later change tightens the web.
ACCESS_POLICY=2
${OS_VARIANT:+VARIANT_ID=$OS_VARIANT}
OS
ln -sf ../usr/lib/os-release "$TARGET/etc/os-release"
printf '%s, %s\n' "$BRAND_NAME" "$BRAND_URL" > "$TARGET/etc/motd"
# Login prompt of the consoles (agetty): name, hostname (\n) and the console's own name (\l).
printf '%s \\n (\\l)\n\n' "$BRAND_NAME" > "$TARGET/etc/issue"

# OpenSSH from Buildroot does not read sshd_config.d: our settings (keys only, keys on userdata) live there.
grep -q '^Include /etc/ssh/sshd_config.d/\*.conf' "$TARGET/etc/ssh/sshd_config" ||
	sed -i '1i Include /etc/ssh/sshd_config.d/*.conf' "$TARGET/etc/ssh/sshd_config"

# Root's passwords: SHA-512 and a login that reports the right password (board/rm10/busybox.fragment, which
# Buildroot merges into busybox's .config, with the method from the defconfig), and passwd with a minimum length for root.
for opt in 'CONFIG_FEATURE_DEFAULT_PASSWD_ALGO="sha512"' CONFIG_LOGIN_SCRIPTS=y CONFIG_PASSWORD_MINLEN=12; do
	grep -qx "$opt" "$BUILD_DIR"/busybox-*/.config || { echo "busybox's .config lacks $opt (board/rm10/busybox.fragment and BR2_TARGET_GENERIC_PASSWD_SHA512 in the defconfig): build again with scripts/build-os.sh busybox-dirclean all" >&2; exit 1; }
done
ln -sf ../libexec/rm10/set-root-password "$TARGET/usr/bin/passwd"

# Virtual media (kvmd msd): the eMMC media partition, read-only until kvmd's helper remounts it. exFAT has
# no owners, so uid/gid give it to kvmd. nofail: a missing or damaged partition must not stop the boot.
mkdir -p "$TARGET/var/lib/kvmd/msd"
grep -q ' /var/lib/kvmd/msd ' "$TARGET/etc/fstab" ||
	echo '/dev/disk/by-partlabel/media /var/lib/kvmd/msd exfat ro,nodev,nosuid,noexec,uid=kvmd,gid=kvmd,fmask=0002,dmask=0002,nofail,X-kvmd.otgmsd-user=kvmd 0 0' >> "$TARGET/etc/fstab"
# sudoers.d files must not be writable by group or others; git keeps only the exec bit.
chmod 0440 "$TARGET/etc/sudoers.d/kvmd"

# The Wi-Fi chip's firmware comes with the aic8800 package (radxa-pkg/aic8800), not from the vendor image.
! grep -q '^BR2_PACKAGE_AIC8800=y' "$BR2_CONFIG" || [ -f "$TARGET/lib/firmware/aic8800D80/fmacfw_8800d80_u02.bin" ] || { echo "the aic8800 package installed no Wi-Fi firmware" >&2; exit 1; }
# The USB Wi-Fi adapters' firmware (os/package/rtw88) comes from linux-firmware.
[ -f "$TARGET/lib/firmware/rtw88/rtw8822b_fw.bin" ] || { echo "linux-firmware installed no rtw88 firmware" >&2; exit 1; }

# Every page of the extras must be in the image (0.13.1 to 0.13.3 shipped without them).
for page in "$REPO"/src/rm10-extras/extras/* "$REPO"/src/rm10-extras/web/*; do
	kind=$(basename "$(dirname "$page")")
	[ -d "$TARGET/usr/share/kvmd/$kind/$(basename "$page")" ] || { echo "the image has no $kind page $(basename "$page")" >&2; exit 1; }
done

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
BRAND_NAME="$BRAND_NAME" BRAND_URL="$BRAND_URL" BRAND_SITE="$BRAND_SITE" "$HOST_DIR/bin/python3" "$BR2_EXTERNAL_RM10_PATH/board/rm10/web_brand.py" \
	"$TARGET/usr/share/kvmd/web" "$kvmd_web"

# The boot images, made here so the system image carries its own boot.img: an update then brings its kernel
# with it, and os-boot writes it to the boot partition (with a way back if it does not start).
"$BR2_EXTERNAL_RM10_PATH/board/rm10/mkboot-images.sh"
install -D -m 0644 "$BINARIES_DIR/boot.img" "$TARGET/usr/share/rm10/boot.img"
