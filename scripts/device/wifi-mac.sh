#!/bin/sh
# Gives wlan0 the device's own MAC, in place of the vendor gl-hw-info module: the factory partition
# holds the base MAC at offset 0x0a and Wi-Fi uses base + 1, as the vendor driver did. Runs right after
# the Wi-Fi driver loads.
i=0; while [ ! -e /sys/class/net/wlan0 ] && [ $i -lt 20 ]; do sleep 0.5; i=$((i + 1)); done
hex=$(dd if=/dev/mmcblk0p9 bs=1 skip=10 count=6 2>/dev/null | od -An -tx1 | tr -d ' \n')
[ ${#hex} -eq 12 ] || exit 1
mac=$(printf '%012x' $((0x$hex + 1)) | sed 's/../&:/g; s/:$//')
ip link set wlan0 down
ip link set wlan0 address "$mac"
