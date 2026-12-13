# Phase 4: extras

What only the GL.iNet web has, rebuilt on top of the original PiKVM. Tracker #25. The list of what goes
in is in [parity.md](parity.md); here is how to build it.

## How PiKVM already does it

kvmd has an extras mechanism: each one is a folder in `/usr/share/kvmd/extras/<name>` with a
`manifest.yaml` (name, icon, path, service, menu order) and, if needed, a piece of nginx configuration.
The PiKVM web lists the extras in the menu, and nginx protects everything with the kvmd login
(`auth_request /auth_check`): an extra does not need its own login. VNC and IPMI come in this way.

## How it will look (decided on 2026-12-07)

- **One service for all the extras**, in Python with `aiohttp`, like kvmd: Python and the libraries are
  already in the image, and the code follows the PiKVM style. It runs as its own user; what needs root
  (network, update) goes through small helpers called by `sudo`, each with one rule, like
  `kvmd-helper-otgmsd-remount`.
- **Pages as kvmd extras**, in the PiKVM web menu, behind the same login. The look of the pages is drawn
  on the canvas before the code.
- **Configuration in `/userdata/system`**, like the rest of what persists.

## Order

| # | Extra | Base |
| :--- | :--- | :--- |
| 1 | Wi-Fi and network: search and save networks, cable with DHCP or static IP, device name | `wpa_supplicant` and `systemd-networkd`, already in the image |
| 2 | Update | Base ready: two copies of the system with automatic rollback (`os-slot`, [system.md](system.md)); the page and the signature with the project key are missing (phase 6) |
| 3 | USB identity and EDID | kvmd already accepts manufacturer, product, VID, PID and serial in `override.yaml`; the page is missing |
| 4 | Privacy switches for the HDMI output and the serial console | Files that `lt86102d` and `kvmd-otg` already read |
| 5 | VPNs: Tailscale, ZeroTier, NetBird, Cloudflare Tunnel | Left for later (user decision, 2026-12-07) |
| 6 | ATX through the USB ATX board | kvmd plugin, written and tested with a fake board ([atx.md](atx.md)); still needs the real board |

## Progress

- **Wi-Fi and network**: the service, the page and Wi-Fi (search, join, forget, order, automatic fallback
  if the new network does not connect) are in [src/rm10-extras](../../src/rm10-extras/README.md); canvas in
  the artifact "Extras: Wi-Fi and network" ("Extras: Wi-Fi e rede"). Cable with static IP and device name
  through the root helper `net-apply`.
- **Privacy and ports**: switches for the HDMI output and the serial console (root gets in, with its
  password), ready and tested on the device.
- **Identity**: page ready and tested, with the USB part and the screen part (name, manufacturer, code and
  serial of the EDID, written by `lt86102d`; the resolutions do not change).
- **System**: System page with the two firmware copies (go back to the previous one), time servers, logs to
  download, restart and restore factory default.
- **ATX**: the `usb` kvmd plugin for the USB ATX board, which turns itself on when the board answers; tested
  against a fake board, to be confirmed on the real one ([atx.md](atx.md)).
- **Front screen**: off until phase 5.

## Decisions

- Service in Python, like kvmd.
- Pages in the PiKVM look, inside its menu; the canvas comes before the code.
- Google STUN in Janus stays, as in PiKVM.
- nginx: the stable version from nginx.org (today 1.30.8), not mainline.
- VPNs are left for later.
