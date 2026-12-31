# Own system (phase 2)

The base of the system built from source with Buildroot, with no GL.iNet image underneath. Tracker #23.

## What it has

| Part | Origin |
| :--- | :--- |
| Buildroot | 2026.02.3 (LTS), compiler and glibc built from source |
| Kernel | `rockchip-linux/kernel` `develop-6.1` with `patches/kernel` and `rm10.config` |
| Init | systemd |
| Network | `systemd-networkd` (cable and Wi-Fi over DHCP), `systemd-resolved`, `wpa_supplicant` |
| Wi-Fi | public driver and firmware from radxa-pkg/aic8800 (`patches/aic8800`), in `/lib/firmware/aic8800D80` |
| HDMI splitter | `lt86102d` (`src/lt86102d`) |
| Access | OpenSSH, key only, off until switched on (`sshd.service.d/10-rm10.conf`) |
| Brand | `config/brand.env`: the device's network name, `os-release` and login message |

It has no GL.iNet program: not `gl-hw-info`, not `repeater`, not their web interface or
front screen. The KVM (kvmd, video, web) comes in at phase 3.

## Decisions

- **systemd, not GL.iNet's BusyBox init.** PiKVM's kvmd relies on systemd (`kvmd-otg` services, terminal
  on the serial port, logs). With it, the kvmd patches that worked around the lack of systemd are no
  longer needed at phase 3.
- **MAC from the factory partition.** A service reads the base MAC (partition 9, offset `0x0a`) before
  `udev` and writes systemd `.link` files: the cable gets the base MAC and the Wi-Fi gets the base MAC + 1,
  as in the GL.iNet system. The interfaces are born with the right MAC, with no race against the network.
- **What persists lives in `/userdata/system`**: SSH keys (`ssh/`), Wi-Fi networks (`wifi/`), test boot
  logs (`logs/`). The rest of the system returns to the image state on every boot.
- **Root password locked in the image.** Until 2026-12-07 the `root` password field came empty and there
  was a login terminal on the board's internal serial port: whoever opened the case got in as root with no
  password. Now it comes as `*`, and the password the administrator sets persists in `/userdata`
  ([serial-console.md](serial-console.md)).
- **`wpa_supplicant` uses the `/userdata` file directly.** It saves by writing a new file and renaming it
  over the old one; through the old link in `/etc`, saving replaced the link with a plain file in memory,
  which vanished on reboot and was readable by everyone (found on 2026-12-07). `network-state` creates the
  file if missing, leaves it root-only and opens the control socket to the `netdev` group.
- **Outbound internet**: NTP at `pool.ntp.org` when DHCP gives no server (the board has no clock
  battery). DNS only what the network hands out: `systemd-resolved` comes without the public fallback
  servers it ships by default.
- **Factory reset**: hold the reset button for 10 s (`reset-button`, `factory-reset`). It erases the web
  password, the TOTP, the IPMI and VNC passwords, kvmd's local settings, the HDMI output privacy, the
  serial console, the virtual media switch, the root password, the front screen's configuration and PIN,
  the Wi-Fi networks, the cable, the name, the time zone, the authorized SSH keys and SSH's switch, and the
  device's SSH host keys and HTTPS key and certificate (a previous owner with root could have copied them;
  `ssh-keys` and `kvmd-state` make new ones at the next start, and clients warn of the changed key). What
  stays is the system, the logs, and the vendor settings if they were kept at install (a pending
  erase of them stays pending: the reset leaves the marker). Afterwards the web interface asks for a
  new password with the code from the front screen. The development image keeps the authorized SSH keys
  (`/usr/lib/rm10/factory-reset.conf`, host keys included) and restarts with a plain `reboot-self` like any image (`systemctl reboot`, then `reboot -f`; never a reboot into `recovery`, which holds the vendor's system). `factory-reset --dry-run` lists what would go. `factory-reset` has no `set -e`: a step that fails is tried once more, then logged to the journal (`factory-reset: could not erase ...`), and the rest goes on, and it always ends in the restart (a plain `reboot -f` if `reboot-self` fails, never into the recovery partition). A step that fails for a password, key, token or PIN also goes to the kernel log and to `/userdata/system/reset-incomplete`, and the front screen shows "Reset not finished" for the first 30 s of each start until a reset completes and removes the file. There is no redirection on a special builtin (`: >`), which ends a POSIX shell such as dash when it fails, so the front screen never waits on "Erasing" for good; the screen also gives up after 60 s ([front-screen.md](front-screen.md)). Flashing the
  firmware itself remains with GL.iNet's U-Boot recovery mode.
- **Own Wi-Fi for configuring from the phone**: `rm10-ap.service` (`wpa_supplicant` in access point mode,
  `BR2_PACKAGE_WPA_SUPPLICANT_AP_SUPPORT`, on an `ap0` interface that `ap-iface` creates next to `wlan0`),
  DHCP from `systemd-networkd` (`30-ap0.network`, 10.42.0.1/24) and `ap-dns`, which answers every name with
  the device. It never comes up at boot: the extras service turns it on through `net-apply ap start` after
  a touch on the front screen. Channel: the current Wi-Fi's when it is on 2.4 GHz, otherwise 6 (a 5 GHz
  channel may require radar detection, which the access point does not do). nginx serves 10.42.0.1:80 with
  only the phone page and API, with no login. There is no packet filter in the image, so nothing else is
  reachable from this Wi-Fi by the services' own configuration: the login web refuses clients of
  10.42.0.0/24 (`deny` in `extras/network/nginx.ctx-server.conf`, which covers :443 of every address) and
  sshd refuses every user from it (`sshd_config.d/99-rm10-ap.conf`, `Match Address`). Both go by the
  client's address, since Linux accepts packets for the cable's address on ap0 too. ap0 has no IPv6
  (`sysctl.d/60-ap0.conf`, and `ap-iface` sets it before ap0 comes up), because both gates are IPv4. What
  stays open: sshd does its key exchange before `DenyUsers` refuses, so its pre-auth code is reachable from
  ap0, and the login web answers there with a 403 over TLS. A packet filter on ap0 (nftables) would be the
  full gate.
- **Name on the local network**: `systemd-resolved` answers mDNS on the cable and on Wi-Fi (drop-in
  `50-mdns.conf` in `/usr/lib/systemd/network/<interface>.network.d`), so the device answers at
  `<name>.local`, with the name from the Network page. LLMNR stays off.

