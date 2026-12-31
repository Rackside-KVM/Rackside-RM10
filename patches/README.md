# Patches

Rackside OS uses the original PiKVM and Rockchip's public kernel, and keeps here only what the Comet
needs and they do not have. Each folder is named after the project it comes from; each section says
which commit the patches were made on top of.

## ustreamer

`0001-rockchip-mpp-nv12-subdev.patch`, on `pikvm/ustreamer` `922590b` (6.67, 2026-12-06). It does three
things, which may still become separate patches (for the contribution to PiKVM):

- **H.264 encoder through Rockchip's open MPP** (`rockchip-linux/mpp`), chosen with
  `--h264-m2m-device=mpp` and built with `MK_WITH_MPP=1`. The frame goes from the capture to the encoder
  by DMA, with no copy, when the frame holds all of its NV12 size (`stride * (height + (height + 1) / 2)`,
  which counts the chroma of an odd height up); a shorter one is copied (and logged once) instead of being
  handed to the encoder, which would read past what the driver filled.
- **NV12 format**, which the Comet's HDMI capture delivers: in the capture, in the CPU JPEG (screenshots
  and MJPEG mode) and in the alignment calculation.
- **`--subdev`**: reads the resolution and rate of the HDMI chip from the subdevice format, for chips that
  do not answer `QUERY_DV_TIMINGS` (the Comet's LT6911C), and checks the format once per second, because
  the chip does not signal the change and keeps the old mode while there is no signal.

`0002-mpp-encode-the-no-signal-frame.patch`, on top of 0001: while there is no signal, the stream draws its
"NO LIVE VIDEO" frame as RGB24 once a second; the MPP encoder now converts it to NV12, so WebRTC viewers see
it instead of no picture at all (issue #1, reported by @wstock).

Measured on the device on 2026-12-06, with HDMI at 3840x2160 at 30 frames:

| Measure | Result |
| :--- | :--- |
| Frames | 300 in 10 s (30 per second) |
| Rate | 20 Mbps, as requested |
| Stream | H.264 Constrained Baseline, level 5.1, valid in ffprobe |
| CPU | 44% of one core (11% of the total) |

Build used for the test: `debian:trixie-slim` arm64 container (same glibc 2.41 as the device), with the
`rockchip-linux/mpp` headers and linked to the image's own `librockchip_mpp`.

### With Janus, in the browser (2026-12-06)

Janus and the vendor image's `kvmd-media` read the shared memory at version 8 (the vendor's `ustreamer`
6.37); PiKVM 6.67 uses version 11. For the test, the `janus/` plugin from the same `ustreamer` commit was
built against the Janus 1.3.1 headers (the device's version), with no code change, and the device's kvmd
and `kvmd-janus` were pointed to the new binaries through `override.yaml`.

Result in the PiKVM web (port 8888), WebRTC H.264 mode: 4K30 video, `ustreamer` at 9% of one core and
Janus at 10%. With kvmd's default, 2 Mbps, the image was more compressed and the delay seemed larger than
on the vendor's web; with 20 Mbps (the rate the vendor uses at 4K), the user rated both as equal to the
vendor's. The Rackside OS default at 4K should be 20 Mbps.

### Resolution change and JPEG (2026-12-06)

With `--dv-timings --subdev=/dev/v4l-subdev5`, switching the output of the Mac connected to the Comet
between 4K30 and 1080p60 for real (not macOS scaling):

| Change | Back in | After |
| :--- | :--- | :--- |
| 4K30 → 1080p60 | about 1 s | 60 frames per second captured and encoded in H.264 |
| 1080p60 → 4K30 | about 2 s | 30 frames per second at 4K |

Screenshot (`/snapshot`) from NV12: 3840x2160 JPEG with the right colours, in 0.06 to 0.3 s.
MJPEG mode at 4K: about 12 frames per second with 4 workers on the CPU.

The `/dev/v4l-subdev5` path comes from the device tree order; the right way is to find the subdevice by
name (`lt6911c`) when the system is assembled.

- While the test runs, the vendor's web (443) has no video: `gl-pion` and `kvmd-media` only read
  version 8.

### Signal lost in mid-stream (2026-12-10)

`0003-subdev-notice-signal-loss.patch`, on top of 0001: the LT6911C keeps its last format after the signal
goes, so `--subdev` reopened the capture with the old mode at every timeout and never said "no signal";
viewers kept the last picture. The driver still says so through `QUERY_DV_TIMINGS` on its subdevice
(`ENOLINK`), and `--subdev` now asks that when it opens the capture and once a second while capturing.
The kernel side is in `0005`: right after a loss the chip can read part of the last mode and noise for the
rest (seen on the device: 3840x2160 with a total width of 131070 at 9 frames per second), which the driver
now takes as no signal; it takes a mode, or no signal, only when two readings in a row agree. A mode with
no standard and an odd width or height is not taken, and `VIDIOC_SUBDEV_S_DV_TIMINGS` from user space only
accepts the timings the chip detects (`ERANGE` otherwise), where Rockchip's driver took anything up to
10000x10000. Reported by
wstock in #8.

### Room for a 4K keyframe (2026-12-10)

`0004-memsink-room-for-a-4k-h264-keyframe.patch`: the H.264 sink held 2 MiB, and a 4K keyframe from the
MPP encoder can pass that (2.2 to 2.7 MiB on a detailed desktop). A frame too big for the sink is dropped,
so after a glitch the browser kept asking for keyframes that never came. The sink now holds 8 MiB; the
size comes from one function that ustreamer, the Janus plugin and the Python module share.

### How to wake the computer, on the no-signal frame (2026-12-10)

`0005-no-signal-frame-says-how-to-wake.patch`: the no-signal frame listed "video suspended" and "cable
problems". On a KVM the usual reason is a computer that put its display to sleep, which the viewer fixes
from the same page, so the frame now says to press a key or move the mouse, and then to check the power
and the HDMI cable. English only, like the rest of the PiKVM pages. Every line is 22 characters or fewer
(the title's width), so the text keeps its size.

### The capture opens as soon as the signal is back (2026-12-10)

`0006-open-the-capture-as-soon-as-the-signal-is-back.patch`, on top of 0003: with no signal the stream
tried to open the capture again once a second, so a returning signal waited up to a second more (1.2 s
measured on the Comet, between the driver taking the mode and the capture starting). With `--subdev` the
wait now also asks the subdevice every 100 ms whether it has a signal; the driver answers from what it
already knows, without touching the chip.

### A small picture for the front screen, with no JPEG (2026-12-13)

`0007-preview-sink.patch`, on top of 0001: the front screen's preview took `/snapshot` twice a second, and
each one has the CPU encode a 3840x2160 NV12 frame to a JPEG of about 490 kB, then the app decoded it:
ustreamer used about 180% of a core for 2 frames a second, and a faster rate made it worse. With
`--preview-sink=PATH` ustreamer writes the picture itself: a file (in `/run/rm10-preview`, a folder of its own: not `/dev/shm`, not `/run/kvmd`) in a format of its own
(`src/ustreamer/preview.h`, the same table is in `docs/dev/front-screen.md`), a 64 byte header with a
seqlock and the frame in XRGB8888 (`--preview-size`, 320x180 by default, the source's aspect ratio kept,
black around; `--preview-fps`, at most 15 by default; `--preview-sink-mode`, 0640 by default).

- It is made only while a client has written its time in the last 2 s in a file of its own (`--preview-client-file`, which has to be a regular file of `--preview-client-user`, read with `pread`). Then it
  counts as a client for the stream, so the capture runs at full rate; without one the preview thread only
  lets the frames go.
- Each output pixel is the mean of 4x4 luma samples and 2x2 chroma samples of its block of the source
  (24 byte samples, read as 6 copies of 16 bytes, 346 k loads for a 4K frame: the capture buffer is probably
  uncached memory, where each load is slow), with the colours of the CPU encoder's NV12 (libjpeg's JFIF), so
  text does not shimmer and the colours are the web's. The picture is made in a private buffer and copied
  into the file inside the seqlock.
- The "NO LIVE VIDEO" frame is written too, with `online` = 0. The app falls back to `/snapshot` when the
  file or its frames are missing for 5 s (an older ustreamer).
- Not a memsink: its own small format, so the app does not need ustreamer's headers.

Measured on the device at 4K30 (NV12, 3840x2160), ustreamer's CPU in % of one core:

| | Frames/s on the screen | ustreamer |
| :--- | :--- | :--- |
| Stream open, no preview | | 6% |
| Before: `/snapshot` JPEG every 500 ms | 2 | 179% |
| This sink, 320x180 | 14.2 | 48% |

It drops back to 6% within 2 s of the screen leaving the preview.

### The group of the video memory sinks (2026-12-13)

`0008-memsink-sink-group.patch`, on top of 0007: ustreamer makes the JPEG, RAW and H.264 sinks with the group of
its process, which is `kvmd`, and the web server is in that group (for kvmd's sockets). `--sink-group=NAME`
sets the group of the sinks right after `shm_open` (`fchown`, so also for an object an earlier run left).
The process must be a member, or the sink is not made. The image passes `--sink-group=kvmd-media-read`
(`main.yaml`). Checked in a container as a user in a second group: the sink gets that group, and a group the
user is not in is refused.

### Encoding while the frame arrives, and 4K60 (2026-12-26)

`0009-encode-while-the-frame-arrives.patch` starts the encoder so that it ends 1 ms after the last line of the
frame arrives, with the driver giving the buffer at line 64 (`wait_line`, set at boot by
`usr/lib/tmpfiles.d/60-capture.conf`). A mark in the last line of each buffer says whether the frame is whole, and
a frame the encoder got ahead of is encoded again. `0010-4k60-in-420.patch`, on top of it, makes 1080p60 out of 4K60 in YCbCr
4:2:0. `0011-queue-is-empty.patch` is a bug of upstream's: the threads that want the newest frame took the oldest. How they work and the numbers: [docs/dev/kernel.md](../docs/dev/kernel.md). Test: `ustreamer/test/test_packed420.c`
(on arm64 it also compares the NEON half with the plain arithmetic, `WITH_SCALAR`) and `ustreamer/test/test_whole.c`
(the marks, only on arm64). The CI has an arm64 job for them.

### Exact pixels while little moves (2026-12-26)

`0012-memsink-tell-a-missed-frame.patch`: a reader of a memory sink knows when it missed a frame, and asks for a keyframe.
`0013-exact-pixels-while-little-moves.patch` (`--h264-exact`): while little of the picture changes, ustreamer writes the H.264 frames
itself, with the pixels as they are. How and the numbers: [docs/dev/kernel.md](../docs/dev/kernel.md). Test:
`ustreamer/test/test_exact264.c`, whose streams FFmpeg has to decode to the same pixels, `test_exact264flow.c` (who writes each
frame) and `test_memsink_gap.c`.

### H.265 (2026-12-30)

`0014-h265-sink.patch` (`--h265-sink`): a second MPP encoder, H.265 Main, with a memory sink and a thread of its own and the
bitrate and GOP of H.264. It encodes only while the sink has a client. `--h264-exact` does not apply to it. Run on a
Comet PoE, not yet on a Comet Pro.

`0015-janus-h265.patch` (`video.h265_sink` in the plugin's settings): the Janus plugin sends the H.265 sink to the clients that ask
for it. Each codec has its own ring, threads and keyframe requests. Test: `ustreamer/test/test_rtpv.c` puts the RTP packets together
again and compares the NALUs, in both codecs.

## kvmd

On `pikvm/kvmd` `8cde212d` (4.242, 2026-12-06), one patch per topic, generated with `git format-patch`:

| Patch | What it does |
| :--- | :--- |
| `0001` | Uses the library's default name (`libc.so.6`, `libxkbcommon.so.0`) when `find_library()` fails: the Comet has no `ldconfig`, `gcc` or `ld` |
| `0002` | Accepts `kvmd/info/hw/vcgencmd_cmd: []`, because `vcgencmd` only exists on the Raspberry Pi |
| `0003` | Lists the extras without systemd; without it, an installed extra's daemon is shown as stopped |
| `0004` | Reconnects the USB when the attached image is of another type (CD or flash drive): the computer only reads the type on connect |
| `0007` | Loads `share/js/hdr.js` (from `rm10-extras`) on the KVM page: the "HDR input" switch under Video mode, and the picture redrawn on the browser's GPU (HDR, or converted to SDR) |
| `0008` | Direct H.264 on the web shows the newest frame when two come between refreshes of the screen; it showed the older one |
| `0009` | A viewer that missed an H.264 frame (VNC, Direct H.264) waits for a keyframe; its picture stayed wrong until one came by chance |
| `0010` | Direct H.265: offers ustreamer's H.265 sink (0014) to the browsers that can decode it; H.264 stays the default |
| `0011` | The login check takes a request of any size and does not read its body, so a system image can be uploaded through it |
| `0012` | WebRTC H.265: the same sink through the Janus plugin (ustreamer's 0015), for the browsers that can receive it |

The original kvmd asks for Python 3.14 and uses features from 3.13 on: it does not run on the vendor
image's Python 3.12. The system assembly (phase 4) needs Python 3.14.

### On the device (2026-12-06)

Test beside the vendor's system, without touching it: kvmd 4.242 runs from `/userdata/rackside-test`
with a standalone Python 3.14 (`python-build-standalone`) and kvmd's libraries, and the original web
comes up on its own nginx on port 8889. The vendor's kvmd stays stopped during the test.

It worked: login with the vendor web's password (the same `htpasswd`), H.264 WebRTC video at 4K through
`ustreamer` with MPP, USB keyboard and mouse (the vendor's gadget has the same HID reports as PiKVM with
horizontal wheel) and the terminal (the `kvmd-webterm` 0.53 extra, from `pikvm/packages`). The Rackside
app, entering through the vendor's port 443, also worked with video, keyboard and mouse, because that
nginx forwards to the same sockets: the app already talks to the original kvmd with no change.

Not yet: virtual media (PiKVM expects the `kvmd` USB gadget and the vendor mounts `rockchip`), ATX, the
log page (PiKVM reads the systemd journal; the test uses a substitute that only warns of its absence).

**Security.** The original kvmd gives passwordless access to whoever connects as `root` through the UNIX
socket (`kvmd/auth/usc/kvmd_users`). If nginx runs as `root`, as on the vendor's system, every web
request gets in without login. In the test this happened for a few minutes on the local network, until it
was noticed and turned off with `kvmd_users: []`. In the assembled system, nginx must run with its own
user, as on PiKVM, or this option must stay empty.

## kernel

On `rockchip-linux/kernel` `develop-6.1` `77168c8d5` (Linux 6.1.172), applied in order with `git apply`,
plus the `rm10.config` fragment over `rv1126bp_gl_rm10_defconfig`. Two patches carry the board's hardware
(its device tree, the HDMI splitter driver), eight are ours (`0004`, `gpio-regulator`; `0005`, HDMI chip through
Rockchip's open driver; `0008`, front screen touch; `0009`, front screen panel reset; `0010`, the colours the HDMI source says it sends, to tell HDR input; `0011`, the stock name of the backlight PWM, for the vendor U-Boot; `0012`, no capture buffer given away while it is written, or before; `0013`, 1080p120 and 4K60 in 4:2:0) and three are Maxim Devaev's, from
PiKVM's kernel (`pikvm/packages`, `packages/linux-rpi-pikvm`): `0006` and `0007`, virtual media (commit
`f8291808`, unchanged), and `0003`, keyboard and mouse wake the computer (`1002`, unchanged, offsets refreshed for this kernel).
`0008` is a new, short driver for the SPD2010: it follows the I2C protocol of Solomon
Systech's driver (Copyright 2021 Solomon Systech Ltd., GPL-2.0), without the firmware loading, the user register access and the test modes. `0009`
inverts the panel reset in `panel-simple.c` when the panel has `reset-gpios-inverted`: the line is active low, the
stock device tree declares it active high and inverts the logic in a modified `panel-simple.c`, and with Rockchip's
driver the panel and the touch (the same chip) stayed stuck in reset. The device tree keeps the stock polarity because
the vendor's U-Boot sets the panel up from it, and shows its pictures with that value. What each one does and the test on the device are in
[docs/dev/kernel.md](../docs/dev/kernel.md).

## aic8800

Wi-Fi driver (AIC8800D80 over SDIO), from AICSemi's public source: `radxa-pkg/aic8800`, commit
`5562c25`, folder `src/SDIO/driver_fw/driver/aic8800`, version 6.4.3.0. Built outside the kernel tree with:

```sh
make -C <kernel output> M=<driver folder> CONFIG_PLATFORM_ROCKCHIP2=y CONFIG_PLATFORM_UBUNTU=n \
    CONFIG_AIC_WLAN_SUPPORT=m CONFIG_AIC8800_WLAN_SUPPORT=m CONFIG_AIC8800_BTLPM_SUPPORT=m modules
```

The patch paths start at the root of the source repository, as Buildroot applies them
(`BR2_GLOBAL_PATCH_DIR` points to `patches/`). The package (`os/package/aic8800`) builds with
`CONFIG_AIC_FW_PATH="/lib/firmware/aic8800D80"`.

`0001-linux-without-android.patch` removes `ANDROID_PLATFORM`, which picks Android's cfg80211 API and does not
build on a plain Linux kernel. The MAC comes from
[scripts/device/wifi-mac.sh](../scripts/device/wifi-mac.sh), which reads the factory partition. The chip
firmware comes from the OEM layer. Tested on the device on 2026-12-06 and 07 (connects by itself, right
MAC).

## rtw88

Driver for USB Wi-Fi adapters with Realtek's RTL8812BU/RTL8822BU chip, from `lwfinger/rtw88`, commit
`f1dd7c3`: Linux 6.1 has rtw88 without its USB part. `0001-usb-8822b-only.patch` builds only the modules these
adapters need, without LEDs (the kernel has no LED class) and debugfs. The firmware comes from
`linux-firmware`. Tested on a Comet PoE with an ASUS adapter (`0b05:184c`), on 2.4 GHz.

## janus-gateway

`0001-js-module-and-ice-servers.patch` is `0001-js.patch` from PiKVM's `janus-gateway-pikvm` package
(`pikvm/packages`, commit `307448b`), unchanged: `janus.js` becomes an ES module (kvmd's web imports it)
and accepts the ICE servers as a function. The `os/package/pikvm-janus` package builds Janus at the same
commit (`53b4173`, 1.4.2) and with the same options as PiKVM, and puts beside it the `adapter.js` of
version 9.0.6 of `webrtcHacks/adapter` (PiKVM downloads `adapter-latest.js` with no pinned version).

## buildroot

Fixes in Buildroot 2026.02.3 itself, applied by `scripts/build-os.sh` over the clean version before each
build. Each one is the change Buildroot would make; it leaves here when a newer 2026.02 release brings it.
The nginx bump matches Buildroot master's commit `558d20a57e` (Peter Korsgaard), which starts from 1.30.7.

| Patch | What it does |
| :--- | :--- |
| `0001` | nginx 1.30.2 to 1.30.8: 1.30.2 has six open security advisories on nginx.org (fixed in 1.30.7 and 1.30.8). File signature checked with Sergey Kandaurov's key published on nginx.org |

## python-yarl and python-propcache

The build backend of both (aio-libs) copies the source to `/tmp/.tmp-<name>-pep517-<random>` and builds
there, and the C generated by Cython keeps that path: two builds of the same commit gave different
binaries (the reproducibility proof found only these two files). The `0001` of each builds in the source
itself, which Buildroot always extracts clean.
