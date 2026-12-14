"""First web password. The image has no default password; while there is none, the setup page (no login)
asks for a code that only the front screen shows, then creates the admin password once.

Web socket (nginx lets these through without a login):
  GET  /api/extras/setup/state      {"needed": bool, "button": {"window": seconds left of the reset button's window, or 0}}
  POST /api/extras/setup/code       makes a code for the screen (or keeps the one showing)
  POST /api/extras/setup/password   {"code" or "token", "password", "zone"?}
  POST /api/extras/setup/claim      while the button's window is open: {"token", "n", "expires_in", "grace"}; 409 without
                                    a window, 429 at the limit ("retry_after" says when to ask again). The browser then asks for n presses
  POST /api/extras/setup/claim-state {"token"}: {"state": pending|second|confirmed|refused|expired|unknown, "window", "n2"? (in the second stage), "reason"? ("two", "count" or "expired", when refused)}
                                    answered from one snapshot of all claims that is read from the root helper at
                                    most once a second, whoever asks: its cost does not grow with the browsers
A token that the snapshot does not show as confirmed is refused at once, before the lock and the helper.
The token stands in for the screen's code: the root helper (auth-apply) holds the claims and takes the
confirmation only from the button's daemon, so this service cannot confirm a claim by itself.
Screen socket only:
  GET  /api/extras/setup/code       {"code": "481902", "expires_in": seconds}, or {"code": ""}
"""

import asyncio
import hashlib
import hmac
import ipaddress
import json
import re
import secrets
import time
from collections.abc import Mapping

from aiohttp import web

from .errors import BadRequest, HelperError, run_helper_out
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
CLAIMS_PER_SOURCE = 6  # Claims one source may ask for in CLAIM_PERIOD_SECONDS
CLAIM_PERIOD_SECONDS = 60
SNAPSHOT_SECONDS = 1  # The claims are read from the helper at most this often
NEW_CLAIM_SECONDS = 3  # A claim just made is answered "pending" before the snapshot has it
HELPERS_AT_ONCE = 2  # Claims made at the same time (each runs the root helper)
CLAIMS_WAITING_MAX = 4  # Claims waiting for one of those: more are told to try again
MAX_TOKEN_LENGTH = 100
NOT_CONFIRMED = "This browser was not confirmed at the device"
NO_WINDOW = "The reset button was not pressed in the last minutes"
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