- **Turning two-factor login off**: `auth-apply totp-off` run through sudo (the web page, user
  `rm10-extras`) reads the current code from stdin and checks it against the key with `totp_matches`
  before it empties the file, so the page's own toggle no longer works for a session alone. A web session cannot
  reach root to run it without a code either: adding an SSH key and installing an image that is not signed both
  need the code on the front screen (see "Approval of root actions from the web"), so the second factor holds
  against a web session alone. A factory reset from the web does erase the key, but also the web password and the
  sessions: the next login needs a new password, which asks for a code from the front screen. What a session can
  still do is listed in "Threat model and known limits". Root on a shell of its own (`geteuid() == 0` and no `SUDO_UID`) needs no code: that is the way back
  when the phone is lost (SSH, or a factory reset, see the user's Recovery page). Wrong codes are counted by root, in
  `kvmd/totp.wrong` (root's, 0600, in a directory `kvmd-state` makes root's at every boot, across restarts and reboots, erased by the factory reset): 5 free, then
  waits of 30 s doubling to 300 s, measured with CLOCK_BOOTTIME and the boot id, so a reboot resumes a running wait from
  the time left at the last look (never from less), and a wait that was served is cleared at the look and never comes
  back. The timer `rm10-extras-tick.timer` (2 min after boot, then every 10 min; `auth-apply totp-tick`, root without sudo
  only) makes that look with no page open. A wait compares nothing. Exit 4 is a wrong code and exit 5 a wait; `twofa.py` maps the exit codes.

## Boot

Since 2026-12-08, on the development Comet, the `boot` partition is ours and the GL.iNet system no longer
starts. Its U-Boot never changed. Its `rootfs` partition now carries the image of the last install, and
its `recovery` partition is GL.iNet's original again (restored on 2026-12-08), so the U-Boot web recovery
works as on a stock device.

- **`boot.img`** (`boot` partition): kernel, device tree, a `resource` with the device tree and the U-Boot
  screens (`logo.bmp`, `logo_kernel.bmp`, `uboot_*.bmp`, `resetting.bmp`, `upgrading.bmp`: the names the
  vendor's U-Boot looks for, our own pictures from `os/board/rm10/uboot-screens`, drawn by its `draw.py`)
  and an initramfs. Every part starts on a 512-byte block (`mkimage -B 0x200`): U-Boot reads the resource
  by block and finds none otherwise. U-Boot shows the logo at every start and hands it to Linux, which
  keeps the screen as U-Boot set it up ([kernel.md](kernel.md), From U-Boot to Linux).
- **Two copies of the system** in `/userdata/system/os`: `a.squashfs` and `b.squashfs`. The initramfs
  `/init` (`os/package/initramfs-init`, built with `SLOTS`) reads `os/state`, mounts the chosen image by
  loop with a writable layer in memory, and hands over to systemd.
- **Install** from the vendor firmware: `install.sh` (`scripts/installer`), run as root over SSH on
  GL.iNet's system, checks the model (`RK_MODEL=RM10` in `/etc/version`), the partition names, the
  release's signature and each file's SHA-256, then writes `a.squashfs` and `state` (`active=a`) in
  `/userdata/system/os` and our `boot.img` to `boot` (last, read back), and restarts. Besides those it
  writes only the marker below: the vendor's `rootfs` stays, and `/init` never boots it.
- **Vendor settings**: the vendor's system leaves `/userdata/overlay` (its `/etc`, `/root` and `/var`),
  `/userdata/backup_config` and `/userdata/log` behind. The installer asks `keep` or `erase`. It cannot
  erase them itself, because the running system is mounted on them, so `erase` leaves
  `/userdata/system/erase-stock-settings`, written before the boot partition (`keep` removes an old one).
  On our system `rm10-erase-stock-settings.service` runs `/usr/libexec/rm10/erase-stock-settings` while the
  marker is there. The marker goes only when all three are gone, so a failure is tried again at the next
  start. The script also runs by hand, and fails if `/userdata` is not mounted. The rest of `/userdata` (the
  vendor firmware's calibration and test files, `media`, `update.img`) is not touched.
- **Install file** (for your own device only, not published): `scripts/install-image.sh` goes through the
  vendor's U-Boot web recovery, which stores it in
  `/userdata/update.img`, writes the recovery command in `misc` (offset 16 KiB) and starts the vendor's
  `recovery` partition; its `updateEngine` writes our `boot.img` to `boot` and our system image to
  `rootfs`. A marker left by an `erase` answer of `install.sh` is honoured by the system installed this way
  too. On the next start, the initramfs finds one of our images there (it mounts and has `os-slot`)
  that it has not copied yet (`os/from-rootfs`: its mkfs time and size), copies it to the slot that is not
  active and makes it active, deleting `/userdata/update.img` first so a full `/userdata` does not stop the
  copy. The vendor's rootfs is noted and left alone (only when it mounted: a passing failure is tried
  again). If no slot holds a system at all, `/init` boots our image straight from the rootfs partition.
  Tested on the device on 2026-12-08 by writing U-Boot's `misc` message from Linux: the vendor's recovery
  wrote both partitions and the first start installed and booted the image, byte for byte.
- **Update**: `os-slot install <image>` puts the new image on the copy that is not running and marks it as
  trial. It refuses an image that brings no kernel of its own and was built for another one, and refuses to
  install while the running system is itself an unconfirmed trial.
- **The boot partition follows the slot** (since 0.13): each system image carries its own `boot.img`
  (`/usr/share/rm10/boot.img`, made by `board/rm10/mkboot-images.sh` in post-build, the same file the
  release publishes). After mounting a slot, `/init` compares the boot partition's FIT header (which holds
  the SHA-256 of every part) with that slot's boot image. When they differ it writes the slot's one, reads
  it back past the cache and restarts, before the trial counts as tried. Before replacing the boot
  partition it saves it as `os/boot-<other slot>.img`, the kernel of the image this start comes from, so a
  failed trial or a rollback to an image without its own `boot.img` gets its kernel back (`os-slot install`
  deletes the copy of the slot it replaces). A write that does not read back puts the saved copy back.
  `boot_size` only accepts a file that covers all of the FIT's data, so a copy cut short by a power cut is
  never written.
- **Bridge from an older /init**: a device whose boot partition still holds an `/init` from before 0.13
  boots a new image on the old kernel. `boot-sync.service`, once that system is confirmed, saves the boot
  partition (`os/boot-bridge.prev`), marks a kernel trial (`os/boot-bridge`, `os/boot-bridge.hdr`), writes
  the image's `boot.img` and restarts. The new `/init` marks the trial tried; `boot-sync` confirms it when
  `os-health` passes, or restarts, and `/init` then puts the saved partition back and records the image in
  `os/boot-failed.hdr` so it is not tried again. Marks whose header the boot partition no longer holds (a
  reflash) are dropped. `os-health` checks the kernel's modules only when the boot partition holds the
  image's own kernel.
- **Not covered**: a kernel that crashes before `/init` runs restarts into itself. The way out is the
  vendor's U-Boot recovery (hold reset while powering on) and a new install. An image installed without a
  signature, after the warning, can also bring a kernel. On the next reboot the trial starts once; when kvmd, nginx and
  extras are active, answer on their sockets, and the owner's other ways in are up too (`rm10-screen`, `reset-button` and, while `/userdata/system/ssh/enabled` exists, `sshd`), all of them staying up a minute without a restart (`os-health`; no network address is checked, so a device with no network set up still confirms; `sshd` is also required on the development image, where it is always on; the list is read once when the hold begins, and left without `sshd` if SSH was switched on or off during the hold). When it fails, `os-health` writes the unit that failed and the seconds since boot to `/userdata/system/os/health-failed` (a pass, `os-slot install`, `os-slot try` and a confirmation by `os-slot commit` remove it; the extras show it only while `failed=` is in the state). `os-health` waits for the units by the clock, 5 minutes at most (a socket that never answers cannot make it outlast the 8 minutes of `os-commit`), and a kill by systemd still records the last unit that failed a check (`os-health` when none had; and nothing is written once this boot is no longer the trial per `os-slot status`); the System page's notice and banner and the front screen's Update screen name it, so a failure that comes from the data partition (a corrupt SSH host key) is not a silent rollback. Over SSH on the trial, `os-slot commit` confirms it by hand,
  `os-commit.service` confirms it. If the trial mark cannot be saved, `/init` boots the active image. Any reboot before that (by hand, by `os-trial-guard` after 10 minutes without
  confirmation, by a kernel panic with `panic=10` or by the chip's watchdog, 30 s) returns to the previous
  one and writes `failed=` in the state. An image that does not mount is skipped right away.
- **Watchdog**: systemd feeds the hardware watchdog (`RuntimeWatchdogSec=30s`); a hung kernel or systemd
  reboots by itself.

Tested on the device on 2026-12-08: normal update (trial and confirmation), an image that does not mount,
a trial that was not confirmed (`tried=1`) and the guard (with 3 s in place of 10 min, it writes
`/userdata/system/logs/trial-failed.log` and reboots); in all three cases the device returned to the
previous copy.

**To install a new image on the development device**: copy it to `/userdata/system/next.squashfs`, run
`os-slot install /userdata/system/next.squashfs` and reboot. Never write over the image that is running
(`os-slot status` says which one it is): the system in use starts reading the new image halfway and breaks
until reboot. This happened once with the `rootfs.squashfs` of the development path.

## Development boot (recovery)

Until 2026-12-08 this path lived in the `recovery` partition, as a safety net. It left on that day,
because the vendor's U-Boot web recovery needs the vendor's `recovery` there (it hands the uploaded file
to it): with ours in its place, the device could not be brought back through U-Boot. `boot-dev.img` is
still built and kept in `/userdata/system`. The path was:

1. `boot-dev.img` (kernel, device tree, a `resource` with only the device tree and the initramfs without
   slots).
2. The system in `/userdata/system/rootfs.squashfs`.
3. A reboot into `recovery`, only once (`systemctl reboot --reboot-argument=recovery`; this path is gone: the
   partition now holds the vendor's system and nothing reboots into it). A normal reboot
   returns to the `boot` partition; the 10 minute timer (`dev-deadman`, turned off by creating
   `/run/boot-ok`) only applies on this path.

Also only on the development boot, `dev-journal-save` writes the journal of each boot to
`/userdata/system/logs/shutdown-NNNNNN.log` at shutdown (the last 10), so a rare failure survives the
reboot that clears it. The name is numbered because the board has no clock battery and a short boot ends
before NTP sets the time.

Only on this boot, so the development device is reachable without a network, there is a root terminal on
the serial port over the KVM's USB (`overlay-dev`, through the serial function of `kvmd-otg`). Only the
development image has it: `DEV=1 scripts/build-os.sh`. In the
product this port is optional and comes off ([serial-console.md](serial-console.md)).


## On the device (2026-12-07)

First boot of our own system on the development Comet, through `recovery`:

| Measure | Result |
| :--- | :--- |
| Boot until systemd is ready | about 20 s; `systemctl is-system-running` = `running`, no failed service |
| Wi-Fi | connects by itself, MAC `…b8:88`, same IP as the GL.iNet system (DHCP by MAC) |
| Cable | MAC `…b8:87`, the GL.iNet one (no cable plugged in during the test) |
| SSH | key only, server keys in `/userdata/system/ssh` (kept across boots) |
| Clock | synchronized by NTP |
| HDMI splitter | `lt86102d` comes up by itself; with the Mac awake, 4K30 and a capture of 10 frames at 3840x2160 |
| Memory in use | 65 MB of 987 (the GL.iNet system uses about 395) |
| Image | `rootfs.squashfs` 25 MB, `boot-dev.img` 17 MB |

Adjustments the test showed: Buildroot's OpenSSH does not read `sshd_config.d` (the post-build adds the
`Include`); `systemd-networkd` identifies itself to DHCP by DUID and was getting another IP
(`ClientIdentifier=mac`); systemd's default for `kernel.pid_max` is not accepted by this kernel (an empty
file in its place).

## PiKVM KVM (phase 3, in progress)

Packages in `os/package`, all from source and with a hash:

| Package | What it is |
| :--- | :--- |
| `rockchip-mpp` | Rockchip's open video encoder library (`rockchip-linux/mpp`, `develop` of 2026-11-03) |
| `pikvm-ustreamer` | `pikvm/ustreamer` with `patches/ustreamer` (H.264 through the MPP, NV12, `--subdev`), the Python module and the Janus plugin |
| `pikvm-janus` | Janus at the commit and with the options of PiKVM's package, with its patch in `patches/janus-gateway` |
| `kvmd` | `pikvm/kvmd` 4.242 with `patches/kvmd`; users from `sysusers.conf` created at build |
| `python-libpass`, `python-pyotp`, `python-zstandard` | Libraries kvmd uses and Buildroot does not have |

The Comet platform (the place of PiKVM's `kvmd-platform-*` package) lives in `board/rm10/rootfs-overlay`:
`/usr/lib/kvmd/main.yaml` (NV12 video through `ustreamer` with MPP at 20 Mbps, HID and virtual media
through `kvmd-otg`, no ATX for now) and `99-kvmd.rules` (fixed `/dev/kvmd-*` names and `video` group
access to the encoder). Only `kvmd`, `kvmd-otg`, `kvmd-nginx`, `kvmd-media` and `kvmd-janus` come up; the
other PiKVM services belong to its hardware or are optional.

**USB identity.** As on PiKVM there is no web page for it: the device shows PiKVM's default USB identity, and
only root changes it, in kvmd's `otg` settings (`manufacturer`, `product`, `vendor_id`, `product_id`, `serial`).
`/etc` returns to the image's state on every boot, so a file root drops in `/etc/kvmd/override.d` is lost at
the next restart. What persists is `/etc/kvmd/override.yaml`, which is `/userdata/system/kvmd/override.yaml`
(then `systemctl restart kvmd-otg kvmd`). The files `kvmd-state` writes to `override.d` (serial console, virtual
media) come from flags in `/userdata/system/kvmd` and are rebuilt at boot. `kvmd-state` also erases
`usb-identity.json`, `usb-identity.yaml` and `edid-identity`, which older versions saved.

**Virtual media switch.** `port-apply media on|off` (the front screen runs it through the screen socket, behind its
PIN; root can run it directly over SSH) writes the flag `/userdata/system/kvmd/media` (`0` is off, no file is on)
and `/etc/kvmd/override.d/55-media.yaml` (`kvmd.msd.type: disabled`, the only setting that removes the function in
the pinned kvmd), then stops `kvmd`, restarts `kvmd-otg` and starts `kvmd`: the mass storage function leaves the
USB gadget, and the keyboard and mouse reconnect for a moment. If the restart fails, the flag and the file go back
to what they were and the helper says so; the web page and the screen also read what the gadget really has
(`/sys/kernel/config/usb_gadget/*/functions/mass_storage.*`) and the screen trusts it over the flag. `kvmd-state`
repeats the switch at boot; a factory reset erases the flag. Root's `/etc/kvmd/override.yaml` loads after
`override.d`, so a `kvmd.msd.type: otg` there silently overrides the switch.

**Access policy level and going back.** `os-release` carries `ACCESS_POLICY` (set by `os/board/rm10/post-build.sh`):

| Level | The web cannot |
| :--- | :--- |
| 1 | change the USB identity or the serial console |
| 2 | add an SSH key, or install an image that is not signed, without the code shown on the front screen |

 The web's rollback (`sys-apply rollback`) refuses an image
whose level is lower than the running one's, or missing, or unreadable (it fails closed), so going back from the
web cannot land on an image that still has the old web pages; the System page shows why instead of the button.
Root over SSH can still run `os-slot try` directly.

The web's **Restart** (`sys-apply restart`) has the same rule: while the booted image is an unconfirmed trial,
a restart boots the active image back and marks the new one failed, which is the same downgrade when the
active image has a lower level (or cannot be read). The helper refuses with "The update is still being
checked; restart in a few minutes. If it is not confirmed, the device goes back by itself" (the System page disables
the button and shows it, and draws it again every 30 s); the web's **Factory reset** waits the same way, since it ends in a restart (the physical reset button calls `factory-reset` directly and is not held back). Once `os-commit` confirms the
trial (a few minutes) it works. Root over SSH is unaffected. `os-commit.service` has `Wants=` on kvmd,
nginx and the extras (not `Requires=`; `os-health` checks all three itself), so a stop of kvmd by the USB
switches does not take it down, and `port-apply` restarts it after every USB rebuild (a plain start is a no-op while it runs; the restart makes `os-health` begin again, and `os-slot commit` writes its state by rename, so killing it is safe; a no-op outside a trial). `os-slot install` removes the other slot's `.release` cache, which is keyed on the image's mtime, size
and inode. The other slot's os-release is read from a mount with `nodev,nosuid,noexec`, only if it stays inside
the mount, as a plain file, up to 64 KiB. Raise the level when a later change tightens what the web can do.

**What persists.** Web passwords, the TOTP secret, `override.yaml` and the HTTPS certificate live in
`/userdata/system/kvmd`, prepared by `kvmd-state` on every boot. There is no default password: until
someone runs `kvmd-htpasswd set <user>`, nobody gets into the web interface, except through the `/setup/`
page: with a code that only the front screen shows, it creates the `admin` password once
(`src/rm10-extras/README.md`, First password). On the development Comet, the GL.iNet web `htpasswd` was
copied.

**Outbound internet.** `kvmd-janus` asks Google's STUN (`stun.l.google.com:19302`) for the public IP, the
PiKVM default, so WebRTC can pass through NAT: once at start and then every 10 s while it runs
(`janus.check.interval` in kvmd 4.242's scheme; `main.yaml` keeps the defaults), from boot, whether or not
anyone watches. The browser gets the same server as its ICE URL. Decided on 2026-12-07: it stays that way, as in PiKVM.

**On the device (2026-12-07):** the services come up with no failure (181 MB of memory in use); `ustreamer`
as user `kvmd` captures 4K30 and encodes H.264 through the MPP at 20 Mbps with 9% of the CPU; the Mac sees
the keyboard and mouse (`PiKVM Composite Device`); Janus loads the plugin. Adjustments the test required:
the cross-built Python found `sem_getvalue` broken (`external.mk` fixes it), and Buildroot enabled all
kvmd services (the preset disables the ones we do not use).

**Virtual media.** Images live in the `media` partition of the eMMC (exFAT, 27 GB), mounted at
`/var/lib/kvmd/msd` read-only. To write, kvmd calls `kvmd-helper-otgmsd-remount` through `sudo`, with the
same single rule as PiKVM (`/etc/sudoers.d/kvmd`). exFAT has no file owner: `uid=kvmd` in `fstab` hands
the partition to kvmd. `kvmd-otg` needs two PiKVM kernel patches (`0006` and `0007`,
[kernel.md](kernel.md)). Test on the device: an image uploaded through the API, attached as a CD, and the
Mac mounted it and read the file.

**macOS and image swapping** (measured on 2026-12-07 with a test kernel that logged every
SCSI command). The gadget is right: the Mac asks about the media every second (`TEST UNIT READY`) and sees
right away each image inserted and removed (`UNIT ATTENTION`, media changed). It locks the media, reads
the disk, and the one that refuses is the Mac itself: `diskarbitrationd` probes the file system
successfully, an approval client denies the mount (`0xF8DA0008`, not permitted) and asks for the eject,
which reaches the gadget as `START STOP UNIT` with eject. It happened with a CD and with a flash drive,
with the Mac's screen locked. With the screen unlocked the Mac mounts both: the refusal came from the
screen lock. The drive type (CD or flash drive) is only read by the Mac when the USB connects: that is why
kvmd patch `0004` reconnects the whole gadget when the attached image is of a different type than the
previous one (keyboard and mouse vanish for a few seconds). A simple reconnection (`UDC` empty and back) is
enough on this controller: the image stays attached and the keyboard returns. Refusing the media lock in
the gadget was tested and makes it worse: the Mac starts ignoring the CD.

With an image mounted, turning it off from the web interface does not remove the disk from the Mac. It
locks the media and should stop asking about it (probable cause, not measured), so the disk stays mounted
until it is ejected on the Mac itself. The kvmd of the original GL.iNet firmware (1.10.3, read from the
bytecode) attaches and detaches the image like PiKVM's, without reconnecting the USB in any case: there
the CD/flash drive swap also fails on the Mac. Decision (2026-12-07): keep the reconnection only on a type
change, which is already better than the original, without dropping keyboard and mouse on every image swap
of the same type.

**HDMI output privacy.** GL.iNet's modes, in the file `/userdata/system/kvmd/privacy` (created with `0` by
`kvmd-state`, owner `kvmd`): `0` pass-through output always on, `2` always off, `3` off while someone is
watching. On GL.iNet, mode 3 depended on one of its programs sending `SIGUSR1` and `SIGUSR2` to the
splitter controller; here `lt86102d -w` watches the `ustreamer` socket, which kvmd only runs when someone
is on the web interface, and kvmd does not need to signal a root process. Tested on the device: the output
turns off with the video running and comes back when it stops. The switch in the web interface is in the
Privacy extras page (phase 4, `src/rm10-extras`).

**Wi-Fi and delay.** The AIC8800 driver ships with the debug log on (`aicwf_dbg_level` 1039), and each
line went to the serial console at 1.5 Mbps inside the Wi-Fi receive path: thousands per minute with video
flowing (27 thousand in 10 minutes in the test). `/usr/lib/modprobe.d/aic8800.conf` leaves only errors and
warnings (3). The serial console also now receives only kernel warnings and errors
(`/etc/sysctl.d/40-printk.conf`); the journal keeps everything. On the device, a frame takes about 62 ms
from capture to ready H.264: 35 ms for the 4K frame to arrive from the chip (one frame at 30 per second)
and 26 ms of encoding (measured with `ustreamer-dump --verbose`).

**Intermittent defect:** once, with the HDMI signal arriving after boot, the capture received no frames
until reboot. In four attempts to repeat it (Mac waking 19 s and 50 s after boot, `ustreamer` or
`v4l2-ctl` opening the capture first, signal cut and restored by the splitter with `ustreamer` running)
the capture recovered by itself. Tracker #31.

## Approval of root actions from the web

`helpers/approval` (plus `approval_core.py`, which the helpers load by absolute path because they run as
`python3 -I`). A web login must not turn into root without someone at the device: adding an SSH key and
installing an image that is not signed will ask for a 6 digit code shown on the front screen. The helpers that
do the action call `approval_core.confirm`; `port-apply ssh add` and `sys-apply install-update` do (below). Root makes, stores and checks the
code, so the extras service never sees it: it asks, shows the answer and relays what the person typed.

| Command | Who | What |
| :--- | :--- | :--- |
| `approval status` | `rm10-extras` (sudo) | JSON without the code; the pages may also read `status.json` |
| `approval refuse <id>` | `rm10-screen` (sudo, `refuse [0-9a-f]*`: a sudoers wildcard also matches spaces, so the helper checks one 16 hex id and that it is the live request's) | drops that request; the next one waits 30 s |
| `approval reset` | root over SSH or console only | forgets wrong codes and waits; refused when `SUDO_UID` is set |
| `approval reset-web` | root only (the web reset) | `reset`, and drops the live request and deletes `budget.json`; refused when `SUDO_UID` is set |

There is no confirm command. The module's `confirm(kind, subject, id, code)` checks kind, subject and id
exactly, takes the lock (`flock`), compares with `hmac.compare_digest`, and spends the request before it
returns True, so a code works once. A wrong code costs one of 3 tries; the third burns the request.

Files: `/run/rm10-approval/request.json` (0640 root:rm10-screen: the code, for the screen),
`/run/rm10-approval-status/status.json` (0644, no code: id, kind, what, subject, state, tries_left,
expires_in, previous) and, kept across reboots, `/userdata/system/approval/` (0700 root: `budget.json`, `lock`).
Both `/run` folders come from `rm10-approval.tmpfiles`. Times are `CLOCK_BOOTTIME`, so the wall clock (NTP,
the time zone page) moves nothing. A request lives 5 minutes; a new one replaces the old (state `replaced`).

Budget, across requests, expiry and restarts (a right code clears the count): a request has 3 tries minus the
wrong codes since the last right one, modulo 3. Each burn makes the next request wait 60 s, 120 s, 240 s and so
on up to 1 h. From 10 burns in a row the wait is 24 h. Other waits: 10 s between two requests, 30 s after a
Refuse. A reboot never clears a wait that is running: a look during a wait saves the time left once a minute at most (each save is an fsync on the eMMC, and a page
polling would otherwise write every second), and the timer's look always saves; the first look after a reboot
resumes from it. A wait that was served is cleared at the next look and never comes back at a reboot. Nobody
needs to look: `rm10-extras-tick.timer` (preset-enabled; 2 min after boot, then every 10 min) runs
`approval tick` and `auth-apply totp-tick`, which are root's own (refused through sudo, so neither the pages nor the
screen can call them) and only do the look and save. A reboot then replays at most about 10 minutes of a served wait,
and never shortens a running one. After a served 24 h wait the burns drop to 8, so the next burn costs 1 h
(the ninth) and the tenth since then locks for 24 h again. The price is for someone who holds a web session and
keeps burning codes: the steady state goes from 3 guesses per 24 h to 6 per about 25 h, so over a year about 2,100
guesses against about 1,100, which is roughly 0.2 % against 0.1 % chance to hit a six digit code. The owner gets
an hour back after a served day instead of another day, and that was judged worth it. A budget file that cannot be read (EIO) refuses that try
and writes nothing; only a link in its place or text that does not parse is treated as tampering, and locks for 24 h.
Root clears it with `approval reset`. The code never goes to stdout, stderr, logs or status (tested).

How the owner gets out of a 24 h lock: root over SSH (or the console) runs `approval reset`, or a factory reset
(web, button) erases `/userdata/system/approval` (`factory-reset`, listed in its `--dry-run`); that also ends
the web logins, so the one who caused the lock loses the session. A damaged `budget.json` counts as a lock,
not as a clean slate.

Known limit: the waits stop guessing, not nuisance. A web session can keep replacing the owner's request
every 10 s (the minimum interval), so the screen's code changes under the owner. Only the owner at the screen
can approve, so this can annoy but never approve.

### SSH key from the web

1. `POST privacy/ssh/keys {"request": key}` runs `port-apply ssh request <key>`: it parses the key and refuses
   before bothering anyone (not a key, already there, 32 keys), then calls `approval_core.request("ssh-key", ...)`
   with the fingerprint and the comment. The answer is id, kind, what, expires_in; the code is never in it.
2. The front screen shows the code, the fingerprint start and end and the comment. The page shows the same two
   and polls `GET privacy/ssh/approval` every 2 s while its dialog is open (it reads `status.json` directly, no
   sudo; the time left comes from the boot clock).
3. `POST privacy/ssh/keys {"add": key, "id": id, "code": code}` validates the id (16 hex) and the code (6 digits)
   and runs `port-apply ssh add <key> --id <id> --code -`: **the code goes on stdin**, because arguments end in
   sudo's log and the process list. `port-apply` checks the key again, then `approval_core.confirm` spends the
   request, and only then is `authorized_keys` written. If the write fails the code is gone: the person asks
   again. Root typing `port-apply ssh add <key>` over SSH or the console (`is_root_direct`: euid 0 and no
   `SUDO_UID`) adds without a code. Removing keys and turning SSH on or off need no code.

On a board without a front screen (`BUTTON_BOARDS`) the answer to `request` has `presses` instead: the page shows the
number, `reset-button` reports each burst with `approval press`, and after both numbers the page posts
`{"add": key, "id": id, "pressed": true}`, which runs `port-apply ssh add <key> --id <id> --pressed`. Root checks by itself
that the presses came (`approval_core.confirm_pressed`); a code is refused there.

A key's comment may be any printable ASCII `port-apply` takes (up to 100). The request binds the whole comment
(by its sha256, which `confirm` compares), and the screen and the page show a cleaned one: only `A-Za-z0-9@._ -`,
every other character as `?`, cut to 64 characters with `...`. Two comments that clean to the same text are still two
different subjects. There is no `approval request` command: `port-apply` and `sys-apply` check what is asked and
call the core themselves (a request made with a bare `approval` would have a subject nobody checked). The code is
accepted only on stdin (`--code -`) from sudo; root typing at a console may give it as an argument. The page's
Cancel runs `port-apply ssh cancel <id>`. Keys added
from the web before this version were not approved by anyone at the device: review the list.

### Image install in root

`sys-apply` (root) decides about an image itself. The extras service stages `image.squashfs`, and the
`manifest.json` and `manifest.json.sig` it got with the release, in `/userdata/system/update` (0700
`rm10-extras`); `update.py` writes the pair beside the image when it stages one (and not at all when the release
has no signature). Root never trusts the service's own verdict:

- **Copy, not link.** `take_update` opens the staged file `O_RDONLY|O_NOFOLLOW`, requires a regular file owned
  by `rm10-extras`, and copies it through that descriptor into a new file (`O_CREAT|O_EXCL|O_NOFOLLOW`, 0600) in
  the root-owned `/userdata/system/os`, hashing sha256 while copying, then `fsync`. The service may keep
  a descriptor open and write after any check, so a link (which is the same inode) would not freeze anything; the
  copy is a different inode with `st_nlink == 1` (tested, with a write through a descriptor opened before the
  take). Then the source is removed. The manifest (64 KiB limit) and the signature (16 KiB) are taken the same
  way into memory; missing, not the service's, or over the limit counts as unsigned.
- **Verification by root.** The ML-DSA-65 signature of `manifest.json` against `/usr/share/rm10/release-key.pub.pem`
  with the same `openssl pkeyutl -verify -pubin -inkey ... -rawin -in ... -sigfile ...` as `update.py:verify`;
  the manifest's sha256 and size must equal the copy's; the signed version must be newer than the running
  `VERSION_ID`, by the same `parse_version` as `update.py` (the helper runs `python3 -I` and cannot import it:
  a test compares the two on a list of versions).
- **Access policy.** Only after the signature verified, the copy's `ACCESS_POLICY` is read with `_release_of`
  (`mount -o ro,loop,nodev,nosuid,noexec`); lower or unreadable counts as lower. An image that is not signed is
  never mounted before the person approves it.
- `sys-apply install-update` without arguments installs only an image that passes all of that, with no code.
  Anything else is refused and the staged files stay. Root over SSH or the console (`is_root_direct`) installs
  without checks or code, as with keys.
- `sys-apply install-request` is for the rest (unsigned, bad signature, not newer, lower policy). It refuses
  before bothering the person when nothing is staged or when the image would install without a code, makes the
  copy (hashing it), calls `approval_core.request("install", {sha256, size})` and prints id, kind, what and
  expires_in (never the code). The copy stays as `/userdata/system/os/incoming.squashfs` with
  `incoming.json` (id, sha256, size): one at a time, a new request replaces the earlier copy.
- `sys-apply install-update --id <id> --code -` (the code on **stdin**) rehashes the copy, calls
  `approval_core.confirm("install", {sha256, size}, id, code)` (which spends the request) and installs THAT copy
  with `os-slot install`. The copy must be a regular file of root's with one link. A wrong code leaves the copy
  for the remaining tries; if the install itself fails after the code, the copy goes and the person asks again.
- **Sweep.** At the start of every `sys-apply` call (without waiting for a copy in progress), and at each start of
  `rm10-extras.service` (`ExecStartPre=-+ sys-apply sweep`), a pending copy goes unless its request is still
  `waiting` for that id: expired, refused, burnt, replaced, done, or leftovers with no request (a copy without
  `incoming.json`, `incoming.new`, `.release` caches). The approval helper does not sweep, so a copy of an
  expired request stays until the next `sys-apply` call (the System page makes one) or the next start.
- **Space.** The service's `_room_for` reserves twice the image size (the staged file and root's copy exist
  together while root works) plus the spare, so a download or upload that would leave `/userdata` almost full is
  refused. The copy is removed when copying fails (full disk).

