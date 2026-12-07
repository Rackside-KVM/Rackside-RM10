"""Privacy and ports page: the HDMI loop-out mode (lt86102d reads it every 500 ms)."""

from aiohttp import web

from .errors import BadRequest, run_helper
from .network import body_of

HELPER = "/usr/libexec/rm10-extras/port-apply"
PRIVACY = "/userdata/system/kvmd/privacy"
STREAMER = "/run/kvmd/ustreamer.sock"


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
        return web.json_response({"hdmi": {"mode": mode, "open": hdmi_open, "watched": watched}})

    @routes.post(f"{base}/hdmi")
    async def post_hdmi(request: web.Request) -> web.Response:
        mode = (await body_of(request)).get("mode")
        if mode not in (0, 2, 3) or isinstance(mode, bool):
            raise BadRequest("mode must be 0, 2 or 3")
        await run_helper(HELPER, "privacy", str(mode))
        return web.json_response({})

    app.add_routes(routes)
