# Rackside OS for the Comet Pro

An open, cloud-free operating system for the GL.iNet Comet Pro (GL-RM10) KVM over IP.

The goal is a system built entirely from source, on top of the original PiKVM, with no closed vendor
program left in it. The path there is in [docs/roteiro.md](docs/roteiro.md). Detailed engineering notes
in `docs/` are written in Portuguese; this file is the English overview.

> **Status: work in progress, not for production.** Phase 1 (the official firmware without the cloud,
> plus our open HDMI splitter controller) is flashed and running on a development unit. Phases 2 and 3
> (our own system built from source with Buildroot, running the original PiKVM) boot on that unit from a
> test slot, with the vendor system kept intact; they are not yet installed permanently.

## What works today

| Area | What we have | State |
| :--- | :--- | :--- |
| Cloud removal | Transition image: the official firmware with every cloud agent, remote terminal and factory test removed | Flashed on a device, web, Wi-Fi and 4K capture working |
| Reproducible build | `build.sh` turns the vendor's image into ours; same input, same sha256 | Done |
| Kernel | Our own kernel from Rockchip's public source, not the vendor fork | Boots and runs the device (test boot) |
| HDMI capture chip | Rockchip's open LT6911C driver with our fixes, up to 4K30 | Tested on the device |
| HDMI splitter | `lt86102d`, our open controller for the LT86102SXE, replacing the vendor's closed one | In the phase 1 image; fixes the 1080p bug |
| Wi-Fi | The chip maker's public AIC8800 driver, MAC read from the factory partition | Tested on the device |
| Video encoding | PiKVM's `ustreamer` with an H.264 encoder on Rockchip's open MPP library | 4K30 at 20 Mbps with 11% CPU |
| Browser video | PiKVM's Janus plugin with the patched `ustreamer` | Tested in the browser |
| Original PiKVM | `pikvm/kvmd` running on the Comet with three small patches | Tested on the device |
| Own system (phase 2) | Buildroot 2026.02 LTS with systemd, our kernel, Wi-Fi and splitter controller; no vendor program | Boots on the device (test slot), 65 MB of RAM in use |
| PiKVM inside it (phase 3) | `kvmd`, `ustreamer` with MPP, Janus and nginx built from source; web, keyboard, mouse, virtual media and HDMI privacy | Tested on the device; ATX needs the vendor's add-on board |

### Hardware limits

The capture chip (LT6911C) and the splitter (LT86102SXE) are HDMI 1.4 parts: the maximum is 4K at
30 frames per second. 4K60 needs different hardware. The splitter feeds the capture chip and the HDMI
loop-out from the same signal, so a monitor on the loop-out also runs at 4K30 at most.

## What changes compared with the official firmware

### Phase 1 image (available now)

Only the root filesystem changes; bootloader, kernel and recovery stay identical. Removed, each with its
reason in [docs/removidos.md](docs/removidos.md) and exact paths in [config/remover.txt](config/remover.txt):

- **Cloud remote access:** the GoodCloud agent (`gl-cloud`), the AstroWarp tunnel (`gl_aw`), the P2P
  daemon, the remote terminal through vendor servers (`rtty`) and the cloud link monitor.
  `/etc/glinet/gl-cloud.conf` ships with the cloud disabled.
- **Factory tests:** including one that posts the device's MAC and IP addresses to an external webhook,
  and one that talks to an MQTT server on the vendor's network.
- **Rockchip sample and test programs:** 87 files, about 10 MB, that nothing on the system calls.
- **Code execution from the writable area:** `S99custom`, which ran any script in
  `/etc/kvmd/user/scripts/` as root at every boot, and a bench-test autorun.
- **Connectivity checks:** connman no longer contacts an external server to test the connection.

Replaced: the closed HDMI splitter program `lt86102sxe_setup` by our open `lt86102d` (below).

Kept, because the user turns them on by choice or they are part of PiKVM: Tailscale, NetBird, ZeroTier,
Cloudflare Tunnel, the KVM core (`kvmd`, `janus`, `ustreamer`, `nginx`) and local networking. The
vendor's closed web UI, touchscreen app and WebRTC engine still run in this phase.

### Kernel (in testing)

Built from `rockchip-linux/kernel`, branch `develop-6.1` (6.1.172), with the patches in
[patches/kernel](patches/kernel). The vendor's published kernel source turned out not to be the kernel
the device runs, so we compared the two symbol by symbol; see [docs/kernel.md](docs/kernel.md).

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
gives the controlled computer a way into the KVM: see [docs/console-serial.md](docs/console-serial.md).