- `sys-apply install-cancel` drops the pending copy and ends its request (`approval_core.cancel`: state
  `cancelled`, the code file goes, no pause as after a Refuse). The page's Cancel and Discard call it; it only
  ends the request whose id `incoming.json` holds, so it cannot end a key's request.

### Install flow from the web and the screen

`update.py` keeps one job. After the image is staged (`ready`), the paths are:

- **Signed** (`signed: true` from the check made here): `POST update/install {"unsigned": ...}` runs
  `sys-apply install-update` with **no arguments**, and root checks everything again. If root finds more than the
  check made here did (a lower access policy, say) it answers "it needs the code from the screen": the job goes back to
  `ready`, not signed, with root's reason in `why`, and the page offers the next path.
- **Not signed** (and the person ticked "I trust where this file came from" and pressed Install anyway, which
  sends `unsigned: true`; an uploaded file goes the same way): `install` runs `sys-apply install-request`
  through `run_helper_out` (which keeps stdout) while the job is `copying` (root copies the image: a busy state,
  the bar at 100%), then the job is `approving` with `id`, `kind`, `what` (`sha256 <16 hex>, <bytes> bytes`) and
  `expires_in`. The staged files are gone by then (root took the copy), so a request that ends without an
  install ends the job too (`error`: "Nothing was installed. Download or send the image again."). `state()` makes that
  turn by reading root's `status.json` (`_reconcile`): expired, refused, cancelled, burnt, replaced, done. A
  status file that cannot be read ends the job too: `approval.status()` returns none on an `OSError`, and `_reconcile`
  ends the job on none (a missing file is the same as a request that is gone).
