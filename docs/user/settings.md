---
title: Settings
description: The device's own web pages, Network, Privacy and ports, and System, and what each setting does.
---

# Settings

Sign in on the device's page. Next to **KVM**, the start page has the device's own pages.

## Network

- **Wi‑Fi**: scan, join a network (or a hidden one by its name), and see the saved ones. If a new network
  does not connect in 30 seconds or the password is wrong, the device goes back to the network it had.
- **Cable**: automatic (the usual), or a fixed address with gateway and DNS servers. A fixed address
  that cuts the page off undoes itself after 2 minutes, so a typo cannot lock you out. A restart before
  the page confirms it undoes it too.
- **Bridge Wi-Fi to the cable**: off at first. **Turn on** puts a device plugged into the cable, such as a
  Raspberry Pi, on the same network as the Wi-Fi: its address comes from that network's router, and the two
  sides reach each other. The choice is saved. It works only while the Wi-Fi is connected: without the
  adapter, or 20 seconds after the connection is lost, the cable goes back to its own settings, and the bridge
  starts again by itself when the Wi-Fi is back. If the adapter is missing when the device starts, or the Wi-Fi
  does not connect within 5 minutes of it, the bridge turns itself off and stays off until you turn it on again.
  Pressing the reset button 5 times quickly turns it off too. After a cable is plugged in, the device looks for a
  router on it for 15 seconds, and does not bridge if one answers. IPv4 only, and names like `raspberrypi.local`
  do not cross: use the address, which the page shows.
- **Device name**: the name on your network. With `rackside`, the page is at `https://rackside.local`.
- **Time zone**: one tap takes your browser's zone.

## Privacy and ports

- **HDMI output**: what a monitor plugged into the device's HDMI output shows.
  **Always on**, **Off while someone is watching** (it goes dark while someone uses the KVM, so people
  at the rack do not see your work), or **Always off**.
- **Front screen PIN**: shows whether the screen has a PIN, and **Remove PIN** if someone forgot it.
- **SSH**: for administrators. A command line on the device over the network. It is off at first and
  accepts only the keys listed here, never a password: paste your public key (the one line in
  `~/.ssh/id_ed25519.pub`), **Add key**, then turn it on. Removing the last key turns it off.
- **Serial console over USB**: for administrators. It adds a serial port on the same USB cable, to
  reach the device when the network fails. It is off at first and needs a root password: turn SSH on,
  log in and run `passwd`. The page only shows it: it is turned on and off on the front screen
  (**Access**) or over SSH. The [Comet PoE](comet-poe.md#serial-console-and-virtual-media) has no screen: it is a
  switch on the page, approved with the reset button.
- **Virtual media over USB**: whether the virtual drives (CD-ROM and flash drive) exist on the USB cable.
  On at first. The page only shows it: it is turned off and on on the front screen (**Access**, needs a
  PIN) or, by an administrator, over SSH (`/usr/libexec/rm10-extras/port-apply media on` or `off`, as root). Turning it off removes the drives from the cable; the USB devices reconnect, so the keyboard and mouse
  drop for a few seconds on the other computer, and a drive that was connected is disconnected. The Comet PoE
  has this switch on the page too, approved with the reset button.

## What the other computer sees

The device shows itself to the other computer as PiKVM's default USB device (a keyboard, a mouse and
the virtual drives), and, on its HDMI port, as the monitor plugged into the device's HDMI output (its name and
colour profile), or as the capture chip's screen when there is none. Like PiKVM, there is no web page to
change this: only root, over SSH, can change the USB identity (kvmd's `override.yaml`).

## System

- **Firmware**: the two copies of the system on the device, which one runs, and **Restart into it** for
  the other one.
- **Updates**: see [Updates](update.md).
- **Time**: the time servers the device asks for the time. The usual ones work for most people.
- **Logs**: downloads a file with the device's logs. Attach it when you report a problem.
- **Restart and reset**: **Restart**, and **Factory reset**, which erases the settings
  ([Recovery](recovery.md)).
