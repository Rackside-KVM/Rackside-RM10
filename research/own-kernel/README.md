# Own kernel test

How the first own kernel was built and tested on the development Comet on 2026-12-06. The result is in
[docs/dev/kernel.md](../../docs/dev/kernel.md).

## Build

In a `debian:trixie-slim` arm64 container:

1. `rockchip-linux/kernel`, branch `develop-6.1`, commit `77168c8d5`, with `patches/kernel/0*.patch`.
2. Wi-Fi: AICSemi's public driver for the AIC8800 SDIO (`radxa-pkg/aic8800`, commit `5562c25`, folder
   `src/SDIO/driver_fw/driver/aic8800`, version 6.4.3.0, the same one GL.iNet uses, only newer), with
   `patches/aic8800/0001-linux-without-android.patch` (removes `ANDROID_PLATFORM`, which picks the wrong
   cfg80211 API on a plain Linux kernel; GL.iNet did the same). The firmware stays the one in
   `/vendor/etc/firmware`. The MAC comes from `scripts/device/wifi-mac.sh` (below). GL.iNet's `gl-hw-info`
   stays until phase 2 (tracker #30), because GL.iNet's `repeater` needs it to connect (section at the
   end).
3. `build.sh` builds the kernel, modules and device tree, adds `panic=10` to the `bootargs`, replaces
   `rk-kernel.dtb` inside GL.iNet's `resource` image (`repack-resource.py`) and generates the FIT image
   (`rackside-test.its`, `mkimage -E -p 0x800`, unsigned).
4. The modules go to `/lib/modules/6.1.172` **without an index** (`modules.*`): with an index, udev loads
   the Wi-Fi before `gl-hw-info` delivers the MAC, and the device changes MAC and IP.

## On the device

- `deadman.sh` is called by `S09re-mountall.sh` and only acts on the test kernel: it saves `dmesg` and
  state in `/userdata/rackside-test/kernel/logs` and reboots in 10 minutes, unless
  `/tmp/rs-kernel-ok` exists.
- `wifi-mac.sh` (a copy of `scripts/device/wifi-mac.sh` with one extra line at the start, which exits if
  the kernel is not 6.1.172) is called by `S40aic8800` right after `insmod` and only acts on the test
  kernel: it reads the base MAC from the factory partition (`/dev/mmcblk0p9`, offset `0x0a`) and gives
  `wlan0` the base MAC + 1, the same as GL.iNet's driver did.
- On the test kernel, `deadman.sh` also opens a root terminal on a serial port over the KVM's USB
  (`/dev/cu.usbmodem…` on the computer connected to the KVM), so the device stays reachable without a
  network. This is only for the test on the development device; in the product the port will be optional
  and off by default (tracker #29).
- Swapping the Wi-Fi driver while the device is running does not work: after `rmmod` of `aic8800_bsp`
  the chip disappears from the bus and no driver finds it again until a reboot. The swap is always
  through boot.
- The image goes to the `recovery` partition (`/dev/mmcblk0p4`), checked by sha256 after writing.
- Reboot into it, once only:
  `python3 -c 'import ctypes,os; os.sync(); ctypes.CDLL(None).syscall(142, 0xfee1dead, 672274793, 0xA1B2C3D4, b"recovery")'`.
  BusyBox's `reboot` does not accept the argument.
- A panic is kept in `/sys/fs/pstore` (ramoops) and shows up on the next boot, already on GL.iNet's
  kernel.
- Video capture: before opening `/dev/video0`, wake the HDMI splitter as kvmd does
  (`kill -USR1 $(cat /var/run/lt86102sxe_setup.pid)`; `-USR2` when done).

## Wi-Fi without `gl-hw-info` (2026-12-06)

The public driver works: it loads the firmware, scans for networks and ends up with the right MAC
(`94:83:c4:00:3c:5a`). But the device does not connect, because what connects on GL.iNet's system is
`repeater` (`/usr/bin/repeater`, compiled Lua, closed). It keeps the networks and passwords in
`/etc/glinet/gl-repeater.conf` and hands them to `wpa_supplicant`; `connman` keeps no password at all.
`repeater` reads `/proc/gl-hw-info/model` and, without `gl-hw-info`, does not stay running (it does not
show in `ps` on the test boot). While the system is GL.iNet's (phase 1), removing `gl-hw-info` leaves
the device without Wi-Fi.

With `gl-hw-info` back (option 1, decided on 2026-12-06), the test kernel with the public driver
connected to the network by itself after boot, with MAC `94:83:c4:00:3c:5a`.