- `POST update/install {"id": ..., "code": ...}` validates 16 hex and 6 digits first, then runs
  `sys-apply install-update --id <id> --code -` with the code on **stdin**. Root's one-line refusals map to the job
  by `approval.reason_of`: `wrong` keeps the request (the dialog shows the tries left), `burnt`, `expired`,
  `refused`, `replaced`, `none` (no image waits) end it, `wait` is a request made too soon (an error, the image
  stays `ready`), and anything else after the code was spent is an install failure (the running version stays).
- `GET update/approval` is `ports.py`'s status for the SSH key, moved to `rm10extras/approval.py` and shared: the
  page reads root's `status.json` (no sudo, no code, the time left from the boot clock) every 2 s only while its
  dialog is open.
- **Discard** (and starting a download or upload while a request waits) runs `install-cancel`, so root's copy
  does not outlive the page's Cancel. When root cannot be reached the discard still happens; the copy then goes with
  its request (expiry, the next `sys-apply` call's sweep, or the next start).

**From the front screen** (Update, hold Install): a signed release installs as before and restarts. For one that is
not signed the screen already shows the "not signed" warning, and the second hold on it is the person's yes
(the screen has no separate "Install without verification?" dialog: that warning page is it). The screen route
`screen/apply {"unsigned": true}` asks root for the code like the web does (job `approving`, `by: "screen"`). The
web must not show a code to the person who just asked at the device, and the extras service cannot read the code,
so the screen does both halves itself: it reads `/run/rm10-approval/request.json` (group `rm10-screen`, 0640) for
the code of the id the job gave, and posts `{id, code}` to `screen/approve`, which runs the same
`install-update --id --code -` and restarts. The hold on the "not signed" warning is the person's yes, and the
screen reads the code only because of it: `approve_own` acts only while a hold armed it (one-shot, at most 10 min, cleared at
first use; see below for the new download), only for a request made after the hold (`expires_at - 300 >= hold - 1`) and only when the request's
sha256 and size are those the job names (`web_own_accept`; the extras computes them from the image it staged). Without
that rule a compromised extras service could serve `job: approving` with a request id of its own and have the code
posted back to it. The limit that remains: a compromised extras can still swap the staged image at the moment of a
genuine hold: the request then names the swapped image's hash, the job names the same one, and the person is not
shown a hash for an install the screen started itself. The screen
marks that id as its own (`web_own_id_set`), so no "WEB REQUEST" screen shows for it; from the moment of the
hold until the id arrives (at most 60 s, ended as soon as the id, an error or a restart shows) install requests are
not shown either, because root copies the image before the id exists. If the code cannot be read (the request was
replaced or expired) the screen posts `screen/cancel`, which discards the job. A request the web made is not the
screen's: `screen_state` shows it as an image that is ready, not verified (no id), and the screen's own hold makes a
new request that replaces it. The screen's own hold also works through a new download: the hold arms the
screen for one request, read at most 10 min after the hold. Past that the hold is spent: the screen cancels that
install, and the person holds again.

**Who can read the panel.** `kvmd` is in group `video` (`kvmd.mk`: it needs `video` for `/dev/mpp_service` and
`dma_heap`, which `99-kvmd.rules` gives to that group). The kernel has `CONFIG_FB=y` and
`CONFIG_DRM_FBDEV_EMULATION=y`, and `50-udev-default.rules` gives `fb0` and the DRM `card*` nodes to group `video`
with mode 0660, and `/sys/class/backlight/*/bl_power` and `brightness` were set to `video` by the screen's rule. So
kvmd, and anything that runs as it, could read the code off the panel, draw a fake screen over it, or turn the
backlight off. `os/package/rm10-screen/61-rm10-screen.rules` (it runs after the default rules) now gives
`/dev/fb[0-9]*` and `/dev/dri/card[0-9]*` to group `rm10-screen`, mode 0660, and the backlight files to
`rm10-screen`. The screen app opens only `/dev/fb0`, `/dev/input/*` and the capture chip's subdevice (group `kvmd`),
so it no longer needs `video`, and `rm10-screen.mk` does not put it there. kvmd keeps `video` for `mpp_service` and
`dma_heap`. Nothing else in kvmd's code (the built `site-packages/kvmd` has only `edidconf` naming a backlight-like
string, unrelated) or in ustreamer's source (`libs/drm`, the DRM output of the original, which this build does not
use for the panel; it opens `/dev/video*` and the subdevice) opens the framebuffer or `/dev/dri/card*`. The DRM render
nodes (`renderD*`, mode 0666 by default) draw nothing on the panel and are left alone. To check on the device, see
[device-tests.md](device-tests.md).

