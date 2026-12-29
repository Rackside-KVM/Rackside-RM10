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
- [ ] Hold through power-on and keep holding after the system starts (as when U-Boot does not take the
  recovery hold): the front screen shows its usual view, no countdown, nothing is erased. Release and hold
  again: the countdown starts from the new press.
- [ ] Hold for 10 s (erases the settings: web password, Wi-Fi, network, PIN): the device restarts, the web
  asks for a new password with the code from the front screen. On the development device the SSH keys
  stay. After that, Wi-Fi has to be set up again (from the front screen or By phone).

## Boot

- [x] **U-Boot screens** (#36, on the dev device on 2026-12-20): with the device off, hold reset and power
  on. After the logo the screen shows the recovery button guide, our own screens (in English and
  Portuguese, a timeline of the hold) the right way up, and the countdown steps through. Released on
  "Release for web recovery": the web recovery guide showed (192.168.1.2, `http://192.168.1.1`).
- [x] **Start logo and hand-over to Linux** (#36, on the dev device on 2026-12-20): power on without
  the button. Our mark shows within a few seconds and stays until the front screen appears, with none of
  the flicker seen before and the right colours (dark background, amber tag). In `dmesg`: no `failed to show kernel logo`, no
  `Update mode to` from the VOP, no `restarting the controller` from the touch, and `Freeing drm_logo
  memory` when the front screen app draws.
- [ ] **Web recovery with a cable**: a cable from the LAN port to a computer set to 192.168.1.2, hold
  reset and power on, release on "Release for web recovery". `http://192.168.1.1` opens and stays open
  (upload nothing). On 2026-12-20 U-Boot left recovery by itself after about 45 s (estimated from the
  kernel log's time offset) and started the system. The device is used over Wi-Fi and its LAN port had no
  link when checked afterwards. U-Boot's binary has the messages `No link` and `httpd failed; host %s is
  not alive`, which fits a page that gives up without a cable, but this was not confirmed with one.
- [ ] **Panel off and on from Linux** (nothing in the system does it; the app only uses the backlight):
  after a start with the logo, `echo 1 > /sys/class/graphics/fb0/blank`, 5 s, `echo 0 > ...`. The colours
  are right and touch answers.
- [ ] **Installer from GL.iNet's firmware**: put GL.iNet's firmware back through its U-Boot recovery, then
  run the command of [docs/user/install.md](../user/install.md). It refuses without `yes`; with it, the
  device restarts into Rackside OS and the front screen shows the setup code. Also: a manifest or file
  changed by hand is refused with nothing written.
- [ ] **Restart from the front screen or from the web**: it comes back to Rackside OS, not to the GL.iNet
  system.

## Web

- [ ] **Mouse polling** at 4 ms and 10 ms. In absolute mode, move and click quickly, drag to a target
  and scroll over two different panes. Try pointer lock and touch too. Switch mouse mode and reconnect
  while moving. The first click after reconnect should not pick up an old movement.
- [ ] **Direct H.264** at 1080p120 on 60 Hz and 120 Hz displays. Check the receive, draw and replacement
  rates under **Video settings**, including a hidden tab, a mode change and a reconnect. Check HDR,
  orientation and a still desktop. Switch to WebRTC or MJPEG and check that the Direct figures disappear.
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
- [ ] **4K60 and 1080p120.** With a 4K60 monitor on the HDMI output the computer
  offers 3840x2160 at 60 Hz and 1920x1080 at 120 Hz; look at the monitor in both (picture, colours, no drop-outs in 10 minutes),
  the web shows 1920x1080 at 60 and at 120 frames a second, and the front screen says 3840×2160 60Hz. Back to 4K30: HDR can be turned on.
  With a 1080p monitor of 120 Hz or more and no 4K: only 1080p120 is added.
  From 4K30 with HDR to 4K60, the front screen never says 60Hz and HDR together.
- [x] **From one mode to another**: 60 Hz, 30 Hz, 60, 30, HDR on, 60: the monitor shows each one, never "out of range" or black
  (2026-12-26, AORUS FO32U2P, `lt86102d` with `MONITOR_OFF_MS`; before it, 60 to 30 Hz and HDR on failed).
- [ ] **1440p60.** With a monitor that lists 2560x1440 at 60 Hz (241.5 MHz), a computer that offers it (a Mac only when the
  monitor has no 4K) shows it on the monitor and on the web, without HDR and with it, and the front screen says
  2560×1440 60Hz. With a 1440p monitor and no 4K it is there too.
- [ ] **The monitor changes what it takes** while it is connected: at 4K60, set its HDMI input to 1.4 in its own menu. The computer
  goes to a mode that the monitor takes, and the picture comes back without touching a cable.
- [ ] **A console** as the source: 1080p60, 4K60 and 1080p120, chosen on the console. A console may protect its picture
  (HDCP) in some applications: those stay black here, as in any capture.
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

## Codes from the front screen (web actions that give root)

Needs the web page and the front screen at hand, with a PIN set on the screen and one unlocked unit. Use a
throwaway SSH key (`ssh-keygen -t ed25519 -f /tmp/rm10test`) and an image that is not signed (a build of your own, or
a release image with one byte changed to be sure it is refused as a different image). Nothing here may print the
code in a log: after the tests, `journalctl -b | grep -c <the code you saw>` must find no line.

- [ ] **An SSH key with the code**: Privacy and ports, paste the public key, **Add key**. The front screen wakes
  and shows "WEB REQUEST" with the code, the key's fingerprint start and end, and its comment; the page shows the
  same fingerprint. Type the code on the page: the key is listed, `ssh -i /tmp/rm10test root@<device>` works after
  turning SSH on. The screen goes back to where it was.
- [ ] **A wrong code three times**: ask again, type a wrong code: the page says "2 tries left", then "1 try left";
  the third wrong code ends the request ("Too many wrong codes"), the screen drops it, and asking again at once is
  refused with "wait 60 seconds". After the wait the next request works; two burns in a row wait 120 s.
- [ ] **Refuse on the screen**: ask for a key, tap **Refuse**. The page (within 2 s) says "Refused on the device" and
  the code no longer works. Asking again at once waits 30 s.
- [ ] **Expiry**: ask and wait 5 minutes without typing. The screen drops the code, the page says "The code
  expired". The time left on the page agrees with the screen within a second, also after changing the time zone or
  the clock.
- [ ] **A locked screen**: with the PIN on and the screen locked, ask for a key. The screen shows only "Web request:
  unlock to see the code" on the PIN pad, never the code; after the PIN it shows the code. A PIN or a Wi-Fi password
  being typed is not interrupted.
- [ ] **An unsigned install with the code**: System, **Install from a file** with the unsigned image, tick the box,
  **Install anyway**. The page shows "Copying the image", then the dialog "Allow installing an image that is not
  verified" with `sha256 <16 hex> · <size> MB`; the screen shows the same line and the code. Type it: the image
  installs in the other copy, **Restart now** starts it as a trial. The wrong code and Refuse behave as above, and
  after either the page says to send the image again (the copy is gone: `ls /userdata/system/os` has no
  `incoming.*`).
- [ ] **Cancel on the page**: ask for the install, press Cancel. The screen drops the code at once and
  `/userdata/system/os` has no `incoming.*`.
- [ ] **A signed install without a code**: download a signed release from System (or send its image). **Download and
  install** installs it with no code and no screen change.
- [ ] **A lower-policy signed install**: a signed image whose `ACCESS_POLICY` is lower than the running one. The
  page shows it as "not signed by the project" with the reason, and it installs only with the code.
- [ ] **A screen-initiated unsigned install**: Update on the front screen with a release the device sees as not
  signed (or sent from the web and taken over), hold Install twice. No "WEB REQUEST" screen shows at any moment,
  the screen goes on by itself (no code to type), the device installs and restarts. Afterwards
  `journalctl -b -u rm10-extras` and the screen's log have no code.
- [ ] **The sweep after a reboot**: ask for the install, restart the device from SSH before typing. After the boot
  `/userdata/system/os` has no `incoming.*` and the page shows nothing waiting.
- [ ] **ACCESS_POLICY=2 rollback refusal**: with this version running as the trial or the confirmed image, the
  System page shows "cannot go back here" on an image of access policy 1 (or one with no policy), and
  `sudo sys-apply rollback` run as root over SSH on that device is refused too (`os-slot try` directly still
  works for root). The same image sent from a file is a "lower policy" install, which needs the code (above).
- [ ] **The journal and the process list**: after the tests above, `journalctl -b | grep -E "port-apply|sys-apply"`
  shows `--code -` and never six digits; `ps` while a confirm runs shows no digits either.
- [ ] **A code as an argument through sudo is refused**: `sudo -u rm10-extras sudo /usr/libexec/rm10-extras/sys-apply
  install-update --id <id> --code 123456` and the same for `port-apply ssh add <key> --id <id> --code 123456` answer
  "The code goes on stdin" and spend no try.
- [ ] **`approval reset` through sudo is refused**: `sudo -u rm10-extras sudo /usr/libexec/rm10-extras/approval reset`
  fails; as root typed at the console or over SSH it works. `approval request ...` is not a command.
- [ ] **Refuse needs the id**: as `rm10-screen`, `sudo -n approval refuse` (no id) and `refuse 0000000000000000`
  are refused, and `refuse <the id on the screen>` works. Another user cannot run it at all.
- [ ] **Modes and owners**: `stat -c '%a %U:%G %n'` gives `750 root:rm10-screen /run/rm10-approval`,
  `640 root:rm10-screen /run/rm10-approval/request.json` (while a request waits), `755`-readable and `644 root:root
  /run/rm10-approval-status/status.json`, `700 root:root /userdata/system/os` with `600 root:root
  incoming.squashfs` (one link: `stat -c %h`) and `700 root:root /userdata/system/approval` with its files `600`.
- [ ] **Group membership**: `id rm10-screen` has `rm10-screen`; `id rm10-extras` and `id kvmd` do not, so only the
  screen reads `request.json`.
- [ ] **`fs.protected_hardlinks`**: `sysctl fs.protected_hardlinks fs.protected_symlinks` are 1 (a link to the staged
  image from another account must not work).
- [ ] **Who can read the panel**: `ls -l /dev/fb0 /dev/dri/* /sys/class/backlight/*/bl_power` gives `rm10-screen`
  as the group of `fb0`, of `card*` (mode 0660) and of `bl_power` (and `brightness`), and no longer `video`
  (`renderD*` stays as it was). `id rm10-screen` has no `video`. The panel still draws (the screen comes up after a
  `systemctl restart rm10-screen`, touch works, the backlight changes). kvmd cannot open it:
  `sudo -u kvmd sh -c ': </dev/fb0'` and `... : >/sys/class/backlight/backlight/bl_power` are refused, while the
  stream and the encoder keep working (kvmd still has `video` for `mpp_service` and `dma_heap`). Rule file:
  `udevadm test /sys/class/graphics/fb0` shows `61-rm10-screen.rules` setting the group.
- [ ] **nginx covers the new routes**: logged out, `curl -k https://<device>/api/extras/update/approval` and
  `.../privacy/ssh/approval` and `POST .../privacy/ssh/cancel` answer 401, not the status.
- [ ] **The copy fits the own window**: send a 512 MB image, hold Install on the screen's unsigned install and time
  from the hold to the screen going on by itself: it must be well under 10 min (the hold's window, `WEB_ARM_MAX_S`),
  or the install is cancelled. Note the time; a web request that comes in meanwhile stays hidden only for the first
  60 s (`OWN_WAIT`).
- [ ] **Pinning and the backlight**: from a PC, ask for a key every 10 s for 5 minutes. The screen comes to the front
  once per request (leave it with **Later**: it does not come back for that request), the panel is lit for the first
  2 minutes of each new one, and with no touch it sleeps after the usual time once new requests stop; **Later** keeps
  the request valid (typing the code on the page still works until it expires). The lock screen's note stays.
- [ ] **A guess that cannot be counted**: fill `/userdata` (or make `/userdata/system/approval` read-only) and try a
  code: the request is closed and nothing is accepted, even the right code.
- [ ] **The orphan after a restart**: ask for the install, then `systemctl restart rm10-extras` before typing. The
  screen drops the code at start (`install-cancel`), `/userdata/system/os` has no `incoming.*`, and the page that was open says
  the request is gone.
- [ ] **os-slot `same_kernel` on `incoming.squashfs`**: install an approved image that has the same kernel as the
  running one and one that has another; check that `os-slot install` takes the copy by its path (`incoming.squashfs`)
  and decides the kernel restart as it does for a staged file (the second boot after a kernel change).
- [ ] **Key comments**: add a key whose comment has `;`, `:` and 90 characters. The screen and the page show the same
  cleaned text (`?` for the others, 64 characters with `...`), and `authorized_keys` has the whole comment.
- [ ] **A killed sudo spends the try**: during a confirm, `kill -TERM` the `sudo` pid that runs
  `install-update --code -` (or `port-apply ssh confirm`): the request counts that code as spent (tries left go
  down by one) and a retry does not give the same guess a second chance.
- [ ] **The pinning test, again**: from a PC, a loop of ssh-key requests every 10 s (`while :; do curl ...; sleep 10;
  done`) for 5 minutes. The panel sleeps after the usual time once nobody touches it, the "request" chip shows on the
  screen, and a hold on Install in the middle of the loop is not cut by the new requests.
- [ ] **Two sessions upload at once**: two logged-in browsers send an image together: the second answers 409 and the
  first one's upload goes on and is the one staged.
- [ ] **How many comment characters show on the panel**: add a key with a 90 character comment of `m`s and count what
  the screen shows (about 25 on one line, ending in `...`). Note the number for `docs/user/privacy.md`.
- [ ] **The unit file**: `systemd-analyze verify rm10-extras.service` prints nothing (no unknown key, no missing
  path), and the same for `rm10-screen.service`.
- [ ] **Root over SSH**: `port-apply ssh add <key>` and `sys-apply install-update` typed by root over SSH need no
  code; through `sudo -u rm10-extras sudo ...` they do.

## Network

- [ ] **Cable** (#2, #23): plug in the cable with Wi-Fi active; the cable becomes the preferred route and
  the device stays at `rackside.local`.

## Hardening (needs the device)

The image with the kernel options, sysctls, node groups and unit limits of "Hardening" in
[system.md](system.md). Run on the dev device on 2026-12-14 (build 6377606, 10 minutes at 4K30 through the
streamer, keyboard and mouse on the Mac): the ticked items passed, the rest is still open. Each unit limit can stop its service from starting
(226, 218/CAPABILITIES, or a crash on a filtered system call): if one does, `journalctl -u <unit> -b` and the
last line of `dmesg` say which, and its drop-in is the one file to relax.

- [ ] **Boot test, 4K30 H.264:** HDMI source at 3840x2160 30 Hz, Chromium (the Mac) on the KVM page with H.264
  (Janus). Picture arrives, then type and move the mouse on the target (the HID gadget is `0600 kvmd` now). Run
  it for 10 minutes: the stream does not stall (`INIT_ON_ALLOC` and the kernel checks cost CPU: compare
  the encoder's CPU with the earlier build).
- [ ] **Wi-Fi AP and msd:** from the front screen start the own Wi-Fi (`rm10-ap`): the phone joins, opens the
  setup page and the page loads. Then, in the KVM page, mount an image as virtual media on the target and
  read it there. `wlan0` (station) still comes up at boot and reconnects (`wpa_supplicant@wlan0`). The web
  Network page and the front screen show the Wi-Fi state and can scan, and "By phone" goes to its next step
  when the phone joins (both talk to `wpa_supplicant` through `rm10extras/wpa.py`).
- [x] **Nodes:** `ls -lL /dev/hidg* /dev/kvmd-video /dev/kvmd-video-subdev /dev/shm/kvmd::*`: `hidg*` and the
  video node are `crw------- kvmd kvmd`; the subdevice `crw-rw---- root kvmd-media-read`; the sinks
  `-rw-rw---- kvmd kvmd-media-read`. `su -s /bin/sh kvmd-nginx -c 'head -c1 /dev/hidg0'` is refused, and so are
  the same for the subdevice and the sinks (a worker can no longer type on the target, write fake frames or
  change the EDID).
- [x] **Known allowed path:** the web server still reaches the picture through the sockets of the group `kvmd`:
  `su -s /bin/sh kvmd-nginx -c 'curl --unix-socket /run/kvmd/ustreamer.sock http://x/snapshot -o /dev/null -w %{http_code}'`
  answers 200 (0660 kvmd, no authentication of its own; `janus-ws.sock` and `media.sock` the same). This is how
  nginx proxies the stream, so it is not closed by this work: say so, and do not read the hardening as "nginx
  cannot see the screen".
- [x] **Groups:** `id kvmd-nginx` has no `kvmd-media-read`; `id kvmd kvmd-janus kvmd-media rm10-screen` have it.
- [x] **Listeners:** `ss -lntup`: the same as before (80, 443, ssh, the extras' sockets, Janus's), nothing new.
- [ ] **Each service running:** `systemctl --failed` is empty, and `systemctl is-active kvmd kvmd-nginx kvmd-janus
  kvmd-media lt86102d wpa_supplicant@wlan0 rm10-extras rm10-screen` all say `active`. After a stop and start of
  the web server, `ps -o user,cmd -C nginx` shows the root master and `kvmd-nginx` workers. (debugfs is off: `/sys/kernel/debug` does not exist, and `sys-kernel-debug.mount` is skipped by its condition, so it must not be in the failed list.)
- [ ] **Unit limits applied:** `systemd-analyze security kvmd-nginx kvmd-janus kvmd-media lt86102d
  wpa_supplicant@wlan0 rm10-ap` (write down the exposure of each), and `grep Cap /proc/$(pidof -s nginx)/status`
  against the capability list of its drop-in.
- [ ] **The filters are live:** `systemd` is built with libseccomp now (`BR2_PACKAGE_LIBSECCOMP=y`; the build
  cleans it when that changes). `journalctl -b | grep -i "compile time"` shows nothing (a build without seccomp
  logs that the directives are ignored), `systemd-analyze security <unit>` for each unit lists the system call
  filter, the address families and the rest as set (not "ignored"), and each unit starts: `systemctl is-active`,
  and `systemctl show -p Result,ExecMainStatus <unit>` has no 31 (SIGSYS) or 218, 226. A unit killed by a filtered
  system call shows as `signal=SYS` or `Operation not permitted` in `journalctl -u <unit>`: relax that drop-in.
- [ ] **Splitter:** change the HDMI source's resolution: `lt86102d` still rewrites the EDID and the privacy
  modes still follow the stream (it sends a uevent with `CAP_NET_ADMIN` only).
- [ ] **dmesg as a user:** `su -s /bin/sh kvmd-media -c dmesg` says `Operation not permitted` (and `dmesg` as
  root works); `sysctl kernel.dmesg_restrict kernel.kptr_restrict kernel.yama.ptrace_scope` says 1, 2, 1;
  `head /proc/kallsyms` as root shows zero addresses.
- [ ] **Kernel:** `zcat /proc/config.gz | grep -E 'COMPAT|FREELIST|STACKPROTECTOR_STRONG|SW_TTBR0|RANDOMIZE_BASE'`
  (or the `.config` of the build); `/sys/kernel/debug` does not exist (debugfs is off, not empty); the Wi-Fi
  (AIC8800) module loads.
- [ ] **Page shuffle:** `cat /proc/cmdline` has `page_alloc.shuffle=1` (the bootloader may replace the
  device tree's `bootargs`: if it is not there, the option does nothing and the line must go to the bootloader).
- [ ] **KASLR:** `ls /proc/device-tree/chosen/` (a `kaslr-seed` there is what the early code reads; `rng-seed`
  is not used for this) and `dmesg | grep -i kaslr` (it says whether the offset was randomized: the kernel needs
  that seed, as the A53 has no RNDR, and says "KASLR disabled" or "no seed" otherwise). Expect no seed from the
  stock U-Boot: if so, correct the KASLR lines in system.md and rm10.config to say it is off. Compare two boots:
  as root, `echo 1 > /proc/sys/kernel/kptr_restrict` (temporarily), `grep ' _text$' /proc/kallsyms`, reboot, the
  same: the addresses differ. Put `kptr_restrict` back to 2 (`sysctl -p /usr/lib/sysctl.d/70-hardening.conf`).

## To close in the tracker

Items that are ready and only wait for their sim: nginx from nginx.org, brand coming from
`config/brand.env` with the web titles still "PiKVM", video through Janus.
