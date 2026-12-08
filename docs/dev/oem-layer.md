# OEM layer

The OEM layer is what we cannot rebuild from published source. The exact list, with the category of each
item, is in [config/oem.txt](../../config/oem.txt):

- `permanent`: hardware or chip vendor code, which stays even in our own system (phase 2 onwards);
- `transitional`: a manufacturer application that phases 2 to 4 will replace;
- `development`: a test tool without published source. It does not go into the user image, but it is kept
  to test screen, touch, button, video and audio on the device while we rebuild the applications.

## Where it lives

- `scripts/extract-oem.sh <official-image.img> <output>` extracts the layer from the official image,
  without changing anything, and generates `MANIFEST.sha256`. Running it again on the same image produces
  the same files.
- The extraction of 1.10.3 is kept in a private repository, for the personal use of the device's owner,
  together with the whole official image (attached to a release). The source repository does not hold
  the binaries, but the release images do: the OEM layer is part of the system image (see
  [releases.md](releases.md)).

This way the device stays recoverable, and the system stays buildable, even if the manufacturer takes the
image offline.

## What was measured (firmware 1.10.3, December 2026)

### The published source is not what was built

The image carries in `/etc/manifest` the internal commit used for each component. None of the main
commits is in the source that the manufacturer published:

| Component | Image commit | In the published source? |
| :--- | :--- | :--- |
| kernel-6.1 | `ed492b125f04` (2026-09-10) | No. The published one is 6.1.118, from 2026-09-02; the device runs 6.1.141 |
| buildroot | `771603ddb9` (2026-09-29) | No |
| kvmd | `2d8a03fa` (2026-09-10) | No. The published one goes up to 1.10.0 |
| kvmd-bin | `f734fb6` (2026-11-21) | No. These are the `.pyc` files of 1.10.3, without source |

### Kernel

The hardware description stored in the `boot` partition was compared node by node with the RM10 variants
in the published source. The closest is `rv1126bp-gl-rm10.dts`. What differs:

- the processor frequency and voltage tables (OPP, OTP, PVTPLL). This belongs to the chip, and is in
  Rockchip's public kernel (`rockchip-linux/kernel`, branch `develop-6.1`, version 6.1.172);
- three board details, which we redo by hand: the `gl_hw/capability_data` node (the model and the chips of
  the board) and the enabling of `hwspinlock@21210000` and `iommu@22002000`.

The kernel can therefore be rebuilt with the manufacturer's source for the board, Rockchip's kernel for
the chip and kernel.org for the fixes. The exception is the `rockit` and `kmpp` video modules, which have
no source and go into the OEM layer.

### Who uses the Rockchip libraries

None of the programs that run in normal use (`gl-pion`, `kvmd-media`, `janus`, kvmd) loads the Rockchip
video libraries. They are used by:

- `rkipc`, which kvmd starts in USB camera mode;
- `rkaiq_3A_server` and `rknn_server`, the ISP and NPU services;
- the test and sample programs, which the build removes from the user image (see
  [removed.md](removed.md)) and which the OEM layer keeps in the `development` category.

Video path, measured with streaming on: `ustreamer` reads `/dev/video0` (HDMI capture), encodes to H.264
through the `kmpp` kernel module with the RGA and writes to shared memory
(`/dev/shm/kvmd::ustreamer::h264`), from where `gl-pion` reads it and sends it to the browser over WebRTC.
`kvmd-media` takes no part in the video. The `ustreamer` is the PiKVM one (GPL-3), version 2.46.1, built
by the manufacturer from an unpublished internal commit; that is why it is listed as transitional.

The average load sits around 9 with the device idle because nine Rockit kernel threads (`venc`, `vpss`,
`vvi_thread`, `valloc` and others) are always in state D, which Linux counts in the load. The CPU is more
than 90% idle even when streaming 4K; it is not real consumption.

### Chip firmware

- **Wi-Fi and Bluetooth (AICSemi AIC8800)**: the firmware runs inside the chip, not in Linux. The driver,
  which is open, only hands it to the chip at power-up. As in any Linux distribution, nobody rewrites this.
- **HDMI capture (Lontium LT6911C)**: the firmware also lives inside the chip, and we do not touch it.
  `lt6911c_upgrade` is the maintenance tool (firmware, EDID and HDCP key); it does not run in normal use.
- **HDMI pass-through output (LT86102SXE)**: `lt86102sxe_setup` was rewritten as open code
  ([src/lt86102d](../../src/lt86102d)) and left the OEM layer (tracker #28).

### `oem` partition

It only has factory test media (video, image, audio, a ROM and a test pattern). It is of no use to the
KVM and does not go into the OEM layer.

## Pending items

- The manifest names components that were not found in the rootfs under those names (`clip_match`,
  `ocr-service`, `remote-uvc`, `uMTP-Responder`, `recovery-led-display`, `gl-kvm-bluetooth`). They may be
  in the `recovery` partition or under another name; the whole stored image covers this until they are
  located.
