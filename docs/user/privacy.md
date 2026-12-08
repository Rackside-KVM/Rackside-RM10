---
title: Privacy and security
description: Who the device talks to on the internet, what protects its web page, the front screen and the setup Wi-Fi, and how updates are checked.
---

# Privacy and security

## Who the device talks to

Rackside OS has no vendor account and no cloud. On its own, the device reaches only:

- **Time servers**, to keep its clock right. You can change them on the System page.
- **GitHub**, once a day, to see if there is a new version, only while **Check for updates once a day**
  is on. You can turn it off on the System page.
- **Google's STUN server**, every 10 seconds while the device is on, as PiKVM does. It only tells the
  device its public address, so the video can reach you through a router. Your browser also asks it when
  you open the video.

Everything else happens on your own network, between your browser and the device.

## What protects it

- **The web page** needs your password. There is no default password: it is created with a code that only
  the front screen shows ([First start](first-start.md)).
- **The front screen** can be locked with a PIN ([The front screen](front-screen.md)).
- **The setup Wi‑Fi** (**By phone**) only turns on from the front screen, uses a new password each
  time, and closes after 10 minutes.
- **SSH** is off until an administrator adds a key and turns it on, and it never accepts a password.
- **The serial console** over USB is off unless an administrator turns it on.
- **Updates are signed.** The device checks each new version's signature before it installs it, and
  warns you about a file that is not signed by the project. It still lets you install your own: it is
  your device ([Updates](update.md)).

## Keep it safe

- Choose a strong web password, and keep the device on a network you trust.
- Do not open the device's page to the internet. To reach it from away, use a VPN to your network.
- Install updates: they fix problems as they are found.

To report a security problem, see the project's
[security policy](https://github.com/Rackside-KVM/Rackside-RM10/blob/main/SECURITY.md).
