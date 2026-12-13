"""First web password. The image has no default password; while there is none, the setup page (no login)
asks for a code that only the front screen shows, then creates the admin password once.

Web socket (nginx lets these through without a login):
  GET  /api/extras/setup/state      {"needed": bool}
  POST /api/extras/setup/code       makes a code for the screen (or keeps the one showing)
  POST /api/extras/setup/password   {"code", "password", "zone"?}
Screen socket only:
  GET  /api/extras/setup/code       {"code": "481902", "expires_in": seconds}, or {"code": ""}
"""

import asyncio
import hmac
import ipaddress
import secrets
import time
from collections.abc import Mapping

from aiohttp import web

from .errors import BadRequest, HelperError
from .network import Network, body_of, str_of

HELPER = "/usr/libexec/rm10-extras/auth-apply"
BASE = "/api/extras/setup"
CODE_SECONDS = 600
NO_PASSWORD_CACHE_SECONDS = 2  # `has` runs at most this often while there is no password
NEW_CODE_SECONDS = 60  # A new code at most this often, and never while the one showing is still valid
# Wrong guesses cost the guesser, never the code the owner is reading. Each source (the client address nginx
# puts in X-Real-IP) has its own count: its first FREE_TRIES wrong codes are free, then each wrong one makes
# that source wait, 30 s doubling up to MAX_WAIT_SECONDS, until it is quiet for FORGET_SECONDS. A guess made
# during the wait is not even compared, so the wait leaks nothing. Other sources are never delayed by it.
# Many addresses could still add up, so wrong guesses also have a budget of CODE_WRONG_MAX in total, shared by
# all sources and NOT refilled by a new code, by a code that expires or by time: the 30th wrong guess burns
# the code showing and empties the budget. One source can spend only SOURCE_BUDGET_MAX of it (then its
# guesses are refused before comparing, even the right code) until it makes no wrong guess for
# FORGET_SECONDS, or until a burn or a created password refills every share; so one burn takes 3 sources, or
# one source over about 3 hours (10 guesses an hour, the shared budget is not given back). After a burn the
# next code can be made only after NEW_CODE_SECONDS, doubling with each burn (60, 120, 240 ... up to
# MAX_NEW_CODE_SECONDS) until a password is created. That bounds compared guesses to about CODE_WRONG_MAX per
# backoff interval, so about 30 an hour at steady state against 1e6 codes. What stays: an attacker can burn
# codes and keep the owner waiting, up to an hour per burn: with 3 or more LAN addresses as often as the
# backoff allows, with a single address about once in 3 hours.
FREE_TRIES = 5
FIRST_WAIT_SECONDS = 30
MAX_WAIT_SECONDS = 300
FORGET_SECONDS = 3600
CODE_WRONG_MAX = 30
SOURCE_BUDGET_MAX = 10  # One source spends at most this much of CODE_WRONG_MAX between burns
MAX_NEW_CODE_SECONDS = 3600
MAX_SOURCES = 256
UNKNOWN_SOURCE = "unknown"
BURNED = "Too many wrong codes were tried on this one: ask for a new one"


def source_of_request(headers: Mapping[str, str]) -> str:
    return source_of(headers.get("X-Real-IP"))


def source_of(header: (str | None)) -> str:
    """The client address from X-Real-IP, in one spelling; anything missing or unreadable shares one bucket."""
    try:
        ip = ipaddress.ip_address((header or "").strip())
    except ValueError:
        return UNKNOWN_SOURCE
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return str(ip)


class Refused(Exception):
    pass


