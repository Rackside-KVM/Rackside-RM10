# What changed, in depth

This note walks through every part of the device, from the boot chain to the web page. For each part it
covers four things: what GL.iNet's firmware does, what was wrong with it, what Rackside OS does instead,
and how that was done and checked on the device. The one-table summary is in the
[engineering overview](README.md#what-changed-compared-with-the-factory-firmware-and-how). The notes
linked from each section hold the full measurements.

The reference is GL.iNet's firmware `glkvm-RM10-1.10.3` (`RK_VERSION=V1.10.3 release1`, Buildroot
2024.02, Python 3.12, built on 2026-11-22). Its image file's SHA-256 is in [removed.md](removed.md).

## How the work was done

- **Read before replacing.** The vendor image was unpacked and read file by file: init scripts,
  binaries, the kvmd bytecode and the strings of the closed web app. The kernel was compared symbol by
  symbol with the source GL.iNet publishes. Every claim below about the factory firmware comes from that
  image or from the device running it.
- **Rebuild from public source.** Every part was rebuilt from upstream (Rockchip, PiKVM, the chip makers,
  Buildroot), plus small patches kept in [patches/](../../patches). A part was replaced only when the
  replacement did everything the original did, minus the cloud ([parity.md](parity.md)).
- **Measure on the device.** Each change ran on a development Comet and was measured against the
  vendor's version on the same unit: video sessions, CPU, memory, boot time, what goes out to the
  network. The device tests still open are in [device-tests.md](device-tests.md).
- **Never touch what cannot be undone.** U-Boot and its recovery mode were never written, so any Comet
  can always go back to GL.iNet's firmware.

## 1. Boot chain and partitions

**Factory.** U-Boot loads the kernel from `boot` and mounts the GL.iNet system from `rootfs`. Updates
replace `rootfs` in place, and a bad one is fixed through U-Boot's web recovery.

**Rackside OS.** U-Boot and the `recovery` partition stay exactly as GL.iNet made them. Only `boot`
changes. It now holds our kernel, our device tree, our initramfs and the pictures U-Boot shows (a logo at
every start, the guide while the reset button is held). Those pictures are drawn by
`os/board/rm10/uboot-screens/draw.py`, under the file names the vendor's U-Boot looks for.

The system itself is not in a partition. It is a squashfs image in `/userdata/system/os`, in two copies
(`a.squashfs`, `b.squashfs`). The initramfs `/init` ([os/package/initramfs-init](../../os/package/initramfs-init))
reads `os/state`, picks a copy, mounts it read-only with a writable layer in memory and hands over to
systemd. Everything that must survive a reboot (passwords, Wi-Fi, keys, settings) lives under
`/userdata/system`. The rest returns to the image state at every boot.

**Why.** Two copies make updates safe (section 13). Leaving U-Boot and `recovery` alone keeps the way
back to GL.iNet's firmware: its web recovery still writes a stock image, as on any unit. A short-lived
design put our development kernel in `recovery`. It was reverted on 2026-12-08, because the vendor's web
recovery needs the vendor's `recovery` partition to work.

