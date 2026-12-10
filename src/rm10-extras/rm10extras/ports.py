"""Privacy and ports page: the HDMI loop-out mode (lt86102d reads it every 500 ms), SSH and its keys, the USB
serial console and the front screen's PIN (removed from here when it is lost)."""

import asyncio
import json
import os

from aiohttp import web

from .errors import BadRequest, HelperError, run_helper
from .network import body_of

HELPER = "/usr/libexec/rm10-extras/port-apply"
PRIVACY = "/userdata/system/kvmd/privacy"
STREAMER = "/run/kvmd/ustreamer.sock"
SERIAL_FLAG = "/userdata/system/kvmd/serial-console"
DEV_YAML = "/etc/kvmd/override.d/90-dev-serial.yaml"
ROOT_PASSWD = "/userdata/system/root-passwd"
USB_VALUES = "/userdata/system/kvmd/usb-identity.json"  # Written by port-apply with the override
EDID_FILE = "/userdata/system/kvmd/edid-identity"  # Read by lt86102d, written by port-apply
EDID_DEFAULT = {  # The capture chip's own, from its EDID (src/lt86102d/test/edid-capture.hex)
    "vendor": "LTM",
    "product": "3132",
    "serial": "2290649088",
    "name": "Lontium semi",
}
USB_DEFAULT = {  # PiKVM's own (kvmd/apps/_scheme.py), what the computer sees until the page changes it
    "manufacturer": "PiKVM",
    "product": "PiKVM Composite Device",
    "vendor_id": "1D6B",
    "product_id": "0104",
    "serial": "CAFEBABE",
    "cdrom_vendor": "",
    "cdrom_product": "Optical Drive",
    "flash_vendor": "",
    "flash_product": "Flash Drive",
    "mouse_mode": "dual",
    "msd_enabled": "true",
    "non_hid_disabled": "false",
    "jiggler_mode": "classic",
    "usb_version": "",
    "device_version": "",
    "max_power": "",
    "max_speed": "",
    "config_str": "",
    "kbd_protocol": "",
    "kbd_subclass": "",
    "kbd_report_length": "",
    "kbd_report_desc": "",
    "mouse_protocol": "",
    "mouse_subclass": "",
    "mouse_report_length": "",
    "mouse_report_desc": "",
}
USB_REQUIRED_KEYS = (
    "manufacturer", "product", "vendor_id", "product_id", "serial",
    "cdrom_vendor", "cdrom_product", "flash_vendor", "flash_product",
)
USB_PRESETS = {
    "default": {**USB_DEFAULT},
    "hid_combo": {
        **USB_DEFAULT,
        "manufacturer": "Generic",
        "product": "USB Wireless Receiver",
        "serial": "",
        "usb_version": "0200",
        "device_version": "0100",
        "max_power": "98",
        "max_speed": "full-speed",
        "mouse_mode": "relative",
        "msd_enabled": "false",
        "non_hid_disabled": "true",
        "jiggler_mode": "natural",
    },
    "hid_dual": {
        **USB_DEFAULT,
        "manufacturer": "Generic",
        "product": "USB Composite HID",
        "serial": "",
        "max_power": "100",
        "max_speed": "full-speed",
        "mouse_mode": "dual",
        "msd_enabled": "false",
        "non_hid_disabled": "true",
        "jiggler_mode": "classic",
    },
}


def _serial() -> dict:
    try:
        with open(SERIAL_FLAG) as file:
            flag = (file.read().strip() == "1")
    except OSError:
        flag = False
    forced = os.path.exists(DEV_YAML)
    root = os.path.exists(ROOT_PASSWD)
    return {"on": forced or (flag and root), "forced": forced, "root_password": root}


def _edid() -> dict:
    values = {}
    try:
        with open(EDID_FILE) as file:
            for line in file:
                (key, sep, value) = line.rstrip("\n").partition("=")
                if sep and key in EDID_DEFAULT:
                    values[key] = value
    except OSError:
        pass
    if set(values) != set(EDID_DEFAULT):
        return {**EDID_DEFAULT, "custom": False}
    return {**values, "custom": True}


def _usb() -> dict:
    try:
        with open(USB_VALUES) as file:
            saved = json.load(file)
    except (OSError, ValueError):
        return {**USB_DEFAULT, "custom": False, "presets": USB_PRESETS}
    return {**USB_DEFAULT, **{k: v for (k, v) in saved.items() if k in USB_DEFAULT}, "custom": True, "presets": USB_PRESETS}


def _privacy() -> int:
    try:
        with open(PRIVACY) as file:
            mode = int(file.read().strip() or "0")
    except (OSError, ValueError):
        return 0
    return mode if mode in (0, 2, 3) else 0


def _watched() -> bool:
    """Someone has the video open: kvmd runs the streamer only then (the same check as lt86102d -w)."""
    try:
        with open("/proc/net/unix") as file:
            return any(line.rstrip().endswith(" " + STREAMER) for line in file)
    except OSError:
        return False


async def _ssh() -> dict:
    """SSH's state and keys. The keys file is root's (0600 in a 0700 folder): the helper reads it."""
    proc = await asyncio.create_subprocess_exec(
        "sudo", "-n", HELPER, "ssh", "status",
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
    )
    (out, _) = await proc.communicate()
    if proc.returncode != 0:
        raise HelperError("Could not read the SSH settings")
    state = json.loads(out)
    return {**state, "has_keys": bool(state["keys"])}


