# Parity matrix

Rackside OS only replaces a manufacturer part when the replacement does everything the original does,
minus the cloud. This matrix lists what exists in the official 1.10.3 firmware, where each part can be
rebuilt from, and in which phase that happens. It is the reference for phases 2 to 4: each row becomes a
test item.

Survey of 2026-12-06, from the official image and from the device running the transition image.

The base of Rackside OS is the original PiKVM (see [roadmap.md](roadmap.md)). In the tables, "PiKVM" means
the function comes ready-made from it; "extras" means it is a Comet feature and goes into our extras
service, with the manufacturer's source as reference.

## Backend: the kvmd API

kvmd 1.10.3 exposes 219 HTTP and websocket routes. Comparing the 1.10.3 bytecode with the published
1.10.0 source, **only one route is new** (`/switch/gui_set_active`); the rest exist in the source. The
published source is the reference for the functions that go into the extras; the behavior difference
between 1.10.0 and 1.10.3 must be checked on the device for each of them.

| Module | Routes | What it does | Open base | Phase |
| :--- | ---: | :--- | :--- | :--- |
| `hid` | 21 | Keyboard, mouse, touch, shortcuts, keymaps, jiggler | PiKVM | 4 |
| `msd` | 14 | Virtual media (ISO, partitions) | PiKVM; Comet partitions in the extras | 4 |
| `atx` | 3 | Power the computer on, off and restart it | PiKVM | 4 |
| `streamer` | 3 | Video parameters, EDID | PiKVM, with the `kmpp` patch | 4 |
| `recorder` | 3 | Screen recording | extras | 4 |
| `serial` | 3 | Serial console | extras | 4 |
| `switch` | 14 | Multi-port KVM switch | PiKVM | 4 |
| `ugpio`, `redfish`, `export`, `log`, `info` | 10 | GPIO, Redfish, Prometheus metrics, log, information | PiKVM | 4 |
| `auth`, `twofa` | 18 | Login, lockout after failed attempts, two-step approval, 2FA | PiKVM (login and 2FA); lockout and approval in the extras; 2FA is turned on from the Privacy and ports page (done) | 4 |
| `system` | 23 | Name, network, firewall, time, general settings | extras | 3 and 4 |
| `upgrade` | 16 | Firmware update | extras, with the project's key and server | 4 |
| `repeater`, `ap`, `modem`, `rndis` | 22 | Wi-Fi client, access point, 4G modem, network over USB | extras; the `repeater` service is closed and is rebuilt | 3 and 4 |
| `wol` | 5 | Wake on LAN | extras | 3 and 4 |
| `tailscale`, `zerotier`, `netbird`, `cloudflare` | 42 | VPNs and tunnel that the user turns on | extras, with each project's official binaries | 3 and 4 |
| `custom_screen` | 7 | Wallpaper and custom front screen | extras | 2 and 3 |
| `fingerbot` | 6 | Accessory that presses a physical button | extras | 3 and 4 |
| `turn` | 1 | TURN server for WebRTC | PiKVM (Janus configuration) | 4 |
| `init` | 2 | First setup | extras | 3 |
| `astrowarp` | 6 | Manufacturer cloud | removed | not rebuilt |

### Comparison with the original kvmd

Of the 219 routes in the manufacturer's kvmd, 164 do not exist in the original PiKVM kvmd (4.242).
Leaving out the cloud (`astrowarp`) and Redfish (PiKVM has its own, more complete), the rest is the API of
the extras service:

| Group | Modules | Routes |
| :--- | :--- | ---: |
| Network | `repeater`, `ap`, `modem`, `rndis`, part of `system` | about 40 |
| VPNs and tunnel | `tailscale`, `zerotier`, `netbird`, `cloudflare` | 42 |
| System and update | `system`, `upgrade`, `init` | about 35 |
| Security | `auth` (lockout after failed attempts, two-step approval), `twofa` | 15 |
| Front screen | `custom_screen` | 7 |
| Devices | `msd` (partitions, external storage), `hid` (touch, jiggler schedule), `serial`, `recorder`, `wol` (device list and network search), `fingerbot` | 29 |
| Other | `turn`, `switch/gui_set_active` | 2 |

