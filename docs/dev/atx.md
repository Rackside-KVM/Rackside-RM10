# ATX power control (USB ATX board)

The RM10 has no ATX header. The official add-on is a small board that plugs into the RM10's USB host port,
wires to the target's power and reset buttons, and reads its power state. This page describes the kvmd plugin
that drives it. Status: written and tested against a fake board only (the hardware was not at hand); the
list of what the real board must still confirm is at the end.

## Design

- **A kvmd ATX plugin**, `kvmd.plugins.atx.usb`, source in
  [`src/rm10-extras/kvmd-plugins/atx/usb.py`](../../src/rm10-extras/kvmd-plugins/atx/usb.py). kvmd loads ATX
  plugins by module name, so no kvmd patch is needed: the `rm10-extras` package installs the file into kvmd's
  Python package (`rm10-extras.mk`), and `board/rm10/post-build.sh` fails the build if it is missing.
  `main.yaml` sets `kvmd.atx.type: usb`.
- **The board is optional, and nothing needs toggling.** With no board (or a device that does not answer),
  the plugin reports `enabled: false`, so the web hides the ATX menu, and retries every 5 s. When the board
  answers `GET_POWER_STATE` the plugin reports `enabled: true` and the controls appear in the open page,
  with no restart and no override file. Three failed polls in a row (about 5 s) count as unplugged. This
  replaces a helper that writes an `override.d` file: there is no root helper, no sudo rule and no new
  network surface.
- **Same semantics as PiKVM's `gpio` plugin**: `power_on` presses only if the power LED is off, `power_off`,
  `power_off_hard` (long press) and `power_reset_hard` only if it is on; `click_*` press unconditionally. The
  power LED is on for state 1; states 0 (off) and 2 (sleep) are off, so "power on" wakes a sleeping machine.
  The disk LED is always off: the board has none.
- **One press at a time.** A single exclusive region gives `busy` and `acts` (a second press while one runs
  gets kvmd's "performing another ATX operation" error). The serial line has an asyncio lock, kept through
  the press, so the 1.5 s poll never meets a board still busy with a press and takes it for gone. Serial I/O
  runs in one worker thread (`select` with a deadline on every call), never on the event loop, and `Board`
  has its own thread lock in case a cancelled request leaves a call running.
- **Cannot send arbitrary text.** The wire commands are the members of the `Cmd` enum (`GET_POWER_STATE`,
  `POWER_SW`, `POWER_SW_FORCE`, `POWER_RESET`); `wire_line` refuses anything that is not a `Cmd` and checks
  the one numeric argument (the hold time, from the `long_click_delay` option). The board's firmware-update
  command and the serial-number query are not in the list on purpose. Nothing from the web reaches the line.

## Protocol

USB CDC-ACM serial, `/dev/ttyACM0`. The plugin sets the line raw with echo off (`stty -echo`). A command is
one text line ended by `\n`. The board echoes `RCV: <command>`, then answers:

| Command | Answer |
| :--- | :--- |
| `GET_POWER_STATE` | a line with `0` (off), `1` (on) or `2` (sleep) |
| `POWER_SW` | short press of the power button |
| `POWER_SW_FORCE 6500` | long press, 6.5 s |
| `POWER_RESET` | press of the reset button |

The plugin waits about 1 s for an answer (`timeout`). A press counts as taken when its echo arrives; for the
long press the wait is extended by the hold time, in case the board answers when it ends. Stale echoes of
another command and unknown lines are skipped, and the input is flushed before each command.

## Options (`kvmd.atx` in `override.yaml`)

| Option | Default | Meaning |
| :--- | :--- | :--- |
| `device` | `/dev/ttyACM0` | Must be a path under `/dev`; at open it must resolve under `/dev` and be a character device |
| `poll_interval` | 1.5 s | State poll while the board is there |
| `retry_interval` | 5 s | Probe while it is not |
| `timeout` | 1 s | Wait for an answer |
| `click_delay` | 0.5 s | How long a short press keeps the plugin busy |
| `long_click_delay` | 6.5 s | Hold time of the long press |

## Permissions

kvmd runs as user `kvmd`. The kernel makes `/dev/ttyACM*` belong to a group kvmd is not in, so
`99-kvmd.rules` hands every ACM serial device to group `kvmd` (mode 0660). The plugin only opens its
`device` path. Once the board's VID:PID is known, narrow the rule to it and give it a stable symlink (see the
TODO in the rules file); until then, a second ACM device that got the name `ttyACM0` would receive
`GET_POWER_STATE` lines every 5 s.

## Tests

`src/rm10-extras/test/test_atx_usb.py`, run by CI with the rest of the extras' tests and by the Buildroot
package. kvmd is not needed (its few modules are stubbed); the board is a fake on a pty pair. They cover the
reply parsing with the echo, the power state mapping, timeouts, unplug and replug, the allowlist, `power_on`
and `power_off` idempotence and the lock (no poll inside a press).

## Needs the real board

- VID:PID, and the device name it gets (is it `ttyACM0`, with the front screen or other USB devices there?).
- Whether it needs DTR or a baud rate to talk (the plugin sets a raw line and opens it once, keeping it open).
- Whether it echoes `RCV:` for every command, and when it echoes `POWER_SW_FORCE` (at once or after 6.5 s).
- Whether `GET_POWER_STATE` answers during a press, and that a press does not leave the board unresponsive.
- That state 2 is really sleep on the target, and how a target in sleep or soft-off (5 V standby) reports.
- That the web shows the ATX menu only with the board plugged, hot-plug both ways, and the buttons work.
- Reaction to the board being unplugged in the middle of a long press.

## Left to do

- TODO(board): the udev rule with the board's VID:PID and a stable symlink, then change the default `device`.
- TODO(web): a setting to turn ATX off for people who plug an unrelated ACM device. Not needed while the
  plugin only enables itself on a valid answer; if wanted, it needs a canvas design first.
