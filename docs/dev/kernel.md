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
| `0002` | GL.iNet | `lt86102sxe` HDMI splitter (power and cable detection; the closed service that controls the splitter depended on it) |
| `0003` | PiKVM, through GL.iNet | USB gadget: HID wakes the computer. It is Maxim Devaev's PiKVM patch (`linux-rpi-pikvm/1002`). GL.iNet's fork carried a trimmed copy without its author, which we used at first; now it is his original, unchanged, with only the line offsets refreshed. The CD-ROM above 700 MB change was dropped: it only changed the size test and still cut the image at 700 MB; PiKVM's `0007` solves it |
| `0004` | ours | `gpio-regulator`: a regulator with only an enable GPIO failed with `-ENOMEM` (the negative GPIO count became a huge memory request), and this took the HDMI chip down |
| `0005` | ours | HDMI chip through Rockchip's open driver (`lt6911c.c`), with what the RM10 needs (below) |
| `0006` | PiKVM | Virtual media: separate identification for flash drive and CD-ROM (`inquiry_string_cdrom`), which `kvmd-otg` writes; without it the USB gadget does not come up (`pikvm/packages`, `linux-rpi-pikvm/1101`) |
| `0007` | PiKVM | Virtual media: an image larger than a CD becomes a DVD (`linux-rpi-pikvm/1102`) |

The fragment enables the open encoder driver (`ROCKCHIP_MPP_SERVICE`, `RKVENC2`, `JPGENC`) and the
hardware lock (`HWSPINLOCK_ROCKCHIP`). Without the lock, the OTP reader waits until the kernel's 10 s
deadline, the `pvtpll` clock turns on with the power block already off and the chip hangs (`SError`): this
was the crash of the first two boots. The device's kernel has the lock; the source published by GL.iNet
does not enable it.