### Threat model and known limits

In scope: a **web login** (any user of the web password, or a stolen session) must not reach root without someone
at the device. Root makes, stores and checks the code, checks kind, subject and id again, and the screen reads it
through its own group, so the unprivileged service never has it at rest. Two ways to root are closed for a web
session by that code: adding an SSH key, and installing an image that is not signed by the project (or that root
finds lower in access policy).

Out of scope, and said plainly: the `rm10-extras` process itself. If code runs in it, it can do more than the web
page:

- it holds `sudo` to the helpers with any arguments, and relays what the person types, so it can show the person a
  different key than the one it asks root for (the screen shows root's, so the fingerprint on the screen is the
  truth: compare it);
- it reaches the Wi-Fi supplicant's control socket (group `netdev`). The earlier worry was loading code into root
  through it. An audit of this build found `wpa_supplicant` 2.11 has no `dlopen`, no OpenSSL engine support and no
  EAP compiled in, so `SET pkcs11_module_path`, `SET opensc_engine_path` and `SET load_dynamic_eap` load nothing.
  What remains is a file-system effect: `SET ctrl_interface DIR=<dir> GROUP=netdev`, `SAVE_CONFIG`,
  `SET ctrl_interface <original>`, `RECONFIGURE` can make root `chown` or `chmod` a directory of its choosing to the
  group. That is a step toward root only with a directory whose ownership matters, and it is the reason the socket stays
  in the "out of scope" list rather than the closed ones;
- it can read and write the framebuffer only if the panel's group is wrong: the udev rule of the screen gives
  `fb0`, the DRM card and the backlight to `rm10-screen` alone, so a compromised extras or kvmd cannot read the code
  off the panel or draw a fake one (see "Who can read the panel" above; check it on the device);
- it serves the pages, so it decides what the page shows;
- it writes the staged image and manifest, so it can swap them for others before root copies them; the person is
  shown root's hash, which is what to compare;
- a rollback to an older signed image of the same access level is allowed.

What a web login can still do, with no code from the front screen (read from the routes of `ports.py`,
`network.py`, `system.py`, `twofa.py`, `update.py` and the helpers behind them):

- turn SSH on or off, and remove keys, with keys already present (a key someone approved earlier, or one added
  before this version: review the list). Adding one needs the code;
- take a **signed** update from the project's release (downloaded here, checked by root against the project key,
  newer, same or higher access policy), restart, go back to the other image of the same or higher access policy,
  and factory reset (which also erases the screen PIN, the two-factor key and the keys);
- remove the front screen's PIN, which is what makes the code appear on a locked screen only after the PIN: a web
  login can remove the PIN, then ask. Whoever must be at the device is still at the device (the screen wakes and
  shows the code), but the PIN is not a second barrier against the web;
- turn two-factor login off, set the time servers and the time zone, change the HDMI privacy mode, join, forget and
  reorder Wi-Fi networks and set the cable and the device name (the network and the clock steer where updates come
  from and whether codes of the two-factor login match);
- save or remove the GitHub token, turn the daily check on or off, discard an image.

What it cannot do from the web: the serial console and the virtual media switch (front screen, behind its PIN),
the first password of a factory-fresh device (a code from the screen) and, since this change, add a key or install
an unsigned image without the code on the front screen.

Owner nuisance, never an approval: a web session can replace the owner's request every 10 s (the minimum
interval), so the code changes under them and the screen comes to the front once for each new id. The person can
leave it with **Later** (the code is hidden for that id; the request keeps its time) or **Refuse**. The panel is
kept awake only for the first 2 minutes of each new id, so asking again and again keeps it lit only for as long as
new ids come; the lock screen's note stays while a request waits. A web session that burns codes (3 wrong codes
spend a request) also delays the screen's own unsigned install, because the waits (60 s doubling to 1 h, 24 h from
10 burns in a row, and 1 h again for the next burn once a 24 h wait is served) are shared by every request: the person waits it out or runs `approval reset` over SSH.

