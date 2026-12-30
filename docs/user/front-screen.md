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
- **At the bottom**: the device's address (type it in a browser), the HDMI input (the resolution, the refresh rate and HDR or SDR that the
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
| **HDMI input** | The signal, the resolution, the refresh rate and an **HDR** or **SDR** badge for what the computer sends, who is watching, and **Preview**: the computer's screen, live, on the device. With no signal, **Wake** moves the mouse and presses Shift to wake the computer. |
| **Access** | SSH, the serial console and virtual media (the drives on the USB cable) on or off, for people who manage the device itself. Needs a PIN; SSH also needs a key added on the web page. Turning virtual media or the serial console on or off reconnects the USB: the keyboard and mouse drop for a few seconds, and a connected drive is disconnected. |
| **Display** | Light, when it turns off, language, time zone, and **Lock with PIN**. |
| **Device** | The version, the serial number and the web address. Tap **System** (the version) for **Software update**, and **Credits** for the open-source parts. Tap the **WEB** row for **Web access**, where holding **HOLD TO RESET** for 2 seconds clears the web password and two-factor key ([Recovery](recovery.md)). |
| **Lock** | Locks the screen now (or creates a PIN). |

## Lock with PIN

A 4-digit PIN keeps people at the rack from using the screen. With a PIN, the screen asks for it when it
wakes and when the device starts. The live preview also stays behind the PIN, since it shows the other
computer's screen.

- Create it in **Display**, **Lock with PIN** (typed twice), or with the **Lock** block.
- After five wrong PINs, the screen makes you wait, longer after each new mistake. The count survives
  a restart: cutting the power does not give the tries back.
- Forgot it? Tap **Forgot PIN?** on the keypad. It says what to do: sign in on the web and use **Remove PIN**
  on the Privacy and ports page, or, if you do not have the web password either, press the reset button 3
  times, quickly. Removing the PIN, or creating a new one, starts the count of wrong PINs over.

## A web request

Some changes made on the web page give the person who makes them full control of the device: adding an SSH
key, or installing an image that is not verified. For these, the page asks for a code that only the front
screen shows, so someone must be at the device.

When one is asked, the screen lights up and shows **WEB REQUEST**: what is being approved (the key's
fingerprint and its comment, or the image's checksum and size), a 6 digit code and the time left (5 minutes).

- If you asked for it: type the code on the web page, and only there. Compare the fingerprint or checksum
  with the one the page shows.
- **Later** hides the code on the screen without refusing: the request keeps its time. The screen comes to the
  front once for each request, and stays lit for the first 2 minutes only. After Later or Refuse, new requests
  do not come to the front or light the screen for 10 minutes (20, 40 and at most 1 hour if you keep
  dismissing them), and never more than 4 times and 5 minutes lit in an hour. While a request waits and is not
  in front, a small amber **WEB REQUEST** tag shows next to the name on the home screen: tap it to see the
  code. A used code, or a tap on the tag, ends the pause.
- If you did not ask for it: tap **Refuse**. Nobody needs to see the code, and you should never read it
  out to anyone, however they ask. A request nobody answers ends by itself after 5 minutes.
- With a PIN, the code is not shown while the screen is locked: the keypad says that a web request waits.
  Type the PIN and the code appears.
- A PIN or a Wi-Fi password being typed is never interrupted: the code appears when you leave that screen.

## Button recovery

If you have no way in, pressing the reset button 3 times, quickly, resets the web access and opens a
10 minute window. The screen shows **BUTTON RECOVERY** with the time left and what to do, even over the PIN
keypad: open the address in a browser on your network, which shows two numbers, and press the button that many
times, one after the other, about once a second. The screen never shows the numbers: they are on your
browser.

- **ASKING** counts the browsers that asked, and **PRESSES** the presses it has counted so far.
- **Two browsers are asking**: do not press. Both were refused. Close other tabs, or use a network only you are
  on, and ask again.
- **The count did not match**: that browser was refused. Ask again there for new numbers.
- **Confirmed**: set the new password in that browser.
- Tap the screen to hide it. It comes back by itself at the next step. When the window ends, or the
  password is set, the screen goes back to the clock or the keypad.

See [Recovery](recovery.md).

## The reset button

The pinhole on the device is also a button.

- **Held for 10 seconds while the device is on**: factory reset. The screen counts down; letting go
  before the end cancels. See [Recovery](recovery.md).
- **Pressed 5 times quickly**: turns **Bridge Wi-Fi to the cable** off. Not while a page waits for presses: they
  answer that page then.
- **Held while you power the device on**: recovery mode, used to [install](install.md) or to go back to the
  original firmware. The screen guides you through it. If the device starts as usual instead, the screen stays on
  its usual view and nothing is erased: a hold from power-on is not a factory reset. Unplug the power and try
  again. Releasing and pressing again with the device on is a new press, which erases after 10 seconds.
