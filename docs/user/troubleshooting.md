---
title: Something is wrong
description: Fixes for common problems, no address, the page does not open, no picture, keyboard or mouse not working, virtual drive refused, Wi-Fi will not join, forgotten password or PIN, an update that went back.
---

# Something is wrong

## The device has no address

The front screen shows **No network**, or the network in red on the home screen.

- With a cable: check that it is plugged into a router or switch that gives addresses (most do).
- With Wi‑Fi: tap the network on the screen and choose **Manual setup** or **By phone** to join again.

## The page does not open

- Use the address the front screen shows, with `https://` in front.
- Your computer must be on the same network as the device. Guest Wi‑Fi networks often keep devices
  apart.
- Turn off a VPN or a proxy.
- The browser warns about the certificate: that is expected, continue to the page
  ([First start](first-start.md)).

## No picture

- The front screen's **HDMI input** says **No signal**: check the HDMI cable, and tap **Wake** in case
  the computer is asleep.
- **The screen is off** with a black picture: the computer's monitor went to sleep. **Wake**, or press a
  key in the browser.

## The keyboard or mouse does not work

- Check the USB cable between the device and the computer, and try another USB port. Some cables carry
  only power.
- Switching a virtual drive between CD and flash, or turning virtual media or the serial console on or
  off on the front screen, reconnects the USB for a few seconds.

## A virtual drive does not appear

- On a Mac, unlock the screen: a locked Mac refuses new drives.
- To boot from it, choose it in the computer's boot menu.
- See [Using the KVM](using-the-kvm.md).

## Wi‑Fi will not join

- The screen says the password is wrong: type it again; passwords care about upper and lower case.
- Networks that ask for a user name as well as a password (company networks) are not supported. Use
  a cable.

## I forgot the web password

Hold the reset button for 10 seconds with the device on. It erases all settings, then the page asks for
a new password with a code on the front screen ([Recovery](recovery.md)).

## I forgot the front screen PIN

Sign in on the web, open **Privacy and ports**, and choose **Remove PIN**. Without the web password
too, the factory reset above removes both.

## An update went back to the version before

The new version did not start properly, so the device went back by itself. Nothing is lost. Download
the logs (**System**, **Logs**) and report it on the project's GitHub page.

## The device does not start at all

See [Recovery](recovery.md): GL.iNet's recovery puts its firmware back, then [Install](install.md) again.
