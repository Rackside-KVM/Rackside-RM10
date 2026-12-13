"""Privacy and ports page: the HDMI loop-out mode (lt86102d reads it every 500 ms), SSH and its keys, the front
screen's PIN (removed from here when it is lost), and the state of the USB serial console and of virtual media,
which only the front screen changes (behind its PIN)."""

import asyncio
import glob
import json
import math
import os
import re
import time

from aiohttp import web

from .errors import BadRequest, HelperError, run_helper, run_helper_out
from .network import body_of

HELPER = "/usr/libexec/rm10-extras/port-apply"
PRIVACY = "/userdata/system/kvmd/privacy"
STREAMER = "/run/kvmd/ustreamer.sock"
SERIAL_FLAG = "/userdata/system/kvmd/serial-console"
GADGET_DRIVES = "/sys/kernel/config/usb_gadget/*/functions/mass_storage.*"  # What the computer is offered
GADGET_DIR = "/sys/kernel/config/usb_gadget"
MEDIA_FLAG = "/userdata/system/kvmd/media"  # 0 is off; anything else (or none) is on
DEV_YAML = "/etc/kvmd/override.d/90-dev-serial.yaml"
ROOT_PASSWD = "/userdata/system/root-passwd"
APPROVAL_STATUS = "/run/rm10-approval-status/status.json"  # Root writes it, without the code; 0644
_ID = re.compile(r"[0-9a-f]{16}")
_CODE = re.compile(r"[0-9]{6}")


SHADOW = "/etc/shadow"
_hash_seen: list = []  # [(inode, mtime, size) of /etc/shadow, the helper's answer]


async def _hash_ok() -> bool:
    """Root's password is a SHA-256 or SHA-512 hash: /etc/shadow is root's, so the helper looks (the same
    check serial-login and kvmd-state make). The pages and the screen ask every few seconds, so the answer is
    kept while /etc/shadow stays the same file: every writer replaces it by rename, which changes the
    inode, and the stat needs only the search permission on /etc."""
    try:
        st = os.stat(SHADOW)
        key = (st.st_ino, st.st_mtime_ns, st.st_size)
    except OSError:
        key = None
    if key is not None and _hash_seen and _hash_seen[0] == key:
        return _hash_seen[1]
    ok = await _helper_says_strong()
    if ok is None:
        return False  # The helper did not answer: not strong this time, and not remembered
    _hash_seen[:] = [key, ok] if key is not None else []
    return ok


async def _helper_says_strong() -> (bool | None):
    """True or False when the helper answers (exit 0 or 1); None when it could not run or failed otherwise."""
    try:
        proc = await asyncio.create_subprocess_exec(
            "sudo", "-n", HELPER, "serial", "check",
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
        )
        code = await proc.wait()
    except OSError:
        return None
    return {0: True, 1: False}.get(code)


async def _serial() -> dict:
    """on: the console is up. root_password: a password that may open it; weak_password: one is set, but with
    a weak hash (an older image's), so the console stays off until it is set again."""
    try:
        with open(SERIAL_FLAG) as file:
            flag = (file.read().strip() == "1")
    except OSError:
        flag = False
    forced = os.path.exists(DEV_YAML)
    saved = os.path.exists(ROOT_PASSWD)
    strong = saved and await _hash_ok()
    return {"on": forced or (flag and strong), "forced": forced, "root_password": strong,
            "weak_password": saved and not strong}


def _media() -> dict:
    try:
        with open(MEDIA_FLAG) as file:
            on = (file.read().strip() != "0")
    except OSError:
        on = True
    # What the gadget has now: null while there is no gadget (kvmd-otg not up), and the screen trusts it
    # over the flag when they disagree (a restart that failed halfway).
    gadget = bool(glob.glob(GADGET_DRIVES)) if glob.glob(GADGET_DIR + "/*") else None
    return {"on": on, "gadget": gadget}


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


