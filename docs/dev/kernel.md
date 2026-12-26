# Kernel

Decision (2026-12-06): Rackside OS builds its own kernel from Rockchip's public source
(`rockchip-linux/kernel`, branch `develop-6.1`) and takes from the GL.iNet fork only what is reviewed and
necessary. No module without source goes into the image.

## The source published by GL.iNet is not the device's kernel

GL.iNet's `gl-inet/kernel-6.1` has two commits ("first commit" and "sync kernel source") and
is Linux 6.1.118. The device runs 6.1.141. The kernel flashed on the Comet cannot be audited from the
published source.

## What GL.iNet changed

Their tree is Rockchip's `develop-6.1` at commit `d2b4477a` (2025-06-20), the closest among the 1410
commits to Linux 6.1.118, plus 304 files (258 new, 46 changed). Review done with
`git diff --no-renames d2b4477a gl/main`:

| Group | Files | What it is | In Rackside OS |
| :--- | :--- | :--- | :--- |
| AIC8800 Wi-Fi | 138 | The chip vendor's driver, whole | Comes from the chip vendor's public source, not from this copy |
| RM10 board and configs | 19 | Device tree (`rv1126bp-gl-rm10*`) and `defconfig` | Comes in, reviewed; without the `*_token` nodes (cloud identity read from partition 9) |
| HDMI chip | 9 | Rewritten `lt6911uxc` driver (about 4 thousand lines), `lt86102sxe` splitter, `gsv1127x` | Only `lt86102sxe` comes in; the HDMI chip uses Rockchip's open driver (below) and the `gsv1127x` does not exist on the RM10 |
| Front screen | 27 | Touchscreen, MIPI DSI panel, DRM/VOP tweaks | Comes in at phase 5 |
| USB gadget | 5 | HID wakes the computer on write (`wakeup_on_write`, dwc2): PiKVM's patch, without its author; virtual CD-ROM above 700 MB | Comes in: useful to the KVM |
| Multi-gateway routing | 18 | Known route and dead-gateway patches (`RTNH_F_SUSPECT`, `ip_nat_route_input`) and the `kmwan` module | Left out until phase 4 (network with cable, Wi-Fi and modem) |
| Logos and image scripts | 58 | GL.iNet boot logos, `mkimg`, `resource_tool` | Logos go; scripts only if the packaging needs them |

I searched the new lines for IP addresses, domains, URLs, passwords, calls to userspace programs, socket
opening and file reads by the kernel. I found nothing unexpected: the Wi-Fi opens its own firmware and MAC
files and has a `call_usermodehelper` wrapper that is never called. The `device_token`, `dev_token` and
`custom_token` device tree nodes point to partition 9, from where `gl_hw_info` reads the device's cloud
identity.

## Video encoder

In the GL.iNet kernel, the encoder driver (`mpp_service` and `mpp_rkvenc2`) lives inside `kmpp.ko`,
out of tree and without source. Without it, the MPP does not start (tested on 2026-12-06). The public
kernel has the same driver, open, in `drivers/video/rockchip/mpp`, with `rockchip,rkv-encoder-rv1126b`;
GL.iNet just did not enable `CONFIG_ROCKCHIP_MPP_SERVICE`. Our kernel enables it, and it works on the
device (below).

## First own kernel on the device (2026-12-06)

Rockchip's `develop-6.1` kernel at `77168c8d5` (Linux 6.1.172) with the patches in
[`patches/kernel`](../../patches/kernel) and the fragment
[`rm10.config`](../../patches/kernel/rm10.config). The test files are in
[`research/own-kernel`](../../research/own-kernel).

| Patch | Origin | What it does |
| :--- | :--- | :--- |
| `0001` | GL.iNet | RM10 board: device trees, `defconfig` and GL.iNet's voltage limits and pins in `rv1126b.dtsi` (in the 3 conflicts with current Rockchip, Rockchip's table stays) |
| `0002` | GL.iNet | `lt86102sxe` HDMI splitter (power and cable detection; the closed service that controls the splitter depended on it). Its hotplug IRQ is freed in `remove()` before the delayed work is cancelled: the devm IRQ would outlive `remove()` and could queue the work again |
| `0003` | PiKVM, through GL.iNet | USB gadget: HID wakes the computer. It is Maxim Devaev's PiKVM patch (`linux-rpi-pikvm/1002`). GL.iNet's fork carried a trimmed copy without its author, which we used at first; now it is his original, unchanged, with only the line offsets refreshed. The CD-ROM above 700 MB change was dropped: it only changed the size test and still cut the image at 700 MB; PiKVM's `0007` solves it |
| `0004` | ours | `gpio-regulator`: a regulator with only an enable GPIO failed with `-ENOMEM` (the negative GPIO count became a huge memory request), and this took the HDMI chip down |
| `0005` | ours | HDMI chip through Rockchip's open driver (`lt6911c.c`), with what the RM10 needs (below) |
| `0006` | PiKVM | Virtual media: separate identification for flash drive and CD-ROM (`inquiry_string_cdrom`), which `kvmd-otg` writes; without it the USB gadget does not come up (`pikvm/packages`, `linux-rpi-pikvm/1101`) |
| `0007` | PiKVM | Virtual media: an image larger than a CD becomes a DVD (`linux-rpi-pikvm/1102`) |
| `0010` | ours | HDMI chip: the colours the source says it sends (AVI InfoFrame), to tell HDR input (below) |
| `0011` | ours | Front screen backlight PWM also named `rockchip,rk3576-pwm`, as in the stock device tree: the only name of that block the vendor U-Boot's PWM driver matches (From U-Boot to Linux, below) |

