# Install

**There is no installer for owners yet.** Installing Rackside OS today means replacing the device's
`boot` partition and copying the system image by hand over SSH, which is how the development unit runs.
A safe, guided install from the vendor firmware is phase 6 of the [roadmap](../dev/roadmap.md).

What stays the same when it arrives:

- The vendor's U-Boot and its recovery mode are never touched, so the device can always go back to the
  official firmware ([Recovery](recovery.md)).
- The system lives in two copies on the data partition; the first boot of a new copy is a trial.
- After the first start, the web asks for a new password with a code shown on the front screen.

If you want to try it now, read [docs/dev/system.md](../dev/system.md) first: it describes the boot, the
two copies and the development boot path, and what was measured on the device. Build the image with
[CONTRIBUTING.md](../../CONTRIBUTING.md).