Details: [system.md](system.md#boot).

## 2. Kernel

**Factory.** A GL.iNet fork of Rockchip's kernel, Linux 6.1.141. The source GL.iNet publishes
(`gl-inet/kernel-6.1`) is 6.1.118, two commits with no history. It is not the kernel the device runs, so
the shipped kernel cannot be audited from its source. The video encoder driver ships as `kmpp.ko`, a
module with no source.

**What was wrong**, found by comparing the device's `/proc/kallsyms` with the published tree:

- the encoder driver was closed, though Rockchip's public kernel has the same driver, open
  (`drivers/video/rockchip/mpp`). GL.iNet simply did not enable it;
- the capture driver failed to reopen video. Of five back-to-back sessions, 1 received frames; the other
  4 got the right format and no frames. Opening `/dev/video0` directly with `v4l2-ctl` crashed the
  kernel (null pointer in `rkcif_queue_setup`), a bug Rockchip had already fixed upstream;
- `/dev/crypto` was writable by every user (`crw-rw-rw-`), and nothing in the image used it;
- the device tree carried five `*_token` nodes, pointers to the device's cloud identity on partition 9.

**Rackside OS.** Rockchip's public `develop-6.1` (Linux 6.1.172), with 11 patches and a config fragment
([patches/kernel](../../patches/kernel)):

| Patch | From | What it does |
| :--- | :--- | :--- |
| `0001` | GL.iNet, reviewed | RM10 board: device trees (on Rockchip's, with Rockchip's copyright), defconfig, voltage limits and pins |
| `0002` | GL.iNet, reviewed | HDMI splitter power and cable detection |
| `0003` | PiKVM (Maxim Devaev), unchanged | USB gadget: keyboard and mouse wake the computer. We first used GL.iNet's trimmed copy, which carried no author; it is now his original patch |
| `0004` | Ours | `gpio-regulator` with only an enable GPIO failed with `-ENOMEM` and took the HDMI chip down |
| `0005` | Ours | HDMI capture through Rockchip's open LT6911C driver (section 3) |
| `0006`, `0007` | PiKVM, unchanged | Virtual media: separate flash and CD-ROM identity, DVD for large images |
| `0008` | Ours | Front screen touch: a short SPD2010 driver that only reads touches, following the I2C protocol of Solomon Systech's driver |
| `0009` | Ours | Front screen panel reset inverted in the driver (`reset-gpios-inverted`); the device tree keeps the stock polarity for U-Boot |
| `0010` | Ours | HDMI chip: the colours the source says it sends, to tell HDR input |
| `0011` | Ours | Front screen backlight PWM also under its stock name, for the vendor U-Boot |

GL.iNet's tree was reviewed in full: 304 files against the Rockchip commit it started from. Each new line
was searched for addresses, URLs, passwords, socket opens and calls to user programs, and nothing
unexpected turned up. What came in is listed above. What stayed out: their copy of the Wi-Fi driver
(section 5), their rewrite of the capture driver, an HDMI chip the RM10 does not have, the boot logos,
and the multi-gateway routing patches.

The config enables what the device's kernel really had (zram, IPv6 firewall, traffic control, USB serial
and modem). It turns on the open encoder (`ROCKCHIP_MPP_SERVICE`), and it turns off
`CONFIG_CRYPTO_DEV_ROCKCHIP_DEV` and every `CONFIG_GL_*` option. The `*_token` and `gl_hw` nodes left the
device tree.

**How it was tested.** The first test kernels booted from `recovery` once, through the `recovery` reboot
mode, so any later reboot returned to GL.iNet's kernel. `panic=10` and a 10-minute timer covered a hang.
The first two boots crashed (`SError`). The cause: the hardware spinlock was missing
(`HWSPINLOCK_ROCKCHIP`), so the OTP reader timed out and powered a clock with its power domain already
off. The device's kernel has that lock; the published source does not enable it.

**Result**, same unit, same Mac at 3840x2160 30 Hz:

| | GL.iNet kernel | Ours |
| :--- | :--- | :--- |
| Sessions with video, of 5 | 1 | 5 |
| `ustreamer` CPU | 37 to 38% of a core | 8 to 10% of a core |
| First frame | 0.2 to 0.3 s | 0.3 to 0.45 s |

Details: [kernel.md](kernel.md).

## 3. HDMI capture chip

**Factory.** The LT6911C chip is driven by GL.iNet's `lt6911uxc.c`, about 4,000 lines derived from
Rockchip's open driver for the same chip.

**Rackside OS.** Rockchip's own `drivers/media/i2c/lt6911c.c`, with patch `0005`:

| | Rockchip's driver as shipped | With `0005` |
| :--- | :--- | :--- |
| Resolutions | fixed list up to 1920x1080 | any size from 640x480 to 3840x2160 |
| Chip power supplies | never turned on | turned on at probe |
| Measured input | block `0x10`: wrong totals on the RM10, no resolution-change interrupt | block `0x11`, the HDMI input |
| Signal present at boot | read only after an interrupt | read once at the end of probe |
| No signal | returns the last mode | `-ENOLINK` |

4K30 is the chip's ceiling (HDMI 1.4), and 4K60 in 4:2:0, with the same clock, since 2026-12-26 ([kernel.md](kernel.md)). Tested: 1080p60 at boot; after a replug, 3840x2160 at 30 Hz with
the right totals (4400x2250) and pixel clock (297 MHz). `ustreamer` ran three sessions in a row, each
with its first frame at 0.3 s.

A side effect worth knowing: GL.iNet's HDMI script recognises the chip by the name `lt6911`. Under our
driver the name is `lt6911c`, so that script would never try to rewrite the chip's firmware. Our system
does not ship the script at all, and the chip's own firmware is never touched.

