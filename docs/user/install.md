---
title: Install
description: Put Rackside OS on the device through the vendor's own recovery mode, with a computer, a network cable and the install file.
---

# Install

Rackside OS installs through the recovery mode built into the device by the vendor. You need a computer
with a network cable to the device, and the install file `rackside-os-rm10-X.Y.Z-install.img` from the
project's releases. The same steps bring back a device that does not start.

1. Turn the device off and connect your computer straight to the device's network port with a cable
   (a USB network adapter works if the computer has no port).
2. Hold the reset button (the pinhole) and power the device on. Keep holding for about 5 seconds, until
   the front screen tells you to let go.
3. Set the computer's wired network by hand: address `192.168.1.2`, mask `255.255.255.0`, router
   `192.168.1.1`.
4. Open `http://192.168.1.1` (turn off any VPN or proxy if it does not load). The vendor's firmware
   update page opens.
5. Choose the install file, then **Update firmware**. The device writes it and restarts by itself in
   about 3 minutes. Do not turn it off meanwhile.
6. Set the computer's network back to automatic and plug the device into your network.
7. On the first start, Rackside OS copies itself into place and starts. The front screen then shows the
   code to create the web password.

These are the vendor's own recovery steps ([GL.iNet: How to unbrick KVM via U-Boot](https://docs.gl-inet.com/kvm/en/faq/how_to_unbrick_kvm_via_u-boot/)),
with the Rackside OS install file in place of the vendor firmware.

What it changes and what it keeps:

- It writes the device's `boot` and `rootfs` partitions, plus the vendor's own loader and partition
  table, the same bytes the device already has. It never changes U-Boot or its recovery mode, so the
  official firmware can always be flashed back the same way ([Recovery](recovery.md)). Only the pictures
  U-Boot shows while you hold reset change: they come from the `boot` partition, which is now ours.
- The settings of the vendor firmware are not carried over: Rackside OS starts as after a factory reset.
- The install file is not signed by the vendor; the vendor's recovery mode does not ask for it. The
  vendor's web update page, on the other hand, refuses any file the vendor did not sign, so it cannot be
  used to install Rackside OS.
- After the first start, updates come from Rackside OS itself ([Update](update.md)).

The system lives in two copies on the data partition; the first start of a new copy is a trial, and the
device goes back to the previous one if it does not come up.
