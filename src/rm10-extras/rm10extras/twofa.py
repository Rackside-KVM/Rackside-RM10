"""Two-factor login, on the Privacy and ports page. kvmd reads /userdata/system/kvmd/totp.secret at every
login: when it holds a key, the last 6 characters of the password are a code from an app. `auth-apply
totp-set` writes the key, only for a code that matches it, so a key nobody holds in an app never locks the
owner out.

Web socket only (behind the web login):
  GET  /api/extras/privacy/twofa          {"on": bool, "clock_synced": bool}
  POST /api/extras/privacy/twofa/start    {}: a new key, its QR code and an "id", kept in memory for 10
                                          minutes (one at a time; a new start replaces it); refused while it
                                          is on
  POST /api/extras/privacy/twofa/confirm  {"code", "id"}: {"on": true} when the code matches the key and the
                                          key is saved, {"on": false, "wrong": true} when not; 400 "Start
                                          again" when nothing is pending, it expired or the id is not its
  POST /api/extras/privacy/twofa/off      {"code"}: {"on": false} when the code matches the key and it is
                                          off, {"on": true, "wrong": true} when not. A web session alone
                                          cannot turn it off: it needs the code from the app too. Root
                                          counts the wrong ones (auth-apply, kept across restarts) and
                                          makes the next tries wait; 400 "Wait N s" then. Lost phone:
                                          root over SSH, `auth-apply totp-off`
The key and the codes are never logged.
"""

import asyncio
import base64
import hashlib
import hmac
import secrets
import socket
import struct
import time
from urllib.parse import quote

from aiohttp import web

from .errors import BadRequest, HelperError
from .network import body_of, str_of
from .setup import HELPER
from .system import _out, properties
from .update import OS_RELEASE, os_release

BASE = "/api/extras/privacy/twofa"
PENDING_SECONDS = 600
STEP = 30
TOTP_WRONG = 4  # auth-apply totp-off: the code did not match
TOTP_WAIT = 5  # auth-apply totp-off: a wait from earlier wrong codes is not over; nothing was compared
TOTP_OFF = 3  # auth-apply totp-has: 0 is on, 3 is off, anything else is an error


