---
title: Using the KVM
description: Open the KVM page, see the other computer's screen and hear its sound, show HDR, use its keyboard and mouse, paste text, send key combinations and attach a virtual USB drive or CD.
---

# Using the KVM

## Connect it to the computer

The device needs two cables to the computer you want to control:

- **HDMI**: from the computer's video output to the device's HDMI input. This is the picture.
- **USB**: from the device's USB port to a USB port of the computer. This is the keyboard, the mouse and
  the virtual drives. Use the cable that came with the device: some cables carry only power.

A local monitor can stay on the computer: plug it into the device's HDMI output and it shows the same
picture ([Settings](settings.md) has a privacy option for it). The computer then sees that monitor: its
name, its colour profile and, if it shows HDR, HDR (see [HDR](#hdr)).

## Open the KVM

Sign in on the device's page and choose **KVM**. The other computer's screen appears in your browser.
Click on it and your keyboard and mouse control that computer.

- The other computer chooses its resolution and refresh rate, as with any monitor: up to 4K at 60 Hz or 1080p at
  120 Hz, if the monitor on the HDMI output takes them. With no monitor there, up to 4K at 30 Hz or 1080p at 120 Hz.
- For games, choose 60 Hz: the monitor gets 4K whole, and the browser gets 1080p at 60 frames per second. For text
  in the browser or for HDR, choose 4K at 30 Hz, which reaches the browser in 4K. For HDR at 60 Hz, choose
  2560x1440, if the monitor has it (a Mac does not list it when the monitor is a 4K one).
- The monitor goes dark for a few seconds at each change of mode. If it stays dark, choose another mode from the KVM page.
- While little moves on the screen (reading, typing, moving the mouse), the browser shows exactly what the device captures, with no
  blur from compression. When a lot moves, as in a video, the picture is compressed, and it becomes exact again a moment after it stops.
  This is for H.264 (Direct and WebRTC), with a bitrate of 3 Mbps or more for 1080p and 10 for 4K; MJPEG is always compressed.
- On a slow network, lower **FPS limit** or the bit rate in the video settings. A still screen uses little of your network, and a
  moving one as much as it needs, up to the bit rate set in the video settings.
- The eye on the device's front screen counts who is watching.
- If the picture is black, the computer may be asleep: on the front screen, open **HDMI input** and tap
  **Wake**, or press a key in the browser.

## Mouse response and video timing

In **System** → **Keyboard & mouse settings**, **Mouse polling** sets how often the browser sends
movement while you move the mouse. The first move goes out right away. The default is 10 ms. Try 4 ms
for a faster mouse, or raise it again if the connection struggles. You can choose 1 to 100 ms.
How often updates actually arrive also depends on the mouse and the browser.

With **Direct H.264**, open **System** → **Video settings**. Each second you can see how many frames
arrived, how many the browser drew and how many it replaced with a newer frame before drawing.
For example, a 60 Hz display can show only half of a 120 fps stream. **To canvas** measures the time
from receiving a frame in the browser to drawing it. The median is the middle value. 95% of the draws
took at most the time shown as **p95**. This excludes the HDMI capture, the network trip to the browser
and the time the display takes to show the picture.

## Sound

The computer's sound comes with the picture. In the KVM page, open the stream settings and choose the
**WebRTC H.264** video mode, then turn on **Multimedia** and raise **Audio volume**. The computer has to
send its sound to the HDMI output: on a Mac, the device shows up as an output in Sound settings.

## HDR

With a monitor that shows HDR on the device's HDMI output, the computer can send HDR, and the monitor shows
it as usual. The device passes the signal; the computer decides.

1. **On the computer**, turn HDR on for the device's screen, which has the monitor's name: on a Mac,
   **High Dynamic Range** in System Settings, Displays; on Windows, **Use HDR** in the display settings.
2. **In the KVM page**, open the **System** menu. **HDR input** has three positions. **Auto**, the default,
   follows what the computer says it sends (the colours in its video signal: BT.2020 is HDR), so turning HDR
   on or off on the computer needs nothing here, and the line next to the switch says what the computer sends
   now. **On** and **Off** force it, for a computer that says it wrongly or says nothing. The choice is saved
   in each browser.
3. A browser that shows HDR on an HDR display (Chrome or Edge) shows the picture in HDR. Any other browser,
   Safari included, converts it to normal colours right away. **Don't convert** turns that off and shows
   the picture as it comes, washed out.

With **Auto**, when the computer says nothing (no signal, or the second or so while the picture locks again
after a change), the page keeps what it was showing. If a computer sends HDR but does not say so, or the
picture looks too dark and strong, use **On** or **Off**.

The front screen says **HDR** or **SDR**, whichever the computer sends, at home and next to the resolution on **HDMI input**.

- Turning HDR on or off on the computer makes the picture go away for a second or two. If the KVM page
  stays without a picture, after a few seconds the device makes the computer send it again, and the
  computer's screen goes dark once for a moment.
- Without a monitor on the HDMI output, or with one that does not show HDR, the computer does not offer
  HDR for the device.
- The device takes at most 4K at 30 Hz with 8 bits for each colour at full colour (RGB or YCbCr 4:4:4), or 4K at 60 Hz at reduced colour (YCbCr 4:2:0), without HDR.
  A Mac sends HDR at half colour (YCbCr 4:2:2), which carries 10 bits and fits. A computer that only
  offers HDR with 10 bits at full colour may not offer it for the device. Tested with a Mac at 4K30.
- The KVM page and the menu are PiKVM's, in English.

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
