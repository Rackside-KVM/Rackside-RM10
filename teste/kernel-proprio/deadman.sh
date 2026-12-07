#!/bin/sh
# Rackside kernel test (dev Comet only). Acts only on the test kernel: saves logs to /userdata and,
# unless /tmp/rs-kernel-ok shows up within 10 minutes, reboots. A plain reboot goes back to the
# vendor kernel, because the test kernel lives in the recovery partition and boots only once.
[ "$(uname -r)" = "6.1.172" ] || exit 0
D=/userdata/rackside-test/kernel/logs; mkdir -p "$D"
N=$(( $(cat "$D/boot-count" 2>/dev/null || echo 0) + 1 )); echo $N > "$D/boot-count"
i=0
while [ $i -lt 85 ]; do
	dmesg > "$D/dmesg-$N.txt" 2>&1
	{ cat /proc/cmdline; lsmod; ip addr; ls -la /dev/mpp_service /dev/video* /dev/v4l-subdev*; ps w; echo "== deferred"; cat /sys/kernel/debug/devices_deferred; echo "== drivers"; ls /sys/bus/platform/drivers/ /sys/bus/i2c/drivers/; } > "$D/estado-$N.txt" 2>&1
	[ $i -eq 25 ] && dmesg > "$D/dmesg-$N-inicio.txt" 2>&1
	sync
	[ -e /tmp/rs-kernel-ok ] && exit 0
	if [ $i -lt 30 ]; then sleep 1; else sleep 10; fi; i=$((i + 1))
done
echo "deadman: reboot" >> "$D/estado-$N.txt"; sync; reboot
