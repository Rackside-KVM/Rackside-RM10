---
title: First start
description: After the install, put the device on your network, open its web page and create the admin password with the code on the front screen.
---

# First start

After the install the device starts on its own. Three things and it is ready: put it on your network,
open its page, and create your password.

## 1. Put it on your network

**With a cable.** Plug it into your router or switch. Nothing else to do: it gets an address by itself.

**With Wi‑Fi.** If no cable is plugged in, after about 30 seconds the front screen shows **No network**
with two buttons:

- **Manual setup** lists the networks in range. Tap yours and type its password on the screen.
- **By phone** turns on a small Wi‑Fi of the device's own and shows a code. Scan it with your phone's
  camera to join, then scan the second code: a page opens on your phone where you choose your network
  and type its password with your phone's keyboard.

Joining takes up to 30 seconds. If the password is wrong, the screen says so and the device stays on its
old network.

![The home screen: the address is at the bottom left](images/main-en.png)

## 2. Open its page

The home screen shows the device's address at the bottom left, like `192.168.1.187`. Type it in your
browser, or open `https://rackside.local` (the name works on most computers and phones).

The first time, the browser warns that the connection is not private. The device makes its own
certificate, which browsers do not know. Choose to continue to the page (in Chrome: **Advanced**, then
**Proceed**; in Safari: **Show details**, then **visit this website**).

## 3. Create your password

No front screen (Comet PoE)? Use the reset button: [Comet PoE](comet-poe.md#create-the-password-with-the-reset-button).

The page asks for a code. Look at the front screen: the code is there, and it stays for 10 minutes.

![The setup code on the front screen](images/setupcode-en.png)

1. Type the code.
2. The user is `admin`. Choose a password of 8 characters or more and type it twice.
3. Optionally pick your time zone (the page offers the one your browser uses).
4. **Create password**. The login page opens: sign in with `admin` and your password.

> **Why a code on the screen?** Only someone standing at the device sees it. Nobody else on your network
> can claim the device before you do.

## If the page does not open

- Check that your computer is on the same network as the device.
- Type the address exactly as the screen shows it, with `https://` in front.
- Turn off a VPN or a proxy while you set it up.
- Still nothing? See [Something is wrong](troubleshooting.md).

Next: [Using the KVM](using-the-kvm.md).
