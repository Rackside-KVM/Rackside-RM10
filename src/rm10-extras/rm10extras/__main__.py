"""Serves the extras' API on UNIX sockets.

The web socket carries the whole API; kvmd's nginx proxies to it behind the web login, except the first
password's routes (setup.py), which work only while the web has no password, and the setup by phone's
(phone.py), which nginx serves only on the device's own Wi-Fi. The screen socket carries
the network routes (with the time zone), the SSH, serial console and virtual media switches and the setup code,
for the front screen app's user: it sets up Wi-Fi and the time zone, turns those switches on or off behind the
screen's PIN, shows the setup code, and starts and stops the setup by phone; nothing else.
"""

import asyncio
import logging
import os
import socket

from aiohttp import web

from . import colorimetry, network, notices, phone, ports, setup, system, twofa, update
from .errors import BadRequest, Conflict, HelperError, host_refused, same_origin
from .wpa import WpaError

SOCKET = "/run/rm10-extras/extras.sock"
SCREEN_SOCKET = "/run/rm10-extras/screen.sock"


@web.middleware
async def guard(request: web.Request, handler):  # type: ignore[no-untyped-def]
    # The web socket: nginx's proxy sets X-Extras-Host from the browser's Host. Routes served without a login
    # answer only under the device's own names.
    if host_refused(request.path, request.headers, socket.gethostname()):
        if request.path == f"{setup.BASE}/state" and request.app.get("setup") is not None:
            try:  # Refused, but a stale flag still clears (asking exposes nothing): see Setup.needed
                await request.app["setup"].needed()
            except HelperError:
                pass
        return _error(403, "Open this page by the device's address or name")
    return await screen_guard(request, handler)


@web.middleware
async def screen_guard(request: web.Request, handler):  # type: ignore[no-untyped-def]
    # Both sockets. On the web socket nginx has already checked the login; the screen socket has no nginx in
    # front, and only the screen app's user can open it. A change must also come from this site's own pages: a
    # JSON body (a form on another site cannot send one) and, when the browser says, the same origin.
    if request.method not in ("GET", "HEAD"):
        # The update's image is the one raw body; a form on another site cannot send that type either.
        # The type must be sent, not assumed (aiohttp takes a missing one as octet-stream, which a no-cors
        # fetch from another site can send), and the browser's Origin must be there to compare.
        raw = (request.path == f"{update.BASE}/upload" and "Content-Type" in request.headers
               and request.content_type == "application/octet-stream" and "Origin" in request.headers)
        if request.content_type != "application/json" and not raw:
            return _error(415, "Expected a JSON body")
        if not same_origin(request.headers):
            return _error(403, "Cross-site request refused")
    try:
        return await handler(request)
    except BadRequest as ex:
        return _error(400, str(ex))
    except Conflict as ex:
        return _error(409, str(ex))
    except WpaError as ex:
        return _error(502, str(ex))
    except HelperError as ex:
        return _error(500, str(ex))


def _error(status: int, text: str) -> web.Response:
    return web.json_response({"error": text}, status=status)


def _systemd_sockets() -> dict[str, socket.socket]:
    """Sockets systemd passed, by FileDescriptorName (fds from 3)."""
    count = int(os.environ.get("LISTEN_FDS", "0"))
    names = os.environ.get("LISTEN_FDNAMES", "").split(":")
    return {
        (names[i] if i < len(names) else str(i)): socket.socket(fileno=3 + i)
        for i in range(count)
    }


async def _site(app: web.Application, sock: (socket.socket | None), path: str) -> None:
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    if sock is not None:
        await web.SockSite(runner, sock).start()
    else:  # Started by hand, for a test
        try:
            os.unlink(path)
        except FileNotFoundError:
            pass
        await web.UnixSite(runner, path).start()
    logging.info("Listening on %s", path)


async def _serve() -> None:
    web_app = web.Application(middlewares=[guard], client_max_size=64 * 1024)
    net = network.setup(web_app)
    ports.setup(web_app)
    system.setup(web_app)
    twofa.setup(web_app)
    updates = update.setup(web_app)
    notices.setup(web_app, updates)
    col = colorimetry.setup(web_app)
    first = setup.setup_web(web_app, net)
    web_app["setup"] = first
    by_phone = phone.Phone(net)
    phone.setup_web(web_app, by_phone)
    screen_app = web.Application(middlewares=[screen_guard], client_max_size=64 * 1024)
    network.setup(screen_app, net)
    ports.setup_screen(screen_app)
    setup.setup_screen(screen_app, first)
    phone.setup_screen(screen_app, by_phone)
    update.setup_screen(screen_app, updates)

    await by_phone.close_stale()  # Before the screen can ask: the own Wi-Fi starts off
    sockets = _systemd_sockets()
    # rm10-extras.socket: nginx's user only (kvmd-nginx group); rm10-extras-screen.socket: the screen's.
    await _site(web_app, sockets.get("web"), SOCKET)
    if sockets or os.environ.get("RM10_EXTRAS_SCREEN") == "1":
        await _site(screen_app, sockets.get("screen"), SCREEN_SOCKET)
    try:
        await asyncio.Event().wait()
    finally:
        col.stop()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    asyncio.run(_serve())


main()
