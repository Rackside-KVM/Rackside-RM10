# Rackside OS

A cloud-free operating system for the GL.iNet Comet Pro (GL-RM10) KVM over IP, with its source available.

Rackside OS replaces the vendor firmware with a system built from source: the original
[PiKVM](https://github.com/pikvm/kvmd) for keyboard, video and mouse, our own kernel, a touchscreen app
for the front panel and a few pages PiKVM does not have. Nothing on the device talks to a vendor cloud.

> **Status: in development, not for production.** It runs every day on a development unit, but there is
> no installer for owners yet (that is phase 6 of the [roadmap](docs/dev/roadmap.md)). Until then this
> repository is for people who want to follow the work or build it themselves.

## What you get

- **PiKVM, unchanged in spirit**: the PiKVM web interface, video in the browser (H.264 through Janus, up
  to 4K30), keyboard and mouse, virtual media (ISO and disk images), HDMI loop-out privacy.
- **Hardware video encoding** on Rockchip's open MPP library: 4K30 at 20 Mbps with 11% of the CPU.
- **Front screen app**: clock, network status, Wi-Fi setup (on the screen or from your phone with a QR
  code), HDMI input status with a live preview, display and PIN lock, English and Portuguese.
- **Extra pages** in the web interface: Wi-Fi and network, privacy and ports, USB and screen identity,
  and System (firmware, time servers, logs, restart, factory reset).
- **Safe updates**: the device keeps two copies of the system. A new version boots once as a trial and
  stays only if it starts; otherwise the device goes back on its own.
- **Updates from the web or the front screen**: the device checks the project's releases, downloads,
  verifies and installs; a bell in the top bar and an amber light on the screen tell you when there is
  something new.
- **No cloud, no phone-home**: no vendor agents, tunnels, remote terminals or connectivity checks.

The hardware is HDMI 1.4: 4K at 30 frames per second is the maximum, on the capture side and on the
loop-out.

## Trust, not lock-in

Every release image comes with a manifest (version, build, SHA-256) and a post-quantum signature of it
(ML-DSA-65, NIST FIPS 204). The device checks it against the project key built into the system and shows
**Signed** or **Not signed**. An image that is not signed still installs after a clear warning: this is
your device, and the firmware is unofficial. Details in [SECURITY.md](SECURITY.md).

## Using it

| Guide | |
| :--- | :--- |
| [Install](docs/user/install.md) | Where installation stands today |
| [Update](docs/user/update.md) | Updates from the web, from a file, and going back |
| [Recovery](docs/user/recovery.md) | Factory reset, the automatic fallback, and the vendor's recovery mode |

## Building it

Everything is built in containers from pinned sources, so the same commit gives the same image.
The parts that cannot be rebuilt (the Wi-Fi chip firmware, Rockchip's media libraries, the U-Boot
screens) are not in this repository: a build takes them from the vendor image you download yourself. The
release images are complete systems, so they include those vendor files, credited to GL.iNet and
Rockchip.

```sh
scripts/extract-oem.sh glkvm-RM10-1.10.3-1122-1795347044.img oem/   # the vendor files we cannot rebuild
scripts/build-os.sh oem/                                            # the OS image, with Buildroot
```

[CONTRIBUTING.md](CONTRIBUTING.md) covers the repository layout, the build, tests, commits and releases.
The engineering notes are in [docs/dev](docs/dev/README.md).

## Repository layout

| Folder | What is in it |
| :--- | :--- |
| [os](os) | The OS definition: Buildroot external tree with the board, configuration and packages |
| [src](src) | Our programs: the front screen app, the extras service and pages, the HDMI splitter controller |
| [patches](patches) | Our changes to upstream projects (kernel, PiKVM, ustreamer, Janus, Buildroot) |
| [config](config) | The brand, the vendor image we start from, the OEM file list, the release public key |
| [scripts](scripts) | Build, OEM extraction, release signing, source mirrors and archive |
| [docs](docs) | Owner guides (docs/user) and engineering notes (docs/dev) |
| [transition](transition) | Phase 1: the vendor firmware with the cloud removed, built from the vendor image |
| [research](research) | Records of experiments on the device (ATX board, HDMI splitter protocol, first own kernel) |

## Licence

Our own code is source-available under [PolyForm Shield 1.0.0](LICENSES/PolyForm-Shield-1.0.0.md): use
it for anything, at home or in your company, change it and share it, but do not sell it or build a
competing product or service with it. Our changes to PiKVM, the Linux kernel, Janus and Buildroot keep
their GPL licences. [LICENSE.md](LICENSE.md) has the full map, file by file in [REUSE.toml](REUSE.toml).

Each release also publishes the source of every open-source package in the image, with its licence
(Buildroot's legal-info), as the GPL asks.

## Credits

`kvmd` and `ustreamer` come from PiKVM under GPL-3.0; the Linux kernel and Buildroot are GPL-2.0. The kernel uses Rockchip's drivers, the Wi-Fi driver comes from
AICSemi (as packaged by Radxa), and the board support and the OEM layer are credited to GL.iNet and
Rockchip. This project is not affiliated with GL.iNet or PiKVM.