In the other direction, PiKVM has `/alerts` and `/hid/inactivity`, which the fork does not have.

## Web interface (`glweb`, closed)

React application in `/usr/share/kvmd/glweb`, no source. In phase 3 the default web becomes the PiKVM
one, and what only `glweb` has goes to the extras page. The PiKVM web is English only; the manufacturer's
has several languages.

| Screen | Content |
| :--- | :--- |
| First setup | Password and initial configuration (to be detailed) |
| Login and 2FA | Login, second factor, two-step approval |
| Main | Video, status bar (codec, resolution, rate), shortcuts |
| Session | Video (transfer, mode, latency, quality, orientation, EDID, view, privacy), audio and camera |
| Toolbox | Tools (virtual keyboard, shortcuts, paste text and others, to be detailed) |
| Accessories | Fingerbot, KVM switch, serial (to be detailed) |
| Virtual Media | Upload ISO and images, partitions, eject |
| Apps Center | VPNs and tunnel (Tailscale, ZeroTier, NetBird, Cloudflare) |
| Settings | USB Devices, Preferences, Network (Wi-Fi, AP, modem, cable), Security (password, 2FA, lockouts), Cloud (removed), System (update, time, restart, restore) |
| Web terminal | `webterm`, via `ttyd` |
| WebRTC statistics | Rate, losses, delay |

### Option by option: what PiKVM already has and what goes to the extras

Taken from the 1,161 English strings of `glweb` and compared with the original PiKVM web (`pikvm/kvmd`
4.242, 2026-12-06).

**Already in the PiKVM web:**
- Video: quality, FPS, H.264 rate and GOP, resolution, orientation, full screen.
- HDMI audio and microphone.
- Keyboard: virtual keyboard, paste text as keystrokes, keymaps, swap Cmd and Ctrl.
- Mouse: absolute or relative, merge relative movements, reversed scroll and speed, local cursor,
  jiggler.
- OCR of part of the screen, screen recording.
- Virtual media: image upload, image by URL, CD-ROM or flash drive.
- ATX, Wake on LAN, KVM switch, web terminal.