class Setup:
    def __init__(self, net: (Network | None)) -> None:
        self.__net = net
        self.__lock = asyncio.Lock()
        self.__needed: (bool | None) = None
        self.__asked = 0.0  # When `has` last said there is no password
        self.__code = ""
        self.__expires = 0.0
        self.__made = -NEW_CODE_SECONDS * 2.0
        self.__sources: dict[str, list[float]] = {}  # Per source: [wrong guesses in a row, last wrong at, wait until]
        self.__code_wrong = 0  # Wrong guesses since the last burn, all sources and codes together
        self.__spent: dict[str, list[float]] = {}  # Per source: [wrong guesses counted in the budget, last one at]
        self.__burned = False  # The code was burned (not expired): until a new one is made
        self.__burns = 0
        self.__next_code = 0.0

    async def needed(self) -> bool:
        # Once there is a password it stays; while the cache says there is none, ask again each time: the
        # owner may have set one over SSH (kvmd-htpasswd), and then the page must not send them to /setup/.
        fresh = self.__needed and time.monotonic() - self.__asked < NO_PASSWORD_CACHE_SECONDS
        if self.__needed is not False and not fresh:
            proc = await asyncio.create_subprocess_exec(
                "sudo", "-n", HELPER, "has", stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
            )
            code = await proc.wait()
            if code not in (0, 1):
                raise HelperError("Could not read whether the web has a password")
            self.__needed = (code == 1)
            self.__asked = time.monotonic()
        return self.__needed

    def shown(self) -> dict:
        left = self.__expires - time.monotonic()
        if not self.__code or left <= 0:
            return {"code": ""}
        return {"code": self.__code, "expires_in": int(left)}

    def __drop(self) -> None:
        self.__code = ""
        self.__expires = 0.0

    @staticmethod
    def __share_used(spent: list[float], now: float) -> str:
        minutes = int((spent[1] + FORGET_SECONDS - now) // 60) + 1
        return f"Too many wrong codes from this address: try again in {minutes} min, or from another device"

    def __spent_by(self, source: str, now: float) -> (list[float] | None):
        spent = self.__spent.get(source)
        if spent is not None and now - spent[1] > FORGET_SECONDS:
            del self.__spent[source]
            return None
        return spent

    def __wrong_guess(self, source: str, now: float) -> str:
        self.__sources = {k: v for k, v in self.__sources.items() if now - v[1] <= FORGET_SECONDS}
        entry = self.__sources.get(source)
        if entry is None:
            if len(self.__sources) >= MAX_SOURCES:
                del self.__sources[min(self.__sources, key=lambda k: self.__sources[k][1])]
            entry = self.__sources[source] = [0, now, 0.0]
        entry[0] += 1
        entry[1] = now
        self.__code_wrong += 1
        self.__spent_by(source, now)
        spent = self.__spent[source] = [self.__spent.get(source, [0, now])[0] + 1, now]
        over = int(entry[0]) - FREE_TRIES
        wait = min(FIRST_WAIT_SECONDS * 2 ** (over - 1), MAX_WAIT_SECONDS) if over > 0 else 0
        if wait:
            entry[2] = now + wait
        if self.__code_wrong >= CODE_WRONG_MAX:
            self.__code_wrong = 0
            self.__spent.clear()
            self.__burned = True
            self.__drop()
            self.__burns += 1
            self.__next_code = now + min(NEW_CODE_SECONDS * 2 ** (self.__burns - 1), MAX_NEW_CODE_SECONDS)
            return BURNED
        if spent[0] >= SOURCE_BUDGET_MAX:
            return self.__share_used(spent, now)
        if not wait:
            return f"Wrong code ({FREE_TRIES - int(entry[0])} tries before a wait)"
        return f"Wrong code: wait {wait} s before the next try"

    async def make_code(self) -> dict:
        async with self.__lock:
            if not await self.needed():
                raise Refused("The web already has a password: log in")
            now = time.monotonic()
            if not (self.__code and self.__expires > now):
                if now - self.__made < NEW_CODE_SECONDS:
                    raise BadRequest(f"Wait {int(NEW_CODE_SECONDS - (now - self.__made)) + 1} s for a new code")
                if now < self.__next_code:
                    raise BadRequest(f"Wait {int(self.__next_code - now) + 1} s for a new code")
                self.__code = f"{secrets.randbelow(1000000):06d}"
                self.__expires = now + CODE_SECONDS
                self.__made = now
                self.__burned = False
            return {"expires_in": int(self.__expires - now)}

    async def create(self, code: str, password: str, zone: str, source: str = UNKNOWN_SOURCE) -> None:
        async with self.__lock:
            if not await self.needed():
                raise Refused("The web already has a password: log in")
            code = "".join(ch for ch in code if ch.isdigit())
            now = time.monotonic()
            if not self.__code or self.__expires <= now:
                self.__drop()
                raise BadRequest(BURNED if self.__burned else "The code expired: ask for a new one")
            spent = self.__spent_by(source, now)
            if spent is not None and spent[0] >= SOURCE_BUDGET_MAX:
                raise BadRequest(self.__share_used(spent, now))
            entry = self.__sources.get(source)
            if entry is not None and now < entry[2]:
                raise BadRequest(f"Too many wrong codes: wait {int(entry[2] - now) + 1} s and try again")
            if not hmac.compare_digest(code.encode(), self.__code.encode()):
                raise BadRequest(self.__wrong_guess(source, now))
            proc = await asyncio.create_subprocess_exec(
                "sudo", "-n", HELPER, "first", "admin",
                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE,
            )
            (_, err) = await proc.communicate((password + "\n").encode())
            text = err.decode("utf-8", "replace").strip().splitlines()
            if proc.returncode == 2:
                raise BadRequest(text[-1] if text else "Refused")
            if proc.returncode != 0:
                raise HelperError(text[-1] if text else "Could not set the password")
            self.__needed = False
            self.__sources.clear()
            self.__spent.clear()
            self.__burns = 0
            self.__code_wrong = 0
            self.__next_code = 0.0
            self.__drop()
        # The password is in; a zone that does not take is not worth failing the page for.
        if zone and self.__net is not None:
            try:
                await self.__net.timezone(zone)
            except (BadRequest, HelperError):
                pass


def _refused(ex: Refused) -> web.Response:
    return web.json_response({"error": str(ex)}, status=409)


def setup_web(app: web.Application, net: Network) -> Setup:
    s = Setup(net)
    routes = web.RouteTableDef()

    @routes.get(f"{BASE}/state")
    async def get_state(_: web.Request) -> web.Response:
        return web.json_response({"needed": await s.needed()})

    @routes.post(f"{BASE}/code")
    async def post_code(_: web.Request) -> web.Response:
        try:
            return web.json_response(await s.make_code())
        except Refused as ex:
            return _refused(ex)

    @routes.post(f"{BASE}/password")
    async def post_password(request: web.Request) -> web.Response:
        body = await body_of(request)
        try:
            await s.create(str_of(body, "code"), str_of(body, "password"), str_of(body, "zone", ""),
                           source_of_request(request.headers))
        except Refused as ex:
            return _refused(ex)
        return web.json_response({})

    app.add_routes(routes)
    return s


def setup_screen(app: web.Application, s: Setup) -> None:
    routes = web.RouteTableDef()

    @routes.get(f"{BASE}/code")
    async def get_code(_: web.Request) -> web.Response:
        return web.json_response(s.shown())

    app.add_routes(routes)
