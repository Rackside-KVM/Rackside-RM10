# Engineering overview

How Rackside OS differs from the vendor firmware, part by part. The owner-facing summary is the
[README](../../README.md); the notes below go deeper.

| Note | About |
| :--- | :--- |
| [roadmap.md](roadmap.md) | Phases, what is done and what is next |
| [system.md](system.md) | The OS: Buildroot, boot, the two system copies, updates, measurements |
| [kernel.md](kernel.md) | Our kernel and how it was compared with the vendor's |
| [oem-layer.md](oem-layer.md) | The vendor files we cannot rebuild, and why each one stays |
| [front-screen.md](front-screen.md) | The front touchscreen app |
| [phase4.md](phase4.md) | The extras service and pages (network, privacy, system, updates) |
| [serial-console.md](serial-console.md) | The opt-in serial console over USB |
| [releases.md](releases.md) | Versions, release signing and updates |
| [parity.md](parity.md) | Feature parity with the vendor firmware |
| [removed.md](removed.md) | What the transition image removes, with the reason for each |
| [device-tests.md](device-tests.md) | Tests that need the device in hand |

## What changes compared with the official firmware

### Phase 1 image (available now)

Only the root filesystem changes; bootloader, kernel and recovery stay identical. Removed, each with its
reason in [docs/removidos.md](removed.md) and exact paths in [config/remover.txt](../../transition/remove.txt):

- **Cloud remote access:** the GoodCloud agent (`gl-cloud`), the AstroWarp tunnel (`gl_aw`), the P2P
  daemon, the remote terminal through vendor servers (`rtty`) and the cloud link monitor.
  `/etc/glinet/gl-cloud.conf` ships with the cloud disabled.
- **Factory tests:** including one that posts the device's MAC and IP addresses to an external webhook,
  and one that talks to an MQTT server on the vendor's network.
- **Rockchip sample and test programs:** 87 files, about 10 MB, that nothing on the system calls.
- **Code execution from the writable area:** `S99custom`, which ran any script in
  `/etc/kvmd/user/scripts/` as root at every boot, and a bench-test autorun.
- **Connectivity checks:** connman no longer contacts an external server to test the connection.

Replaced: the closed HDMI splitter program `lt86102sxe_setup` by our own `lt86102d` (below).

Kept, because the user turns them on by choice or they are part of PiKVM: Tailscale, NetBird, ZeroTier,
Cloudflare Tunnel, the KVM core (`kvmd`, `janus`, `ustreamer`, `nginx`) and local networking. The
vendor's closed web UI, touchscreen app and WebRTC engine still run in this phase.

### Kernel (in testing)

Built from `rockchip-linux/kernel`, branch `develop-6.1` (6.1.172), with the patches in
[patches/kernel](../../patches/kernel). The vendor's published kernel source turned out not to be the kernel
the device runs, so we compared the two symbol by symbol; see [docs/kernel.md](kernel.md).

| Patch | Origin | What it does |
| :--- | :--- | :--- |
| `0001` | Vendor fork, reviewed | RM10 board: device trees, defconfig, voltage limits and pins |
| `0002` | Vendor fork, reviewed | Kernel side of the HDMI splitter (power, cable detect) |
| `0003` | Vendor fork, reviewed | USB gadget: keyboard and mouse wake the computer |
| `0004` | Ours | `gpio-regulator`: a regulator with only an enable GPIO failed and took the HDMI chip down |
| `0005` | Ours | Rockchip's open LT6911C driver on the RM10: up to 3840x2160, power supplies, reads the HDMI receiver (the stock driver measured the wrong block), picks up a signal already present at boot |
| `0006`, `0007` | PiKVM's kernel, unchanged | Virtual media: separate flash and CD-ROM identification (needed by `kvmd-otg`), DVD for images larger than a CD |

The vendor's rewrite of the capture chip driver and an unused HDMI chip driver are no longer included.
Also removed: the cloud identity tokens in the device tree, and `/dev/crypto`, which the vendor kernel
leaves writable by every user and nothing uses.

A serial console over the KVM's USB cable is supported but **off by default and opt-in**, because it
gives the controlled computer a way into the KVM: see [docs/console-serial.md](serial-console.md).

### HDMI splitter controller

The vendor's closed `lt86102sxe_setup` decided "not 4K" at every start because of a state bug, so the
computer was offered 1080p until someone unplugged and replugged the cable. We recorded its I2C traffic,
documented the protocol ([research/hdmi-splitter](../../research/hdmi-splitter)) and wrote
[`lt86102d`](../../src/lt86102d/lt86102d.c), a small replacement with its source published:

- The computer gets the capture chip's own EDID. 4K30 stays when there is no monitor on the loop-out or
  the monitor accepts 4K30; otherwise the EDID is limited to 1080p so the monitor always gets a picture.
- The EDID is rewritten only when it changes, so the computer's screen does not blink for nothing.
- Same receiver equaliser tuning and output switching as the vendor program, without its race between
  threads.
- Keeps the interface the KVM services use: privacy signals (`SIGUSR1`, `SIGUSR2`) and the `hdmi_out`
  status.

It starts in 4K30 with no replugging. The phase 1 image ships it as `/usr/sbin/lt86102d`, with the old
name as a link so the init script, `kvmd` and `webrtc_client` keep finding it.

### Wi-Fi

The vendor's AIC8800 driver is an older copy of the chip maker's public driver plus one change: reading
the MAC address from a file created by its `gl-hw-info` module. We use the public driver (same version
6.4.3.0, newer revision) with a one-line build fix, and a boot script that reads the MAC from the
factory partition. `gl-hw-info` stays until phase 2, because the vendor's network manager (`repeater`,
which stores Wi-Fi passwords) depends on it; it leaves together with that program.

### Video

[patches/ustreamer](../../patches/ustreamer) adds to PiKVM's `ustreamer`: H.264 encoding through Rockchip's
open MPP library (the vendor uses the closed Rockit library), NV12 capture, and reading the resolution
from the capture chip's subdevice. Measured on the device: 4K30 at 20 Mbps, valid H.264, 11% of the CPU.

### PiKVM

[patches/kvmd](../../patches/kvmd) holds small patches to run the original `pikvm/kvmd` on the Comet; each one is listed in
[patches/README.md](../../patches/README.md).