async def _ssh() -> dict:
    """SSH's state and keys. The keys file is root's (0600 in a 0700 folder): the helper reads it."""
    proc = await asyncio.create_subprocess_exec(
        "sudo", "-n", HELPER, "ssh", "status",
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
    )
    (out, _) = await proc.communicate()
    if proc.returncode != 0:
        raise HelperError("Could not read the SSH settings")
    state = json.loads(out)
    return {**state, "has_keys": bool(state["keys"])}


def _asked(out: str) -> dict:
    """What `ssh request` printed: the request's id and what is asked; never a code."""
    try:
        doc = json.loads(out)
        return {key: doc[key] for key in ("id", "kind", "what", "expires_in")}
    except (ValueError, KeyError, TypeError) as ex:
        raise HelperError("The approval request gave no answer") from ex


def _approval() -> dict:
    """The state of the request on the front screen, from root's status file (read only, no code in it)."""
    try:
        fd = os.open(APPROVAL_STATUS, os.O_RDONLY | os.O_NOFOLLOW)
        with os.fdopen(fd) as file:
            doc = json.loads(file.read(65536))
    except (OSError, ValueError):
        return {"state": "none"}
    if not isinstance(doc, dict):
        return {"state": "none"}
    keys = ("state", "tries_left", "expires_in", "id", "kind", "what", "previous", "wait")
    out = {key: doc[key] for key in keys if key in doc}
    # The file was written when the request was made: the time left comes from the boot clock, as root counts it
    if out.get("state") == "waiting":
        (at, boot) = (doc.get("expires_at"), doc.get("boot_id"))
        if isinstance(at, (int, float)) and boot == _boot_id():
            out["expires_in"] = max(0, math.ceil(at - _boottime()))
            if out["expires_in"] == 0:
                (out["state"], out["tries_left"]) = ("expired", 0)
    return out


def _boottime() -> float:
    return time.clock_gettime(time.CLOCK_BOOTTIME)


def _boot_id() -> str:
    try:
        with open("/proc/sys/kernel/random/boot_id") as file:
            return file.read().strip()
    except OSError:
        return ""


def _access_routes(routes: web.RouteTableDef, base: str, screen: bool = False) -> None:
    """SSH on or off: the switch the front screen has too (its Access screen)."""
    @routes.get(f"{base}/ssh")
    async def get_ssh(_: web.Request) -> web.Response:
        return web.json_response(await _ssh())

    @routes.post(f"{base}/ssh")
    async def post_ssh(request: web.Request) -> web.Response:
        on = (await body_of(request)).get("on")
        if not isinstance(on, bool):
            raise BadRequest("on must be true or false")
        if screen and not await _screen_pin():
            raise BadRequest("Set a PIN on the front screen first")
        await run_helper(HELPER, "ssh", ("on" if on else "off"))
        return web.json_response(await _ssh())


def _screen_only_routes(routes: web.RouteTableDef, base: str) -> None:
    """The serial console and virtual media: only the front screen changes them, behind its PIN. The web page
    shows their state (in /state), read only."""
    @routes.get(f"{base}/serial")
    async def get_serial(_: web.Request) -> web.Response:
        return web.json_response(await _serial())

    @routes.post(f"{base}/serial")
    async def post_serial(request: web.Request) -> web.Response:
        on = (await body_of(request)).get("on")
        if not isinstance(on, bool):
            raise BadRequest("on must be true or false")
        # The screen asks for its PIN first; checked here too, so the screen's socket alone is not enough.
        if not await _screen_pin():
            raise BadRequest("Set a PIN on the front screen first")
        await run_helper(HELPER, "serial", ("on" if on else "off"))
        return web.json_response({})

    @routes.get(f"{base}/media")
    async def get_media(_: web.Request) -> web.Response:
        return web.json_response(_media())

    @routes.post(f"{base}/media")
    async def post_media(request: web.Request) -> web.Response:
        on = (await body_of(request)).get("on")
        if not isinstance(on, bool):
            raise BadRequest("on must be true or false")
        if not await _screen_pin():
            raise BadRequest("Set a PIN on the front screen first")
        await run_helper(HELPER, "media", ("on" if on else "off"))
        return web.json_response(_media())