### HDMI splitter controller

The vendor's closed `lt86102sxe_setup` decided "not 4K" at every start because of a state bug, so the
computer was offered 1080p until someone unplugged and replugged the cable. We recorded its I2C traffic,
documented the protocol ([teste/divisor-hdmi](teste/divisor-hdmi)) and wrote
[`lt86102d`](src/lt86102d/lt86102d.c), a small open replacement:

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

[patches/ustreamer](patches/ustreamer) adds to PiKVM's `ustreamer`: H.264 encoding through Rockchip's
open MPP library (the vendor uses the closed Rockit library), NV12 capture, and reading the resolution
from the capture chip's subdevice. Measured on the device: 4K30 at 20 Mbps, valid H.264, 11% of the CPU.

### PiKVM

[patches/kvmd](patches/kvmd) holds three small patches to run the original `pikvm/kvmd` on the Comet:
library lookup fallback, no Raspberry Pi `vcgencmd`, and the extras page without systemd.

## Roadmap

| Phase | Content |
| :--- | :--- |
| 0 | Understand the device: image format, flashing and recovery (done) |
| 1 | Transition image: official firmware without the cloud (done, on a device) |
| 2 | Our own base system: Buildroot and our kernel, Wi-Fi, splitter controller (boots on a device) |
| 3 | The original PiKVM: `kvmd`, `ustreamer` with our encoder, Janus, nginx (runs on a device) |
| 4 | Extras: Wi-Fi and network settings, updates, VPNs built from source |
| 5 | Our own touchscreen app (C and LVGL) |
| 6 | Release: signed updates, published source and build |

Some parts cannot be rewritten, such as the Wi-Fi chip firmware and Rockchip's video blobs. They form the
OEM layer ([docs/oem.md](docs/oem.md)): the build extracts them from the vendor image each person
downloads, and the project does not redistribute them.

## Building our own system (phases 2 and 3)

Needs `podman`. The OEM layer (Wi-Fi firmware) comes from the official image each person downloads:

```sh
./build.sh oem glkvm-RM10-1.10.3-1122-1795347044.img oem/
scripts/sistema.sh oem/
```

Details, the test boot and what was measured on the device are in [docs/sistema.md](docs/sistema.md).

## Building the transition image

Needs `podman` or `docker`. The build runs in a Linux container pinned by digest. Our own programs are
compiled in the arm64 variant of that container, so on an x86 machine the container runtime needs arm64
emulation (`qemu-user-static`); on an ARM Mac it runs natively. The output is the same either way.

```sh
curl -LO https://fw.gl-inet.com/kvm/rm10/release/glkvm-RM10-1.10.3-1122-1795347044.img
./build.sh glkvm-RM10-1.10.3-1122-1795347044.img out/
```

The script checks the official image's sha256 (in `config/base.env`) and refuses any other file. The
output folder holds the new image, its sha256 and a diff of the file listing for review.

### Why a script and not a ready image

The official image contains closed vendor programs (web UI, touchscreen app, WebRTC engine and others)
that we have no right to redistribute. The script lets each person download the vendor's own image and
publishes only our code, which is short and auditable. Once the system is built from source, the
finished image will be published with its source.

## Vendor source mirrors

The source the vendor publishes is mirrored in private repositories of the organisation
([config/espelhos.txt](config/espelhos.txt)). A weekly workflow syncs them without ever deleting: if
the origin rewrites or deletes history, the old version is kept under `preservado/<date>/`.
`scripts/espelhos-teste.sh` tests that behaviour with local repositories.

## Recovery

If something goes wrong, the device returns to the official image through the vendor's U-Boot recovery
mode: [How to unbrick KVM via U-Boot](https://docs.gl-inet.com/kvm/en/faq/how_to_unbrick_kvm_via_u-boot/).
This project never touches the bootloader or that recovery path.

## Licences and credits

`kvmd` and `ustreamer` come from PiKVM under GPL-3.0; the kernel and Buildroot are GPL-2.0. Changes to
code from those projects keep the original licence. The kernel uses drivers from Rockchip, the Wi-Fi
driver comes from AICSemi (as packaged by Radxa), and the board support and OEM layer are credited to
GL.iNet and Rockchip.