## Button recovery

An owner whose front screen is dead, or who lost every way in, sets a new web password by being at the device.
This part of the work is the protocol in root, the setup API and the setup page, and the reset button's daemon
(`reset-button`), which writes the window and counts the presses.

**The threat.** `/setup/` and `/api/extras/setup/` are served to the whole LAN without a login. A rule such as
"setup takes no code for 10 minutes after the button" would let any device on the network poll the page and
set the password first. So the presses must confirm one browser. A stranger on the network may cause a refusal
(a denial of service) but must never take over. A compromised `rm10-extras` is out of scope (it already serves
the page), but it must not open the window or confirm a claim by itself: it reaches root only through
`sudo auth-apply <cmd>`, and what it cannot do is written by root files it cannot write.

**The protocol** (all state in root-owned files under `/run/rm10`):

1. **The window.** `/run/rm10/presence.json`, `root:root 0644`, `{"until": <CLOCK_BOOTTIME seconds>}`. The
   reset button writes it after running the web reset, with `until = now + 600`. `auth-apply` only reads
   it: a file that is missing, unparseable, a symlink, not root's, writable by others or past its deadline is
   no window.
2. **`auth-apply claim`** (through sudo from the extras; stdin has an opaque tag of the asker, its address).
   Refused (exit 2, nothing written) without a window, or when `/run/rm10/web-setup` is gone (the device has
   a password), or while a claim is confirmed and not yet used. Otherwise it makes a claim: a token of 32
   random bytes (urlsafe base64, 43 characters) and two numbers N and N2, each uniform from 4 to 9
   (`secrets`; never 3, the count of the opening gesture). It stores `sha256(token)`, N, N2, the creation
   time, the tag and the state `pending` in `/run/rm10/presence/claims.json` (folder `0700`, file `0600`)
   under a `flock`, and prints `{"token", "n", "expires_in": 120, "grace": 60}`. A claim lives 120 s from its creation
   (an expired one is told as `expired` for 60 s more, then pruned, and it is a contender meanwhile). At most
   8 claims are active (pending or second; refused and expired ones are out of the cap) and 2 per tag. A tag
   that still has an expired claim in its grace gets "Wait N s" (the page keeps "Ask again" disabled with a
   countdown in the expired view, and "Ask for a number" in the start view after a 429), so the owner's next burst is not counted as two browsers. A confirmed claim and a
   full cap are refused with the very same words, so a stranger cannot tell that the owner is confirmed.
3. **`auth-apply claim-state`**: the token on stdin (never in argv, which sudo logs). Prints
   `{"state": pending|second|confirmed|refused|expired|unknown, "window": seconds left}`; in `second` also
   `n2`, only to the token's holder; for `refused` a `reason`: `two`, `count` or `expired`. The hashes are
   compared with `hmac.compare_digest`.
4. **`auth-apply claim-confirm <count>`**, root without sudo only (the test of `totp-off`: refused when
   `SUDO_UID` is set). The reset-button daemon calls it after a burst of presses. Two stages: a burst equal
   to N moves the claim to `second` (the page then shows N2), and a burst equal to N2 confirms it. Every
   claim still stored and asking (pending or second, an expired one in its 60 s grace too) is a contender:
   two or more are all refused (reason `two`), at either stage and whatever the count; a lone one that
   expired is refused (`expired`); a wrong count at either stage refuses it (`count`: the browser asks
   again and gets new numbers). No contender, no window, or a confirmed claim still unused: nothing.
   Prints `{"result": second|confirmed|refused|none}`. A confirmed claim is good for 120 s; after that
   it is gone and a new claim can be made (a reload that lost the token is not stuck).
5. **`auth-apply first admin`**: stdin is the password, and optionally a second line, the claim token. Without
   it, nothing changes: the extras have checked the screen's code. With it, root needs a live window and a
   confirmed claim whose hash matches, held under the claims lock until the password is in. On success (by
   either path) the window file and every claim are deleted, so a set password always closes the window.

**What the web does** (`setup.py`): `GET state` carries `button.window`; `POST claim` is limited per source
(6 a minute here, 2 active claims per source in the helper), answers 409 without a window and 429 at a
limit (the 429 carries `retry_after`; the page counts it down on "Ask for a number" too);
`POST claim-state` is answered from one snapshot of all claims, read through `auth-apply claim-states` at
most once a second, one read at a time and shared by every browser, so its cost does not depend on how many
look (and a flood of `GET state` or `claim-state` makes no queue of root helpers; the window is read from the
same snapshot). A browser finds its claim by the sha256 of its token; an unknown hash is "unknown" without a
helper call. `POST password` with a token first looks the token's hash up in the same snapshot: only a claim that is
confirmed there (read again once, twice at most, when it is known but not yet confirmed) goes on to the lock and to
`first`; any other token is refused at once with no lock, no helper and no wrong-code count, so made-up tokens
cannot queue ahead of the owner. Root still checks the claim in `first`. `first` runs under its own lock and
never waits for the other routes. A claim
costs one root helper, at most 2 at once, and at most 4 wait; `POST password` takes `token` in place of `code`.
The page keeps the token in memory only, and in the code form it looks at the state every 3 s, so a page
opened before the button was pressed moves to the button flow.

**What rm10-extras sees.** `claim-states` gives the web service each claim's state and numbers (n, and n2
in the second stage), keyed by the hash of the token. That is fine: confirming takes physical presses at
the device, which rm10-extras cannot make, and a compromised rm10-extras can already make claims of its own
and read their numbers. The tokens are never sent: root keeps only their hashes.

**What the reset-button daemon does** (`/usr/libexec/rm10/reset-button`; the protocol relies on it):

- (a) The opening gesture's 3 presses, and any burst that starts within 5 s after the window opened, never
  reach `claim-confirm`.
- (b) A burst is presses less than 3 s apart, and it ends 3 s after its last press. Each press is a short one:
  the button is down for less than 1 s (a longer press is not counted, and a hold of 10 s is the factory
  reset). The page asks for about one press a second, well inside both limits.
- (c) Opening a window (the gesture) deletes `claims.json`, so claims of an earlier window are gone.
- (d) The web reset recreates `/run/rm10/web-setup` before the window opens, because `claim` is gated on
  that flag.

The daemon is a class with no I/O (`Gesture`: events and ticks in, actions out) and a thin shell around it, so
`test_reset_button.py` feeds it presses and a clock and runs it against the image's own `auth-apply`. Details:

- A press is down less than 1 s to count. A press of 1 s or more is not counted and ends the burst at once. A burst
  ends 3 s after its last release (presses 2.9 s apart are one burst, 3.1 s apart two). The factory reset is
  unchanged (10 s held, released earlier cancels) and works at all times, a web reset in progress included.
- Durations come from the events' timestamps, with the event clock set to `CLOCK_MONOTONIC` (`EVIOCSCLOCKID`), so a
  change of the wall clock cannot distort a press; timers are monotonic, and the window is `CLOCK_BOOTTIME`.
  If the ioctl fails, the kernel's wall-clock stamps are mapped to monotonic with the offset between the two
  clocks taken at each read, never later than the read. A stamp that maps to before the previous read proves a
  step of the wall clock and is taken as of this read, so a press cannot stretch back to an old read into a hold. The button is handled before the files are looked at, and
  the looking is its own step, so a failed look cannot lose a release or stop a hold. On `SYN_DROPPED` the events up
  to the next `SYN_REPORT` are dropped and the key is read with `EVIOCGKEY`: if it is up, the press and the burst
  are cleared without acting. While events are dropped no hold fires: the key state decides.
- A burst of exactly 3, window or no window: `presence.json` is deleted (the old window ends with the gesture),
  `systemctl --no-block start rm10-web-reset.service` runs, then `claims.json` is deleted (contract c; always under
  the claims lock `auth-apply` takes, waited for at most 5 s, and never unlinked without it). The daemon follows `web-reset.json` without blocking, until a record
  that is this run's (`started` at least the boot second read before the start; `web-reset` writes `started`) says
  `ok` or `failed`, and gives up after 330 s. When the gesture finds a run already going (started by root over SSH or
  by the screen), `systemd` writes no new `running` record, so the daemon joins it as the screen does: after it read a
  `running` record with an older `started` since the gesture, and 5 s without any record of its own (one that began at or after the gesture ends the joining), it takes that
  run's end (an `at` from the gesture's second on). With the result in and `/run/rm10/web-setup` present (contract d)
  it writes `presence.json` (`root:root 0644`, `until` = whole `CLOCK_BOOTTIME` seconds + 600, an integer, a
  temporary file made with `O_EXCL|O_NOFOLLOW` and renamed). Right before the rename it deletes `claims.json`
  again, under the claims lock, which it holds through the rename, so no claim of the time before is there when the
  window opens (and if the lock cannot be had, or the write fails, no window opens: the daemon counts a window as
  open, for the 5 s rule and the view, only once the file is written). Without the flag it opens no window and logs why.
  A `failed` run, its own or a joined one, opens it only when `auth-apply has` (as root) says the web has no
  password: exit 1 and `none` on stdout (`has` prints `set` or `none`, since Python also exits 1 on a crash; any
  other answer counts as a password): the flag alone is not enough when a password file could not be emptied.
  Bursts that end while the web reset runs are ignored.