class Limited(Exception):
    """Too many claims: answered 429, with when to ask again."""

    def __init__(self, message: str, retry_after: int = 0) -> None:
        super().__init__(message)
        self.retry_after = retry_after


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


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
        self.__claims: dict[str, list[float]] = {}  # Per source: when its claims were asked
        self.__snap: dict = {"window": 0, "claims": {}, "at": -SNAPSHOT_SECONDS * 2.0}  # The helper's look at every claim
        self.__snap_task: (asyncio.Future | None) = None
        self.__needed_task: (asyncio.Future | None) = None
        self.__fresh: dict[str, float] = {}  # Claims made a moment ago: hash of the token, when
        self.__helpers = asyncio.Semaphore(HELPERS_AT_ONCE)
        self.__waiting = 0

    async def needed(self) -> bool:
        # Once there is a password it stays; while the cache says there is none, ask again: the owner may
        # have set one over SSH (kvmd-htpasswd), and then the page must not send them to /setup/. One ask at a
        # time, shared by all who wait for it, and the time of it is taken when it ends.
        fresh = self.__needed and time.monotonic() - self.__asked < NO_PASSWORD_CACHE_SECONDS
        if self.__needed is not False and not fresh:
            if self.__needed_task is None:
                self.__needed_task = asyncio.ensure_future(self.__ask_has())
            await asyncio.shield(self.__needed_task)
        return self.__needed

    async def __ask_has(self) -> None:
        try:
            proc = await asyncio.create_subprocess_exec(
                "sudo", "-n", HELPER, "has", stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
            )
            (out, _) = await proc.communicate()
            code = proc.returncode
            # Python also exits 1 when the helper crashes: "no password" is exit 1 together with "none", and an
            # exit 1 without it is an error (not cached), so a crash never shows the setup page.
            if code not in (0, 1) or (code == 1 and out.strip() != b"none"):
                raise HelperError("Could not read whether the web has a password")
            self.__needed = (code == 1)
            self.__asked = time.monotonic()
        finally:
            self.__needed_task = None

    async def __snapshot(self, max_age: float) -> dict:
        """Every claim and the button's window, from the helper: one read at a time, shared by all who wait
        for it, and at most every max_age seconds."""
        if time.monotonic() - self.__snap["at"] >= max_age:
            if self.__snap_task is None:
                self.__snap_task = asyncio.ensure_future(self.__read_snapshot())
            await asyncio.shield(self.__snap_task)
        return self.__snap

    async def __read_snapshot(self) -> None:
        try:
            try:
                data = json.loads(await run_helper_out(HELPER, "claim-states"))
                window = data["window"] if isinstance(data["window"], int) and data["window"] > 0 else 0
                claims = {k: v for k, v in data["claims"].items() if isinstance(v, dict)}
            except (BadRequest, HelperError, ValueError, KeyError, TypeError, AttributeError):
                (window, claims) = (0, {})
            self.__snap = {"window": window, "claims": claims, "at": time.monotonic()}  # Stamped when it ends
        finally:
            self.__snap_task = None

    async def window(self, max_age: float = NO_PASSWORD_CACHE_SECONDS) -> int:
        """Seconds left of the reset button's window (0: none)."""
        snap = await self.__snapshot(max_age)
        return max(0, snap["window"] - int(time.monotonic() - snap["at"]))

    async def claim(self, source: str = UNKNOWN_SOURCE) -> dict:
        if not await self.needed():
            raise Refused("The web already has a password: log in")
        now = time.monotonic()
        self.__claims = {k: [t for t in v if now - t < CLAIM_PERIOD_SECONDS] for k, v in self.__claims.items()}
        self.__claims = {k: v for k, v in self.__claims.items() if v}
        if source not in self.__claims and len(self.__claims) >= MAX_SOURCES:
            del self.__claims[min(self.__claims, key=lambda k: self.__claims[k][-1])]  # The oldest makes room
        asked = self.__claims.setdefault(source, [])
        if len(asked) >= CLAIMS_PER_SOURCE:
            raise Limited("Too many numbers asked for: wait a minute", int(CLAIM_PERIOD_SECONDS - (now - asked[0])) + 1)
        if self.__waiting >= CLAIMS_WAITING_MAX:
            raise Limited("Too many browsers are asking: wait a little", 5)
        asked.append(now)
        if not await self.window(0):
            raise Refused(NO_WINDOW)
        self.__waiting += 1
        try:
            async with self.__helpers:
                claim = json.loads(await run_helper_out(HELPER, "claim", stdin=source + "\n"))
            token = str(claim["token"])
            self.__fresh = {k: t for k, t in self.__fresh.items() if time.monotonic() - t < NEW_CLAIM_SECONDS}
            self.__fresh[_hash(token)] = time.monotonic()
            return {"token": token, "n": int(claim["n"]), "expires_in": int(claim["expires_in"]),
                    "grace": int(claim.get("grace", 0))}
        except BadRequest as ex:  # The helper refused: the window ended meanwhile, or too many are asking
            if not await self.window(0):
                raise Refused(NO_WINDOW) from ex
            wait = re.search(r"Wait (\d+) s", str(ex))
            raise Limited(str(ex), int(wait.group(1)) if wait else 5) from ex
        except (ValueError, KeyError, TypeError) as ex:
            raise HelperError("The claim could not be read") from ex
        finally:
            self.__waiting -= 1

    async def claim_state(self, token: str, source: str = UNKNOWN_SOURCE) -> dict:
        """The state of one browser's claim, found in the snapshot by the hash of its token: no helper call of
        its own, and an unknown token costs nothing (so no limit on looks is needed)."""
        snap = await self.__snapshot(SNAPSHOT_SECONDS)
        window = max(0, snap["window"] - int(time.monotonic() - snap["at"]))
        if not token or len(token) > MAX_TOKEN_LENGTH or not token.isprintable():
            return {"state": "unknown", "window": window}
        digest = _hash(token)
        found = snap["claims"].get(digest)
        if found is None:
            if time.monotonic() - self.__fresh.get(digest, -NEW_CLAIM_SECONDS) < NEW_CLAIM_SECONDS:
                return {"state": "pending", "window": window}
            return {"state": "unknown", "window": window}
        try:
            answer = {"state": str(found["state"]), "window": window}
            if answer["state"] == "second":
                answer["n2"] = int(found["n2"])
            if answer["state"] == "refused":
                answer["reason"] = found.get("reason") if found.get("reason") in ("two", "expired") else "count"
            return answer
        except (KeyError, TypeError, ValueError):
            return {"state": "unknown", "window": window}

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

    def __check_code(self, code: str, source: str) -> None:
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

    async def __confirmed(self, token: str) -> bool:
        """Is this token's claim confirmed, by the snapshot (root still checks it in `first`)? A claim that is
        known but not confirmed yet may be confirmed since the snapshot was read: it is read again (once the
        read in flight has ended, so one that began before the confirmation is not the answer)."""
        if not token or len(token) > MAX_TOKEN_LENGTH or not token.isprintable():
            return False
        digest = _hash(token)
        snap = await self.__snapshot(SNAPSHOT_SECONDS)
        for _ in range(2):
            found = snap["claims"].get(digest)
            if found is None:
                return False  # Not a claim of this window: no read, no helper
            if found.get("state") == "confirmed":
                return True
            snap = await self.__snapshot(0)
        found = snap["claims"].get(digest)
        return found is not None and found.get("state") == "confirmed"

    async def create(self, code: str, password: str, zone: str, source: str = UNKNOWN_SOURCE,
                     token: str = "") -> None:
        """The password, once: with the screen's code, or with the token of a claim the button confirmed (then
        the helper is the one that checks it, and the screen's code is not asked)."""
        if token and not await self.__confirmed(token):
            # Before the lock and the helper: made-up tokens must not queue behind each other and the owner
            raise BadRequest(NOT_CONFIRMED)
        async with self.__lock:
            if not await self.needed():
                raise Refused("The web already has a password: log in")
            if token:
                if len(token) > MAX_TOKEN_LENGTH or not token.isprintable():
                    raise BadRequest(NOT_CONFIRMED)
            else:
                self.__check_code(code, source)
            # Never behind the other routes' helpers: the owner's password waits only for this lock
            proc = await asyncio.create_subprocess_exec(
                "sudo", "-n", HELPER, "first", "admin",
                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE,
            )
            (_, err) = await proc.communicate((password + "\n" + (token + "\n" if token else "")).encode())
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
            self.__snap = {"window": 0, "claims": {}, "at": time.monotonic()}
            self.__drop()
        # The password is in; a zone that does not take is not worth failing the page for.
        if zone and self.__net is not None:
            try:
                await self.__net.timezone(zone)
            except (BadRequest, HelperError):
                pass


