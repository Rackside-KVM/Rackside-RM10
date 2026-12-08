#!/bin/sh
# Rackside kernel test (dev Comet only). Acts only on the test kernel: saves logs to /userdata and,
# unless /tmp/rs-kernel-ok shows up within 10 minutes, reboots. A plain reboot goes back to the
# vendor kernel, because the test kernel lives in the recovery partition and boots only once.
[ "$(uname -r)" = "6.1.172" ] || exit 0
D=/userdata/rackside-test/kernel/logs; mkdir -p "$D"
# Root shell on a USB serial port (ACM) next to the KVM keyboard and mouse, so the test kernel
# stays reachable without network. Waits for S50usbdevice to bind the gadget, then adds the port.
(
	G=/sys/kernel/config/usb_gadget/rockchip; i=0
	while [ -z "$(cat $G/UDC 2>/dev/null)" ] && [ $i -lt 120 ]; do sleep 1; i=$((i + 1)); done
	U=$(cat $G/UDC); C=$(ls -d $G/configs/*/ | head -1)
	mkdir $G/functions/acm.rs0 || exit 0
	echo "" > $G/UDC; ln -s $G/functions/acm.rs0 "$C"; echo "$U" > $G/UDC
	while :; do /sbin/getty -n -l /bin/sh -L ttyGS0 115200 vt100; sleep 1; done
) </dev/null >/dev/null 2>&1 &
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
