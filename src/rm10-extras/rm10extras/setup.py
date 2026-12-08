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
import secrets
import time

from aiohttp import web

from .errors import BadRequest, HelperError
from .network import Network, body_of, str_of

HELPER = "/usr/libexec/rm10-extras/auth-apply"
BASE = "/api/extras/setup"
CODE_SECONDS = 600
NEW_CODE_SECONDS = 60  # A new code at most this often, and never while the one showing is still valid
# Wrong guesses cost the guesser, never the code the owner is reading: the first FREE_TRIES wrong codes are
# free, then each wrong one makes everybody wait, 30 s doubling up to MAX_WAIT_SECONDS, until the right
# code is entered (or an hour passes with no wrong guess). A guess made during the wait is not even
# compared, so the wait leaks nothing. Against a million codes that is a handful of guesses per code.
FREE_TRIES = 5
FIRST_WAIT_SECONDS = 30
MAX_WAIT_SECONDS = 300
FORGET_SECONDS = 3600


class Refused(Exception):
    pass


class Setup:
    def __init__(self, net: (Network | None)) -> None:
        self.__net = net
        self.__lock = asyncio.Lock()
        self.__needed: (bool | None) = None
        self.__code = ""
        self.__expires = 0.0
        self.__made = -NEW_CODE_SECONDS * 2.0
        self.__wrong = 0  # Wrong guesses in a row, for every client together
        self.__wrong_at = 0.0
        self.__wait_until = 0.0

    async def needed(self) -> bool:
        if self.__needed is None:
            proc = await asyncio.create_subprocess_exec(
                "sudo", "-n", HELPER, "has", stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
            )
            code = await proc.wait()
            if code not in (0, 1):
                raise HelperError("Could not read whether the web has a password")
            self.__needed = (code == 1)
        return self.__needed

    def shown(self) -> dict:
        left = self.__expires - time.monotonic()
        if not self.__code or left <= 0:
            return {"code": ""}
        return {"code": self.__code, "expires_in": int(left)}

    def __drop(self) -> None:
        self.__code = ""
        self.__expires = 0.0

    def __wrong_guess(self, now: float) -> str:
        if now - self.__wrong_at > FORGET_SECONDS:
            self.__wrong = 0
        self.__wrong += 1
        self.__wrong_at = now
        over = self.__wrong - FREE_TRIES
        if over <= 0:
            return f"Wrong code ({FREE_TRIES - self.__wrong} tries before a wait)"
        wait = min(FIRST_WAIT_SECONDS * 2 ** (over - 1), MAX_WAIT_SECONDS)
        self.__wait_until = now + wait
        return f"Wrong code: wait {wait} s before the next try"

    async def make_code(self) -> dict:
        async with self.__lock:
            if not await self.needed():
                raise Refused("The web already has a password: log in")
            now = time.monotonic()
            if not (self.__code and self.__expires > now):
                if now - self.__made < NEW_CODE_SECONDS:
                    raise BadRequest(f"Wait {int(NEW_CODE_SECONDS - (now - self.__made)) + 1} s for a new code")
                self.__code = f"{secrets.randbelow(1000000):06d}"
                self.__expires = now + CODE_SECONDS
                self.__made = now
            return {"expires_in": int(self.__expires - now)}

    async def create(self, code: str, password: str, zone: str) -> None:
        async with self.__lock:
            if not await self.needed():
                raise Refused("The web already has a password: log in")
            code = "".join(ch for ch in code if ch.isdigit())
            now = time.monotonic()
            if now < self.__wait_until:
                raise BadRequest(f"Too many wrong codes: wait {int(self.__wait_until - now) + 1} s and try again")
            if not self.__code or self.__expires <= now:
                self.__drop()
                raise BadRequest("The code expired: ask for a new one")
            if not hmac.compare_digest(code.encode(), self.__code.encode()):
                raise BadRequest(self.__wrong_guess(now))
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
            self.__wrong = 0
            self.__wait_until = 0.0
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
            await s.create(str_of(body, "code"), str_of(body, "password"), str_of(body, "zone", ""))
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
