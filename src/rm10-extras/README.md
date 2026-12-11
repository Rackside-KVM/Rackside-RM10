# rm10-extras

Pages the PiKVM web does not have, as kvmd extras: each one shows in the PiKVM menu and sits behind the
same login. One Python service (`rm10extras`, aiohttp, like kvmd) serves all of their APIs. Plan and
order in [docs/dev/phase4.md](../../docs/dev/phase4.md).

| Folder | Installed at |
| :--- | :--- |
| `rm10extras/` | `/usr/lib/rm10-extras` |
| `extras/<page>/` | `/usr/share/kvmd/extras/<page>`: the menu entry (`manifest.yaml`) and the nginx locations |
| `web/<page>/` | `/usr/share/kvmd/web/<page>`: the page, on PiKVM's own stylesheets |
| `helpers/` | `/usr/libexec/rm10-extras`: root helpers, one sudo rule each |
| `test/` | run on the build machine by the Buildroot package |

The service runs as `rm10-extras`. systemd makes its socket (`rm10-extras.socket`,
`/run/rm10-extras/extras.sock`) readable only by nginx's user, and nginx checks the web login before
proxying `/api/extras/...` to it. Changes must be JSON (a form on another site cannot send one) and come
from the same origin. The front screen gets a second socket, `/run/rm10-extras/screen.sock`, with only
the network routes, the SSH and serial console switches (`/api/extras/privacy/ssh` and `/serial`) and the
setup code (`/api/extras/setup/code`); the screen changes them only behind its PIN, and cannot add keys. Anything that needs root goes through a small helper called with `sudo`, one rule
each.

## Languages

The pages follow the browser: a `pt` in `navigator.languages` gives Brazilian Portuguese, anything else
English. Each page's `text.js` has both dictionaries with the same keys; the HTML keeps the English and
marks what changes (`data-i18n`, `data-i18n-attr`), and script builds the rest with `t()`, all through
`web/share/js/i18n.js`. The phone page's server serves that one shared file and nothing else of `share/`.
Use the front screen's words (`src/rm10-screen/src/i18n.c`) for the same things. Messages written by the
service itself (errors of a join, a check, a download) are still English only.

## Network

- **Wi-Fi**: talks to `wpa_supplicant` through its control socket (the `netdev` group). Scan, join, forget
  and order the saved networks. Joining runs as a job the page follows: if the new network does not connect
  in 30 seconds, or the password is wrong, the device removes it and goes back to its saved networks. WPA2
  passwords are saved as the derived key (PBKDF2), not as typed; WPA3-only networks need the password itself.
  Enterprise, WEP and OWE networks are not offered. A saved network is joined again by its id
  (`wifi/join`), with the key it was saved with; asking for the network already in use answers done.
- **Cable and device name**: through the root helper `helpers/net-apply` (sudo). Settings go to
  `/userdata/system/network` and `network-state` loads them at boot, over the image's defaults in
  `/usr/lib/systemd/network`. A cable change undoes itself after 2 minutes unless the page, still able to
  reach the device, confirms it. Left out of the canvas for now: turning Wi-Fi off and the MTU.
- **Time zone**: `net-apply timezone` takes a zone of the system's `zone.tab` (or UTC), saves it in
  `/userdata/system/network/timezone` and links `/etc/localtime`; `network-state` links it again at boot.
  The page offers the browser's zone in one tap; the front screen picks it in Display > Time zone.

## System