def setup_screen(app: web.Application) -> None:
    """SSH on or off, the serial console and virtual media: for the front screen, which changes them only behind
    its PIN. Keys are added and removed on the web page only."""
    routes = web.RouteTableDef()
    _access_routes(routes, "/api/extras/privacy", screen=True)
    _screen_only_routes(routes, "/api/extras/privacy")
    app.add_routes(routes)


async def _screen_pin() -> bool:
    """Whether the front screen has a PIN. Its settings file is the screen's only (the PIN's hash): ask root."""
    proc = await asyncio.create_subprocess_exec(
        "sudo", "-n", HELPER, "screen-pin", "status",
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
    )
    (out, _) = await proc.communicate()
    if proc.returncode != 0:
        raise HelperError("Could not read the front screen's settings")
    return out.decode().strip() == "on"


def setup(app: web.Application) -> None:
    routes = web.RouteTableDef()
    base = "/api/extras/privacy"

    # Web only: the screen changes its own PIN. Removing it is for a lost PIN; the web login is the proof.
    @routes.get(f"{base}/screen-pin")
    async def get_screen_pin(_: web.Request) -> web.Response:
        return web.json_response({"on": await _screen_pin()})

    @routes.post(f"{base}/screen-pin")
    async def post_screen_pin(request: web.Request) -> web.Response:
        if (await body_of(request)).get("on") is not False:
            raise BadRequest("Only removing the PIN is possible here: send {\"on\": false}")
        await run_helper(HELPER, "screen-pin", "off")
        return web.json_response({"on": await _screen_pin()})

    @routes.get(f"{base}/state")
    async def get_state(_: web.Request) -> web.Response:
        mode = _privacy()
        watched = _watched()
        hdmi_open = (mode == 0) or (mode == 3 and not watched)
        return web.json_response({
            "hdmi": {"mode": mode, "open": hdmi_open, "watched": watched},
            "serial": await _serial(),
            "ssh": await _ssh(),
            "media": _media(),
        })

    @routes.post(f"{base}/hdmi")
    async def post_hdmi(request: web.Request) -> web.Response:
        mode = (await body_of(request)).get("mode")
        if mode not in (0, 2, 3) or isinstance(mode, bool):
            raise BadRequest("mode must be 0, 2 or 3")
        await run_helper(HELPER, "privacy", str(mode))
        return web.json_response({})

    _access_routes(routes, base)

    # Web only: a key is pasted, which the screen cannot do. Adding takes two steps: "request" makes the front
    # screen show a code (root makes it, this service never sees it), then "add" with the request's id and the
    # code the person typed. Or remove a key by its fingerprint.
    @routes.post(f"{base}/ssh/keys")
    async def post_ssh_keys(request: web.Request) -> web.Response:
        body = await body_of(request)
        if isinstance(body.get("request"), str):
            out = await run_helper_out(HELPER, "ssh", "request", body["request"])
            return web.json_response(_asked(out))
        if isinstance(body.get("add"), str):
            (req_id, code) = (body.get("id"), body.get("code"))
            if not (isinstance(req_id, str) and _ID.fullmatch(req_id)):
                raise BadRequest("The request id is missing or not valid: ask again")
            if not (isinstance(code, str) and _CODE.fullmatch(code)):
                raise BadRequest("The code is six digits")
            # The code goes in stdin: arguments land in sudo's log and the process list
            await run_helper_out(HELPER, "ssh", "add", body["add"], "--id", req_id, "--code", "-", stdin=code + "\n")
        elif isinstance(body.get("remove"), str):
            await run_helper(HELPER, "ssh", "remove", body["remove"])
        else:
            raise BadRequest('Send {"request": "<public key>"}, {"add": "<public key>", "id": ..., "code": ...} '
                             'or {"remove": "<fingerprint>"}')
        return web.json_response(await _ssh())

    # What the page shows while it waits for the person: no code in it, and no sudo to read it
    @routes.get(f"{base}/ssh/approval")
    async def get_ssh_approval(_: web.Request) -> web.Response:
        return web.json_response(_approval())

    app.add_routes(routes)