**How the test runs without risk.** The test kernel goes in the `recovery` partition (the original is
stored off the device) and the Comet reboots into it only once, through the `recovery` reboot mode. Any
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
| Measured input (`0xD283`) | `0x10`: on the RM10 the totals come out wrong and the resolution change interrupt does not arrive | `0x11`, the HDMI input |
| Signal already present at boot | only reads after an interrupt | reads at the end of probe, as after an interrupt (below) |
| Resolution query without signal | returns the last one | `-ENOLINK` |
| Measurement right after a loss | takes part of the last mode and noise as a mode (3840x2160 at 9 Hz, 131070 wide in total) | below 20 frames per second, totals not larger than the picture, or past the chip's limits (pixel clock over 400 MHz): no signal |
| Readings after an interrupt | one, 50 ms after it, taken as the new state | a state (a mode, or no signal) is taken only when two readings in a row agree, both begun 1.5 s or more after the interrupt before them, no more than 3 s apart and with no interrupt between them but the echo of a reading (below); an interrupt starts a series whose readings come every 500 ms until one confirms the state kept, at most 12, and a series that ends unsettled means no signal; nothing is read for 1.5 s after an interrupt, because the firmware is then at work on the picture it has just locked to and reading holds it: eight reads in a row placed between 0.3 s and 1.4 s after the interrupt made the chip lock again or go on with no picture coming out and no interrupt to say so (2 of 7 tries ended with no picture), and from 1.2 s on none of 8 did; an interrupt during a series postpones the next reading by the same 1.5 s and, unless it is an echo, leaves the series four readings at least; a reading postponed six times and still too soon reports no signal, with nothing read, and keeps waiting for the pause, because the chip interrupts no more once it has locked; a reading during which one came neither settles nor is agreed with, and no pixel clock is measured after one; a mode measured or a state taken always gets the readings that finish it; user space hears of a reading only when it changes the state; at 1920x1080 60 Hz the chip, once in a while, locks again some 0.3 s after it is read and interrupts (seen after reads of the meter and of the timings, by hand: 3 of 3 and 5 of 5 with the chip in that state, none after opening its registers alone), and each interrupt asked for a reading, so a frame was lost every 1.8 s without end (13 interrupts and 51 capture errors in 30 s of a still picture); an interrupt within 0.45 s of a reading is taken for its echo (seen 0.3 s after it most of the time, now and then up to 0.6 s, and one missed costs a reading more): with no series under way and a mode kept, the first echo since an interrupt that was not one starts a series, in case it was a change, and the echoes after it ask for nothing (the capture starting again then reads once more), so a change costs one reading more and the loop ends after a reading or two (an echo later than 0.45 s counts as an interrupt, and starts a series of its own); during a series an echo postpones the next reading without adding readings, and two readings agree across it; with that, 60 s of a still 1080p60 picture brought no interrupt |
| What a reading writes to the chip | at every reading, the frequency meter is switched to the pixel clock; the firmware keeps the meter on a clock it watches the input by, and the switch makes the chip lock again and interrupt about one time in three, some 0.7 s later (measured at 3840x2160: 24 of 80 tries with the switch, none of 46 without it) | a reading leaves the meter alone and takes the clock it shows, which tells one mode from another; a mode that does not read as the one kept takes the watched clock for its pixel clock when its frame, porches included, is a standard one (CEA-861 or DMT, 60 frames a second or fewer) at that clock within 0.2%, so the usual modes need no write at all (with more bits a colour the watched clock would be 1.25, 1.5 or 2 times the pixel clock, and only 16 bits a colour makes another standard frame: 1080p30 would read as 1080p60); any other mode has its pixel clock measured once, when two readings agree on it, and the next reading waits 0.9 s, so the chip has interrupted by then if it was going to lock again, and that interrupt brings its own 1.5 s pause before the mode is taken and the capture starts; a signal that comes back in the mode kept is taken with no write at all; the watched clock only has to stay the same while the mode does, so a frame that can be one, with a clock of 10 MHz or more, is a reading whatever that clock shows, and the pixel clock measured for it decides: believed when it makes a mode and fits the watched clock, or comes out the same the second time, and a reading not believed by then counts as no signal until the next series; so a write falls only inside a series, at most twice for a reading and with a reading after it, and a settled series writes nothing; when the chip does not answer where its meter is, the reading is one of no signal and nothing is written; after it interrupts the firmware moves the meter itself for a moment (seen: `0x40` about 0.5 s and `0x1a` about 1 s later), and a reading that finds it moved stops there, reads nothing more and writes nothing; it is not counted against the series, and what the reading before it was owed stays owed (measuring the old way only when three readings in a row of one series find it moved, and putting the meter back where it was found); the other write of a reading, which block the timings are measured on, stays: the firmware already holds that value, writing it raised no interrupt (none of 8), and without it the sync widths read wrong now and then while the chip locks (58, 70 and 72 for 88), so readings did not agree |
| Frame interval | that of the list mode | that of the measured signal |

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

## Front screen touch (2026-12-07)

The front screen's panel and touch are the same chip, a Solomon Systech SPD2010: image over DSI, touch
over I2C (`5-0053`). Two patches of ours:

- **`0008`, new short driver.** It only reads touches (up to 5 fingers, multitouch protocol B). The I2C
  protocol follows Solomon Systech's driver as shipped in GL.iNet's kernel (Copyright 2021 Solomon Systech Ltd.,
  GPL-2.0, close to 6,000 lines), without what it has on top: firmware
  loading, a user register access device, test modes and files read from disk. Since the touch only
  answers with the panel on, and the panel turns on after the probe, the driver retries in the background
  every half second (every 5 s after 20 attempts). It only resets the chip when the chip answers.
- **`0009`, panel reset active low.** GL.iNet declares the panel reset as active high and inverts the
  logic in its kernel's `panel-simple.c`. Rockchip's driver follows the device tree, and the panel (with
  the touch) was stuck in reset. Fixed in the device tree, which now says what the hardware is.

Measured on the device: the touch comes up by itself at boot, about 0.9 s after the panel (`event2`,
area 180x454, upright like the panel). Turning the panel off (`fb0/blank`) resets the touch too. So the
screen should only go dark through the backlight, to keep waking up on a touch.
