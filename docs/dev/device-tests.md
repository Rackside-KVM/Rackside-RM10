# What is left to test on the device

Tests that can only be done with the device in hand: touch, button, phone, cable, another computer. What
was already checked over SSH, in the simulator or by automated test is not listed here. When testing,
tick the item and say what you saw; the tracker (stream `rackside-os`) closes each part with its sim.

## Front screen

- [x] **By phone (Pelo celular)** (#26, tested by the user on 2026-12-08): on No network (Sem rede) or at the top of Wi-Fi, tap By phone.
  - Step 1 shows a QR code; the phone camera offers to join `RACKSIDE-xxxx`.
  - When the phone joins, the front screen goes to step 2 and the phone opens the page on its own (if it
    does not open, scan the step 2 QR code or open `10.42.0.1`).
  - On the page: the network list, pick one, type the password. The front screen shows Joining and then
    Connected or Could not join. With a wrong password, Try again goes back to the phone step.
  - After connecting, the page shows the new address and the device's Wi-Fi disappears in about 30 s.
  - The X closes the device's Wi-Fi right away.
- [ ] **Credits (Créditos)**: the list scrolls with a finger.
- [ ] **Network**: cable unplugged shows Not connected; with a cable, the address; the top shows
  `rackside.local`.
- [ ] **Wake (Acordar)**: with the computer asleep, the preview shows The screen is off (all-black image) or
  No signal, and Wake (Acordar) wakes the computer.
- [ ] **Live preview**: open it by touch, see the image moving.
- [ ] **Time zone (Fuso horário)**: Display, Time zone, pick region and city; the home clock changes.
- [ ] **PIN**: create a PIN in Display, wait for the front screen to turn off, see the keyboard asking for
  the PIN on wake. The keyboard's back button while creating the PIN stays.
- [ ] **PIN count kept**: type 3 wrong PINs, cut the power, start again: 2 more wrong ones start the 30 s wait.
  During a wait, restart: the wait runs again from the boot. After it was served, restart: no wait. A right
  PIN, a new PIN, or Remove PIN on the web starts over (`/userdata/system/screen/lockout` is gone).
- [ ] **Serial console lockout** (release image, root password of 12 or more characters, console on): from
  the controlled computer, fail 10 login sessions (3 wrong passwords each); the 11th is refused at the user name and ends with the
  console off, the web's bell shows "The serial console was turned off", the switch shows off, and it stays off
  after a restart. `serial on` clears the notice and the count; a right password also zeroes the count.
  `passwd -d root` over SSH with the console on turns it off at once.
- [ ] **Serial console on the front screen** (Access): the switch only works with a PIN.
- [ ] **SSH switch** (release image): a new device has SSH off and nothing on port 22. On Privacy and
  ports, add a key, turn SSH on, log in with that key; a password is refused. Turn it on and off from
  Access on the front screen (with a PIN). Remove the last key: SSH turns off. A factory reset turns it off
  and erases the keys.
- [ ] **Wi-Fi from the front screen**: join a network with a password using the on-screen keyboard.
- [ ] **First password code**: shows on the front screen when the web asks for it (only after a reset).
- [ ] **HDR badge** (HDMI input): with the Mac sending HDR (BT.2020), the amber HDR badge shows next to the
  resolution; turn HDR off on the Mac and it goes. Change the resolution or HDR while watching: the badge
  stays through the relock (the word goes unknown for 0.5 to 1.5 s, the screen keeps it up to 3 s) and does
  not blink. Check that the screen app's user can read `/sys/bus/i2c/devices/1-002b/colorimetry` (no badge and
  no error with an older kernel that lacks it).

## Reset button

- [ ] Hold for 3 or 4 s and release: the countdown appears and goes away, nothing is erased.
- [ ] Hold for 10 s (erases the settings: web password, Wi-Fi, network, PIN): the device restarts, the web
  asks for a new password with the code from the front screen. On the development device the SSH keys
  stay. After that, Wi-Fi has to be set up again (from the front screen or By phone).

## Boot

- [ ] **U-Boot screens**: with the device off, hold reset and power on. The screen shows the recovery
  button guide, now our own screens (in English and Portuguese, a timeline of the hold) the right way up,
  and the countdown steps through. Release without reaching recovery mode.
- [ ] **Installer from GL.iNet's firmware**: put GL.iNet's firmware back through its U-Boot recovery, then
  run the command of [docs/user/install.md](../user/install.md). It refuses without `yes`; with it, the
  device restarts into Rackside OS and the front screen shows the setup code. Also: a manifest or file
  changed by hand is refused with nothing written.
- [ ] **Restart from the front screen or from the web**: it comes back to Rackside OS, not to the GL.iNet
  system.

## Web

- [ ] **Remove PIN** on the Privacy and ports page, with the front screen stuck on the PIN keyboard: it
  unlocks in about 3 s.
- [ ] **Two-factor login** on the Privacy and ports page: turn it on (scan the QR code, type the code);
  `/userdata/system/kvmd/totp.secret` stays `kvmd:kvmd` with mode 0600; log in with the code in the **2FA
  code** field; a wrong code is refused; turn it off (the page asks for the current code; a wrong one is refused and
  the sixth in a row makes it wait; `/userdata/system/kvmd` is `root:root`, and `totp.wrong` is root's, 0600) and log in without a code. Lost phone: over SSH as root,
  `/usr/libexec/rm10-extras/auth-apply totp-off` turns it off with no code; through `sudo` as `rm10-extras` it
  refuses without the current code on stdin. After a restart with no
  time server, codes are refused until the clock syncs.
- [ ] **Screenshot** and **smooth 1080p60** in the browser; **automatic resolution** when
  changing the computer's resolution.
- [ ] **Virtual media**: swap ISO and disk image from the web with the Mac unlocked.
- [ ] **/legal page** while logged in.
- [ ] **Second Wi-Fi network** saved from the network page.
- [ ] **System page** in the browser: the two versions, the clock running, save and clear time servers,
  download the logs and open the .tar.gz, and Restore factory default (same effect as the 10 s button).
  Going back to the previous version, Restart, time servers and logs I have already tested through the
  API.
- [ ] **HDR input, Auto** (KVM page, System menu): with a Mac switching HDR on and off, in Chrome and in
  Safari: Auto follows it by itself (HDR in Chrome on an HDR display, converted in Safari), the tip says what
  the computer sends, the page goes to off about 2 s after a stable non-HDR word, and stays on through a relock
  (a resolution change while HDR is on). On and Off force it, and an old saved On still reads as On. Hide the
  tab and show it again several times: a hidden tab's request ends within 25 s and no new one starts; with
  more than 16 tabs a 429 may appear for up to 25 s and clears by itself (the page retries in 5 s).
- [ ] **HDMI colorimetry long poll through nginx**: `GET /api/extras/hdmi/colorimetry?after=<word>` waits and
  wakes on a real `sysfs_notify` when the Mac changes HDR, 25 s with no change answers the same word, the
  service's CPU stays near zero while idle and with a few tabs waiting, and it needs the login.
- [ ] **The real word sequence when HDR is turned off** on the Mac: write down the words the file goes
  through (bt2020, unknown, which word after) and how long, to check that Auto's 2 s and the screen's 3 s fit.

## Network

- [ ] **Cable** (#2, #23): plug in the cable with Wi-Fi active; the cable becomes the preferred route and
  the device stays at `rackside.local`.

## To close in the tracker

Items that are ready and only wait for their sim: nginx from nginx.org, brand coming from
`config/brand.env` with the web titles still "PiKVM", video through Janus.
