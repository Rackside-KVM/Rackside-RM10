"""Network page: Wi-Fi through wpa_supplicant, addresses from iproute2.

Joining a network goes through a job so the page can follow it: if the new network does not connect,
the device removes it and goes back to the networks it had.
"""

import asyncio
import datetime
import json
import os
import socket
import zoneinfo

from aiohttp import web

from .errors import BadRequest, run_helper
from .wpa import Wpa, WpaError, wpa_psk

CONNECT_TIMEOUT = 30.0
HELPER = "/usr/libexec/rm10-extras/net-apply"
SETTINGS = "/userdata/system/network"
SHARE_STATUS = "/run/rm10-share.json"  # Written by net-share while its service runs
SHARE_SETTLED = "/run/rm10-share-settled"  # net-share: whether it turned the choice off after a start
ZONEINFO = "/usr/share/zoneinfo"


class Network:
    def __init__(self, wpa: Wpa) -> None:
        self.wpa = wpa
        self.job: dict = {}
        self.__lock = asyncio.Lock()
        self.__scan_cache: list[dict] = []

    # ===== State

    async def state(self) -> dict:
        try:
            wifi = await self.wpa.status()
            saved = await self.wpa.saved()
        except WpaError as ex:
            # The cable and the name stay usable without Wi-Fi.
            (wifi, saved) = ({"state": "UNAVAILABLE", "ssid": None, "error": str(ex)}, [])
        addrs = await _addresses()
        wifi["ip"] = addrs.get("wlan0", [])
        return {
            "hostname": socket.gethostname(),
            "timezone": _timezone(),
            "wifi": wifi,
            "saved": [_public(n) for n in saved],
            "cable": {
                "carrier": _carrier("eth0"),
                "ip": addrs.get("eth0", []),
                **_cable_settings(),
            },
            "share": _share_settings(),
            "job": self.job,
        }

    async def scan(self) -> list[dict]:
        nets = await self.wpa.scan()
        saved = {n["ssid_raw"] for n in await self.wpa.saved()}
        self.__scan_cache = nets
        return [
            {**_public(n), "bands": sorted(n["bands"]), "saved": n["ssid_raw"] in saved}
            for n in nets
        ]

    # ===== Changes

    def start_connect(self, ssid: str, password: str, hidden: bool) -> None:
        if self.job.get("state") == "running":
            raise BadRequest("Another change is still running")
        raw = ssid.encode()
        if not 1 <= len(raw) <= 32:
            raise BadRequest("The network name must have 1 to 32 bytes")
        security = "psk" if hidden and password else ("open" if hidden else None)
        for net in self.__scan_cache:
            if net["ssid_raw"] == raw:
                security = net["security"]
        if security is None:
            raise BadRequest("Network not found, scan again")
        if security == "unsupported":
            raise BadRequest("This network's security type is not supported")
        if security in ("psk", "sae"):
            if not 8 <= len(password) <= 63 or not password.isprintable():
                raise BadRequest("The password must have 8 to 63 printable characters")
        self.job = {"kind": "wifi", "ssid": ssid, "state": "running"}
        asyncio.get_running_loop().create_task(self.__connect(raw, password, security, hidden))

    def start_join_saved(self, nid: int) -> None:
        """Joins a network saved before, with the password it was saved with."""
        if self.job.get("state") == "running":
            raise BadRequest("Another change is still running")
        self.job = {"kind": "wifi", "ssid": None, "state": "running"}
        asyncio.get_running_loop().create_task(self.__join_saved(nid))

    async def __join_saved(self, nid: int) -> None:
        async with self.__lock:
            try:
                saved = {n["id"]: n for n in await self.wpa.saved()}
                if nid not in saved:
                    error = "No such saved network"
                elif (now := await self.wpa.status())["state"] == "COMPLETED" and now.get("id") == nid:
                    self.job["ssid"] = saved[nid]["ssid"]
                    error = None  # already on it: SELECT_NETWORK would not report a new connection
                else:
                    self.job["ssid"] = saved[nid]["ssid"]
                    error = await self.__select(nid)
                    # SELECT_NETWORK disabled the others for this attempt: give them back either way.
                    await self.wpa.ok("ENABLE_NETWORK all")
                    if error:
                        await self.wpa.request("REASSOCIATE")
            except WpaError as ex:
                error = str(ex)
            self.job = {**self.job, "state": ("failed" if error else "done"), "error": error}

    async def __connect(self, raw: bytes, password: str, security: str, hidden: bool) -> None:
        async with self.__lock:
            try:
                error = await self.__try_connect(raw, password, security, hidden)
            except WpaError as ex:
                error = str(ex)
            self.job = {**self.job, "state": ("failed" if error else "done"), "error": error}

    async def __try_connect(self, raw: bytes, password: str, security: str, hidden: bool) -> (str | None):
        wpa = self.wpa
        saved = await wpa.saved()
        top = max((n["priority"] for n in saved), default=0)
        nid = int((await wpa.request("ADD_NETWORK")).strip())
        try:
            await wpa.ok(f"SET_NETWORK {nid} ssid {raw.hex()}")
            if security == "open":
                await wpa.ok(f"SET_NETWORK {nid} key_mgmt NONE")
            elif security == "psk":
                await wpa.ok(f"SET_NETWORK {nid} key_mgmt WPA-PSK")
                await wpa.ok(f"SET_NETWORK {nid} psk {wpa_psk(password, raw)}")
            else:  # WPA3 only: SAE needs the passphrase itself
                await wpa.ok(f"SET_NETWORK {nid} key_mgmt SAE")
                await wpa.ok(f"SET_NETWORK {nid} sae_password {password.encode().hex()}")
                await wpa.ok(f"SET_NETWORK {nid} ieee80211w 2")
            if hidden:
                await wpa.ok(f"SET_NETWORK {nid} scan_ssid 1")
            await wpa.ok(f"SET_NETWORK {nid} priority {top + 1}")
            error = await self.__select(nid)
        except BaseException:
            await self.__restore(nid)
            raise
        if error:
            await self.__restore(nid)
            return error
        # Joined: the new entry replaces older ones with the same name, the others go back to normal.
        for net in saved:
            if net["ssid_raw"] == raw:
                await wpa.ok(f"REMOVE_NETWORK {net['id']}")
        await wpa.ok("ENABLE_NETWORK all")
        await wpa.ok("SAVE_CONFIG")
        return None

    async def __select(self, nid: int) -> (str | None):
        loop = asyncio.get_running_loop()
        async with self.wpa.monitor() as mon:
            await self.wpa.ok(f"SELECT_NETWORK {nid}")
            deadline = loop.time() + CONNECT_TIMEOUT
            while (left := deadline - loop.time()) > 0:
                event = await mon.next(left)
                if event is None:
                    break
                if event.startswith("CTRL-EVENT-CONNECTED"):
                    return None
                if event.startswith("CTRL-EVENT-SSID-TEMP-DISABLED") and "reason=WRONG_KEY" in event:
                    return "Wrong password"
        return "The network did not answer"

    async def __restore(self, nid: int) -> None:
        # Back to the networks the device had: SELECT_NETWORK disabled them for this attempt.
        try:
            await self.wpa.request(f"REMOVE_NETWORK {nid}")
            await self.wpa.ok("ENABLE_NETWORK all")
            await self.wpa.request("REASSOCIATE")
        except WpaError:
            pass

    # ===== Cable and name, through the root helper

    async def cable(self, mode: str, address: str, gateway: str, dns: str) -> None:
        if mode == "dhcp":
            await _helper("cable", "dhcp")
        elif mode == "static":
            await _helper("cable", "static", address.strip(), gateway.strip() or "-", dns.strip() or "-")
        else:
            raise BadRequest("mode must be dhcp or static")

    async def confirm(self) -> None:
        await _helper("confirm")

    async def share(self, on: bool) -> None:
        await _helper("share", "on" if on else "off")

    async def hostname(self, name: str) -> None:
        await _helper("hostname", name.strip())

    async def timezone(self, zone: str) -> None:
        await _helper("timezone", zone.strip())

    async def forget(self, nid: int) -> None:
        async with self.__lock:
            if nid not in [n["id"] for n in await self.wpa.saved()]:
                raise BadRequest("No such saved network")
            await self.wpa.ok(f"REMOVE_NETWORK {nid}")
            await self.wpa.ok("SAVE_CONFIG")

    async def order(self, ids: list[int]) -> None:
        async with self.__lock:
            saved = [n["id"] for n in await self.wpa.saved()]
            if sorted(ids) != sorted(saved):
                raise BadRequest("The order must list every saved network once")
            for (pos, nid) in enumerate(ids):
                await self.wpa.ok(f"SET_NETWORK {nid} priority {len(ids) - pos}")
            await self.wpa.ok("SAVE_CONFIG")