The fragment enables the open encoder driver (`ROCKCHIP_MPP_SERVICE`, `RKVENC2`, `JPGENC`) and the
hardware lock (`HWSPINLOCK_ROCKCHIP`). Without the lock, the OTP reader waits until the kernel's 10 s
deadline, the `pvtpll` clock turns on with the power block already off and the chip hangs (`SError`): this
was the crash of the first two boots. The device's kernel has the lock; the source published by GL.iNet
does not enable it.

**How the test runs without risk.** The test kernel goes in the `recovery` partition (the original is
stored off the device) and the Comet rebooted into it only once, through the `recovery` reboot mode (history: that partition now holds the vendor's system, and nothing reboots into it any more). Any
later reboot returns to the GL.iNet kernel. `panic=10` reboots on a panic; a timer at boot saves the log
in `/userdata` and reboots after 10 minutes if nobody confirms the test. The device's U-Boot does not
require a signature: there is no public key in its device tree.

**Result.** With the whole GL.iNet system on top, Wi-Fi (correct MAC), SSH, kvmd, Janus, nginx, `gl-pion`
and the HDMI chip came up; no device was left waiting for a dependency. The closed `kmpp.ko` does not load
(different kernel version) and is not missed.

**Video, measured the same on both kernels** (2026-12-06,
[`ab.sh`](../../research/own-kernel/ab.sh)): five consecutive `ustreamer` sessions with H.264 through the
MPP, each one the way kvmd opens it (wakes the HDMI splitter, opens, closes), 8 s apart, Mac at 3840x2160
and 30 frames:

| Measure | GL.iNet kernel (6.1.141) | Our kernel (6.1.172) |
| :--- | :--- | :--- |
| Sessions that receive video | 1 of 5 (the others get no frames, with the right format detected) | 5 of 5 |
| First frame | 0.2 to 0.3 s | 0.3 to 0.45 s |
| Frames per second | 30 | 30 |
| `ustreamer` CPU | 37 to 38% of one core | 8 to 10% of one core |

On ours, 10 s of recording gives 300 valid 4K H.264 frames (Constrained Baseline, level 5.1, one I frame
every 60). The failure to reopen the capture is in the GL.iNet kernel; on ours, Rockchip's current capture
driver does not have the problem.

It is not the final kernel yet:

- Front screen off: its drivers (DSI panel, touch) come in at phase 5.
- For this test, these stayed as on the device: the Wi-Fi from the GL.iNet copy, `gl-hw-info` and the
  `*_token` device tree nodes. Later (2026-12-06 and 07) the Wi-Fi moved to the public source, with the MAC
  read from the factory partition, and the five token nodes left the device tree: no program in the image
  reads `/proc/gl-hw-info/*_token` (they were the cloud identity). On 2026-12-08 the `gl_hw` node (the
  map of the factory partition for `gl-hw-info`: MAC, serial, DDNS name, certificate) and the
  `CONFIG_GL_*` options left too: nothing in the image reads them.
- `kmwan` does not build without the routing patches (left for phase 4).

**Found along the way.** On the GL.iNet kernel, opening `/dev/video0` with `v4l2-ctl` without going
through `ustreamer` brings the device down (null pointer in `rkcif_queue_setup`). Rockchip's current
driver already has the fix (`afd39d5`, "rkcif fix crash due to illegal pointer").

The RM10 has no fan: the `gl-fan` node is commented out in GL.iNet's device tree, and the driver they
enable in the `defconfig` loads without a device. Cooling is passive; under heat, the kernel only lowers
the frequency of the memory (`devfreq-dmc`) and of the encoder (`rkvenc`). The driver does not go into our
kernel.

## The device's kernel compared to ours (2026-12-06)

The 6.1.141 source was not published and the image does not carry the embedded configuration
(`IKCONFIG`). The comparison uses function names: the device's `/proc/kallsyms` against the `System.map`
of ours, with each function mapped to the configuration option that builds it.

- **Configuration.** The device's kernel enables a lot more than the published `defconfig`: zram, IPv6
  firewall, `ipset`, network queues (`tc`), USB serial adapters, USB modem, USB audio. `rm10.config`
  enables these groups, either because the system uses them (zram at boot, `ip6tables`, VPNs) or because
  they serve the KVM (serial console of servers, modem). Left out are the studio sound card drivers, the
  camera video path (`DVBM`, ISP), LEDs (the RM10 has no LED; GL.iNet's LED service only runs on the RM1)
  and the crypto engine (no node in the RM10 device tree).
- **HDMI chip driver.** The device's is the one published by GL.iNet with two more functions
  (`lt6911c_set_nocable` and `plugin_detect_irq_handler`, handling of an unplugged cable). GL.iNet's
  rewrite (`lt6911uxc.c`) derives from Rockchip's open driver for the same chip
  (`drivers/media/i2c/lt6911c.c`, compatible `lontium,lt6911c`). Neither touches the chip when starting or
  stopping video.
- **`/dev/crypto`.** GL.iNet's `defconfig` enables `cryptodev`, which creates `/dev/crypto` with
  permission for any user (`crw-rw-rw-`). No program or library in the image opens the device. Our kernel
  disables `CONFIG_CRYPTO_DEV_ROCKCHIP_DEV` and keeps the crypto engine only for the kernel itself
  (2026-12-07).

With the full configuration, on the device: zram active, `ip6tables` and `tc` working, no device waiting
for a dependency, and 1080p video at 60 frames in three consecutive sessions, first frame within 0.3 s and
`ustreamer` at 8% of one core (36% on the GL.iNet kernel, at the same resolution).

## HDMI chip driver: Rockchip's open one, with no GL.iNet code (2026-12-06)

The HDMI chip (LT6911C) uses Rockchip's `drivers/media/i2c/lt6911c.c`, with patch `0005`. GL.iNet's
rewrite (`lt6911uxc.c`, derived from it) leaves the image.

| | Rockchip original | With `0005` |
| :--- | :--- | :--- |
| Resolution | fixed list up to 1920x1080 | any size from 640x480 to 3840x2160 (4K30 is the chip's limit, HDMI 1.4) |
| Chip supplies (`avdd`, `dovdd`, `dvdd`) | does not turn on | turns on at probe |
| Measured input (`0xD283`) | `0x10`: on the RM10 the totals come out wrong and the resolution change interrupt does not arrive | not written: the chip's firmware keeps it on `0x11`, the HDMI input |
| Signal already present at boot | only reads after an interrupt | reads at the end of probe, as after an interrupt (below) |
| Resolution query without signal | returns the last one | `-ENOLINK` |
| Measurement right after a loss | takes part of the last mode and noise as a mode (3840x2160 at 9 Hz, 131070 wide in total) | the firmware's status says when its output runs, and a reading is checked against it (below) |
| Readings after an interrupt | one, 50 ms after it, taken as the new state | the state the chip's firmware keeps, 0.1 s after its interrupt, and nothing it measures with (below) |
| What a reading writes to the chip | at every reading, the frequency meter is switched to the pixel clock; the firmware keeps the meter on a clock it watches the input by, and the switch makes the chip lock again and interrupt about one time in three, some 0.7 s later (measured at 3840x2160: 24 of 80 tries with the switch, none of 46 without it) | nothing |
| Frame interval | that of the list mode | that of the standard mode of that size, totals and clock, or of the totals and clock |

### Reading the firmware's state (2026-12-11)

The chip runs its own firmware (an 8051 core, code in the chip's flash). Read back from the device and
disassembled, it shows that the firmware watches the input itself: every 40 ms or so it checks the input
clock (through the frequency meter, `0xA034` and `0xB8B1`-`0xB8B3`) and the active size (`0xD28B`,
`0xD296`), and on any change it locks again, sets up the MIPI output and only then says so. What it found
it keeps in registers of its own:

| Register | What |
| :--- | :--- |
| `0xD211` | status: `0x55` once the output runs, `0xFF` after a loss, `0x00` before the first lock since power-up |
| `0xD212`, `0xD214`, `0xD215` | the input clock at lock, in kHz |
| `0xC20C`-`0xC20D`, `0xC206`-`0xC207` | width and height of the output |

Each change of the status is written before a pulse of about 200 ms on the interrupt line: one on a
loss (only from `0x55`), one when the output runs again, 1 to 1.5 s later. The registers the old
readings used (the meter, `0xD28B`, `0xD299`) are those its checks compare, which is why touching them
made it lock again (above, and at 1920x1080 60 Hz a read of them now and then started an interrupt for
every reading that followed: a frame lost every 1.8 s). Other drivers for the chip seen
(Rockchip's, Radxa's, CoolPi's) do as Rockchip's original; Sipeed's later one and NanoKVM-OS leave the
meter alone and read the output size.

So the driver reads the status, the output size, the clock and the totals (`0xD289`-`0xD28A`,
`0xD29E`-`0xD29F`, which tell 1080p50 from 1080p60: same size, same clock), and nothing else:

- A pulse while a mode is kept is a loss: no signal at once, with nothing read, because the firmware
  is locking again then. 1.5 s later the status is read, in case a pulse was missed.
- Any other pulse is read 0.1 s after it. A reading counts when every read worked, the status is
  `0x55` before and after it, and it is a mode: a size the chip takes, totals larger than the picture,
  20 to 61 frames a second. A standard mode (CEA-861 or DMT) of that size, totals and clock (at 8, 10,
  12 or 16 bits a colour) is taken at once, with its porches; any other only when the next reading
  shows it too (while a source switched to 1080p60 the firmware once said `0x55` with 1080 lines in a
  total of 1687). Otherwise it is read again 0.3 s later, six readings in all, and then no signal until
  the next pulse. A mode with no standard is also refused when its width or height is odd (it is noise:
  the NV12 capture and the encoder need both even). A reading begun before a pulse is dropped.
- `VIDIOC_SUBDEV_S_DV_TIMINGS` is open to every user of the `kvmd` group, and the chip decides the mode,
  not them: the driver only accepts the timings it detects and answers `ERANGE` to any other. Nothing in
  the image calls `S_DV_TIMINGS` (`ustreamer` runs with `--subdev` and only queries); a round trip of the
  queried timings, as `v4l2-ctl --set-dv-bt-timings query` does, is accepted. Rockchip's code accepted anything up to
  10000x10000, and kept it for `G_DV_TIMINGS` and the format.
- 0.5 s after a mode is taken, the status alone is read once more: a loss while the pulse that said
  the output runs is still high has no edge of its own.

Tested on the device:

| | Committed driver (`13c5cb6`) | Firmware state |
| :--- | :--- | :--- |
| 60 s still, 4K30 and 1080p60 | 0 interrupts | 0 interrupts, 0 capture errors |
| Mode taken after the chip's pulse, 16 cuts | 1.5 s or more | 0.08 to 0.12 s, one pulse each |
| First frame after the Mac's display wakes, 6 wakes | 4.5 to 7.3 s | 2.0 to 3.4 s |
| 1080p60 to 1080p50 and back, 24 quick switches | 24 right | 24 right |
| 4K30 to 1080p60 and back with the source connected, 8 | | right mode every time, 2.2 to 2.4 s after the switch (once 6.8 s) |

Once, after the monitor on the splitter's output dropped its hot-plug, the input came back and the chip
never locked (no pulse); `lt86102d`'s recovery (the EDID written again after 10 s) brought the picture
back, as with the old driver.


The chip's device tree is also ours: interrupt on `gpio4 PA3`, reset on `gpio4 PA2`. The cable detect pin
(`gpio4 PA6`) stays with the splitter node, so the driver considers the cable always present.

Tested on the device: at boot it read 1080p60; reconnecting the cable, it answered "no signal" during the
switch and then 3840x2160 at 30 frames, with the right totals (4400x2250) and pixel clock (297 MHz). With
`ustreamer`, three consecutive sessions at 4K30, first frame at 0.3 s and no failures.

The patch series applied from scratch on `77168c8d5` produces the same driver and device tree; its kernel
came up on the device and captured 1080p60 in three consecutive sessions.

With Rockchip's driver, the standard resolution query (`VIDIOC_SUBDEV_QUERY_DV_TIMINGS`) works on the
chip's subdevice. `/dev/video0` (`rkcif`) does not pass it on, so `ustreamer` still goes to the subdevice
(`--subdev`); now it can use the standard query instead of the format.

GL.iNet's HDMI script (`S23hdmi`) recognizes the chip by the name `lt6911`; with Rockchip's driver the name
is `lt6911c`, the script falls into "unknown device" and does not try to rewrite the chip's firmware.

## HDR input: the colours the source sends (patch `0010`, 2026-12-13)

A computer with HDR on sends the picture as BT.2020 instead of BT.709, and the Comet has to know it: without
that, an HDR screen is shown pale. The chip passes the picture on as it is and does not say it. What the
source sends about the colours is in the AVI InfoFrame, a packet of every frame, and the chip's HDMI receiver
keeps it in bank `0xC0` (passive packet registers: the firmware reads them too). Measured on the device with a
Mac sending 3840x2160 at 30 frames, HDR switched on and off in the display settings:

| Register | Byte | HDR off | HDR on |
| :--- | :--- | :--- | :--- |
| `0xC071` | data byte 1: Y (colour format, bits 6:5) | `0x52`: Y=10, YCbCr 4:4:4 | `0x32`: Y=01, YCbCr 4:2:2 |
| `0xC072` | data byte 2: C (colorimetry, bits 7:6) | `0xA8`: C=10, BT.709 | `0xE8`: C=11, extended |
| `0xC073` | data byte 3: EC (bits 6:4), Q (bits 3:2) | `0x00` | `0x60`: EC=110, BT.2020 |
| `0xC074` | data byte 4: VIC | `0x5F` (95) | `0x5F` (95) |

`0xC075` (data byte 5, which has YQ, the range of YCbCr) is `0x00` in both, so the range of a YCbCr source is
not known and stays at the default. `0xC016` also changes between the two (`0x03` in one of them); what it
is, is unknown, and the driver does not read it.

**What the driver does.** In the same window of host access in which it reads the mode (the firmware's
status, size, clock and totals), it reads these four bytes with one more transfer, and nothing else. It
does so when a mode is taken and at the readings of the status that follow (0.5 s later, then every second
until two in a row agree, at most 4 more readings than those two), and never otherwise: no polling. It reads
them only while the firmware says its output runs (reading in the middle of a lock makes the firmware lose
it). A reading is believed only when it fits the mode and the one before it was the same (below). The bytes
are kept with the mode, under the driver's lock, and everything below comes from that copy:

- The subdevice format (`VIDIOC_SUBDEV_G_FMT`, so `v4l2-ctl` and `ustreamer --subdev` see it): `colorspace`,
  `ycbcr_enc` and `xfer_func`. `quantization` stays `DEFAULT`: the chip always outputs UYVY (`UYVY8_2X8`),
  and the range of an RGB input (Q) does not describe it; the range of a YCbCr input (YQ) is not read.
  `ycbcr_enc` is set only for a YCbCr source (for RGB it stays `DEFAULT`, as the chip's own conversion is
  not known). The mapping, by C and EC:

  | AVI | `colorspace` | `ycbcr_enc` | `xfer_func` | word |
  | :--- | :--- | :--- | :--- | :--- |
  | EC=6 (BT.2020) | `BT2020` | `BT2020` | `SMPTE2084` | `bt2020` |
  | EC=5 (BT.2020 constant luminance) | `BT2020` | `BT2020_CONST_LUM` | `SMPTE2084` | `bt2020` |
  | C=2 (ITU-R BT.709) | `REC709` | `709` | default | `bt709` |
  | EC=1 (xvYCC709) | `REC709` | `709` | default | `bt709` |
  | C=1 (ITU-R BT.601) | `SMPTE170M` | `601` | default | `bt601` |
  | EC=2 (sYCC601) | `SRGB` | `601` | default | `srgb` |
  | EC=0 (xvYCC601) | `REC709` | `XV601` | default | `unknown` |
  | EC=3 (opYCC601) | `OPRGB` | `601` | default | `unknown` |
  | EC=4 (opRGB) | `OPRGB` | default | default | `unknown` |
  | C=0, no data (CTA-861 default) | RGB `SRGB`; YCbCr `SMPTE170M` up to 576 lines, `REC709` above | `601` or `709` | default | `srgb`, `bt601` or `bt709` |

  With no signal, or while the colours are not known yet (below), the format stays as it was (`SRGB`, the
  rest default).
- `/sys/bus/i2c/devices/<bus>-002b/colorimetry` (`1-002b` on the RM10), mode `0444`, one word and a line
  feed: `bt2020`, `bt709`, `bt601`, `srgb` or `unknown`. `unknown` is no signal, colours not known yet (from the
  mode taken until two readings agree, 0.5 s or more), or colours with no word (the three marked above, and a reserved EC); a
  signal that sends no colorimetry (C=0) has a word of its CTA-861 default. A read does no I2C; there is no
  writable file.
- A change of the word is announced: the driver calls `sysfs_notify` for the file whenever the word changes
  (also when the signal is lost and when a mode is taken), from the work and from the interrupt thread. A
  reader that wants to follow it (and not poll by time) opens the file, reads it, and then loops on
  `lseek(fd, 0, SEEK_SET)` + `poll()` with `POLLPRI | POLLERR` and a re-read each time `poll()` returns.
  The first value of a mode comes about 0.5 s after the `V4L2_EVENT_SOURCE_CHANGE` (later if the first
  readings are torn), so a reader does not need to ask at a fixed time.
- One line in the log when a mode is taken or its colours change, for example
  `colorimetry bt2020 (AVI 32 e8 60 5f)`.

**Readings in the middle of a lock are noise.** On the device, with the splitter's EDID rewritten and the
Mac locking again four times in 9 s, two readings came back as `6b 99 39 bd` (Y=3, which HDMI 1.4 does not
have) and `32 92 4c c8` (VIC 200 for a 3840x2160 mode at 30, which is VIC 95), and the cache said bt709
while the Mac sent BT.2020. So a reading is dropped when Y is 3 or when the VIC (byte 4) is neither 0 nor one
of a small table (640x480, 480p, 576p, 720p, 1080p at 24 to 60, 4K at 24 to 30) whose size and rate (within 1
frame a second; the table has the 16:9 and the 64:27 VICs of these, 720p to 4K at 24 to 60, and the
1680x720 and 2560x1080 ones) are those of the mode taken. Colours replace the ones kept only after two such
readings in a row are the same, and a dropped reading keeps what was there when the mode is the same.
It keeps reading, one second apart, until two in a row agree twice (a new pair that differs from the colours
kept replaces them), and gives up after 4 readings that did not agree (a status that could not be read
counts as one), so one torn reading in the middle (good, torn, good) or two wrong ones alike followed by a
right one do not leave `unknown` or a wrong word. A
new mode starts with `unknown`, so a mode taken off the table, or one that is never read twice alike, shows
`unknown` and not a wrong word. The log line is written when the colours kept change, which is after the
mode is taken (about 0.5 s). A change of colours alone is not a source change event, so the capture is not
restarted; the word is announced through sysfs instead (above).

**PQ is assumed.** The chip does not show the packet that says the transfer function (the Dynamic Range and
Mastering InfoFrame, type `0x87`; it was not found in bank `0xC0`), so PQ and HLG cannot be told apart. A
source sending BT.2020 is taken as HDR10 with PQ (SMPTE ST 2084), which is what macOS and Windows send. An
HLG source would be shown as PQ.

**Every HDR switch makes the link lock again.** The driver logs `firmware status 0xff: no signal` and then
`Format_change: New format: 3840x2160p30.00`, the same path as any change of mode. So the bytes are read at
the readings the driver already makes after that, and nothing polls. The other registers seen to disturb the
chip when the host reads them (`0xB8B1`-`0xB8B3`, `0xD28B`, `0xD299`) are not read. A colour change
the link does not lock again for would be seen only at the next mode taken (not seen so far).

Tested on the device with the built kernel (the first version of the patch): a Mac with HDR on gave
`bt2020` with SMPTE ST 2084, HDR off gave `bt709`, no signal gave `unknown`, and three rewrites of the
splitter's EDID were never wrong. The reading rules of the second version (reading until two agree,
no reading while the firmware is not locked, `sysfs_notify`, the words `srgb` and the CTA-861 default) and
the table above are only compiled so far (the HDMI chip's driver with the patch built against the 6.1
kernel tree, no warning at `W=1`).

**To check on the device**

- Whether `0xC070` holds data byte 0 of the AVI InfoFrame, the checksum (PB0), so that the four bytes could
  be checked with it: all the bytes of the InfoFrame sum to 0 modulo 256 with the header (type `0x82`,
  version, length). TODO: not read yet.

## Video that leaves as it arrives (patch `0012`, `patches/ustreamer` 0009, 2026-12-26)

A frame at 60 a second takes 16 ms to arrive. The driver used to give it to `ustreamer` after its last line, and
the encoder started then. Now the driver gives the buffer when line 64 arrives (`wait_line` of `rkcif`, an option
of Rockchip's driver; `60-capture.conf` sets it at boot, and it is read when a stream starts), and `ustreamer` starts the
encoder so that it ends 1 ms after the last line. The encoder reads the picture from top to bottom faster than it
arrives, so ending after it means being behind it at every line.

From the first line of a frame, on the device, 120 to 900 frames each. The last column is at a Direct H.264
client on the device itself:

| Input | H.264 ready before, median / 95% | H.264 ready now | Of which the frame arriving | At the client now |
| :--- | :--- | :--- | :--- | :--- |
| 1080p60 | 28 / 31 ms | 17.4 / 17.9 ms | 16.0 | 20.9 / 22.7 ms |
| 4K30 | 67 / 84 ms | 33.7 / 42 ms | 32.0 | 38.5 / 40.1 ms |
| 4K60 (4:2:0, sent as 1080p60) | none | 18.4 / 19.6 ms | 16.0 | 21.8 / 24.4 ms |
| 1080p120 | none | 9.5 / 10.2 ms | 8.0 | 13.5 / 15.1 ms |

(The three middle columns of 4K30 were taken with the clocks held at their highest, the rest as the system runs.)

- **It does not tear.** Each buffer was painted white before it went back to the driver, and the encoded
  frames searched for white lines: none in over 7,000 frames of 1080p60, 1080p120, 4K30 and 4K60 (there the encoder's own buffer
  was painted too), with and without an MJPEG viewer, with an FPS limit, MJPEG alone, and with the source cut five times. With the timing taken out, as a control, 58 of 60
  frames had them.
- The encoder's time depends on the size alone: 0.4 ms plus 2.6 ms a megapixel, at its 550 MHz. It is bound
  by its own clock: a faster memory or CPU changes nothing.
- **No FPS limit by default.** kvmd's is 30, so a 1080p60 source was streamed at 30. `main.yaml` sets it to 0, no limit.
  With one, the encoder is told the rate that is left; before, it used only half of the bit rate.
- Half of what was lost before was not the encoder's: `ustreamer` searched each packet for a keyframe in memory the
  CPU does not cache (4 ms), and a big frame was encoded twice.
- **The timings are not trusted alone.** Each buffer goes to the driver with 64 bytes of a pattern in its last line. A frame
  that still has them is not whole, whatever the clock says (a source that stopped in the middle, a late interrupt),
  and nobody gets it. The first ten frames of a size wait for their last line and tell how fast the encoder is; after each frame the encoder's pace is compared with the time the lines were there, and a frame it got ahead
  of is encoded again as a keyframe; the log counts them when a stream ends.
- **Patch `0012`.** With `wait_line`, the driver mishandled an application slow to give buffers back (a busy CPU).
  It gave away the buffer it was writing to, and the same one again at the next frame; a buffer that came back went
  into a slot without its register, so the frame was written to the old one and the application got the new one,
  empty; and a second shortage stopped the DMA while the line interrupts went on giving buffers away. The slot of each line
  interrupt also came from counting them, so one lost interrupt would shift every frame after it (by reading the code, not
  seen); now the end of the last frame says it. The first three were found by the paint test with an
  MJPEG viewer open: 87 of 300 frames were white. Now a frame is dropped and the next one is right.
- **A buffer nobody wanted** (an FPS limit, or MJPEG alone) goes back to the driver only after its last line: that line would
  erase the mark the buffer takes with it, and the next frame would look whole from the start.
- **Who gets the CPU.** The thread that unpacks 4K60 has the lowest real-time priority (`kvmd.service.d/10-video.conf` allows it):
  without it, it woke up to 6 ms late and one frame in 15 was encoded twice; with it, none in 900. The one that feeds the encoder has it too, and the
  threads that make JPEG have nice 10. `--buffers=8` in `main.yaml`: with 5, one MJPEG viewer held every buffer and
  left everybody at 30 frames a second; with 8, H.264 stays at 60 and MJPEG gets about 30. It costs 10 to 40 MB, by the input, while somebody is watching.

The rest of the way, for Direct H.264: the server gives the frame to the client 3 ms after it is ready, and the page draws it
5 ms after receiving it (it was 14 ms at 1080p120, when the page kept the older of two frames, `patches/kvmd` 0008).
The network and the viewer's screen are not in these numbers.

`80-latency.conf` limits what waits unsent in a TCP connection to 128 kB: with the default it could be megabytes, seconds of video.

## Exact pixels while little moves (`patches/ustreamer` 0012 and 0013, 2026-12-26)

The encoder is never exact, and on a picture that does not move it spends the whole bit rate to be up to 57 levels (of 255) away
at the edges of letters. It has no lossless mode. H.264 does have a way to carry pixels as they are, `I_PCM`, in the part of the
standard that every decoder has. While little moves, `ustreamer` writes the frames itself (`src/libs/exact264.c`), inside the
encoder's stream: a macroblock (16x16) that did not change is skipped, one that did carries its pixels or says "like the one
beside me". The client needs nothing new, and there is nothing to turn on (`--h264-exact` in `main.yaml`).

A test picture painted over the capture (text, dithering, typing, a pointer, scrolling, a video of 640x360), 120 frames of each,
the decoded frames compared with what was painted, 1080p60 at 20 Mbps:

| | Encoder: the most a pixel is off, bit rate | Now | Frames written by `ustreamer` |
| :--- | :--- | :--- | :--- |
| Still | 55, 12.5 Mbps | 0 | all |
| Still, with the dithering of macOS | 55, 21 Mbps | 4 (the dithering itself), 2.4 Mbps | all |
| Typing | 54, 20 Mbps | 4 (the same), 2.5 Mbps | all |
| A pointer moving | 55, 21 Mbps | 4 (the same), 3.2 Mbps | all |
| Scrolling, a video | 57, 21 Mbps | the encoder's | none |

- **It is not slower.** 17.8 ms from the first line of a frame to its H.264 at 4K60, against 18.5 of the encoder: the lines are
  compared with what the viewer has while they arrive, an eighth of the picture at a time. A frame of a still picture has
  14 bytes, and of a dithered one 5.8 kB, against 35 kB. `ustreamer` uses about a third of a core more, at that input.
- **On a real desktop** (a Mac at 4K60, dithering, 0.1% of the picture changing, 9 s): 507 of 540 frames written by `ustreamer`, all but the first 0.55 s;
  60.0 frames a second and none missing, 4.9 Mbps, 17.8 ms (p95 18.0). 22 of them were compared with the capture: 20 had every value within the 4 levels of
  the noise below, and 2, from the first second, were still being filled in. With a video in 13% of the picture the encoder makes nearly all of them, as above.
- **Exact means the capture's pixels**: 8 bits, and colour at half the resolution (4:2:0). At 4K60, the 1080p picture made of it.
- **Who writes a frame.** The encoder makes the first one, the ones that a viewer asks for and everything while more moves than fits
  in the bit rate. After 0.3 s with less than that, `ustreamer` goes on from the encoder's last frame and replaces what it made by the
  exact pixels, within the bit rate: 1.5 s for a whole picture at 1080p. A frame may take 3 times its share of the bit rate, and
  15 frames' share in a row; then it is the encoder's turn, with a keyframe, because it does not know what the viewers have. When
  that was soon, or a frame begun here had to be given up, the next wait is longer, up to 3 s, so that something that moves by fits
  and starts does not cost a keyframe or a late frame each time.
- **Noise is not a change.** macOS dithers: every pixel moves by a level or so in every frame, by up to 4 after 4K60 is unpacked.
  Sent as it is that would be the whole picture 60 times a second. A macroblock with no pixel off by more than 4 and
  whose mean stays within 1.25 (3.25 for colour) is noise: it was sent exactly once, and then comes back with an eighth of the
  bit rate. On a real desktop the mean of a flat area moves by up to 1 (3 for colour), where the whole area goes from one level to
  the next at once, and goes back some frames later. If the difference stays the same for 30 frames (half a second at 60 fps) it is not noise, and it is sent.
- **A low bit rate stays with the encoder.** The whole picture has to become exact within 10 s of it: 2.5 Mbps at 1080p, 10 at 4K.
- **A lost frame matters more.** Before, a keyframe every half second hid it. The frames of a memory sink now have consecutive
  numbers, and a reader that sees a gap asks for a keyframe, until it comes. Behind the sink, VNC and Direct H.264 have a queue for
  each client, and one that had to leave frames out gets nothing more until a keyframe (`patches/kvmd` 0009). They ask for it when
  the client can take it, and `ustreamer` makes at most two a second for all of them.
- Only streams it knows are continued: CAVLC, one reference frame, 4:2:0, 8 bits. For any other the encoder makes every frame.
- The tests (`patches/ustreamer/test`): `test_exact264.c` writes the changes of a screen, and streams of random sizes, changes and
  encoders, and FFmpeg has to see the same pixels; the numbers of the frames, which FFmpeg does not mind, are checked there.
  `test_exact264flow.c` is who writes each frame. Apple's decoder was checked too, with the device's stream.

## 4K at 60 Hz (patch `0013`, `patches/ustreamer` 0010, `lt86102d`, 2026-12-26)

HDMI 2.0 has a way to send 4K60 in the clock of 4K30: YCbCr 4:2:0, two pixels in each clock. The splitter copies
it to the monitor without knowing. The capture chip takes it for 1920x2160 at 60 in RGB, where G is the brightness of the even
pixels, R of the odd ones and B is Cb in the even lines and Cr in the odd ones, and converts that "RGB" to YCbCr BT.709,
limited range. The conversion can be undone:

- brightness, the mean of each two pixels: `1.1644 (Y - 16) + 0.6299 (V - 128) - 0.1066 (U - 128)`
- colour (Cb or Cr, by the line): `1.1644 (Y - 16) + 2.1124 (U - 128)`

`ustreamer` does it with NEON while the lines arrive, 120 at a time, and makes 1920x1080, 6 ms of one core a frame.
The capture has to be NV16: NV12 would mix the lines of Cb and Cr. The mode is told by its totals (2200x2250, or 2640x2250 at 50 Hz).

That conversion was not always there. The chip's firmware sets it (`0xa050`, `0xa055`, `0xa057`) by the AVI InfoFrame when it
locks, for RGB, 4:2:2 and 4:4:4, and does nothing for 4:2:0. If the InfoFrame has not come yet, it reads zero, which is RGB, and the
picture is right. If it has, the registers stay as they were: `00 00 00` at power-up, no conversion, and the web was green and
magenta until the next lock. The driver now sets the values for RGB (`00 fc 00`) in this mode, before it says there is a
signal and again while it reads the InfoFrame, only when the InfoFrame says 4:2:0, and says so in the log when it had to ("the colour conversion was not set"). The monitor never had this.

The web does not get 3840x2160 at 60 because the encoder takes 22 ms for a frame of it, and there are 16.7. The MPP library's
settings (search range, sub-pixel stages, prediction modes, filters) were tried one by one and together: 21 ms at best.

1080p at 120 Hz has the same clock too. The driver used to refuse anything above 61 frames a second. With a Mac in that mode, in HDR,
the streamer made 1077 frames in 9.0 s and missed 3; a Direct client had each one 13.5 ms after its first line (p95 19.9).

The same clock has a trap: at a change between these modes, or with HDR on or off, the input was gone for less than a second, and the
monitor (an AORUS FO32U2P) went on with the timings of the mode before: "out of range", or black. `lt86102d` now keeps the
monitor's output off for 2 s at least each time it goes off (`MONITOR_OFF_MS`), and the capture chip's not. With it, five
changes in a row (60, 30, 60, 30, HDR on, 60 Hz) all came back.

The EDID offers each one that the monitor takes, and the computer chooses, as with any monitor. With no monitor it offers
1080p120 but not 4K60, which would take the web from 4K to 1080p for nothing.
4K30 stays the preferred mode, but a computer or console may still go to 4K60 by itself (macOS scores it higher).
There the web has 1080p instead of 4K, and there is no HDR: 10 bits in 4:2:0 need 371 MHz, and the most seen through
these chips is 297. For HDR at 60 Hz there is 2560x1440 (241.5 MHz, YCbCr 4:2:2), offered when the monitor lists it.
Not seen yet: 1440p60 through these chips (a Mac hides it when the monitor has 4K), the picture on a monitor at 1080p120, and a console
as the source.

## Front screen touch (2026-12-07)

The front screen's panel and touch are the same chip, a Solomon Systech SPD2010: image over DSI, touch
over I2C (`5-0053`). Two patches of ours:

- **`0008`, new short driver.** It only reads touches (up to 5 fingers, multitouch protocol B). The I2C
  protocol follows Solomon Systech's driver as shipped in GL.iNet's kernel (Copyright 2021 Solomon Systech Ltd.,
  GPL-2.0, close to 6,000 lines), without what it has on top: firmware
  loading, a user register access device, test modes and files read from disk. The touch only
  answers with the panel on. U-Boot turns the panel on before Linux starts (below), so it normally answers
  at the probe; when it does not, the driver retries in the background every half second (every 5 s after
  20 attempts). It only resets the chip when the chip answers.
- **`0009`, panel reset inverted.** The line is active low. GL.iNet declares it active high and inverts the
  logic in its kernel's `panel-simple.c`; Rockchip's driver follows the device tree, and the panel (with
  the touch) was stuck in reset. The device tree keeps the stock polarity, because the vendor's U-Boot sets
  the panel up from it: U-Boot shows its pictures with the line declared active high (seen on the device),
  so that is the value it works with. Declared active low (the first form of this patch) was never tried
  with a boot image U-Boot could read; if its driver follows the flag, as Rockchip's open U-Boot does, the
  panel would end up held in reset. A boolean `reset-gpios-inverted` on the panel tells `panel-simple.c` to
  invert the line instead.

Measured on the device: the touch comes up at boot (`event2`, area 180x454, upright like the panel). Now
that U-Boot leaves the panel on, it is up 7.1 s into the kernel log, before Linux takes the display over
(7.8 s); while U-Boot showed nothing, it came up about 0.9 s after Linux turned the panel on. Turning the
panel off (`fb0/blank`) resets the touch too. So the screen should only go dark through the backlight, to
keep waking up on a touch.

### From U-Boot to Linux

The vendor's U-Boot drives the front screen before Linux: a logo at every start, and the guide while the
reset button is held (how the owner reaches its web recovery). It takes everything from the boot image's
`resource`: our device tree (`rk-kernel.dtb`) and the pictures. Until 2026-12-20 it showed nothing with our
boot image (issue #36), and the hold could not be timed. What it needs, all found on the device that day:

- **The `resource` on a 512-byte block.** U-Boot reads it from the partition by block. `mkimage` placed the
  parts of the boot image one right after the other, the resource started at an odd offset, and U-Boot
  found none: no device tree for the screen, no pictures. `mkimage -B 0x200` (`mkboot-images.sh`) starts
  every part on a block, as in the stock image. This was the cause; the logo showed only after it.
- **The stock values in the nodes it reads**: the panel reset declared active high (`0009`, above) and the
  backlight PWM named `rockchip,rk3576-pwm` (`0011`: the only name of that block in U-Boot's PWM driver, read
  from its binary; Rockchip's current device tree calls it `rockchip,rk3506-pwm`. Linux knows both names,
  with different data for each, and takes the one listed first, so `rk3576-pwm` has to stay last). These
  two went in before the block alignment was found and were not tried one at a time.
- **`logo.bmp` and `logo_kernel.bmp`** (`os/board/rm10/uboot-screens/logo.png`, our mark; `mkboot.py`
  stores it twice, top-down, as the stock image does). U-Boot shows the first and hands the second to
  Linux: it fills `logo,offset` and the rest in `/display-subsystem/route/route-dsi` and the address of
  `/reserved-memory/drm-logo`. Linux then takes the screen over as it is (`rockchip_drm_logo.c`, loader
  protect in the VOP, the DSI host and `panel-simple.c`): no panel reset, no second setup, and the logo
  stays until the front screen app draws (`Freeing drm_logo memory` in the log).

Without `logo_kernel.bmp` Linux finds no picture to continue from and takes its normal path: it resets
the panel and sends its setup again, with the display already running from U-Boot. Seen on the device: the
panel then shows wrong colours (a light background, amber shown pink) and holds ghost images, and the
screen flickers between the logo and the system. Turning the panel off and on from Linux after a start
with the logo is not measured yet ([device-tests.md](device-tests.md)); nothing in the system does it (the
front screen app only uses the backlight).
