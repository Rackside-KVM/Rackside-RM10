---
title: Updates
description: How updates work, from the web page, the front screen or a file, with two system copies, a trial start and signatures.
---

# Updates

The device keeps two copies of the system, A and B. An update always goes to the copy that is not
running. At the next restart the new version starts once as a trial; it stays only when the KVM and the web
pages come up and keep running for a minute. If it does not start (or nothing confirms it within 10 minutes), the
device goes back to the version before on its own, and tells you so.

Each version brings its own kernel. When an update changes the kernel, the device restarts once more by
itself to put it in place, so the update takes about a minute longer. If the new kernel does not start, the
device goes back to the previous one with the previous version.

## From the web

Open **System** in the web interface (the PiKVM index, then System), section **Updates**.

1. **Check now** asks GitHub for the newest release that has a system image. With **Check for updates once a day** on, the device
   does this by itself and the bell in the KVM top bar shows a new version.
2. **Download and install** downloads the image, checks its signature and installs it in the other copy.
3. **Restart now** starts the new version. About a minute without video, keyboard and mouse.

If your device follows releases from a private repository (a private fork, for example), the check
needs a GitHub token with read access to its contents: open **GitHub token** under Updates and save it. It stays on the device, and a factory reset
erases it.

## From the front screen

On the device's screen, open the menu, then **Device**, then tap the **System** cell (the version). When a
newer version is known, the Device tile and the System cell show it in amber.

- **Check** asks GitHub now (the device also checks once a day).
- **Install** is held for 2 seconds. The device downloads the image, checks its signature, installs it
  in the other copy and restarts by itself. The KVM keeps working during the download; holding
  **Cancel** for 2 seconds stops it.
- An image that is not signed by the project stops before installing and asks for a second hold. That
  second hold is your yes: the device then asks itself for the code it would show a web page, and it
  continues on its own, with nothing to type.

A GitHub token, when one is needed, is saved on the web, never typed on the screen.

## From a file

**Install from a file** takes a `.squashfs` system image from your computer. If it is the image of the
latest release, it shows as **Signed**. Any other image shows a warning; tick **I trust where this file
came from** and **Install anyway**. It still starts as a trial.

An image that is not signed by the project can be anything, so a web login alone is not enough to install it:
someone has to be at the device. After **Install anyway** the page asks for a **code**, and the device's front screen
wakes and shows it (6 digits, valid for 5 minutes, one use) with the start of the image's hash and its size. Check
that the hash on the screen starts as the one on the page, type the code on the page, and press **Confirm**. If it is
not your image, tap **Refuse** on the screen. Never read the code to anyone: it is for the person at the device to
type, not to pass on.

- A wrong code costs one of 3 tries; the third cancels the request, and asking again then waits 1 minute, then
  2, 4 and so on up to an hour.
- When the code expires, you refuse it or you cancel, the copy the device made is thrown away: send the image again.
- With the screen locked by its PIN, the code appears after you unlock it.
- An image signed by the project installs with no code, even from a file, as long as it is newer than the running
  version and keeps the same or a higher level of access rules than it. A signed image with a lower level also
  asks for the code.

## Signed or not signed

Each release has a `manifest.json` (version, build, size, SHA-256) and `manifest.json.sig`, an ML-DSA-65
signature (post-quantum) by the project key. The device verifies it with the public key built into the
system. A download from a signed release that does not match is refused: it was damaged or changed on
the way. The device checks the signature again itself before it installs, so what the web page says is not what
decides. See [SECURITY.md](../../SECURITY.md).

## Going back

The other copy stays on the device. **Go back to this version**, on the version before in System, starts
it once and keeps it if it starts. A version older than the access rules of the running one (for example, from
before the USB identity and the serial console left the web) cannot be reached from the web: the page says so. For the same reason **Restart** and **Factory reset** on the System page wait while a new version is still being checked (a few minutes after it starts); the page says so, and if the version is not confirmed the device goes back by itself. The reset button on the device is not held back.