def _public(net: dict) -> dict:
    return {k: v for (k, v) in net.items() if k != "ssid_raw"}


async def _helper(*args: str) -> None:
    await run_helper(HELPER, *args)


def _cable_settings() -> dict:
    """What the page set for the cable (none: the image's default, DHCP) and whether it awaits a confirm."""
    out = {"mode": "dhcp", "address": "", "gateway": "", "dns": ""}
    try:
        with open(os.path.join(SETTINGS, "20-eth0.network")) as file:
            text = file.read()
    except OSError:
        text = ""
    dns = []
    for line in text.splitlines():
        (key, _, value) = line.partition("=")
        if key == "Address":
            out.update(mode="static", address=value)
        elif key == "Gateway":
            out["gateway"] = value
        elif key == "DNS":
            dns.append(value)
    out["dns"] = ", ".join(dns)
    out["pending"] = any(os.path.exists(os.path.join(SETTINGS, f"20-eth0.network.{end}"))
                         for end in ("prev", "prev-none"))
    return out


def _has_wifi() -> bool:
    return os.path.exists("/sys/class/net/wlan0")


def _share_settings() -> dict:
    """The saved choice, and what net-share is doing about it now."""
    if not os.path.exists(os.path.join(SETTINGS, "share")):
        try:
            with open(SHARE_SETTLED) as file:
                gave_up = file.read(32).strip() == "gave-up"
        except (OSError, ValueError):
            gave_up = False
        return {"on": False, "state": ("gave-up" if gave_up else "off"), "devices": []}
    if not _has_wifi():
        return {"on": True, "state": "no-adapter", "devices": []}
    try:
        with open(SHARE_STATUS) as file:
            status = json.load(file)
        return {"on": True, "state": str(status["state"]), "devices": [str(a) for a in status["devices"]]}
    except (OSError, ValueError, KeyError, TypeError):
        return {"on": True, "state": "starting", "devices": []}