def _access_routes(routes: web.RouteTableDef, base: str, screen: bool = False) -> None:
    """The switches the front screen has too (its Access screen): SSH and the serial console."""
    @routes.get(f"{base}/ssh")
    async def get_ssh(_: web.Request) -> web.Response:
        return web.json_response(await _ssh())

    @routes.post(f"{base}/ssh")
    async def post_ssh(request: web.Request) -> web.Response:
        on = (await body_of(request)).get("on")
        if not isinstance(on, bool):
            raise BadRequest("on must be true or false")
        if screen and not await _screen_pin():
            raise BadRequest("Set a PIN on the front screen first")
        await run_helper(HELPER, "ssh", ("on" if on else "off"))
        return web.json_response(await _ssh())

    _serial_routes(routes, base, screen)


def _serial_routes(routes: web.RouteTableDef, base: str, screen: bool = False) -> None:
    @routes.get(f"{base}/serial")
    async def get_serial(_: web.Request) -> web.Response:
        return web.json_response(_serial())

    @routes.post(f"{base}/serial")
    async def post_serial(request: web.Request) -> web.Response:
        on = (await body_of(request)).get("on")
        if not isinstance(on, bool):
            raise BadRequest("on must be true or false")
        # The screen asks for its PIN first; checked here too, so the screen's socket alone is not enough.
        if screen and not await _screen_pin():
            raise BadRequest("Set a PIN on the front screen first")
        await run_helper(HELPER, "serial", ("on" if on else "off"))
        return web.json_response({})


def setup_screen(app: web.Application) -> None:
    """Only SSH on or off and the serial console: for the front screen, which changes them only behind its
    PIN. Keys are added and removed on the web page only."""
    routes = web.RouteTableDef()
    _access_routes(routes, "/api/extras/privacy", screen=True)
    app.add_routes(routes)


async def _screen_pin() -> bool:
    """Whether the front screen has a PIN. Its settings file is the screen's only (the PIN's hash): ask root."""
    proc = await asyncio.create_subprocess_exec(
        "sudo", "-n", HELPER, "screen-pin", "status",
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
    )
    (out, _) = await proc.communicate()
    if proc.returncode != 0:
        raise HelperError("Could not read the front screen's settings")
    return out.decode().strip() == "on"


def setup(app: web.Application) -> None:
    routes = web.RouteTableDef()
    base = "/api/extras/privacy"

    # Web only: the screen changes its own PIN. Removing it is for a lost PIN; the web login is the proof.
    @routes.get(f"{base}/screen-pin")
    async def get_screen_pin(_: web.Request) -> web.Response:
        return web.json_response({"on": await _screen_pin()})

    @routes.post(f"{base}/screen-pin")
    async def post_screen_pin(request: web.Request) -> web.Response:
        if (await body_of(request)).get("on") is not False:
            raise BadRequest("Only removing the PIN is possible here: send {\"on\": false}")
        await run_helper(HELPER, "screen-pin", "off")
        return web.json_response({"on": await _screen_pin()})

    @routes.get(f"{base}/state")
    async def get_state(_: web.Request) -> web.Response:
        mode = _privacy()
        watched = _watched()
        hdmi_open = (mode == 0) or (mode == 3 and not watched)
        return web.json_response({
            "hdmi": {"mode": mode, "open": hdmi_open, "watched": watched},
            "serial": _serial(),
            "ssh": await _ssh(),
            "usb": _usb(),
            "edid": _edid(),
        })

    @routes.post(f"{base}/hdmi")
    async def post_hdmi(request: web.Request) -> web.Response:
        mode = (await body_of(request)).get("mode")
        if mode not in (0, 2, 3) or isinstance(mode, bool):
            raise BadRequest("mode must be 0, 2 or 3")
        await run_helper(HELPER, "privacy", str(mode))
        return web.json_response({})

    _access_routes(routes, base)

    # Web only: a key is pasted, which the screen cannot do. One field: add a key, or remove one by its
    # fingerprint.
    @routes.post(f"{base}/ssh/keys")
    async def post_ssh_keys(request: web.Request) -> web.Response:
        body = await body_of(request)
        if isinstance(body.get("add"), str):
            await run_helper(HELPER, "ssh", "add", body["add"])
        elif isinstance(body.get("remove"), str):
            await run_helper(HELPER, "ssh", "remove", body["remove"])
        else:
            raise BadRequest('Send {"add": "<public key>"} or {"remove": "<fingerprint>"}')
        return web.json_response(await _ssh())

    @routes.post(f"{base}/usb")
    async def post_usb(request: web.Request) -> web.Response:
        body = await body_of(request)
        if body.get("reset") is True:
            await run_helper(HELPER, "usb", "reset")
        else:
            values = []
            for key in USB_DEFAULT:
                if key in body:
                    value = body[key]
                elif key in USB_REQUIRED_KEYS:
                    value = None
                else:
                    value = USB_DEFAULT[key]
                if not isinstance(value, str):
                    raise BadRequest(f"{key} must be text")
                values.append(f"{key}={value.strip()}")
            await run_helper(HELPER, "usb", *values)
        return web.json_response({})

    @routes.post(f"{base}/edid")
    async def post_edid(request: web.Request) -> web.Response:
        body = await body_of(request)
        if body.get("reset") is True:
            await run_helper(HELPER, "edid", "reset")
        else:
            values = []
            for key in EDID_DEFAULT:
                value = body.get(key)
                if not isinstance(value, str):
                    raise BadRequest(f"{key} must be text")
                values.append(f"{key}={value.strip()}")
            await run_helper(HELPER, "edid", *values)
        return web.json_response({})

    app.add_routes(routes)