`system.py` and the root helper `sys-apply`. Shows the two system images (`os-slot`: which one runs,
each one's build, read once from an image that is not running and cached beside it), and goes back to the
other one (`os-slot try`, then a restart: it stays only if it starts). Time servers go through
`net-apply ntp` to `/userdata/system/network/ntp`; `network-state` writes them for `systemd-timesyncd` at
boot. The logs are a .tar.gz packed by the helper (this boot's journal, the kernel log, the logs saved in
`/userdata/system/logs`, the system's state). Restart and factory reset run the same scripts as the reset
button.

## Setup by phone

`phone.py`. The front screen starts the device's own Wi-Fi (`net-apply ap start`, which writes a new
password and starts `rm10-ap.service`) and shows it as a QR code. On that Wi-Fi nginx serves only the page
(`web/phone`) and `/api/extras/phone/` on 10.42.0.1:80, without the web login, and only to clients in 10.42.0.0/24 (`allow`/`deny` in the nginx
server block; Linux accepts 10.42.0.1 on eth0 too); the logged-in server does not route those paths. The page scans, joins (the network page's own join job) and follows the job. Every page
route answers 409 while the own Wi-Fi is off. It closes after 10 minutes, on the screen's X, or 30 s after
a join from the page succeeds. The on flag is cleared only after `net-apply ap stop` succeeds (a failed stop
keeps it on and the watcher retries), the service runs the same stop at startup, and `rm10-ap.service` has
`StopPropagatedFrom=rm10-extras.service` and `RuntimeMaxSec=660`, so the own Wi-Fi never outlives its timer.

## Front screen PIN

The privacy page shows whether the front screen has a PIN and can remove it, for a lost PIN: the web login is
the proof. The screen's settings file holds the PIN's hash and stays the screen's only, so `port-apply
screen-pin status|off` reads and changes it as root. Setting a PIN happens on the screen itself.

## First password

The image has no web password. While there is none, `kvmd-state` makes `/run/rm10/web-setup` and nginx
sends the login page to `/setup/`, which works without a login, as does `/api/extras/setup/`. The page asks
the service for a code (6 digits, 10 minutes, 5 tries, a new one at most once a minute) that only the front
screen's socket serves; the code and the password typed twice create the `admin` user through
`helpers/auth-apply` (sudo), which reads the password on stdin and refuses once the web has one. Then the
flag goes and the page sends to the login.

Tested on the device (2026-12-07): state, scan, a hidden network that does not exist and a wrong password
(both went back to the saved network with the saved file unchanged). Not yet tested: joining a second real
network.

## Privacy and ports

- **HDMI output**: the loop-out mode (always on, off while someone watches, always off) in
  `/userdata/system/kvmd/privacy`, through `helpers/port-apply`; `lt86102d` applies it within 500 ms. The page
  shows whether the local monitor has the picture now. Tested on the device (2026-12-07).
- **Two-factor login**: kvmd reads `/userdata/system/kvmd/totp.secret` at every login and, when it is not
  empty, takes the last 6 characters of the password as a code (RFC 6238, one step each way). The page
  (`twofa.py`, web socket only) makes a key with `secrets`, keeps one pending setup in memory (a new start
  replaces it, 10 minutes) and draws the QR code with `qrcode` (imported only there). `start` also gives an
  id that `confirm` sends back (another tab that started again makes it "Start again"); `confirm` checks
  the code itself and answers `wrong` without touching the helper; a right one runs `helpers/auth-apply
  totp-set` (key and code on stdin, which checks both again, refuses when it is already on and writes the
  file atomically for `kvmd` only). `totp-off` empties the file in place. Nothing restarts. Neither the key
  nor a code is logged. The TOTP is the standard library's in both places, so the tests run without
  `pyotp`.
- **SSH**: the keys that can log in (`/userdata/system/ssh/authorized_keys`, root's) and the switch, through
  `helpers/port-apply ssh`. A key is checked field by field (type, sizes; no options such as `command=`)
  before it is written; on needs a key, and removing the last key turns SSH off. `sshd` starts only while
  `/userdata/system/ssh/enabled` exists (`sshd.service.d/10-rm10.conf`); the development image clears that
  condition (`overlay-dev`, `90-dev.conf`) and keeps SSH on.
- **Serial console**: kvmd-otg's serial port with a root login prompt, through `helpers/port-apply`. It turns
  on only once root has a password (set over SSH with `passwd`, kept in `/userdata/system/root-passwd`);
  `kvmd-state` repeats it at boot. In the development image it is always on. Tested on the device.

## USB identity

Manufacturer, product, Vendor and Product ID, serial, and the virtual CD-ROM and flash drive names the
controlled computer sees (kvmd's `otg` settings), through `helpers/port-apply usb`. The helper checks every
field, writes `/etc/kvmd/override.d/40-usb-identity.yaml` (kept in `/userdata/system/kvmd`, put back by
`kvmd-state` at boot) and rebuilds the USB gadget; if kvmd does not start with it, the previous identity
comes back by itself. Tested on the device with new names on the same IDs (2026-12-07): live gadget, after
a reboot, and back to PiKVM's defaults.

## Screen identity (EDID)

On the same page: the monitor name, maker code, product code and serial the controlled computer reads
from the HDMI port, in place of the capture chip's ("Lontium semi", `LTM`). `port-apply edid` writes
`/userdata/system/kvmd/edid-identity`; `lt86102d` (`-i`) checks it again, notices the change within a
second and rewrites the EDID with a hot-plug pulse. Resolutions are not touched. Tested with a Mac as the
controlled computer (2026-12-07): the new name live, after restarting `lt86102d`, and back to the chip's.