def totp_code(secret: str, counter: int) -> str:
    # RFC 6238 with HMAC-SHA1 and 6 digits; the same as auth-apply's, which cannot be imported (it is a
    # script run by root) and kvmd's pyotp.
    digest = hmac.new(base64.b32decode(secret), struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    number = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return f"{number % 1000000:06d}"


def totp_matches(secret: str, code: str, at: float) -> bool:
    counter = int(at // STEP)
    found = False
    for step in (counter - 1, counter, counter + 1):  # kvmd's valid_window=1
        found |= hmac.compare_digest(totp_code(secret, step), code)
    return found


def new_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode()  # 32 letters, no padding


def provisioning_uri(secret: str, name: str, issuer: str) -> str:
    # The shape of pyotp's provisioning_uri
    return f"otpauth://totp/{quote(issuer)}:{quote(name)}?secret={secret}&issuer={quote(issuer)}"


def qr_rows(text: str) -> list[str]:
    import qrcode  # Only here: the build machine's tests have no qrcode

    code = qrcode.QRCode(border=0)
    code.add_data(text)
    code.make(fit=True)
    return ["".join("1" if cell else "0" for cell in row) for row in code.get_matrix()]


def _issuer(fallback: str) -> str:
    return os_release(OS_RELEASE).get("NAME") or fallback


async def _helper(*args: str, stdin: (str | None) = None) -> int:
    proc = await asyncio.create_subprocess_exec(
        "sudo", "-n", HELPER, *args,
        stdin=(asyncio.subprocess.PIPE if stdin is not None else asyncio.subprocess.DEVNULL),
        stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE,
    )
    (_, err) = await proc.communicate(stdin.encode() if stdin is not None else None)
    text = err.decode("utf-8", "replace").strip().splitlines()
    if proc.returncode == 2:
        raise BadRequest(text[-1] if text else "Refused")
    if args[0] == "totp-off" and proc.returncode == TOTP_WAIT:
        raise BadRequest(f"Too many wrong codes. {text[-1] if text else 'Wait a while'}")
    allowed = {"totp-has": (0, TOTP_OFF), "totp-off": (0, TOTP_WRONG)}.get(args[0], (0,))
    if proc.returncode not in allowed:
        raise HelperError(text[-1] if text else f"The helper failed ({proc.returncode})")
    return proc.returncode


async def _is_on() -> bool:
    return await _helper("totp-has") == 0  # 0 on, 3 off, anything else raised


async def _clock_synced() -> bool:
    try:
        shown = properties((await _out("timedatectl", "show")).decode())
    except (BadRequest, HelperError, OSError):
        return False
    return shown.get("NTPSynchronized") == "yes"


class TwoFactor:
    def __init__(self) -> None:
        self.__lock = asyncio.Lock()
        self.__secret = ""
        self.__id = ""
        self.__expires = 0.0

    def __pending(self) -> str:
        if self.__secret and time.monotonic() < self.__expires:
            return self.__secret
        self.__secret = ""
        return ""

    async def state(self) -> dict:
        return {"on": await _is_on(), "clock_synced": await _clock_synced()}

    async def start(self) -> dict:
        async with self.__lock:
            if await _is_on():
                raise BadRequest("Two-factor login is already on")
            name = socket.gethostname()
            issuer = _issuer(name)
            secret = new_secret()
            uri = provisioning_uri(secret, name, issuer)
            rows = qr_rows(uri)
            self.__secret = secret
            self.__id = secrets.token_hex(8)
            self.__expires = time.monotonic() + PENDING_SECONDS
            return {"id": self.__id, "secret": secret, "uri": uri, "name": name, "issuer": issuer, "qr": rows}

    async def confirm(self, code: str, setup_id: str) -> dict:
        async with self.__lock:
            secret = self.__pending()
            # Another tab that started again has replaced the key this page shows
            if not secret or not hmac.compare_digest(setup_id.encode(), self.__id.encode()):
                raise BadRequest("Start again")
            code = "".join(code.split())
            if not (len(code) == 6 and code.isascii() and code.isdigit()) or not totp_matches(secret, code, time.time()):
                return {"on": False, "wrong": True}
            await _helper("totp-set", stdin=f"{secret}\n{code}\n")
            self.__secret = ""
            self.__id = ""
            return {"on": True}

    async def off(self, code: str) -> dict:
        code = "".join(code.split())
        if not (len(code) == 6 and code.isascii() and code.isdigit()):
            raise BadRequest("Type the 6-digit code the app shows now")
        async with self.__lock:
            # The count and the waits are root's (auth-apply): they survive a restart of this service
            if await _helper("totp-off", stdin=f"{code}\n") == TOTP_WRONG:
                return {"on": True, "wrong": True}
            return {"on": False}


def setup(app: web.Application) -> TwoFactor:
    two = TwoFactor()
    routes = web.RouteTableDef()

    @routes.get(BASE)
    async def get_state(_: web.Request) -> web.Response:
        return web.json_response(await two.state())

    @routes.post(f"{BASE}/start")
    async def post_start(request: web.Request) -> web.Response:
        await body_of(request)
        return web.json_response(await two.start())

    @routes.post(f"{BASE}/confirm")
    async def post_confirm(request: web.Request) -> web.Response:
        body = await body_of(request)
        return web.json_response(await two.confirm(str_of(body, "code"), str_of(body, "id")))

    @routes.post(f"{BASE}/off")
    async def post_off(request: web.Request) -> web.Response:
        body = await body_of(request)
        return web.json_response(await two.off(str_of(body, "code")))

    app.add_routes(routes)
    return two
