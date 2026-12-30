# Front screen

The touch screen on the front of the RM10 (180x456 upright, used sideways: 456x180) shows the
`rm10-screen` app (`src/rm10-screen`), in C with LVGL 9.6. The design follows the front screen canvas
(<https://claude.ai/artifact/2Fs9kL9dkcDt2DqF3tyRA3>), in the Rackside app's design system. GL.iNet's
`gl_kvm_gui` is not in the image.

## What exists so far (2026-12-07)

| Screen | Shows | Where it comes from |
| :--- | :--- | :--- |
| Booting | boot steps: system, network, video, web | default route with an address, kvmd answering, port 443 open |
| Main | brand, date, time; network (Wi-Fi with name and signal, cable with speed, or none), temperature, uptime; address, HDMI input (resolution, Hz, HDR or SDR; only the resolution with no network), who is watching | `os-release`, clock, `/proc/net/route`, wireless extensions, `/proc/net/wireless`, `/sys/class/net`, `/sys/class/thermal`, HDMI chip, kvmd |
| Panel | menu in 8 blocks, network and HDMI LEDs | the same data |
| Device | system and build, serial number, uptime, web address (a link to WebAccess) | `os-release` (`NAME`, `VERSION_ID`, `BUILD_ID`), device tree, `/proc/uptime` |
| WebAccess | Device's WEB row opens it: password set or not, and a button held 2 s that resets web access (password, 2FA, sessions); five results: resetting, done, unchanged (password not changed), partial (did not finish) and failed (the web did not come back) | `/run/rm10/web-reset.json` and the flag `/run/rm10/web-setup` (read by the app); starts `rm10-web-reset.service` by sudo, see `system.md` Web reset |
| ButtonRecovery | the reset button pressed 3 times opened a window: what the person at the device does, a countdown ("9:41 left", "faltam 9:41") and the counters ASKING and PRESSES; seven states: resetting, open, asking, pressing, two (two browsers asked, both refused), count (the count did not match) and confirmed. It never shows the numbers to press | `/run/rm10/button-recovery.json`, see `system.md` Front screen view file |
| ForgotPin | opened by the link on the PIN pad: the two ways back in (remove the PIN on the web; press the reset button 3 times) and Back to the PIN pad | ready-made text |
| Error | hardware failure, hold 1 s to restart | ready-made text; nothing triggers the screen yet |
| HDMI input | signal, resolution and Hz with the HDR or SDR badge, who is watching, HDMI output, Preview (Prévia) button; with no signal, a Wake (Acordar) button | HDMI chip (timings), the driver's colorimetry word, kvmd, privacy mode in `/userdata/system/kvmd/privacy` |
| HdmiPreview | the input image at 320x180, up to 15 per second; all black, the screen-off notice with Wake (Acordar) | kvmd streamer (`/run/rm10-preview/picture`; `/snapshot` as the fallback) |
| Credits | the main image packages, with version and license, and the total; points to the /legal page | `/usr/share/rm10-screen/credits.tsv`, generated at build |
| Display | light, time until it turns off (30 s, 1 min, 5 min, never), language, time zone and PIN | `/userdata/system/screen/settings`; the time zone through the extras |
| TimeZone | region, then city, with the difference from UTC; the current one highlighted | `network/timezones` of the extras (the system's `zone.tab`) |
| SetupCode | the code for the first web password and how long until it expires | `setup/code` on the front screen socket |
| Network | in the design of No network (Sem rede): online or not, the name to open in the browser (`<name>.local`), how it is connected (network and signal), cable and Wi-Fi with the address or the reason there is none, and the Manual setup (Manual) buttons (network list, in amber) and By phone (Pelo celular), as in No network | `/state` of the extras (address per interface), `/proc/net/wireless` |
| Lock | PIN keyboard: asks for the PIN on wake; also creates a new PIN, typed twice | `pin=` in `/userdata/system/screen/settings` |
| Software update | this version, the newer release, Check and Install (held 2 s), download progress, signed or not, why a check failed | `/api/extras/update/screen/*` on the front screen socket (see [releases.md](releases.md)) |
| Access | SSH, the serial console over USB and virtual media, on or off, and their switches (only with a PIN; SSH only with a key) | `/api/extras/privacy/ssh`, `/serial` and `/media` on the front screen socket |
| Offline | no network: cable and saved Wi-Fi, Manual setup (Manual) and By phone (Pelo celular) buttons | `/state` of the extras |
| Wi-Fi | networks in range, signal, saved or open; the current one highlighted | `wifi/scan` and `/state` of the extras |
| Keyboard | network password, with show and hide | typed on the screen; goes only in the connection request |
| Joining, JoinFailed, SetupDone | joining, could not join (wrong password, network not answering), connected with the web address | the extras' connection job |
| Phone (step 1 and 2) | the own Wi-Fi as a QR code, with name and password; with a phone on it, the page QR code | `phone/state` on the front screen socket |

**HDMI input.** Read straight from the capture chip (`VIDIOC_SUBDEV_QUERY_DV_TIMINGS` on the LT6911C
subdevice, found by name). The chip answers even with nobody watching, when kvmd has the video stopped.

**HDR and SDR.** The badge at the right of the resolution row (canvas board Hdmi; the same words in both
languages, so they have no string) is an amber `HDR` while the capture driver's colorimetry word is `bt2020` and a
grey `SDR` for any other known word; home says the same after the rate. The app
reads `/sys/bus/i2c/devices/1-002b/colorimetry` in its 1 s timer (`sources_poll_fast`): the read is cached
in the kernel and does no I2C, and a missing file (an older kernel) reads as unknown, so no badge. The word
goes `unknown` for 0.5 to 1.5 s while the input locks again after a mode change; `range_badge_update` in
`logic.c` keeps the badge through up to `RANGE_KEEP_MS` (3 s) of `unknown`, changes it at once for another
known word, and takes it out at once when the size or the rate is another one: the word was the old mode's.
`color_parse` and the rule have unit tests. The simulator draws `HdmiHdr`, `HdmiHdrRelock` and `MainWide`
(home with the longest strip).

**Who is watching.** From the streamer state in kvmd: MJPEG clients, plus one when the H.264 output
(WebRTC through Janus) has any client, and one when the H.265 output has. kvmd does not count WebRTC clients one by one, so two browsers over
WebRTC show up as one.

**Time.** From the system clock, set over the network, in the time zone chosen in Display > Time zone
(Tela > Fuso horário) or on the Network page (UTC until someone chooses). The app calls `tzset()` every
second, so changing the time zone shows in the clock without a restart.

**Wake.** With no signal on the HDMI input, the Preview (Prévia) button becomes Wake (Acordar), as in the
app: kvmd moves the mouse back and forth for about a second around the last position, once, as its jiggler
does (`send_mouse_jiggle`, Maxim Devaev's commit in kvmd patch `0005`), and presses Shift. The screen says it was sent and waits for the image for
3 s. As in the app, no signal only counts after 1.5 s without it (the input drops for a moment when the
resolution changes).

**Screen off.** With signal but an all-black image (the computer's monitor went to sleep and the video
card keeps sending black), the preview shows "The screen is off (A tela está apagada)" with Wake (Acordar)
over the image. The rule is the app's `BlankDetector`: one sample per second from a grid of the frame,
average below 20 and peak below 40 in 3 samples in a row; the first image that is not black clears the
notice. Only the preview sees the image: the input screen does not turn on video to check.

**First web password.** While the web has no password, the `/setup/` page asks for a code, and the front
screen shows it up front (SetupCode), turning the light on and keeping it on while the code is valid. With
a PIN, the code stays behind the PIN keyboard. Once used or expired, the screen goes back to home.

**Build.** `scripts/build-os.sh` writes the repository commit into the `BUILD_ID` of `os-release` (with
`+` when there was an uncommitted change). The system does not have a version number (`VERSION_ID`) yet;
the screen shows only the build until it exists.

**Home in three states.** The default route's interface says how the device is on the network: with
`/sys/class/net/<interface>/wireless` it is Wi-Fi (network name through the wireless extensions, which do
not need privileges, and signal in dBm from `/proc/net/wireless`, in 1 to 4 bars); without it, it is cable
(speed from `/sys/class/net/<interface>/speed`). With no route or no address, home shows the network in
red and the bottom strip invites setting it up. The amber label is the first word of `NAME` in
`os-release`, which comes from `config/brand.env`.

## Live preview

kvmd only turns the video on while someone is watching. With the preview screen open, the app opens the
kvmd websocket with `stream=1` (the same request as the web page), and the streamer (ustreamer, patch 0007)
writes a 320x180 picture for it in `/run/rm10-preview/picture`, 15 times a second at most: no JPEG, the 4K
NV12 frame is reduced to the small size (4x4 luma and 2x2 chroma samples a pixel, fitted with black bars).
The app maps the file (read only) and takes each new picture with the seqlock. It says it wants pictures by
writing its time every 66 ms in a file of its own, `/run/rm10-screen/preview-client` (the streamer makes
pictures only for 2 s after that). When leaving the screen, the websocket closes and kvmd turns the video
off if nobody else is watching.

Who can write what, and why two files and a folder: the picture is made by the streamer (user kvmd) in
`/run/rm10-preview`, a folder of its own that tmpfiles makes (`d /run/rm10-preview 0750 kvmd rm10-screen`).
Not in `/dev/shm`, which is for everyone, and not in `/run/kvmd`, which the group kvmd can write and which
many services are in (the web proxy, Janus, VNC, IPMI, the media and storage helpers and the screen
itself: they face the network or run user data), so any of them could move a file of its own into place.
In the new folder only the user kvmd writes; the group rm10-screen, which the screen's user is in (and it
is in the group kvmd too), can read it. At each start the streamer removes the path and makes a new file
(never one that was there), 0640, with its room allocated (a full `/run` fails at start, not as a fault
later), and it refuses a mode others can write. The app opens it without following links or waiting
(a FIFO there does not hang it), and takes it only as a regular file with one link of the user kvmd, that
nobody else can write, and with at least the size of the picture; it maps it read only, no more than the
picture, and opens the path again when a run of the streamer makes another file. The signal that the app
wants pictures is the other file, in the folder of the app (`RuntimeDirectory` of its service, mode 0755,
the user rm10-screen), 8 bytes: milliseconds of CLOCK_MONOTONIC, little endian. The streamer reads it with
`pread` (it never maps it) and only from a regular file of the user rm10-screen; a time more than 100 ms
ahead of its own clock does not count. So the picture is the streamer's alone and the signal the app's
alone: neither can be changed by the rest of the group kvmd.

The picture file, all numbers little endian:

| Offset | Size | Field |
| :--- | :--- | :--- |
| 0 | 8 | magic `RM10PRV1` |
| 8 | 4 | version, 1 |
| 12 | 4 | header size, 64: where the pixels start |
| 16 | 4 | seq: odd while the streamer writes, even when the frame is whole; 0 before its first frame |
| 20, 24 | 4, 4 | width, height of the picture in the file (bars included) |
| 28 | 4 | online: 1 for the capture, 0 for the "no live video" frame |
| 32 | 8 | reserved |
| 40 | 8 | frame_ts: the same clock, when the streamer made the frame |
| 48 | 16 | reserved |
| 64 | w * h * 4 | XRGB8888 (`0xFFRRGGBB`), row after row |

The app reads seq, copies the pixels, reads seq again and tries again if it changed or was odd; it ignores a
frame made (frame_ts) before it opened the screen, since the file outlives the streamer. The file never gets
smaller, and the app maps no more than the picture. Without the file, or without a frame in it for 5 seconds (a streamer without the patch), the app
goes back to the old way: `/snapshot` through the streamer's socket twice a second, the JPEG decoded at 1/8
by libjpeg.

The preview counts as someone watching: in privacy mode 3 (close the HDMI output while someone is
watching), opening the preview closes the output. With no signal, the Preview (Prévia) button is dimmed.
The PIN of the Lock screen, when it exists, must apply before the preview, because the preview shows the
computer's screen to whoever is standing in front of the rack.

The live state follows the app's session rail: solid green LED and LIVE (AO VIVO) in amber, with the real
rate underneath.

## Credits and third-party notices

The build generates the list on its own, from Buildroot's own data (`make show-info`, which only reads the
configuration): `board/rm10/credits.py`, called in post-build, writes the front screen list and the
`/legal` web page (behind the login, like the others). The page has every third-party package in the
image with version, license, the text of each license file that ships with the code, where the code comes
from and how many patches the device applies to it. The repository's own packages (version `local`) are
left out.

The front screen shows the main ones, in the order of `MAIN` in the script, and the total. Device > CREDITS
(Aparelho > CRÉDITOS) opens the screen.

## PIN

With a PIN, the screen locks when the light goes off and when the device powers on (the boot shows; then
the PIN keyboard). While locked, only the PIN keyboard, the boot and the error screen are shown: clock,
menu, preview and settings stay behind it. The Lock (Bloquear) block in the menu locks right away; with
no PIN, it creates one.

The PIN has 4 digits, created in Display > Lock with PIN (typed twice) (Tela > Bloquear com PIN) or
through the Lock (Bloquear) block. Only the hash is stored (SHA-256 of a random salt and the PIN) in the
configuration file, which becomes 0600. Five wrong PINs in a row make it wait 30 s, doubling at each new round of five up to 16 min. The failures are
kept in `/userdata/system/screen/lockout` (wrong tries, waits served, and `pending` while a wait runs), written
through a temporary file with fsync before the next try. A wait that was running at a restart starts again
from the boot (there is no clock to trust), and one that was served is not repeated. A new PIN, a right PIN
or Remove PIN on the web starts the count over. If the file cannot be written the screen logs it, shows
"Could not save" and takes one try per restart. Turning the switch off
removes the PIN: whoever gets to the Display screen (Tela) already went through the lock. In create mode,
the padlock becomes a back arrow (the Lock canvas only draws the unlock).

**Lost PIN.** The web's Privacy and ports page (with login) shows whether there is a PIN and has Remove
PIN; the front screen rereads the file within 3 s and, if it was on the PIN keyboard, goes back to home.
Without the web password too, the way out is the factory reset with the button.

## Button recovery

Pressing the reset button 3 times, quickly, is the way back for an owner with no web password and no way in
(`system.md`, Front screen view file). The screen only draws what the root daemon's view file says.

- **File and states.** `btnread.c` reads `/run/rm10/button-recovery.json` once a second in the fast timer
  (`O_NOFOLLOW`, under 512 bytes, `button_recovery_parse`: keys in any order, strict types; an unknown word or a wrong
  type is no file). `button_recovery_state` (`logic.c`, unit tested) maps it: phase `resetting` is resetting; phase `open` is
  confirmed, else pressing (`presses` above 0), else two or count (the last result refused for that reason, at most
  `BR_REFUSAL_S` = 20 s old), else asking (`asking` 1 or more), else open. Phase `closed`, no file, or an open window
  whose `until` has passed: not shown. Resetting has no `until` (null) and shows no countdown. ASKING shows `asking` and PRESSES the live count or "–".
- **The numbers are never on the screen.** Each belongs to one browser; showing it would let whoever asked first,
  even a stranger on the network, have the owner press for them.
- **Comes forward by itself** (`btnrec_update`), over the PIN pad too (it shows no secret and the person is at the
  device; `ui_show` lets it and Forgot PIN through while locked). It stays over a setup code or a web request's
  code, but never over the factory reset's countdown, Booting or Error. `ui_home` returns it while it is shown, so
  the screen does not go home after 30 s, and `btnrec_active` keeps the panel lit and awake while the window is
  open. When the window ends or the password is set (the file goes `closed` or away) it goes where home would be:
  the clock, or the PIN pad if there is a PIN.
- **Back.** The board has no button, so a tap anywhere on the screen is the Back: it is hidden until the phase or
  the last result changes, a browser asks (`asking` from 0 to 1 or more) or the presses start (`presses` from 0 to 1 or
  more) (`button_recovery_same_event`), and then comes forward again.
- **Short presses and a dead daemon.** While the window is open a press under 1 s (`BR_PRESS_MAX_MS`) does not show
  the factory reset's countdown, so the counters stay in front; 1 s or more does. A resetting phase the screen has seen
  for more than 360 s (`BR_RESETTING_GIVE_UP_S`) is a daemon that died: not shown, and the panel may sleep. With no
  network the Open text says to connect the device first.
- **Forgot PIN.** The link under the dots of the PIN pad (not in create mode) opens ForgotPin; its back arrow
  returns to the PIN pad. While a web request's line is on the pad, the padlock gives way to fit the link.
- **Simulator.** `ButtonRecovery<State>-<lang>.bmp` for each state, `ForgotPin-<lang>.bmp`, `Lock-<lang>.bmp` (with
  the link); it also checks that the screen comes over the PIN pad and leaves when the window closes.
- **Deviation from the board.** The counters' numbers are semibold 18 px as in the board; the Open text names the
  device's address in place of the board's sample one (or "no network").

## Web request for root

`webcode.c` draws the canvas frame WebCode (`SCR_WEB_CODE`) for a request that root's `approval` helper keeps
in `/run/rm10-approval/request.json` (0640 root:rm10-screen; see Approval of root actions in `system.md`). The
screen reads it itself, so the extras service never has the code.

- **Reading** (`webreq.c`, from the 1 s `fast` timer, not from the extras worker: a request must show within a
  second and the worker polls every 5 s): `stat` each pass, and the file is opened (`O_NOFOLLOW`, 4 KiB at most)
  and parsed with jansson only when inode, mtime or size changed. The fields go to `web_request_parse`
  (`logic.c`, tested without jansson): kind `ssh-key` or `install`; id 16 lowercase hex; code exactly 6
  digits; `subject.fingerprint` `SHA256:` plus 43 base64 characters and `subject.comment` of `[A-Za-z0-9@._ -]`,
  up to 64 (key); `subject.sha256` 64 lowercase hex and `subject.size` an integer from 1 to 999999999999
  (image); `expires_at` a finite positive number. Anything else is no request, with no log. The code is never
  printed, logged or kept in a label longer than the screen shows it.
- **Time**: `expires_at` is `CLOCK_BOOTTIME` seconds, as in the helper; the screen counts `web_left` against
  `boot_seconds()` each second, so an expired file nobody swept yet is ignored.
- **When it shows** (`web_view_of`): unlocked, a valid unexpired request is `SCR_WEB_CODE` (the panel wakes and
  does not sleep for the first `WEB_AWAKE_S` (120 s) after it is first seen, like the setup code, then sleeps as
  usual; the code screen comes to the front **once per request id** (`shown`), and `ui_home` returns it only for an id
  that has not been in front yet, so the person may leave it and it does not come back; setup code first, if both
  exist). Locked, the code is not shown and not even kept on a label (it is wiped
  and filled again when the screen is unlocked): the PIN pad gets one amber line (`lock_web_note`), and unlocking goes to `ui_home`. While the PIN is
  typed (new PIN, with the screen unlocked), a Wi-Fi password is typed or a join runs, it waits and shows when
  that screen is left (within a second). A request that ends, expires or is refused here returns to home.
- **Refuse** runs `sudo -n /usr/libexec/rm10-extras/approval refuse <id> >/dev/null 2>&1` on a detached thread, with the
  id the screen shows (16 hex digits, checked first) and hides that id at once; the helper refuses another id than the
  live request's. A failure only logs "refuse failed". **Later** ("Depois") hides the code of that id on this screen
  only (`later`): the request keeps its time, the page can still use it, the lock screen keeps its note, and the
  panel is no longer kept awake for it.
- **Pacing** (`struct web_pace` in `logic.c`, held by `webcode.c`, tested): a web login can make a new request every
  10 s, so the web cannot pin the screen. Later and Refuse start a backoff of `WEB_BACKOFF_MIN` (10 min) in which a
  new request neither comes to the front nor lights the panel (`webcode_active`); each further dismissal doubles
  it up to `WEB_BACKOFF_MAX` (1 h). A used code starts it over: when the request vanishes (and was not refused
  here), the screen reads root's `/run/rm10-approval-status/status.json` (0644, `webreq_used`) for up to 10 s,
  and `state` `done` for that id resets it (refused, expired and replaced do not). A tap on the chip resets it too.
  Whatever the backoff, at most `WEB_PULLS_PER_HOUR` (4) pull-forwards (sliding hour) and `WEB_LIT_PER_HOUR`
  (300 s, a fixed hour from the first lit second) lit per hour, both on `CLOCK_BOOTTIME`. A hold on Install
  (`update_holding`) counts as typing: nothing comes in front of it.
- **The chip**: a small amber tag (`T_WEB_CHIP`, the WebCode frame's tag: amber, radius 3, label font) in the home
  screen's header row, after the brand, shown (`web_chip_visible`) while a request is live, unlocked and not
  refused or the screen's own, and its code screen is not in front: after Later, in a backoff, over a cap, or
  after the person left it. A tap (`webcode_open`) opens the code screen, clears Later and resets the backoff;
  it does not count as a pull. The lock screen's note stays as it was.
- **The screen's own requests**: `web_own_id_set(id)` marks a request the screen itself made (the unsigned install
  from the Update screen); it is not shown as a web request. The screen reads that request's code only when a hold on
  Install armed it (`own` in `netsetup.c`, `own_arm` in `logic.c`), once, at most 10 min after the hold (a download
  and the copy of a 512 MB image take minutes), for a request made after the hold (`expires_at - 300`), and for the
  image (sha256 and size) the job names (`web_own_accept`); see "Install flow" in system.md. Without an armed hold,
  or if the approve post does not answer 200, the screen posts `/cancel` (again each cycle until the extras service
  answers, then never for that request).
- **Subject lines**: the fingerprint is cut as `SHA256:` + first 8 + `…` + last 6 of the digest (an image:
  `sha256` + first 16 hex), then on a second line the key's comment in quotes (cut with an ellipsis if long: a
  stranger writes it) or the image's size ("54.7 MB", no quotes). The web dialog must show the same fingerprint start and end, and the same
  short sha256.
