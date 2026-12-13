# Serial console over the KVM USB

A serial port over the same USB cable that carries keyboard and mouse to the controlled computer. It is
for getting into the Comet when the network fails. **It ships off and only turns on by choice of whoever
administers the device.** Tracker #29.

## The risk

With the port on, the computer plugged into the KVM USB gets an entry point into the KVM itself. With the
login terminal on, any person or program on that computer can try to log in to the Comet without going
through the network. Only turn it on if you trust the controlled computer, and change the default
passwords first. PiKVM gives the same warning.

## How it works (own system, phases 2 and 3)

It follows PiKVM ([Serial-over-USB connection](https://docs.pikvm.org/usb_serial/)), in two independent
steps, both off by default:

1. **The port.** In `/etc/kvmd/override.yaml`:

   ```yaml
   otg:
       devices:
           serial:
               enabled: true
   ```

   `kvmd-otg` adds an ACM function to the USB gadget, and the controlled computer sees a serial port
   (`/dev/ttyACM0` on Linux, `/dev/cu.usbmodem…` on macOS). Without step 2, the port gives access to
   nothing: it is for exchanging data with programs that open it on purpose.

2. **The login terminal.** The `kvmd-otg-getty@ttyGS0` service puts a `getty` on the port, asking for user
   and password. `root` only gets in through it if `ttyGS0` is in `/etc/securetty`.

The kernel supports the function (`CONFIG_USB_CONFIGFS_ACM=y` in `patches/kernel/rm10.config`), but
nothing creates it without step 1. The image does not ship with either step on, and the update does not
turn them on.

## Phase 1

The transition image uses GL.iNet's kernel and USB gadget and does not offer the port.

## On the development device

The development image of the own system (`os/board/rm10/overlay-dev`) turns on both steps the PiKVM way,
so the development Comet is reachable without a network: the port through
`/etc/kvmd/override.d/90-dev-serial.yaml` and `kvmd-otg-getty@ttyGS0` with automatic root login, no
password. This only exists in that image, built with `DEV=1 scripts/build-os.sh` (its os-release says
`VARIANT_ID=dev`). The release image does not carry `overlay-dev`, and `scripts/release-image.sh` refuses
an image that does.

The own-kernel test (`research/own-kernel/deadman.sh`) did the same with a serial-only gadget, only in the
test kernel.

## The switch (phase 4)

The front screen (Access, behind its PIN) turns both steps on and off together; the Privacy extras page only shows it, with the warning above (`src/rm10-extras`,
helper `port-apply serial`). The one who logs in is `root`, with its password (decision of 2026-12-07):
the switch only turns on after the administrator sets a password over SSH (`passwd`), and `kvmd-state`
only rebuilds the port at boot while that password exists. The choice is kept in
`/userdata/system/kvmd/serial-console`. Turning it on or off rebuilds the USB gadget: keyboard, mouse and
virtual media reconnect on the controlled computer.

The image ships with the `root` password locked (`*`): no password login, neither on the board's internal
serial (`ttyFIQ0`, which used to accept `root` without a password) nor over USB, until the administrator
sets one. The password set with `passwd` is kept in `/userdata/system/root-passwd` (hash only, root only):
`root-passwd-save.path` saves it from `/etc/shadow` on every change, and `root-passwd` restores it at
boot. `passwd -l root` locks it again and deletes the saved hash. SSH stays key-only.

Tested on the device (2026-12-07): turning on creates `/dev/ttyGS0` and the login terminal, turning off
removes both, kvmd stays up; with the switch on, boot rebuilds the port and restores the hash; the ACM
function fit in the gadget with keyboard, mouse and virtual media.

## To do

- The switch on the front screen.
