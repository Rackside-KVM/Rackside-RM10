"""Privacy and ports page: the HDMI loop-out mode (lt86102d reads it every 500 ms) and the USB serial console."""

import os

from aiohttp import web

from .errors import BadRequest, run_helper
from .network import body_of

HELPER = "/usr/libexec/rm10-extras/port-apply"
PRIVACY = "/userdata/system/kvmd/privacy"
STREAMER = "/run/kvmd/ustreamer.sock"
SERIAL_FLAG = "/userdata/system/kvmd/serial-console"
DEV_YAML = "/etc/kvmd/override.d/90-dev-serial.yaml"
ROOT_PASSWD = "/userdata/system/root-passwd"


def _serial() -> dict:
    try:
        with open(SERIAL_FLAG) as file:
            flag = (file.read().strip() == "1")
    except OSError:
        flag = False
    forced = os.path.exists(DEV_YAML)
    root = os.path.exists(ROOT_PASSWD)
    return {"on": forced or (flag and root), "forced": forced, "root_password": root}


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


def setup(app: web.Application) -> None:
    routes = web.RouteTableDef()
    base = "/api/extras/privacy"

    @routes.get(f"{base}/state")
    async def get_state(_: web.Request) -> web.Response:
        mode = _privacy()
        watched = _watched()
        hdmi_open = (mode == 0) or (mode == 3 and not watched)
        return web.json_response({
            "hdmi": {"mode": mode, "open": hdmi_open, "watched": watched},
            "serial": _serial(),
        })

    @routes.post(f"{base}/hdmi")
    async def post_hdmi(request: web.Request) -> web.Response:
        mode = (await body_of(request)).get("mode")
        if mode not in (0, 2, 3) or isinstance(mode, bool):
            raise BadRequest("mode must be 0, 2 or 3")
        await run_helper(HELPER, "privacy", str(mode))
        return web.json_response({})

    @routes.post(f"{base}/serial")
    async def post_serial(request: web.Request) -> web.Response:
        on = (await body_of(request)).get("on")
        if not isinstance(on, bool):
            raise BadRequest("on must be true or false")
        await run_helper(HELPER, "serial", ("on" if on else "off"))
        return web.json_response({})

    app.add_routes(routes)