- **Deviations from the frame**: the subject takes two lines (the frame has one, cut with an ellipsis) so the
  comment is readable and labelled by its quotes; the small text is the safety line (type it only on the page
  that asked, never read it out) in place of "Type this code on the web page to allow it"; the Portuguese
  title "Instalar sem verificação?" does not fit at 22 px next to the code, so it steps down to 19 or 17 px.

## Factory reset

Holding the reset button (the `gpio-keys` "keys", `KEY_RESTART`) for 10 s with the device on erases the
settings and restarts. The front screen shows the countdown over everything, the PIN keyboard included
(the button is physical and erases everything), and releasing early cancels. What erases is
`reset-button.service` (root), which reads the same button; the front screen only reads it to draw, by the
service's rule: only a press seen to go down counts, from when it went down (`key_hold_ms` and `key_hold_event`
in logic.c, from the key's events and its state). So a button held while the device powers on (the U-Boot
recovery hold, when U-Boot did not take it) shows no countdown until it is released: the service would erase
nothing for it, and the screen would show "Erasing" and then "Did not restart" (issue #36). The cases the
screen cannot see are in the comment of `struct key_hold`. What goes and what stays is in [system.md](system.md).

The screen stays on "Erasing" until the device restarts. `factory-reset` keeps erasing past a failure,
logs each one to the journal and always restarts (a forced `reboot -f` if `reboot-self` fails), so that
normally takes seconds. If it has not restarted 60 s after "Erasing" appeared (`RESET_GIVE_UP_MS`,
`reset_gave_up` in `logic.c`, unit tested; for instance `reset-button.service` is dead, so nothing erases),
the screen stops saying it is erasing and shows "Did not restart" ("Não reiniciou") with the
instruction to unplug the power for 5 seconds and plug it back in (`reset_stuck`). The simulator draws it
as `ResetStuck-en.bmp` and `ResetStuck-pt.bmp`.

When `factory-reset` could not erase a password, key, token or the PIN (it restarts all the same), it leaves
`/userdata/system/reset-incomplete`. At each start the screen shows "Reset not finished" ("Reset incompleto",
`reset_incomplete`) for 30 s (`RESET_INCOMPLETE_MS`, `reset_incomplete_due`, unit tested), saying to hold the
reset button again, until a reset completes and removes the file. `ResetIncomplete-<lang>.bmp`.

The Update screen's note under "Up to date" (not under an available version, which keeps its hold note) names the service that kept the
last new version from starting (`trial_failed` of the extras' screen state, from `os/health-failed`): "The last
update did not start: rm10-extras failed. Nothing changed." / "A última atualização não iniciou: ...".
`UpdateTrialFailed-<lang>.bmp` and `UpdateTrialFailedAvail-<lang>.bmp`.

## Access: SSH, serial console and virtual media

Three switches, each a whole 50 px row (no title row; switch 48x28, knob 22, detail in Inter 13). SSH turns the SSH server on or off; it also stays idle until a key
exists, because keys are pasted on the web page only (the screen socket has no route to add one). The
serial switch turns the USB root serial console on or off, through the extras. Both only work with a PIN on
the screen: with no PIN, the screen shows the state and says to create one in Display (Tela). It also
stays idle with no root password (the console does not turn on without it) and when the development image
forces the console. Changing it reconnects the USB, and with it the controlled computer's keyboard and
mouse. The third, virtual media (`/api/extras/privacy/media`, `port-apply media`), takes the mass storage function
out of the USB gadget when off (kvmd `msd` type disabled): the web's drives disappear from the
USB cable. It needs only the PIN. Changing it restarts `kvmd-otg` (with `kvmd` stopped around it), so the keyboard and mouse drop for a few seconds
and a connected drive is disconnected. On by default; the web page shows it read only.

## No network

If boot goes 30 s without an address, the front screen leaves Booting for No network (Sem rede), which
always offers both ways: Manual setup (Manual) (Wi-Fi list and keyboard on the screen itself) and By phone
(Pelo celular). Plugging in a cable or the saved network coming back goes straight to home. Tapping home
with no network also opens No network.

**By phone (Pelo celular).** The button (on No network and at the top of Wi-Fi) turns on the device's own
Wi-Fi: `ap0`, a second mode on the same radio as `wlan0`, with WPA2, the system name plus the last 4 digits
of the MAC (`RACKSIDE-3C5A`) and a new password each time, shown only on the front screen. Step 1 is the
standard join-Wi-Fi QR code; when a phone joins, step 2 shows the page QR code (`10.42.0.1`). The DNS of
that Wi-Fi answers everything with the device itself, so the phone opens the page on its own, like a
captive portal. The page lists the networks and asks for the password; the connection it starts shows on
the front screen in the same Joining (Entrando), Could not join (Não entrou) and Connected (Conectado)
screens. The own Wi-Fi closes after 10 minutes, at the X, or 30 s after the device joins a network (so the
page can show the new address). It needs a tap on the front screen: nobody turns it on remotely. While the
screen is on this step, it does not turn off.

The list comes from the extras through the front screen socket, in a separate thread (the search takes a
few seconds and the screen does not freeze). A saved network joins with the key already stored
(`wifi/join`); an open one joins directly; one with a password opens the keyboard. The keyboard accepts
what WPA accepts (8 to 63 ASCII characters) and only enables Join (Entrar) with a valid password; the
password stays in memory only until the request goes out. While the connection runs (up to 30 s), the
screen does not go back to home on its own. If it does not join, the extras goes back to the previous
network and the screen says why.

## Languages

English and Brazilian Portuguese. The screen texts live in a single table (`src/i18n.c`), one column per
language; a test checks that no text is missing in either. Dates and weekdays follow the language
(`MON 07 DEC` in English, `SEG 07 DEZ` in Portuguese); numbers, units, network names and addresses are not
translated.

The language is kept in `/userdata/system/screen/settings` (`lang=en` or `lang=pt`), which survives
updates. The app rereads the file every 3 s and, if the language changed, builds the screens again on the
same screen it was on. On the front screen, the choice is in Menu > Display (Menu > Tela).

The simulator draws each screen in both languages (`Main-en.bmp`, `Main-pt.bmp`, and home also on cable
and with no network), to check that the Portuguese fits.

## Screen, touch and light

- The app draws on a 456x180 area and rotates a quarter turn to the left when copying to the framebuffer
  (the direction of the GL.iNet U-Boot screens, with the text going up).
- Touch comes from the kernel's `0008` driver ([kernel.md](kernel.md)), by device name
  (`SPD2010 touchscreen`). The app looks again every 2 s if it has not shown up yet or has disappeared.
- With no touch for 30 s, it goes back to the clock; after the time chosen in Display (1 min by default),
  it turns the backlight off. The light goes from 5 to 100% (80% by default) and changes while the finger
  drags; the file (`brightness=`, `sleep=` in seconds, 0 for never) is written when the finger lifts. A
  value outside what the screen offers goes back to the default. The first touch with the light off only
  turns it on, it presses nothing.
- The screen turns off only through the backlight. Turning the panel off (`blank`) resets the touch, which
  is the same chip, and it would not wake on a touch. The old udev rule that blanked the front screen at
  boot is gone.

## Permissions

Own user, `rm10-screen`, in the groups `video` (framebuffer and backlight, through a udev rule), `input`
(touch), `kvmd` (HDMI chip) and `kvmd-selfauth` (kvmd accepts members of this group on the unix socket
without a password). `sudo` allows only `systemctl reboot`, for the error screen, and `approval refuse <id>`, for the
Web request screen. The group also reads `/run/rm10-approval/request.json`.

To configure Wi-Fi, the front screen talks to the extras through a socket of its own,
`/run/rm10-extras/screen.sock` (group `rm10-screen`), which serves only the network routes (with the time
zone), the SSH, serial console and virtual media switches (`/api/extras/privacy/ssh`, `/serial` and `/media`, which the front
screen only uses behind the PIN) and the first password code (`/api/extras/setup/code`, which the web socket does not serve). The
Wake (Acordar) button talks straight to kvmd, through the same socket as the preview. The web socket
(`extras.sock`, nginx group) keeps the whole API, behind the login; the front screen cannot reach HDMI,
the USB identity or the root password.

## Checking against the canvas

`make sim` generates `build/screen-sim`, which draws each screen with sample data into BMP:

```
make sim LVGL_DIR=<lvgl 9.6.0 source>
. ../../config/brand.env
SIM_NAME="$BRAND_NAME" SIM_HOST="$BRAND_HOST" build/screen-sim <folder with space-grotesk/, jetbrains-mono/ and inter/> <output folder>
```

`make test` runs the tests of the pure functions (touch and image rotation, text formats). Buildroot runs
the tests before building the app.

## Fonts

Space Grotesk (bold), JetBrains Mono (medium and semibold) and Inter (regular, medium and semibold), all
SIL OFL, each in a Buildroot package with a fixed download and hash. LVGL draws straight from the TTFs
(Tiny TTF). The canvas clock uses Space Grotesk 600; the static package only has 500 and 700, and the app
uses 700.
