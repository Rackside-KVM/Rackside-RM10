---
title: Using the KVM
description: Open the KVM page, see the other computer's screen, use its keyboard and mouse, paste text, send key combinations and attach a virtual USB drive or CD.
---

# Using the KVM

## Connect it to the computer

The device needs two cables to the computer you want to control:

- **HDMI**: from the computer's video output to the device's HDMI input. This is the picture.
- **USB**: from the device's USB port to a USB port of the computer. This is the keyboard, the mouse and
  the virtual drives. Use the cable that came with the device: some cables carry only power.

A local monitor can stay on the computer: plug it into the device's HDMI output and it shows the same
picture ([Settings](settings.md) has a privacy option for it). If that monitor shows HDR, the computer can
turn HDR on for it. In the KVM page, turn on **HDR input** in the **System** menu while it does: a browser
on an HDR display shows the picture in HDR, and any other converts it to normal colours (**Don't convert**
turns that off).

## Open the KVM

Sign in on the device's page and choose **KVM**. The other computer's screen appears in your browser.
Click on it and your keyboard and mouse control that computer.

- The picture goes up to 4K at 30 frames per second.
- The eye on the device's front screen counts who is watching.
- If the picture is black, the computer may be asleep: on the front screen, open **HDMI input** and tap
  **Wake**, or press a key in the browser.

## Sound

The computer's sound comes with the picture. In the KVM page, open the stream settings and choose the
**WebRTC H.264** video mode, then turn on **Multimedia** and raise **Audio volume**. The computer has to
send its sound to the HDMI output: on a Mac, the device shows up as an output in Sound settings.

## Keys your computer keeps for itself

Some key combinations never reach the other computer, because your own computer catches them first
(Ctrl+Alt+Delete on Windows, Command+Tab on a Mac). Use the **Shortcuts** menu in the KVM's top bar to
send them.

To type a long text (a password or a command), use the **Text** menu: paste it there and the device
types it on the other computer, key by key.

## Virtual drives

The device can act as a USB flash drive or a CD for the other computer. Use it to install an operating
system or run a rescue disk without walking to the machine.

1. Open the **Drive** menu in the KVM's top bar.
2. **Upload new image**: pick an image file from your computer (`.iso` or `.img`). It stays on the
   device, which has about 27 GB for images.
3. Choose it under **Image**, set **Mode** to **CD/DVD** or **Flash**, then **Connect drive**.
4. The other computer sees a new drive. To boot from it, pick it in the computer's boot menu.

Switching between a CD and a flash drive reconnects the USB for a few seconds, so the keyboard and mouse
disappear and come back.

> **On a Mac**, a locked screen refuses new drives. Unlock the Mac first. Eject the drive on the Mac
> before you disconnect it on the device.

## More

The KVM page is [PiKVM](https://docs.pikvm.org/)'s, the open-source project Rackside OS builds on. Its
documentation covers every menu in detail. Some PiKVM features need hardware this device does not have
(power buttons through ATX, for example), so they do not show.
