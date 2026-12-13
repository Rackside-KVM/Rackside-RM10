"""Setup by phone: the device's own Wi-Fi (net-apply ap) and the page phones open on it.

It needs a touch on the front screen to start; it closes after 10 minutes, on cancel, or 30 s after the
device joins a network from the page (so the page can still show the new address).

Screen socket:
  GET  /api/extras/phone/state   {"on", "ssid", "password", "phones", "expires_in", "page"}
  POST /api/extras/phone/start   turns it on with a new password, or keeps the one on
  POST /api/extras/phone/stop
Web socket, through the own Wi-Fi only (nginx serves these on 10.42.0.1, without the web login; the
logged-in server does not route them). Each answers 409 while the own Wi-Fi is off:
  GET  /api/extras/phone/info    {"ssid"}: the own Wi-Fi's name, for the page's header
  POST /api/extras/phone/scan    the networks nearby
  POST /api/extras/phone/join    {"ssid", "password", "hidden"?}
  GET  /api/extras/phone/job     {"state", "ssid", "error", "address"}
"""

import asyncio
import ipaddress
import json
import logging
import time

from aiohttp import web

from .errors import BadRequest, HelperError
from .network import Network, _addresses, body_of, str_of
from .wpa import Wpa, WpaError

HELPER = "/usr/libexec/rm10-extras/net-apply"
BASE = "/api/extras/phone"
PAGE = "http://10.42.0.1/"
ON_SECONDS = 600
AFTER_JOIN_SECONDS = 30
WATCH_EVERY = 2.0
RETRY_STOP_EVERY = 8.0


class Refused(Exception):
    pass


AP_CLASH_MARK = "ap-clash:"  # net-apply ap start refuses with this at the start of its line
AP_NET = ipaddress.IPv4Network("10.42.0.0/24")  # ap0's own network


class ApClash(HelperError):
    """The network around the device uses the own Wi-Fi's addresses: it cannot start."""


def clash(addresses: dict[str, list[dict]]) -> bool:
    """An interface other than ap0 and lo has an address in the own Wi-Fi's network (see net-apply)."""
    for (name, found) in addresses.items():
        if name in ("ap0", "lo"):
            continue
        for item in found:
            try:
                if ipaddress.IPv4Interface(f"{item['address']}/{item['prefix']}").network.overlaps(AP_NET):
                    return True
            except (ValueError, KeyError):
                continue
    return False


_ROUTE_KINDS = {"local", "broadcast", "unicast", "blackhole", "unreachable", "prohibit", "throw", "multicast",
                "anycast"}


def route_clash(routes: str) -> bool:
    """`ip -4 route show table all`: a route that overlaps the own Wi-Fi's network and does not go out of ap0
    (net-apply checks the same before it starts). Its own routes, local and broadcast ones too, are expected."""
    for line in routes.splitlines():
        tokens = line.split()
        if tokens and tokens[0] in _ROUTE_KINDS:
            tokens = tokens[1:]
        if not tokens or tokens[0] in ("default", "nexthop"):
            continue
        if "dev" in tokens[:-1] and tokens[tokens.index("dev") + 1] == "ap0":
            continue
        try:
            if ipaddress.IPv4Network(tokens[0], strict=False).overlaps(AP_NET):
                return True
        except ValueError:
            continue
    return False


async def _routes() -> str:
    proc = await asyncio.create_subprocess_exec(
        "ip", "-4", "route", "show", "table", "all", stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
    )
    (out, _) = await proc.communicate()
    return out.decode("utf-8", "replace")