def _offset(zone: str) -> int:
    """Minutes from UTC now; 0 when the zone has no data."""
    try:
        offset = datetime.datetime.now(zoneinfo.ZoneInfo(zone)).utcoffset()
        return int(offset.total_seconds() // 60) if offset is not None else 0
    except (zoneinfo.ZoneInfoNotFoundError, ValueError):
        return 0


def _timezone() -> dict:
    """The zone in use (where /etc/localtime points) and its offset from UTC now, in minutes."""
    try:
        # One level: tzdata links zones to each other, and the name chosen is the one linked.
        target = os.path.normpath(os.path.join("/etc", os.readlink("/etc/localtime")))
        zone = os.path.relpath(target, ZONEINFO) if target.startswith(ZONEINFO + "/") else "UTC"
    except OSError:
        zone = "UTC"
    if zone in ("Etc/UTC", "Etc/UCT", "UCT", "Zulu", "Etc/Zulu", "Universal", "Etc/Universal"):
        zone = "UTC"
    return {"zone": zone, "offset": _offset(zone)}


def _zones() -> list[dict]:
    """The zones of the system's zone table, and UTC, with their offsets now."""
    names = {"UTC"}
    try:
        with open(os.path.join(ZONEINFO, "zone.tab")) as file:
            for line in file:
                fields = line.split("\t")
                if not line.startswith("#") and len(fields) >= 3:
                    names.add(fields[2].strip())
    except OSError:
        pass
    return [{"zone": name, "offset": _offset(name)} for name in sorted(names)]


def _carrier(iface: str) -> bool:
    try:
        with open(f"/sys/class/net/{iface}/carrier") as file:
            return file.read().strip() == "1"
    except OSError:
        return False


async def _addresses() -> dict[str, list[dict]]:
    proc = await asyncio.create_subprocess_exec(
        "ip", "-j", "-4", "addr", "show",
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
    )
    (out, _) = await proc.communicate()
    result: dict[str, list[dict]] = {}
    try:
        for iface in json.loads(out or b"[]"):
            result[iface["ifname"]] = [
                {"address": a["local"], "prefix": a["prefixlen"], "dhcp": bool(a.get("dynamic"))}
                for a in iface.get("addr_info", [])
            ]
    except (ValueError, KeyError):
        pass
    return result


# ===== HTTP

def setup(app: web.Application, net: (Network | None) = None) -> Network:
    """Adds the network routes to app. Pass the same net to serve them on more than one socket."""
    net = net or Network(Wpa())
    routes = web.RouteTableDef()
    base = "/api/extras/network"

    @routes.get(f"{base}/state")
    async def get_state(_: web.Request) -> web.Response:
        return web.json_response(await net.state())

    @routes.post(f"{base}/wifi/scan")
    async def post_scan(_: web.Request) -> web.Response:
        return web.json_response({"networks": await net.scan()})

    @routes.post(f"{base}/wifi/connect")
    async def post_connect(request: web.Request) -> web.Response:
        body = await body_of(request)
        net.start_connect(
            ssid=str_of(body, "ssid"),
            password=str_of(body, "password", ""),
            hidden=bool(body.get("hidden", False)),
        )
        return web.json_response({"job": net.job}, status=202)

    @routes.post(f"{base}/wifi/join")
    async def post_join(request: web.Request) -> web.Response:
        body = await body_of(request)
        net.start_join_saved(_int(body.get("id")))
        return web.json_response({"job": net.job}, status=202)

    @routes.post(f"{base}/wifi/forget")
    async def post_forget(request: web.Request) -> web.Response:
        body = await body_of(request)
        await net.forget(_int(body.get("id")))
        return web.json_response({})

    @routes.post(f"{base}/wifi/order")
    async def post_order(request: web.Request) -> web.Response:
        body = await body_of(request)
        ids = body.get("ids")
        if not isinstance(ids, list):
            raise BadRequest("ids must be a list")
        await net.order([_int(x) for x in ids])
        return web.json_response({})

    @routes.post(f"{base}/cable")
    async def post_cable(request: web.Request) -> web.Response:
        body = await body_of(request)
        await net.cable(
            mode=str_of(body, "mode"),
            address=str_of(body, "address", ""),
            gateway=str_of(body, "gateway", ""),
            dns=str_of(body, "dns", ""),
        )
        return web.json_response({})

    @routes.post(f"{base}/cable/confirm")
    async def post_confirm(_: web.Request) -> web.Response:
        await net.confirm()
        return web.json_response({})

    @routes.post(f"{base}/share")
    async def post_share(request: web.Request) -> web.Response:
        on = (await body_of(request)).get("on")
        if not isinstance(on, bool):
            raise BadRequest("on must be true or false")
        await net.share(on)
        return web.json_response({"share": _share_settings()})

    @routes.get(f"{base}/timezones")
    async def get_timezones(_: web.Request) -> web.Response:
        return web.json_response({"zones": _zones()})

    @routes.post(f"{base}/timezone")
    async def post_timezone(request: web.Request) -> web.Response:
        body = await body_of(request)
        await net.timezone(str_of(body, "zone"))
        return web.json_response({"timezone": _timezone()})

    @routes.post(f"{base}/hostname")
    async def post_hostname(request: web.Request) -> web.Response:
        body = await body_of(request)
        await net.hostname(str_of(body, "name"))
        return web.json_response({})

    app.add_routes(routes)
    return net


async def body_of(request: web.Request) -> dict:
    try:
        body = await request.json()
    except ValueError as ex:
        raise BadRequest("The body must be JSON") from ex
    if not isinstance(body, dict):
        raise BadRequest("The body must be a JSON object")
    return body


def str_of(body: dict, key: str, default: (str | None) = None) -> str:
    value = body.get(key, default)
    if not isinstance(value, str):
        raise BadRequest(f"{key} must be text")
    return value


def _int(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise BadRequest("Expected a number")
    return value