- A burst of 1 or more that is not 3, while a window is open and when it started 5 s or more after the window
  opened (contract a), runs `auth-apply claim-confirm <count>` as root (no sudo) and logs the burst and the
  result, never a token. A window the daemon finds (it was restarted, or a look failed) counts as just opened, so the 5 s run from
  when it was found.
- A burst of exactly 5 with no window open and no approval waiting runs `net-apply share off`: the bridge of the
  Wi-Fi to the cable stops and its saved choice goes. Within 15 s after a burst for an approval it is ignored, as
  one of 3 is. Every other burst is logged and ignored.
- No exception ends the loop (each action fails alone and is logged). A missing input device at start is
  today's behavior: exit 1, and the unit restarts it.
- For tests only, `RESET_BUTTON_ROOT`, `RESET_BUTTON_SYSTEMCTL`, `RESET_BUTTON_AUTH_APPLY`,
  `RESET_BUTTON_APPROVAL`, `RESET_BUTTON_NET_APPLY` and `RESET_BUTTON_FACTORY_RESET` move the paths and commands (a test checks that the unit sets none).

**The view file** `/run/rm10/button-recovery.json` (`root:root 0644`, written atomically when it changes and at most
once a second, no secret; a failed write is tried again) is what the front screen reads (the exact format it accepts is in
[Front screen view file](#front-screen-view-file)):

```json
{"phase": "closed", "until": null, "presses": 0, "asking": 0, "confirmed": false, "last": null}
```

- `phase`: `resetting` (the web reset runs), `open` (a valid window) or `closed`. It is `closed` also when
  `presence.json` is gone (a set password deletes it) or past its `until`; the file then says `closed` and stays.
- `until`: the window's end in whole `CLOCK_BOOTTIME` seconds (an integer) while `open`, else `null`.
- `presses`: short presses of the burst in progress (counted at release), 0 when none.
- `asking`: claims that are `pending` or `second` and not expired; `confirmed`: a confirmed claim that is not past
  its 120 s. Both are 0 and false unless `open`. The daemon reads `claims.json` itself (it is root), under a shared
  `flock` on the lock file `auth-apply` uses, only when the file's modification time, inode or size changes (no
  helper is started every second). A bad file means 0.
- `last`: `null`, or `{"result": "second"|"confirmed"|"refused"|"none", "reason": "two"|"count"|"expired"|"", "at": <boot seconds>}`
  of the last confirm burst (the reason of a refusal is read from the claims it refused). A new gesture clears it.

**What a stranger on the LAN can and cannot do.**

- It can read that a window is open (`button.window`, a number of seconds).
- It can ask for claims (up to 8 active, 2 per address, a few a minute). With the owner's claim alive too,
  the two are refused together when the owner presses: the owner sees "ask again". It can keep doing that
  while the window is open (up to 10 minutes): a denial of service, not a takeover.
- It cannot confirm a claim: that needs root without sudo, which only the button's daemon has, after
  presses counted at the device. Nor learn another browser's token (only its hash is kept; 256 bits).
- It cannot set the password without a confirmed token of its own. A burst from someone with no claim of
  their own (the owner pressing again to be sure the gesture took) confirms a stranger's claim with a
  probability of 1 in 36 per two stray bursts in a row, made with no live claim of the owner (a match at
  each of two stages, each 1 in 6), and only when exactly one stranger claim exists. The gesture's own 3 never matches, since N and N2 are never 3.
- Once a claim is confirmed, no new claim is made until it is used or its 120 s end, so a stranger's later
  claim cannot ride on the owner's presses.
- What stays open: a person at the device who reads N and N2 off the screen of a browser that is not theirs
  can confirm it. Being at the device is the proof this design asks for.

### Front screen view file

`/run/rm10/button-recovery.json`, `root:root 0644`, written atomically (a temporary file and a rename) by the reset
button's daemon at each change. It holds no secret, and never the numbers to press (they belong to one browser; the
front screen never shows them either). JSON, one object:

```
{"phase":"closed|resetting|open","until":null|<boot seconds>,"presses":0,"asking":0,"confirmed":false,
 "last":null|{"result":"second|confirmed|refused|none","reason":"two|count|expired|","at":<boot seconds>}}
```

| Key | Value |
| :--- | :--- |
| `phase` | `resetting` (the web reset runs), `open` (the window is open) or `closed` |
| `until` | `CLOCK_BOOTTIME` second the window ends: a number only while `open`, `null` otherwise. Whole or decimal (`1834`, `1834.0`, `533765.008019`) |
| `presses` | the burst in progress, 0 when none (whole, at most 9999) |
| `asking` | claims that are active (at most 9999); 0 unless `open` |
| `confirmed` | a claim is confirmed and not yet used; `false` unless `open` |
| `last` | `null`, or the last answer of `claim-confirm` and the boot second it came at (`at`: whole or decimal, as `until`); `reason` may be missing, `null` or `""` (no reason). A new gesture clears it |

When the window ends the file stays and says `closed`; it is not removed. `closed` and a missing file both mean
the screen shows nothing. The front screen reads it once a second (`btnread.c`: `O_NOFOLLOW`, nothing of 512 bytes
or more, or with a NUL in it). This subsection is the one contract of the file; the daemon's own description points here. The keys may come in any order and with white space between them, but the types are strict: numbers that are not negative (`until` and `at` with up to 10 digits before the point and up to 17 after it (Python's shortest float text, `1514.9935834359999`; the first 9 count), no exponent; the counts whole), the three phases, the four results, a key once, no key that is not in the table. Anything
else, an unknown word included, is taken as no file. What it shows is in [front-screen.md](front-screen.md).

## Web reset

`/usr/libexec/rm10/web-reset`, run as root by `rm10-web-reset.service` (oneshot, `RequiresMountsFor=/userdata`, no
`[Install]`: started on demand, by the device only). For an owner who lost the password or the two-factor phone:
it clears web access and nothing else.

**Clears:** the live approval request and `budget.json` (`approval reset-web`, under the approval lock);
`totp.secret` and `totp.wrong` (`auth-apply totp-off` as direct root); `htpasswd`, `ipmipasswd` and `vncpasswd`,
emptied in place so owner and mode stay (as in `factory-reset`); and every open web session. It makes
`/run/rm10/web-setup`, so nginx sends `/login` to `/setup/`.

**Keeps:** network, Wi-Fi (the setup hotspot, which stops with extras, comes back after them if it was on, so a setup
by phone is not dropped; a failure to start it is only logged), SSH keys and the SSH switch, the HTTPS key and certificate, the front screen's
settings and PIN, both OS slots and the device's identity (what `factory-reset` erases on top of this).

Order, and why:

1. Stop `kvmd-nginx`, `rm10-extras.socket`, `rm10-extras-screen.socket` and `rm10-extras.service` before any file changes. Every web session ends, and the extras service (which
   may run `auth-apply` through sudo) is down, so an old session cannot set a key of its own between the steps and
   lock the owner behind it. If the stop fails, or one of the four units is still active, no file is touched (as when
   `totp-off` fails), the web comes back at the end and the result is `failed` at `stop-web`. The sockets go too: the front screen polls extras all the time, and a socket still
   listening would start the service again before `htpasswd` is empty, and `setup.py` would cache `needed()` as
   false.
2. Approval, so no wait or request outlives the reset.
3. TOTP before the password: a run that stops half way never leaves a device with no password and a key an old
   phone must answer. If `totp-off` fails, nothing after it is touched (run it again). As direct root, `totp-off`
   also takes `totp.wrong.lock` and removes `totp.wrong` even when the key is already empty.
4. The three password files, then the flag. Each is emptied with `true >`, not `: >`: a failed redirection on a
   special builtin ends a POSIX shell (dash), and the steps after it and the status file would be lost. A file that
   cannot be emptied is logged (step `passwords`) and the others still are. The flag is made anyway: while `htpasswd`
   still has the old password, the setup page asks for it (`needed()` reads `htpasswd`), finds one and sends the
   person to the login, so the flag does no harm. The result is `failed`, two-factor is already off, the old password
   still works, and the reset can be run again.
5. `restart kvmd`, then `try-restart kvmd-janus kvmd-vnc kvmd-ipmi`: after every file has changed, so no stream or
   client survives with the old state. `try-restart` leaves alone a unit the owner stopped (the VNC and IPMI units are
   off unless turned on). Setup works without kvmd.
6. Whatever failed before, the web comes back: `start` the two sockets, `restart` (not start) `rm10-extras.service`, so it
   always comes up after `htpasswd` is empty even if something woke it, because `setup.py` caches `needed()` once a
   password exists; then `start kvmd-nginx`. The web never stays down.
7. `restart --no-block os-commit.service` last (as `port-apply` does), so os-health does not watch the restarts above
   and fail a good update trial. Its `ExecCondition` makes it do nothing outside a trial.
   A reset in the last minute or two of an update trial can still roll the update back: `os-slot guard` reboots at a fixed
   600 s, and os-health needs its 60 s hold after the restart. The data and the first setup survive. The script does not
   refuse during a trial: that would block the owner's recovery for up to 10 minutes.

`/run/rm10/web-reset.json` (0644, no secret): `{"result":"running"|"ok"|"failed","step":"<name>","started":<seconds since boot>,"at":<seconds since boot>}`; `started` is the second of the run's own `running` record, the same in every record of the run.
It says `running` (step `start`) before the first step, so the screen reads progress and not the last run's result.
`step` is the last step on success (`os-commit`) and the first one that failed otherwise (a failed `start-sockets`, `restart-extras` or `start-web` wins over an earlier one): `stop-web`, `approval`, `totp`,
`passwords`, `flag`, `restart-kvmd`, `restart-others`, `start-sockets`, `restart-extras`, `start-web` or `os-commit`; `killed` is written by `--after`. The script exits 1 when it is `failed`.
The unit has `TimeoutStartSec=5min`, and two `ExecStopPost` lines: `web-reset --after` rewrites a status that still says
`running` (the run died: the timeout, a hung `systemctl`, a stop from outside) as `failed`, step `killed`, and leaves an
`ok` or `failed` one alone; then `systemctl --no-block start` of the sockets, extras and nginx, so the web never stays
down with the script.