def _refused(ex: Refused) -> web.Response:
    return web.json_response({"error": str(ex)}, status=409)


def _limited(ex: Limited) -> web.Response:
    return web.json_response({"error": str(ex), "retry_after": ex.retry_after}, status=429)


def setup_web(app: web.Application, net: Network) -> Setup:
    s = Setup(net)
    routes = web.RouteTableDef()

    @routes.get(f"{BASE}/state")
    async def get_state(_: web.Request) -> web.Response:
        needed = await s.needed()
        return web.json_response({"needed": needed, "button": {"window": await s.window() if needed else 0}})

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
            if "token" in body:  # A browser the reset button confirmed, in place of the screen's code
                if not str_of(body, "token"):
                    raise BadRequest(NOT_CONFIRMED)
                await s.create("", str_of(body, "password"), str_of(body, "zone", ""),
                               source_of_request(request.headers), token=str_of(body, "token"))
            else:
                await s.create(str_of(body, "code"), str_of(body, "password"), str_of(body, "zone", ""),
                               source_of_request(request.headers))
        except Refused as ex:
            return _refused(ex)
        return web.json_response({})

    @routes.post(f"{BASE}/claim")
    async def post_claim(request: web.Request) -> web.Response:
        try:
            return web.json_response(await s.claim(source_of_request(request.headers)))
        except Refused as ex:
            return _refused(ex)
        except Limited as ex:
            return _limited(ex)

    @routes.post(f"{BASE}/claim-state")
    async def post_claim_state(request: web.Request) -> web.Response:
        body = await body_of(request)
        return web.json_response(await s.claim_state(str_of(body, "token"), source_of_request(request.headers)))

    app.add_routes(routes)
    return s


def setup_screen(app: web.Application, s: Setup) -> None:
    routes = web.RouteTableDef()

    @routes.get(f"{BASE}/code")
    async def get_code(_: web.Request) -> web.Response:
        return web.json_response(s.shown())

    app.add_routes(routes)
