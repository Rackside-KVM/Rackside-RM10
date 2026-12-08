# What leaves the official image, and why

Base: `glkvm-RM10-1.10.3-1122-1795347044.img`, sha256
`6ef5d59f011440c3914713fa0bc0efee61ebd0d44567fc4eb157397876e889bd`.

Status: applied by the phase 1 build and checked file by file against the official image; not yet tested on the device.

Criterion: what leaves is what talks to the manufacturer's infrastructure without the user choosing it, or
what has no function for someone using the KVM (factory and bench tests). Everything the user turns on by
choice stays, even if it uses an external service, and so does everything that is official PiKVM standard.

## Remote access through the cloud

| Component | What it does | Action |
| :--- | :--- | :--- |
| `S99gl-cloud`, `gl-cloud`, `check_cloud_status.sh`, Lua modules `cloud/*` and `gl/cloud.so` | GoodCloud cloud agent; the modules are only loaded by it | Remove; the init script becomes a do-nothing stub, because the front screen calls it |
| `gl_aw` | Sets up the AstroWarp `mptun` tunnel with configuration coming from the cloud | Remove |
| `gl-p2p-daemon` | P2P connection started by the cloud agent | Remove |
| `S99rtty`, `rtty`, `check_rtty_status.sh`, `/etc/glinet/rtty` | Remote terminal through GL.iNet servers | Remove; stub in the script, because the front screen calls it |
| `S99gl_kvm_monitor`, `gl_kvm_monitor` | Watches the link to the cloud | Remove |

In addition, `/etc/glinet/gl-cloud.conf` now ships with `"enable": false` (the official one ships with
`true`), so the front screen shows the cloud as off, and the build writes `/etc/firmware-build` with the
origin of the image.

**Known limitation (tested on the device on 2026-12-06):** when the cloud is turned on from the front
screen menu, it writes `"enable": true`, calls the stub and shows "Checking cloud service status..." until
it times out, because it asks the `gl-cloud` ubus object for the state, which was published by the removed
agent. Nothing goes out to the network. Turning it off from the same menu sets the file back to `false`.
On the web (Settings → Cloud) the same happens: the switch writes `"enable": true`, kvmd calls
`S99gl-cloud restart` (the stub ignores it) and the page shows "Not Bound"; turning it off in "More
Settings" sets it back to `false`. Our own front screen in phase 5 will not have this menu; whoever wants
the manufacturer's cloud uses the official firmware.

## Factory tests

They only start with the trigger file `/etc/glinet/enable_testing`, but have no use outside the factory.

| Component | What it does | Action |
| :--- | :--- | :--- |
| `S99test_cold_boot`, `test_cold_boot` | Sends the device MAC and IPs to an external webhook | Remove |
| `S99test_mqtt`, `test_mqtt` | Talks to an MQTT server on the manufacturer's internal network | Remove |
| `S99test_plugin`, `test_plugin` | Peripheral test | Remove |
| `gl_modetest`, `gl_btntest`, `gl_tptest` | Screen, button and touch tests | Remove |

## Rockchip test and sample programs

The Rockchip kit ships 87 example and test files (`sample_*`, `simple_*`, `rk_mpi_*_test`,
`mpi_*_test`, `mpp_info_test`, `rknn_common_test`, `rkaiq_tool_server`, `simple_cmd.txt`,
`simple_test.sh`), about 10 MB, made for people developing cameras. No script, service or system program
calls them: the ones that appear mentioned are only mentioned by each other. The libraries and services
the system uses stay (`rkipc`, `rkaiq_3A_server`, `rknn_server`). The exact list is in
`transition/remove.txt`.

They leave the user image, but are not lost: the ones with no published source are kept in the OEM layer,
category `development` (see [oem-layer.md](oem-layer.md)), because they are useful to test screen, touch,
video and audio directly on the device while the applications are rebuilt. The MPP tests (`mpi_*_test`
and `mpp_info_test`) have source in `rockchip-linux/mpp` and are compiled when we need them.

## Code execution from the writable area

Without `rtty`, the manufacturer's self-hosted cloud (`glkvm-cloud`) does not work on this firmware:
whoever wants the manufacturer's cloud uses the official firmware.

| Component | What it does | Action |
| :--- | :--- | :--- |
| `S99custom` | Runs as root, on every boot, any `S??*` in `/etc/kvmd/user/scripts/` | Remove; it is not from PiKVM, no interface uses it, and the only published use is the manufacturer's self-hosted cloud installer, which brings up `rtty` through it |
| `S99-auto-reboot` | Runs test scripts in `/userdata/rockchip-test/` if they exist | Remove; bench test with no function for the user |

## Replaced by our own code

| Component | Replacement | Why |
| :--- | :--- | :--- |
| `lt86102sxe_setup` | `lt86102d` ([src/lt86102d](../../src/lt86102d)), compiled in the build | The closed program controlled the HDMI splitter and picked 1080p at every start because of a state bug (tracker #28). The old name stays as a link to the new one, because init, kvmd and `webrtc_client` call it and send signals to it by that name |

## What stays

| Component | Why |
| :--- | :--- |
| `gl-pion` | Local WebRTC video and HID engine used by the web (`/pion/ws`); closed, under observation |
| `gl_kvm_gui` | Front screen; closed, to be replaced in a later phase |
| `glweb` | Web; closed, to be replaced in a later phase |
| `kvmd`, `janus`, `ustreamer`, `nginx` | KVM core |
| `repeater`, `glmwan` | Local network (Wi-Fi repeater, multiple WANs) |
| `gl-route-monitor` | Listens for route changes (netlink) on `wlan0` and `wwan0` and updates gateway and DNS; it contacts no address |
| Tailscale, NetBird, ZeroTier, Cloudflare Tunnel | Only start if the user configures them on the web; the manufacturer's binaries will be replaced by builds from the official source in the full build phase |

## Connections to the internet

| Origin | Destination | Proposal |
| :--- | :--- | :--- |
| connman | Connectivity check on an external server | Turned off (`EnableOnlineCheck = false`); nothing in the system reads that state and connman is not from PiKVM. Mandatory test on the device: Wi-Fi alone, Wi-Fi switch from the front screen and from the web, cable and Wi-Fi together |
| janus | Google STUN, PiKVM default, announced to WebRTC clients (web and app) | Keeps the default; document how to turn it off in `override.yaml` |