**Callers.** The front screen is one: on Web access (Device, the WEB row) the owner holds a button for 2 seconds, and the
app runs `sudo -n /usr/bin/systemctl --no-block start rm10-web-reset.service`. The line in `os/package/rm10-screen/sudoers`
names exactly those arguments, no wildcard. `--no-block` returns at once, and the app is its own service, not in
`rm10-extras`' cgroup (the reset stops that service, and what runs in its cgroup goes with it); the reset button is the
next caller. The screen then reads `/run/rm10/web-reset.json` once a second: the screen is Resetting from the hold until a result of this run comes (`running` is not a result), then
`ok` is Done and `failed` is one of three ends by `step`: the first step that failed, except that a web that did not come back wins (the
first of `start-sockets`, `restart-extras`, `start-web` that failed names the record, over any earlier failure, so
"try again" is never said with the web down). `stop-web` or `totp` (password not changed), `approval`, `passwords`, `flag`, `restart-kvmd` or `restart-others` (part may remain, hold again),
`start-sockets`, `restart-extras`, `start-web`, `killed` or an unknown step (the web did not come back). A failed
`os-commit` alone is shown as Done: the web is back and every file is cleared. The start command failing is
"password not changed". A file from an earlier run is not this run's result. Every record carries `started` (the boot second of the run's own
`running` record, kept by the final one and by the `--after` one). The screen reads the boot second just before it runs
the command, and a record is this run's when its `started` is at least the whole second of that read. So a run that
ended in the hold's second, or before it, is ignored. A hold while a run is already going (root started it over SSH)
joins it: systemd writes no new running record, so the screen takes that run's end (an `at` from the hold's second on)
only after it read a `running` record with an older `started` since the hold, and 5 s without a record of its own.
Without that sight it waits for its own record, or gives up. A result stays on the screen
for 30 s before it may go home or to sleep (counted from when it came), only while that screen is the one shown. After 330 s (the unit's 5 min and a margin) with no result
of this run, the screen says Failed. While the extras' sockets are gone (tens of seconds) the screen keeps working: its
calls to them fail and it shows what it last knew. It knows whether the web has a password from the flag
`/run/rm10/web-setup` (a stat); it cannot know whether two-factor is on (`totp.secret` is kvmd's and is a secret), so
the idle line says only `PASSWORD SET` or `NO PASSWORD YET`.

**Not reachable from the web.** No line of `os/package/rm10-extras/sudoers` names the script or the unit (a test
checks it). Starting a system unit as `rm10-extras` would go through systemd's D-Bus interface, where a non-root
caller needs polkit to be let in. `rm10_defconfig` and the packages do not enable polkit and no D-Bus rule or sudoers
line gives that user the right (read from the build files, not yet checked on a built image: try
`systemctl start rm10-web-reset.service` as `rm10-extras` on a device).

## Hardening (needs the device)

Written without the device in hand and not yet tried on it: the checklist is "Hardening (needs the device)" in
[device-tests.md](device-tests.md). What each part guards against:

- **Kernel options** (`patches/kernel/rm10.config`, each checked with `olddefconfig` against the tree). Heap:
  `SLAB_FREELIST_HARDENED`, `SLAB_FREELIST_RANDOM`, `SHUFFLE_PAGE_ALLOCATOR`, `INIT_ON_ALLOC_DEFAULT_ON` (a heap
  overflow has no known neighbour, and old contents are not leaked). Stack: `STACKPROTECTOR_STRONG`,
  `SCHED_STACK_END_CHECK`. Kernel and user memory: `ARM64_SW_TTBR0_PAN` (the cores, Cortex-A53, have no hardware
  PAN), `HARDENED_USERCOPY`, `FORTIFY_SOURCE`, `RANDOMIZE_BASE` (random address of the kernel image, but only when the bootloader passes
  `/chosen/kaslr-seed`: the cores have no RNDR to fall back on, and the stock U-Boot probably passes no seed, so
  until the KASLR check in [device-tests.md](device-tests.md) says otherwise, count the address as fixed).
  `STRICT_DEVMEM` and `IO_STRICT_DEVMEM`: `/dev/mem` does not reach RAM or memory a driver owns.
  `SECURITY` and `SECURITY_YAMA`: the ptrace limit below. `SHUFFLE_PAGE_ALLOCATOR` only works with
  `page_alloc.shuffle=1`, which is in the `bootargs` of the device tree. `DEBUG_FS_ALLOW_NONE`: no debugfs. Off:
  `COMPAT` (the userland is 64-bit only), `LDISC_AUTOLOAD` (no module load by opening a tty) and
  `WL_ROCKCHIP` (the vendor Broadcom Wi-Fi drivers; the board has the AIC8800, and the rfkill power sequencing
  it uses is in `net/rfkill`, not under this option).
- **Sysctls** (`/usr/lib/sysctl.d/70-hardening.conf`): `kernel.dmesg_restrict=1` (the kernel log is for root),
  `kernel.kptr_restrict=2` (no kernel addresses, root included), `kernel.yama.ptrace_scope=1` (a process can trace
  only its own children, so a bug in one service cannot read another's memory). Nothing in the image reads
  `dmesg` as a user: the log bundle of `sys-apply` runs as root.
- **Device nodes and groups** (`99-kvmd.rules`, the users tables of the `kvmd` and `rm10-screen` packages). The web
  server is in the group `kvmd` (it needs kvmd's and the streamer's sockets), so what is `0660 kvmd` is readable
  and writable by a bug in a web worker. What this changes: `hidg0..2` (the keyboard and mouse sent to the target)
  and the capture node are owned by `kvmd`, `0600`, so a worker cannot inject keystrokes; the capture chip's
  subdevice (EDID, timings) and the video memory sinks (JPEG and H.264, made by ustreamer) are in the new group
  `kvmd-media-read`, so a worker cannot write them (no fake frames, no EDID or timings change) or open the
  shared memory directly. What it does not change: the workers still reach the picture through the sockets of
  the group `kvmd` that nginx proxies to (`ustreamer.sock`, 0660 kvmd, with `/snapshot` and `/stream` and no
  authentication of its own; `janus-ws.sock` and `media.sock` the same). So "a bug in nginx cannot see the
  screen" is not true, and not claimed. Members of `kvmd-media-read`: `kvmd`, `kvmd-janus` (reads the H.264
  sink), `kvmd-media` (H.264), `kvmd-vnc` (JPEG and H.264, an opt-in service), and the front screen (the
  subdevice). `lt86102d` opens the subdevice as root. `patches/ustreamer/0008` adds `--sink-group` so the sinks
  are made in that group (0600, then the group, then the mode). The group has a fixed gid (990): with an
  automatic one every group after it in the users table would move by one (checked with Buildroot's `mkusers`),
  and files owned by group number, like the TLS key in `/userdata`, would change group. `kvmd-state` also sets
  the key's group by name at every boot.
- **Unit limits** (`<unit>.service.d/*-sandbox.conf`) for `kvmd-nginx`, `kvmd-janus`, `kvmd-media`, `lt86102d`,
  `wpa_supplicant@` and `rm10-ap`: capabilities cut to what each needs, `NoNewPrivileges`, system call filter
  (not for Janus), address families, no realtime, no setuid files, no personality change. Only options that
  need no namespace: `CONFIG_NAMESPACES` is off, so `PrivateNetwork`, `PrivateUsers`, `ProtectHostname` and
  the like would fail with 226/NAMESPACE. The mount namespace is a different case (see below). Not on `kvmd`,
  `rm10-extras` and `rm10-screen`, which run `sudo`.
  Note: the own Wi-Fi runs `wpa_supplicant` in AP mode, not hostapd.
  The system call filter, the address families, `LockPersonality`, `RestrictRealtime`, `RestrictSUIDSGID` and
  `MemoryDenyWriteExecute` are made by systemd with libseccomp, so the defconfig has `BR2_PACKAGE_LIBSECCOMP=y`
  (without it systemd is built with no seccomp and ignores these lines without an error), and `build-os.sh`
  cleans systemd when that setting changes.
- **Mount namespace.** `CONFIG_NAMESPACES` gates the user, net, pid, uts and ipc namespaces; the mount namespace
  (`kernel/nsproxy.c`, `CLONE_NEWNS`) is always built, and the image's units already use it (`PrivateDevices`
  in `kvmd-nginx`, `PrivateTmp` in `rm10-extras` and `rm10-screen`, `ProtectSystem` in `rm10-ap-dns`). The
  drop-ins still do not use `ProtectSystem` and the like: the rootfs is already read-only, and a wrong
  `ReadWritePaths` would only show on the device.
- **Left to the owner:** `dr_mode` in the device tree (whether the target port needs host mode) and the FIQ
  debugger.

## How to build

Needs `podman`, and nothing from the vendor image:

```sh
scripts/build-os.sh               # the release image
DEV=1 scripts/build-os.sh         # the development image (overlay-dev); never released
```

Buildroot, the downloads and the output live in the podman volume `rs-br`; the images in `/b/out/images`.

**Reproducible.** Two from-scratch builds of the same commit (`d4d976c`, 2026-12-07), in the same output
folder, gave byte-identical `rootfs.squashfs` and `boot-dev.img`. The first proof (`360765a`) only differed
in `python-yarl` and `python-propcache`, fixed in `patches/` ([README](../../patches/README.md)).