## 4. HDMI splitter (`lt86102d`)

**Factory.** A closed program, `lt86102sxe_setup`, drives the LT86102 splitter. The splitter sends the
computer's signal to both the capture chip and the HDMI loop-out. A state bug made the program decide
"not 4K" at every start, so the computer got 1080p until someone unplugged and replugged the cable.

**How it was replaced.** The I2C traffic between the closed program and the chip was recorded. From
that recording the register sequences were worked out and rewritten as
[`lt86102d`](../../src/lt86102d), a single C file with no dependencies. It:

- gives the computer the capture chip's EDID. It keeps 4K30 when the loop-out has no monitor or the
  monitor accepts 4K30, and otherwise limits the EDID to 1080p and to the faster modes that the monitor lists
  (1080p120, 1440p60), so the monitor always gets a picture;
- rewrites the EDID only when it changes, so the computer's screen does not blink for nothing;
- tunes the receiver equaliser as the vendor program did, without its race between threads;
- keeps the monitor's output off for 2 s at least when the computer changes the mode: with two modes of the same clock
  (4K30 and 4K60, or HDR on and off) a monitor may not notice the change, and says "out of range";
- (until 2026-12-13 it also wrote an identity from a web page into the EDID; removed, see section 9)
- closes the loop-out for privacy. In mode 3 it does so while someone watches, by watching the
  `ustreamer` socket (`-w`), instead of waiting for signals from another root program.

An EDID unit test runs before every build. Result: the device starts in 4K30 with no replugging.

## 5. Wi-Fi

**Factory.** An older copy of AICSemi's AIC8800 driver, with one change: it read the MAC address from a
file created by GL.iNet's `gl-hw-info` kernel module. GL.iNet's network manager (`repeater`, Lua
bytecode) ran on top of connman.

**Rackside OS.** AICSemi's public driver, as Radxa publishes it (`radxa-pkg/aic8800`, same version
6.4.3.0, newer revision). It carries one patch, which removes the Android build switch, as GL.iNet's copy
also did. The MAC comes from the factory partition (partition 9, offset `0x0a`), read by a boot service
before `udev`. That service writes systemd `.link` files, so each interface is born with its MAC: the
base MAC for the cable, base + 1 for Wi-Fi, as before. Networks are kept by `wpa_supplicant`, and the
extras service manages them (section 9).

**Found along the way.** The driver ships with its debug log on. Every line went to the serial console
at 1.5 Mbps from inside the receive path: 27,000 lines in 10 minutes with video flowing. A modprobe
option now keeps only errors and warnings, and the console only receives kernel warnings and errors.

The chip's own firmware (`/lib/firmware/aic8800D80`) is still a binary from the chip maker, as on every
Linux system that uses this chip.

## 6. Video: capture, encoding and WebRTC

**Factory.** PiKVM's `ustreamer` 6.37, modified by GL.iNet to encode H.264 through Rockchip's closed
Rockit library (`kmpp`). WebRTC went through `gl-pion`, a closed engine built on the open Pion library.
Janus ran too, for the Rackside app.

**Rackside OS.**

- **Encoding.** PiKVM's current `ustreamer` (6.67) with its patches in
  [patches/ustreamer](../../patches/ustreamer). They add H.264 through Rockchip's open MPP library
  (`rockchip-linux/mpp`), with frames passed from capture to encoder by DMA and no copy. It also adds NV12
  capture, which is what this chip delivers, and `--subdev`, which reads the resolution from the capture
  chip's subdevice and checks it once per second, since the chip does not signal a change. While there is
  no signal, the "no signal" frame ustreamer draws is encoded to H.264 too, so WebRTC viewers see it.
  While little moves, the frames have the exact pixels of the capture ([kernel.md](kernel.md)).
- **WebRTC.** Janus, built at the commit and with the options PiKVM uses, with PiKVM's one patch.
  `gl-pion` is gone. The one thing only it did was the virtual webcam (the browser's camera shown to the
  controlled computer as a USB webcam). That is left out for now, and noted in [parity.md](parity.md).

**Measured** at 3840x2160 30 Hz: 300 frames in 10 s, 20 Mbps, valid H.264 (Constrained Baseline, level
5.1), about 11% of the whole CPU. A frame takes about 62 ms from capture to H.264: 35 ms for the frame
to arrive from the chip and 26 ms of encoding. A resolution change (4K30 to 1080p60) is picked up in 1 to
2 s. In the browser, at 20 Mbps, the picture was rated equal to the vendor's.

