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
| 3 | USB identity and EDID | kvmd accepts manufacturer, product, VID, PID and serial in `override.yaml`. No web page, on purpose (2026-12-13): as on PiKVM, only root changes it, so the device cannot be disguised from the web (an Identity page existed from 2026-12-07 and was removed) |
| 4 | Privacy switches for the HDMI output and the serial console | Files that `lt86102d` and `kvmd-otg` already read |
| 5 | VPNs: Tailscale, ZeroTier, NetBird, Cloudflare Tunnel | Left for later (user decision, 2026-12-07) |
| 6 | ATX through the GL.iNet board | kvmd plugin; needs the board |

## Progress

- **Wi-Fi and network**: the service, the page and Wi-Fi (search, join, forget, order, automatic fallback
  if the new network does not connect) are in [src/rm10-extras](../../src/rm10-extras/README.md); canvas in
  the artifact "Extras: Wi-Fi and network" ("Extras: Wi-Fi e rede"). Cable with static IP and device name
  through the root helper `net-apply`.
- **Privacy and ports**: the HDMI output switch; SSH and its keys; the serial console and virtual media are shown
  read only (changed on the front screen behind its PIN, or over SSH). Tested on the device before the
  2026-12-13 change; the read-only version needs a device check.
- **Identity**: removed on 2026-12-13 (page, API, `port-apply usb` and `edid`, and the `-i` file of
  `lt86102d`). `kvmd-state` erases the files an older version saved, so an updated device is back to PiKVM's
  defaults; `lt86102d` keeps passing the loop-out monitor's name and colours, which is functional.
- **System**: System page with the two firmware copies (go back to the previous one), time servers, logs to
  download, restart and restore factory default.
- **Front screen**: off until phase 5.

## Decisions

- Service in Python, like kvmd.
- Pages in the PiKVM look, inside its menu; the canvas comes before the code.
- Google STUN in Janus stays, as in PiKVM.
- nginx: the stable version from nginx.org (today 1.30.8), not mainline.
- VPNs are left for later.