**Goes to the extras (only the manufacturer's web has it):**

| Group | Functions |
| :--- | :--- |
| Network | Wi-Fi client (search, saved networks, hidden network; enterprise network not supported), access point, cable (DHCP or static IP, DNS, MTU), device name |
| 4G modem | SIM and PIN, APN, AT commands, cellular network firewall |
| Security | Admin password, turn on 2FA, trusted addresses (with a default of private networks), own TLS certificate |
| System | Date, time, time zone and sync; restart; restore factory default; export logs; firmware update (over the internet and by file) |
| USB | USB identity (manufacturer, product, VID, PID, serial, names of the camera, microphone, flash drive and CD-ROM), choice of emulated devices within the endpoint limit, own EDID synced with the identity | Deliberately not on the web (decision of 2026-12-13): PiKVM has no page for it, only root changes it, in kvmd's `override.yaml`. A page that renames the USB device and the monitor would let anyone with the web login disguise the device from endpoint detection tools, which we do not offer. The device shows PiKVM's default USB identity and the monitor's own EDID |
| Video and audio | Screen privacy (turns off the HDMI pass-through output), microphone with push-to-talk key |
| Storage | Read-write flash drive to exchange files with the controlled computer, external storage in place of the internal one |
| Front screen | Wallpaper, clock, world clock, date and time format, lock |
| Apps | Tailscale, ZeroTier, NetBird, Cloudflare Tunnel |
| Accessories | Fingerbot |
| Interface | First setup, languages (PiKVM's is English only), connection statistics |

**Does not come back:** the manufacturer's cloud (login by region, registration, binding), the
manufacturer's test-version channel, the help center with manufacturer links, options that only exist in
`gl-pion` (FEC, bad-link mode) and the virtual webcam until the end of the project.

## Front screen (`gl_kvm_gui`, closed)

LVGL application with 14 screens. Replaced in phase 5.

| Screen | Content |
| :--- | :--- |
| `booting`, `welcom` | Startup and welcome |
| `home`, `hiboard` | Home screen and shortcut panel |
| `lock`, `screen_lock` | Password lock and automatic lock |
| `wifi` | Network list, connect, disconnect |
| `net_info` | Addresses, cable, Wi-Fi |
| `dev_info`, `info` | Model, version, serial number |
| `display_setup` | Brightness, orientation, always on, language |
| `hdmi_in` | HDMI input state |
| `vpn` | VPN state |
| `hardware_err` | Hardware failure warning |
| `cloud_service` | Manufacturer cloud: not rebuilt |

The front screen talks to kvmd through the local API, to the `repeater` through ubus (`update_wifi_info`,
saved network list) and reads `/etc/glinet/*.conf`.

## System services

| Service | Function | Status | Phase |
| :--- | :--- | :--- | :--- |
| `ustreamer` | Video capture and encoding | PiKVM (open) adapted by the manufacturer for `kmpp`, no source | 4 |
| `gl-pion` | Sends video, audio and HID over WebRTC | closed; leaves with `glweb` | 3 |
| `janus` | PiKVM WebRTC; it is what the Rackside app uses | open | already runs |
| `kvmd-media` | H.264 video straight over websocket (`/api/media/ws`), used by the app's Direct mode | compiled by the manufacturer; the original is Python in PiKVM's kvmd | 4 |
| `repeater` | Wi-Fi management on top of connman | closed (Lua bytecode) | 4 |
| `glmwan`, `kmwan` | Multiple WANs | open kernel module, closed program | 4 |
| `gl-route-monitor` | Watches routes | closed | 4 |
| `lt86102sxe_setup` | HDMI splitter (capture and pass-through output) | replaced by `lt86102d`, ours ([src/lt86102d](../../src/lt86102d)) | 1 |
| `rkipc` | USB camera mode | Rockchip, closed | OEM |
| `connman`, `dnsmasq`, `nginx`, `dropbear`, `ttyd`, `bluetoothd` | Network, DNS, web, SSH, terminal, Bluetooth | open | 4 |

## Janus or gl-pion

Both run on the device and read the same H.264 from `ustreamer`. Measured on 2026-12-06 in the source, in
the device configuration and in the web JavaScript.

| | Janus (PiKVM) | `gl-pion` (manufacturer) |
| :--- | :--- | :--- |
| Code | Open | Closed, on top of the open Pion library |
| Packet loss in video | Retransmission (NACK) | Retransmission and error correction (FEC) |
| Video rate | Fixed, the same for everyone | Adjusted per client according to the network |
| HDMI sound and microphone | Yes, Opus | Yes, Opus |
| Virtual webcam (the browser's camera becomes a USB webcam on the controlled computer) | No | Yes: receives the camera and hands it to `rkipc` |
| Keyboard and mouse | kvmd websocket | WebRTC data channel, with the websocket as fallback |
| Who uses it | PiKVM web and the Rackside app | Only the manufacturer's web |

The virtual webcam is the only function that only `gl-pion` has. Measured path: the browser sends the
camera in H.264, `gl-pion` (module `vplay`) writes the frames to its own shared memory ("V3 SHM"), and
`rkipc` (a Rockchip program modified by the manufacturer, closed, in the OEM layer) reads from there and
presents itself as a USB webcam (UVC). `rkipc` only runs with the camera on. Janus already does the
virtual microphone: the `ustreamer` plugin plays the browser audio on the USB sound card (`aplay`,
`multi_uac_output`).

Decision: Janus. If quality over Wi-Fi turns out bad, the path is a server of our own on top of Pion,
compatible with the same protocol, which is entirely in the open JavaScript (`pion_*.js`). The virtual
webcam needs a piece of our own anyway: a small service on top of Pion that receives the browser camera
and hands it to `rkipc` in its shared memory format, or straight to an open Linux UVC gadget. It is left
for the end of the project, together with HDR. `gl-pion` leaves in phase 3 with the manufacturer's web,
and the virtual webcam stays out until then.

`kvmd-janus` queries a STUN server every 10 seconds to find the external IP (PiKVM default, Google). In
the manufacturer's fork, with the country set to China, it switches to `stun.gl-inet.cn`. Both can be
adjusted in `override.yaml`.
