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
- **Two-factor login** (optional) makes the login ask for a code from an app on your phone as well
  (see below).
- **The front screen** can be locked with a PIN ([The front screen](front-screen.md)).
- **The setup Wi‑Fi** (**By phone**) only turns on from the front screen, uses a new password each
  time, and closes after 10 minutes.
- **SSH** is off until an administrator adds a key and turns it on, and it never accepts a password. Adding a key from the web needs a code shown on the front screen (see below).
- **The serial console** over USB is off unless an administrator turns it on, on the front screen (with a PIN) or over SSH. Not on the web, except on a device without a front screen, with its reset button ([Comet PoE](comet-poe.md#serial-console-and-virtual-media)). It needs a root
  password of at least 12 characters. After 10 failed login sessions it turns itself off and the bell
  tells you, so the connected computer cannot keep guessing.
- **Virtual media** (the drives on the USB cable) can be taken off the cable on the front screen, with a PIN, or by an administrator over SSH. Not on the web, except on a device without a front screen, with its reset button ([Comet PoE](comet-poe.md#serial-console-and-virtual-media)).
- **Updates are signed.** The device checks each new version's signature before it installs it, and
  warns you about a file that is not signed by the project. It still lets you install your own, with a
  code shown on the device's screen so that a web login alone cannot do it: it is your device ([Updates](update.md)).

## Two-factor login

With it on, the password alone does not log in: the login also asks for a 6-digit code that an
authenticator app on your phone makes (Aegis, 2FAS, Google Authenticator, 1Password and others).

To turn it on, open **Privacy and ports**, find **Two-factor login** and press **Turn on**. Scan the QR
code with the app (or type the key by hand), type the code the app shows and press **Check and turn on**.
Nothing changes until a code matches, so a mistake cannot lock you out.

- On the login page, type the code in the **2FA code** field.
- Apps and scripts that log in to the API with the password, and VNC with a user name, add the code to the
  end of the password: with the password `my-password` and the code `123456`, they send
  `my-password123456`. A VNC password and IPMI have their own passwords and are not covered by two-factor
  login.
- The code depends on the clock. The device sets its clock from a time server; the page warns you when it
  has not done so yet (see the time servers on the System page). The device has no battery-backed clock, so after
  a restart the login accepts codes only once a time server answers. On a network without internet
  access, set a local time server on the System page before turning this on. A wrong clock on the phone
  makes codes fail too.
- To turn it off, press **Turn off** on the same page, then type the code the app shows now. Being logged in
  is not enough to turn it off on that page. Nor can a web login get around it by way of root: adding an SSH
  key and installing an update that is not signed by the project both need a code shown on the device's front
  screen, so someone has to be at the device. A factory reset from the web erases the key too, but also the web
  password, and the next login needs a code from the front screen. Log out on shared computers.
- Lost the phone and logged out? Hold the reset button for 10 seconds: a factory reset erases the key
  ([Recovery](recovery.md)). Over SSH as root, `/usr/libexec/rm10-extras/auth-apply totp-off` (or
  `kvmd-totp del`) turns it off without a code and without erasing anything else.

## SSH keys

SSH takes only keys, never a password. Whoever holds one of the keys listed on **Privacy and ports** has full
control of the device, so adding one needs someone at the device:

1. On **Privacy and ports**, paste the public key (the `.pub` file) in **SSH** and press **Add key**.
2. The front screen wakes and shows a 6-digit code, the start and end of the key's fingerprint and its comment.
   Check the fingerprint against your key (`ssh-keygen -lf key.pub`).
3. Type the code in the page's box and press **Confirm**. The code works once, for that key, for 5 minutes.
   Three wrong codes spend the request, and each time that happens the next request waits longer (up to a day after ten in a row). A restart does not
   restart the wait: it goes on from the time left, and a wait you have already sat out does not come back. After a day's wait the next
   spent request costs one hour, not another day. **Refuse** on the screen cancels it.

A device without a front screen asks for presses of its reset button instead of a code
([Comet PoE](comet-poe.md#add-an-ssh-key)).

Type the code only on the page where you asked for the key, and never read it to anyone. The comment is a label
the key's owner wrote, not proof of who it is: the device shows it with any character it cannot draw safely as a `?`,
cut to 64 characters on the page (the front screen, which has one line of about 25 characters for it, may cut it shorter), and the key is added with its whole comment. **Later** on the screen hides the code on the
screen without refusing the request; it stays valid for its 5 minutes. Removing a key, or turning SSH on or off with keys already there,
needs no code. An administrator logged in over SSH as root can add a key without one.

**Keys added from the web before this version were not approved at the device.** Open **Privacy and ports** and
review the list: remove any you do not know.

The web login can also remove the front screen's PIN (for a lost PIN), so the PIN does not stop someone with the
web password from asking for a key; the code still has to be typed by someone who can read the screen.

## Keep it safe

- Choose a strong web password, and keep the device on a network you trust.
- Do not open the device's page to the internet. To reach it from away, use a VPN to your network.
- Install updates: they fix problems as they are found.

To report a security problem, see the project's
[security policy](https://github.com/Rackside-KVM/Rackside-RM10/blob/main/SECURITY.md).
