---
title: Recovery
description: Factory reset, going back to the original firmware, and bringing back a device that does not start.
---

# Recovery

From the gentlest to the strongest.

## A version that does not start

Nothing to do: the device goes back to the version before by itself (see [Update](update.md)). The bell
in the KVM top bar and the System page say it happened, and the boot log is in **System, Logs**.

## Factory reset

Erases the settings and keeps the firmware: the web password and two-factor key, Wi-Fi networks and
network settings, device name and time zone, the front screen PIN, HDMI output
privacy, SSH and its keys, the serial console, the virtual media switch, the update settings and GitHub token,
and the count of wrong approval codes (and any wait it caused). The device's own SSH host keys and its HTTPS
key and certificate go too, so whoever had access before cannot pass for the device. The logs and both system
copies stay. If you chose `keep` when you installed, the settings of GL.iNet's firmware stay too. To erase
them, log in over SSH as root and run `/usr/libexec/rm10/erase-stock-settings`.

- **From the web**: System, **Factory reset**.
- **With the button**: hold the reset button for 10 seconds. The front screen counts down; letting go
  before the end cancels it. The screen shows "Erasing" until the device restarts, which takes a few
  seconds. If it still shows "Erasing" after a minute, it changes to "Did not restart": unplug the power
  for 5 seconds and plug it back in. The device keeps erasing past anything it cannot erase and restarts
  anyway, so this only happens when the reset itself could not run. If a password, key or token could not
  be erased, the device still restarts, and the front screen shows "Reset not finished" for the first
  seconds of each start: hold the reset button again, until it stops showing.

After the restart the web asks for a new password, with a code shown on the front screen. Without a
network cable, set up Wi-Fi again on the front screen (or **By phone**).

The device makes new keys at that start. The browser warns about a certificate it has not seen, and an
SSH client warns that the host key changed (`REMOTE HOST IDENTIFICATION HAS CHANGED`) until you remove the
old line with `ssh-keygen -R <address>`. Both are expected after a reset.

## A new web password with the reset button

For when the front screen does not work and no other way in is left. Lost every way in:

1. Press the reset button 3 times quickly (each press shorter than a second, less than 3 seconds apart).
   The device clears web access (see "Reset web access" below) and then opens a ten-minute window.
2. Open the device's address in a browser. The setup page asks for numbers.
3. Ask for the numbers. The page shows a number of presses.
4. Press the button that many times, as shown. The page may then show a second number: press that many
   times too.
5. Set the new password.

The page proves that the browser in front of you is the one at the device. Pressing is only counted
in the ten minutes after the reset, starting 5 seconds after the window opens. If the page says "ask again",
ask again and use the new numbers. A hold of 10 seconds is still the factory reset (above).

## An update that did not start

The device goes back to the version before by itself. The System page's notice and the front screen's
Update screen say which service did not come up (for example `sshd.service`, when SSH is on and its host
key is damaged). Fix that cause (turn SSH off in Privacy and ports, or do a factory reset, which makes new
host keys and turns SSH off) and install the update again. If you have a root shell on the new version
during its trial (the first 10 minutes), `os-slot commit` confirms it by hand.

## Reset web access

For an owner who lost the web password or the phone with the two-factor key, and wants to get in again without
erasing the device. It clears web access only: the web, IPMI and VNC passwords, the two-factor key and every
open web session (a live stream included), and any approval waiting for a code, with the wrong codes and waits
of earlier ones. The web then asks for a new password, with a code shown on the front screen, as after a factory
reset.

It keeps everything else: the network and Wi-Fi settings, SSH and its keys, the device's HTTPS certificate (the
browser does not warn again), the front screen's settings and PIN, both system copies and the device's identity.

It starts only at the device, never from the web. On the front screen: tap the clock, then **Device**, then the **WEB** row
(the address), then hold **HOLD TO RESET** for 2 seconds. The screen shows **RESETTING** for about 20 seconds, then
**WEB ACCESS RESET**: open the address, and the web asks for a new password with a code shown on the front screen.
Letting go before 2 seconds cancels. If it ends without finishing, the screen says why: **PASSWORD NOT CHANGED** (it could not start or stopped
early; the password and 2FA stay; tap **OK** and try again, and if it repeats, restart the device), **DID NOT FINISH** (part of the web access may remain; tap **OK** and hold again) or
**THE WEB DID NOT COME BACK** (restart the device). It also starts with the reset button: 3 quick presses (see "A new web password with the reset button" above).

If it ends with **DID NOT FINISH** (for example at the password step), two-factor is already off and the old password
may still work: tap **OK** and hold **HOLD TO RESET** again to finish.

## Back to the vendor firmware

Rackside OS never changes the vendor's U-Boot or its recovery mode (only the pictures U-Boot shows, the
logo at every start and the guide while you hold reset, which come from the system's own `boot`
partition), so the official firmware can always
be flashed back: [How to unbrick KVM via U-Boot](https://docs.gl-inet.com/kvm/en/faq/how_to_unbrick_kvm_via_u-boot/)
(GL.iNet documentation).

The vendor firmware's settings come back only if you chose `keep` when you installed
([Install](install.md)) and did not erase them later. GL.iNet's firmware file may also erase the data
partition, and the settings with it.

## A device that does not start at all

A new version that does not come up is undone by itself: the device goes back to the previous copy. If
neither copy starts, put GL.iNet's firmware back with its recovery mode (above), then install Rackside OS
again ([Install](install.md)). GL.iNet's firmware file may erase the data partition, and with it the
Rackside OS settings.