## 7. Init, network and system base

**Factory.** BusyBox init scripts (`S00` to `S99`), connman, dnsmasq and dropbear, with GL.iNet's
services on top: `gl-hw-info`, `repeater`, `glmwan`, `gl-route-monitor` and the cloud set (section 11).
It uses about 395 MB of memory at rest.

**Rackside OS.** Buildroot 2026.02.3 built from source, systemd, `systemd-networkd` and
`systemd-resolved`, `wpa_supplicant`, OpenSSH. None of GL.iNet's programs are in the image. Choices worth
knowing:

- **systemd**, because PiKVM's kvmd relies on it (the `kvmd-otg` services, the logs). With systemd, the
  kvmd patches written to work around its absence are no longer needed.
- **DNS** comes only from what the network hands out: `systemd-resolved` ships without its public
  fallback servers. **NTP** goes to `pool.ntp.org` only when DHCP gives no server, since the board has no
  clock battery.
- **mDNS** on cable and Wi-Fi, so the device answers at `<name>.local`. LLMNR stays off.
- **Watchdog**: systemd feeds the hardware watchdog (30 s), so a hung kernel reboots by itself.

**Bugs found and fixed while building it:**

- until 2026-12-07 our own image shipped an empty root password and a login on the board's internal
  serial port: opening the case gave root. The image now locks root (`*`); a password the owner sets
  lives in `/userdata`;
- `wpa_supplicant` saves by writing a new file and renaming it. Through a link in `/etc`, that replaced
  the link with a plain file in memory, readable by all, which vanished at reboot. It now writes the
  `/userdata` file directly, root only;
- `systemd-networkd` identified itself by DUID and got a different address than GL.iNet's system. It now
  uses the MAC (`ClientIdentifier=mac`).

The base system without the KVM uses 65 MB of memory. With the full KVM running, it uses 181 MB. Boot to
a running systemd takes about 20 s.

Details: [system.md](system.md).

## 8. KVM core: PiKVM's kvmd

**Factory.** A GL.iNet fork of kvmd, compiled to bytecode, with 219 HTTP routes. 164 of them do not exist
in PiKVM: the cloud, GL.iNet's network manager, its VPN pages and more ([parity.md](parity.md)).

**Rackside OS.** The original `pikvm/kvmd` (4.242), with six small patches, each one a topic
([patches/kvmd](../../patches/kvmd)):

| Patch | Why |
| :--- | :--- |
| `0001` | Library names fall back to defaults: the device has no `ldconfig`, `gcc` or `ld` |
| `0002` | Accepts no `vcgencmd`, which only exists on a Raspberry Pi |
| `0003` | Lists the extras without systemd, their daemons shown as stopped (from the early tests) |
| `0004` | Reconnects USB when the attached image changes type (CD or flash drive): a computer reads the type only on connect |
| `0005` | Maxim Devaev's single jiggle API (`send_mouse_jiggle`, PiKVM commit `77c65cf`, unchanged until a kvmd release brings it), used by the front screen's Wake button |
| `0006` | A notification bell in the top bar: new version, a version that did not boot, clock not set |

The Comet's platform settings, the part PiKVM keeps in its `kvmd-platform-*` packages, live in
`os/board/rm10/rootfs-overlay`. They set NV12 video through MPP at 20 Mbps, HID and virtual media through
`kvmd-otg`, and fixed `/dev/kvmd-*` names. Virtual media images live on the eMMC's 27 GB `media`
partition.

**A security point found in testing.** The original kvmd lets in, without a password, whoever connects as
`root` over its Unix socket. GL.iNet's nginx runs as root, so in an early test every web request got in
without logging in. Our nginx serves requests from its own user (`kvmd-nginx`), as on PiKVM.

**No default password.** Until the owner sets one, nobody gets into the web interface. The first password
is set on the `/setup/` page with a short code that only the front screen shows.

## 9. Web extras: network, privacy, system

**Factory.** The closed React app `glweb` holds every Comet-specific setting.

**Rackside OS.** PiKVM's web interface, plus our pages added through kvmd's own extras mechanism. They
sit in PiKVM's menu, behind the same login, in PiKVM's style. The pages are served by one Python service,
[`rm10-extras`](../../src/rm10-extras), which runs as its own user. What needs root goes through four
small helpers called by `sudo` (`net-apply`, `port-apply`, `sys-apply`, `auth-apply`). Each helper
checks every argument and takes files without following links.

