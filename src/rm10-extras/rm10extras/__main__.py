"""Serves the extras' API on a UNIX socket; kvmd's nginx proxies to it behind the web login."""

import asyncio
import logging
import os
import socket

from aiohttp import web

from . import network, ports
from .errors import BadRequest, HelperError
from .wpa import WpaError

SOCKET = "/run/rm10-extras/extras.sock"


@web.middleware
async def guard(request: web.Request, handler):  # type: ignore[no-untyped-def]
    # nginx has already checked the login. A change must also come from this site's own pages: a JSON
    # body (a form on another site cannot send one) and, when the browser says, the same origin.
    if request.method not in ("GET", "HEAD"):
        if request.content_type != "application/json":
            return _error(415, "Expected a JSON body")
        origin = request.headers.get("Origin")
        if origin is not None and origin.split("://", 1)[-1] != request.headers.get("Host"):
            return _error(403, "Cross-site request refused")
    try:
        return await handler(request)
    except BadRequest as ex:
        return _error(400, str(ex))
    except WpaError as ex:
        return _error(502, str(ex))
    except HelperError as ex:
        return _error(500, str(ex))


def _error(status: int, text: str) -> web.Response:
    return web.json_response({"error": text}, status=status)


async def _serve() -> None:
    app = web.Application(middlewares=[guard], client_max_size=64 * 1024)
    network.setup(app)
    ports.setup(app)
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    if os.environ.get("LISTEN_FDS") == "1":
        # rm10-extras.socket made the socket, readable by nginx's user only (kvmd-nginx group).
        sock = socket.socket(fileno=3)
        await web.SockSite(runner, sock).start()
    else:  # Started by hand, for a test
        try:
            os.unlink(SOCKET)
        except FileNotFoundError:
            pass
        await web.UnixSite(runner, SOCKET).start()
    logging.info("Listening on %s", SOCKET)
    await asyncio.Event().wait()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    asyncio.run(_serve())


main()
