---
title: The front screen
description: What the touch screen on the front of the device shows, its menu, display settings, PIN lock, live preview and Wake.
---

# The front screen

The small touch screen on the front shows how the device is doing and lets you set it up without a
computer. It speaks English and Portuguese.

## Home

![The home screen](images/main-en.png)

- **The time and date**, in the time zone you chose.
- **The network**: the Wi‑Fi name and signal, or the cable. Red means no network; tap to set one up.
- **Temperature and time since the last start.**
- **At the bottom**: the device's address (type it in a browser), the HDMI input (the resolution the
  computer sends, or no signal), and the eye with how many people are watching.

The screen goes back to home after 30 seconds without a touch, and turns its light off after the time
you choose (1 minute at first). A touch wakes it; that first touch presses nothing.

## The menu

Tap the clock to open the menu. Every screen has a **Back** strip on its left edge.

![The menu](images/panel-en.png)

| Block | What it does |
| :--- | :--- |
| **Clock** | Back to home. |
| **Network** | How the device is connected, its name and address, and buttons to set up Wi‑Fi. |
| **Wi‑Fi** | The networks in range. Tap one to join; a password opens a keyboard. **By phone** does it from your phone. |
| **HDMI input** | The signal, the resolution (with an **HDR** badge while the computer sends HDR), who is watching, and **Preview**: the computer's screen, live, on the device. With no signal, **Wake** moves the mouse and presses Shift to wake the computer. |
| **Access** | SSH, the serial console and virtual media (the drives on the USB cable) on or off, for people who manage the device itself. Needs a PIN; SSH also needs a key added on the web page. Turning virtual media or the serial console on or off reconnects the USB: the keyboard and mouse drop for a few seconds, and a connected drive is disconnected. |
| **Display** | Light, when it turns off, language, time zone, and **Lock with PIN**. |
| **Device** | The version, the serial number and the web address. Tap **System** (the version) for **Software update**, and **Credits** for the open-source parts. |
| **Lock** | Locks the screen now (or creates a PIN). |

## Lock with PIN

A 4-digit PIN keeps people at the rack from using the screen. With a PIN, the screen asks for it when it
wakes and when the device starts. The live preview also stays behind the PIN, since it shows the other
computer's screen.

- Create it in **Display**, **Lock with PIN** (typed twice), or with the **Lock** block.
- After five wrong PINs, the screen makes you wait, longer after each new mistake. The count survives
  a restart: cutting the power does not give the tries back.
- Forgot it? Sign in on the web and use **Remove PIN** on the Privacy and ports page. Removing the PIN, or
  creating a new one, starts the count of wrong PINs over.

## The reset button

The pinhole on the device is also a button.

- **Held for 10 seconds while the device is on**: factory reset. The screen counts down; letting go
  before the end cancels. See [Recovery](recovery.md).
- **Held while you power the device on**: recovery mode, used to [install](install.md) or to go back to the
  original firmware. The screen guides you through it.