| Page | What it does |
| :--- | :--- |
| Network | Wi-Fi scan, join, forget and order, with automatic fallback when a new network fails; cable with DHCP or static IP; device name; time zone |
| Privacy and ports | HDMI loop-out privacy, SSH on or off and its keys; the serial console and virtual media shown read only |
| System | Both firmware copies and going back to the previous one, updates, time servers, logs, restart, factory reset |

Decision of 2026-12-13: the Identity page (USB identity and EDID) is gone, with its API and helper commands. PiKVM
has no such page and only root changes the USB identity, in kvmd's `override.yaml`; a page that renames the device
and its monitor would let anyone with the web login hide it from endpoint detection tools. The serial console
moved off the web too (it stays on the front screen, behind its PIN, and over SSH), and a new switch on the
front screen (Access) takes the virtual drives off the USB cable. Boot erases the identity files older versions
saved, so updated devices return to the defaults.

Phone setup: when the front screen asks, the device opens its own Wi-Fi with a new password each time,
shown as a QR code. nginx answers that page only to addresses of that Wi-Fi.

Waits after wrong approval or two-factor codes no longer come back: a served wait is cleared, and a reboot resumes
the time left (saved by a timer every 10 minutes) instead of starting the wait again. One exception on the update
that brings this: the budget file the older version wrote keeps the whole span of a running or already served wait,
and the files do not say whether the wait was served before the update's own reboot (the clock of the old boot is
not kept). So a device that was locked for 24 h at update time may see that lock once more, and a wait of a few
minutes may run again. Root clears it at once with `approval reset`.

Details: [phase4.md](phase4.md), [src/rm10-extras/README.md](../../src/rm10-extras/README.md).

## 10. Front screen

**Factory.** `gl_kvm_gui`, a closed LVGL app with 14 screens. It talks to GL.iNet's `repeater` over ubus
and reads `/etc/glinet/*.conf`. One of its menus turns the cloud on.

