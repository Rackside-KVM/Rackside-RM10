#!/bin/sh
# Buildroot post-build: brand from config/marca.env and the OEM layer (Wi-Fi firmware).
# $1 = target directory. OEM_DIR = output of ./build.sh oem (the vendor image each person downloads).
set -eu
TARGET=$1
REPO=$BR2_EXTERNAL_RM10_PATH/..
. "$REPO/config/marca.env"

echo "$MARCA_HOST" > "$TARGET/etc/hostname"
cat > "$TARGET/usr/lib/os-release" <<OS
NAME="$MARCA_NOME"
PRETTY_NAME="$MARCA_NOME (base)"
ID=$MARCA_HOST
ID_LIKE=buildroot
HOME_URL="$MARCA_URL"
OS
ln -sf ../usr/lib/os-release "$TARGET/etc/os-release"
printf '%s, %s\n' "$MARCA_NOME" "$MARCA_URL" > "$TARGET/etc/motd"

# OpenSSH from Buildroot does not read sshd_config.d: our settings (keys only, keys on userdata) live there.
grep -q '^Include /etc/ssh/sshd_config.d/\*.conf' "$TARGET/etc/ssh/sshd_config" ||
	sed -i '1i Include /etc/ssh/sshd_config.d/*.conf' "$TARGET/etc/ssh/sshd_config"

: "${OEM_DIR:?set OEM_DIR to the output of ./build.sh oem (it holds the Wi-Fi firmware)}"
fw=$OEM_DIR/rootfs/vendor/etc/firmware
[ -f "$fw/fmacfw_8800d80_u02.bin" ] || { echo "Wi-Fi firmware not found in $fw" >&2; exit 1; }
rm -rf "$TARGET/lib/firmware/aic8800D80"
mkdir -p "$TARGET/lib/firmware/aic8800D80"
cp -p "$fw"/* "$TARGET/lib/firmware/aic8800D80/"
