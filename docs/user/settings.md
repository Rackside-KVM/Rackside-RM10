---
title: Settings
description: The device's own web pages, Network, Privacy and ports, Identity and System, and what each setting does.
---

# Settings

Sign in on the device's page. Next to **KVM**, the start page has the device's own pages.

## Network

- **Wi‑Fi**: scan, join a network (or a hidden one by its name), and see the saved ones. If a new network
  does not connect in 30 seconds or the password is wrong, the device goes back to the network it had.
- **Cable**: automatic (the usual), or a fixed address with gateway and DNS servers. A fixed address
  that cuts the page off undoes itself after 2 minutes, so a typo cannot lock you out. A restart before
  the page confirms it undoes it too.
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
  log in and run `passwd`.

## Identity

What the other computer sees of the device: a USB keyboard, mouse and drive, and a monitor on its HDMI
port. Most people never change this. Some computers and programs treat a device called "PiKVM"
differently; here you can give it other names, choose a **Profile preset**, switch **Mouse mode**
between **Absolute + relative (default)** and **Relative only**, turn **Expose virtual drive (mass
storage)** or other non-HID USB functions off, switch **Mouse jiggler style** to **Natural
(humanized)**, or configure optional USB speed/power/version attributes and custom USB HID descriptors
under **Advanced: USB gadget & custom HID descriptors** (leaving **Serial number** blank omits it).
All settings and custom descriptor files are kept on the data partition and survive system updates.
With a monitor on the device's HDMI output and no name
set here, the computer sees that monitor's name and colours, so it uses the monitor's colour profile.
Applying reconnects the keyboard and mouse, or makes the
computer's screen go dark for a moment. **Back to the defaults** undoes it.

## System

- **Firmware**: the two copies of the system on the device, which one runs, and **Restart into it** for
  the other one.
- **Updates**: see [Updates](update.md).
- **Time**: the time servers the device asks for the time. The usual ones work for most people.
- **Logs**: downloads a file with the device's logs. Attach it when you report a problem.
- **Restart and reset**: **Restart**, and **Factory reset**, which erases the settings
  ([Recovery](recovery.md)).