**Rackside OS.** Our own app, [`rm10-screen`](../../src/rm10-screen), in C with LVGL 9.6, in English and
Portuguese, drawn on the design canvas before it was coded. It reads the system directly (network,
temperature, the capture chip's timings) and talks to the extras service over a local socket. It shows:

- the clock, network and HDMI input;
- a live preview of the input at about 2 frames per second;
- Wi-Fi setup by hand or by phone;
- the first-password code;
- software updates (install is held 2 s);
- the Access switches for SSH and the serial console;
- a PIN lock.

The two kernel patches it needed (touch driver and panel reset) are in section 2.

Details: [front-screen.md](front-screen.md).

## 11. Cloud and phone-home

**Factory**, all removed:

| Component | What it did |
| :--- | :--- |
| `gl-cloud` | GoodCloud agent: remote management through GL.iNet's servers |
| `gl_aw` | AstroWarp tunnel, set up with configuration sent from the cloud |
| `gl-p2p-daemon` | P2P connections, started by the cloud agent |
| `rtty` | Remote root terminal through GL.iNet's servers |
| `gl_kvm_monitor` | Watched the link to the cloud |
| `test_cold_boot` | Factory test that posts the device's MAC and IP addresses to an outside webhook |
| `test_mqtt` | Factory test that talks to an MQTT server on GL.iNet's internal network |
| `S99custom` | Ran as root, at every boot, any script found in `/etc/kvmd/user/scripts/` |
| connman online check | Contacted an outside server to test the connection |
| `gl-hw-info` | Exposed the device's cloud identity, serial and DDNS name from the factory partition |

**What still goes out, and why.** The OS makes three kinds of outgoing connection by itself. NTP sets the
clock. The release check on GitHub runs once a day and can be turned off. And `kvmd-janus` asks Google's
STUN server for the public address, as PiKVM does by default, so WebRTC video passes through NAT. Nothing
connects to a vendor service. The list is kept in [SECURITY.md](../../SECURITY.md).

## 12. Access: SSH and serial console

**Factory.** dropbear SSH, root with the web admin password.

**Rackside OS.** OpenSSH, keys only, never a password. It ships off. Its service carries
`ConditionPathExists=/userdata/system/ssh/enabled`, so sshd does not even start until the owner turns it
on. Keys are added only on the Privacy page, behind the web login. The switch is on that page and on the
front screen behind its PIN. A factory reset turns SSH off and erases the keys. Each change goes through
`port-apply ssh`, which refuses keys with options, duplicates and anything that is not one valid line.

The serial console over the KVM's USB is new. It also ships off, because it gives the controlled computer
a way into the KVM, and turning it on needs a root password. See
[serial-console.md](serial-console.md).

## 13. Updates and trust

**Factory.** The update page checks a GL.iNet signature before it installs a file (`verify_firmware_signature` in its kvmd upgrade API), and writes the system in place.

**Rackside OS.** The new image goes to the copy that is not running and boots once as a trial
(`os-slot install`). `os-health` checks that kvmd, nginx and the extras are active and answer on their
sockets, that the front screen, the reset button and (when SSH is on) sshd are active, and that all of
them stay up for a minute without a restart. When they pass, `os-commit` confirms the new copy.
Any reboot before that confirmation returns to the previous copy and records the failure: by hand, by the
10-minute guard, by a kernel panic or by the watchdog. Each of those paths was tested on the device,
along with an image that does not mount.

Each image also carries its own kernel (`boot.img`). `/init` makes the boot partition follow the copy it
boots, saving the previous kernel first, so an update changes the kernel too and a failed trial or a
rollback gets the old kernel back. Devices still on an `/init` from before this switch over once, through
`boot-sync`, as a kernel trial of their own. A kernel that crashes before `/init` runs is the one case left
to GL.iNet's recovery.

Each release has a manifest (version, build, size and SHA-256 of the image and of `boot.img`) signed with
ML-DSA-65, a post-quantum signature (NIST FIPS 204). Releases are built and signed by GitHub Actions,
from the tag, with the key only in the signing step. The signature is
for trust, not lock-in. A signed download that fails the check is refused. An unsigned image installs,
after a warning and the owner's confirmation, because this is your device. Updates run from the System
page or the front screen.

Details: [releases.md](releases.md), [SECURITY.md](../../SECURITY.md).

## 14. Installing from GL.iNet's firmware

GL.iNet's update page only accepts its own signed files, so the way in is SSH, which GL.iNet's firmware
offers. The installer, [`install-from-stock.sh.in`](../../scripts/installer/install-from-stock.sh.in), is
a plain shell script that the website publishes as `install.sh`. In order, it:

1. checks the model (`RK_MODEL=RM10`), the chip and the partition layout;
2. downloads the newest release that has an image;
3. checks the manifest's signature with the key built into the script, then each file's SHA-256;
4. asks for `yes`, then whether to `keep` or `erase` GL.iNet's settings (with `erase`, our system deletes
   them at its first start);
5. writes the system image to `/userdata` and our `boot.img` last, reads `boot.img` back, and restarts.

It writes nothing else (with `erase`, also the marker that asks for it). GL.iNet's `rootfs` stays on the
eMMC, unused, and GL.iNet's recovery can put its firmware back at any time.

No release carries a vendor-format install file. That format needs the vendor's loader, a GL.iNet build
of GPL U-Boot with no published source, which the project cannot redistribute.

Details: [docs/user/install.md](../user/install.md).

## 15. Build, licences and credits

- **From source.** Every package comes from its public source with a pinned hash. A build needs nothing
  from the vendor image. Two builds of the same commit from scratch gave byte-identical images, once two
  Python packages that leaked a temporary path were fixed ([patches/README.md](../../patches/README.md)).
- **Licences.** Each release carries Buildroot's legal-info: the source, patches and licence of every
  package in the image, plus this repository at the tag. That is what the GPL asks of whoever ships
  binaries.
- **Credits.** PiKVM's logo and links (pikvm.org, documentation, GitHub) sit beside ours on the web
  interface's start page and login. Its copyright and licence are on the Open source page, and kvmd is
  listed in the front screen's credits. The system's name comes from `config/brand.env`, not from code.

## 16. Still closed

| What | Where it runs | Why it stays |
| :--- | :--- | :--- |
| AIC8800 Wi-Fi and Bluetooth firmware | Loaded into the chip by Linux at start | The chip maker publishes only the binary, as on every distribution using this chip |
| LT6911C capture chip firmware | In the chip's own flash | Never read or written by us |
| Bootloader (U-Boot, Rockchip's DDR init) | Before Linux | Never written by us; it is how a unit can always go back to GL.iNet's firmware |

The source repository holds none of these files, nor any other file from the vendor image.