class Phone:
    def __init__(self, net: Network) -> None:
        self.__net = net
        self.__ap = Wpa(iface="ap0")
        self.__lock = asyncio.Lock()
        self.__on: (dict | None) = None  # {"ssid", "password"} while on
        self.__until = 0.0
        self.__phones = 0
        self.__joining = False  # The current network job came from the page
        self.__watch: (asyncio.Task | None) = None

    def state(self) -> dict:
        if self.__on is None:
            return {"on": False}
        return {
            "on": True,
            **self.__on,
            "phones": self.__phones,
            "expires_in": max(0, int(self.__until - time.monotonic())),
            "page": PAGE,
        }

    def info(self) -> dict:
        self.__check()
        assert self.__on is not None
        return {"ssid": self.__on["ssid"]}

    def __check(self) -> None:
        if self.__on is None:
            raise Refused("The device's own Wi-Fi is off: start it on the front screen")

    async def start(self) -> dict:
        async with self.__lock:
            if self.__on is None:
                out = await _helper_out("ap", "start")
                self.__on = {"ssid": out["ssid"], "password": out["password"]}
                self.__phones = 0
                self.__joining = False
                self.__until = time.monotonic() + ON_SECONDS
                self.__watch = asyncio.get_running_loop().create_task(self.__watcher())
            return self.state()

    async def stop(self) -> None:
        async with self.__lock:
            await self.__stop()

    async def close_stale(self) -> None:
        """At startup: an own Wi-Fi left up by a service that restarted is closed, since this one starts off."""
        async with self.__lock:
            try:
                await _helper_out("ap", "stop", json_out=False)
            except HelperError as ex:
                logging.error("Could not close a leftover own Wi-Fi: %s", ex)

    async def __stop(self) -> None:
        if self.__on is None:
            return
        # Still on until the helper says it is off: if it fails, the screen keeps showing it on and the
        # watcher (or a touch on the X) tries again.
        await _helper_out("ap", "stop", json_out=False)
        self.__on = None
        self.__phones = 0
        if self.__watch is not None and self.__watch is not asyncio.current_task():
            self.__watch.cancel()
        self.__watch = None

    async def __watcher(self) -> None:
        while True:
            await asyncio.sleep(WATCH_EVERY)
            job = self.__net.job
            if self.__joining and job.get("state") == "done":
                self.__joining = False
                self.__until = min(self.__until, time.monotonic() + AFTER_JOIN_SECONDS)
            try:
                self.__phones = await self.__count_phones()
            except WpaError:
                pass
            try:
                gone = clash(await _addresses()) or route_clash(await _routes())  # A network joined while it is on can be the one it needs
            except OSError:
                gone = False
            if gone:
                logging.error("The network around uses the own Wi-Fi's addresses (10.42.0.x): closing it")
            if gone or time.monotonic() >= self.__until:
                try:
                    async with self.__lock:
                        await self.__stop()
                except HelperError as ex:
                    logging.error("Could not close the own Wi-Fi, trying again: %s", ex)
                    await asyncio.sleep(RETRY_STOP_EVERY)
                    continue
                return

    async def __count_phones(self) -> int:
        count = 0
        reply = (await self.__ap.request("STA-FIRST")).strip()
        while reply and reply != "FAIL" and count < 64:
            count += 1
            mac = reply.split("\n", 1)[0].strip()
            reply = (await self.__ap.request(f"STA-NEXT {mac}")).strip()
        return count

    async def scan(self) -> list[dict]:
        self.__check()
        return await self.__net.scan()

    def join(self, ssid: str, password: str, hidden: bool) -> None:
        self.__check()
        self.__net.start_connect(ssid, password, hidden)
        self.__joining = True

    async def job(self) -> dict:
        self.__check()
        job = self.__net.job
        out = {"state": job.get("state", ""), "ssid": job.get("ssid"), "error": job.get("error")}
        if out["state"] == "done":
            wlan = (await _addresses()).get("wlan0", [])
            out["address"] = wlan[0]["address"] if wlan else ""
        return out


async def _helper_out(*args: str, json_out: bool = True) -> dict:
    proc = await asyncio.create_subprocess_exec(
        "sudo", "-n", HELPER, *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
    )
    (out, err) = await proc.communicate()
    if proc.returncode != 0:
        text = err.decode("utf-8", "replace").strip().splitlines()
        if proc.returncode == 2 and text and text[-1].startswith(AP_CLASH_MARK):
            raise ApClash(text[-1])
        raise HelperError(text[-1] if text else "Could not change the device's own Wi-Fi")
    if not json_out:
        return {}
    try:
        return json.loads(out)
    except ValueError as ex:
        raise HelperError("The Wi-Fi helper gave no answer") from ex


def _refused(ex: Refused) -> web.Response:
    return web.json_response({"error": str(ex)}, status=409)


def setup_screen(app: web.Application, phone: Phone) -> None:
    routes = web.RouteTableDef()

    @routes.get(f"{BASE}/state")
    async def get_state(_: web.Request) -> web.Response:
        return web.json_response(phone.state())

    @routes.post(f"{BASE}/start")
    async def post_start(_: web.Request) -> web.Response:
        try:
            return web.json_response(await phone.start())
        except ApClash as ex:  # The screen shows its own text for this one, not the failure's
            return web.json_response({"error": str(ex), "clash": True}, status=409)

    @routes.post(f"{BASE}/stop")
    async def post_stop(_: web.Request) -> web.Response:
        await phone.stop()
        return web.json_response(phone.state())

    app.add_routes(routes)


def setup_web(app: web.Application, phone: Phone) -> None:
    routes = web.RouteTableDef()

    @routes.get(f"{BASE}/info")
    async def get_info(_: web.Request) -> web.Response:
        try:
            return web.json_response(phone.info())
        except Refused as ex:
            return _refused(ex)

    @routes.post(f"{BASE}/scan")
    async def post_scan(_: web.Request) -> web.Response:
        try:
            return web.json_response({"networks": await phone.scan()})
        except Refused as ex:
            return _refused(ex)

    @routes.post(f"{BASE}/join")
    async def post_join(request: web.Request) -> web.Response:
        body = await body_of(request)
        hidden = body.get("hidden", False)
        if not isinstance(hidden, bool):
            raise BadRequest("hidden must be true or false")
        try:
            phone.join(str_of(body, "ssid"), str_of(body, "password", ""), hidden)
        except Refused as ex:
            return _refused(ex)
        return web.json_response({})

    @routes.get(f"{BASE}/job")
    async def get_job(_: web.Request) -> web.Response:
        try:
            return web.json_response(await phone.job())
        except Refused as ex:
            return _refused(ex)

    app.add_routes(routes)
