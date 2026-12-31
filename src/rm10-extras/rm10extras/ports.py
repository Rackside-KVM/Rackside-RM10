"""Privacy and ports page: the HDMI loop-out mode (lt86102d reads it every 500 ms), SSH and its keys, the front
screen's PIN (removed from here when it is lost), and the state of the USB serial console and of virtual media,
which only the front screen changes (behind its PIN), or this page with the reset button on a device without one."""

import asyncio
import glob
import json
import os

from aiohttp import web

from . import approval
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
            "screen": not approval.by_button(),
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
    # code the person typed. A device without a front screen asks for presses of its reset button instead: "add" then
    # has "pressed", and root knows by itself whether they came. Or remove a key by its fingerprint.
    @routes.post(f"{base}/ssh/keys")
    async def post_ssh_keys(request: web.Request) -> web.Response:
        body = await body_of(request)
        if isinstance(body.get("request"), str):
            out = await run_helper_out(HELPER, "ssh", "request", body["request"])
            return web.json_response(approval.asked(out))
        if isinstance(body.get("add"), str):
            (req_id, code) = (body.get("id"), body.get("code"))
            if not (isinstance(req_id, str) and approval.ID.fullmatch(req_id)):
                raise BadRequest("The request id is missing or not valid: ask again")
            if body.get("pressed") is True:
                await run_helper_out(HELPER, "ssh", "add", body["add"], "--id", req_id, "--pressed")
            elif isinstance(code, str) and approval.CODE.fullmatch(code):
                # The code goes in stdin: arguments land in sudo's log and the process list
                await run_helper_out(HELPER, "ssh", "add", body["add"], "--id", req_id, "--code", "-", stdin=code + "\n")
            else:
                raise BadRequest("The code is six digits")
        elif isinstance(body.get("remove"), str):
            await run_helper(HELPER, "ssh", "remove", body["remove"])
        else:
            raise BadRequest('Send {"request": "<public key>"}, {"add": "<public key>", "id": ..., "code": ... or "pressed": true} '
                             'or {"remove": "<fingerprint>"}')
        return web.json_response(await _ssh())

    # A device without a front screen only (root refuses it on the others): the serial console and virtual media, in
    # the same two steps as a key, with the reset button.
    @routes.post(f"{base}/switch")
    async def post_switch(request: web.Request) -> web.Response:
        body = await body_of(request)
        (name, on, req_id) = (body.get("name"), body.get("on"), body.get("id"))
        if name not in ("serial", "media"):
            raise BadRequest("name must be serial or media")
        if req_id is not None and not (isinstance(req_id, str) and approval.ID.fullmatch(req_id)):
            raise BadRequest("The request id is not valid: ask again")
        if req_id is not None and body.get("cancel") is True:
            await run_helper(HELPER, name, "cancel", req_id)
            return web.json_response({})
        if not isinstance(on, bool):
            raise BadRequest("on must be true or false")
        value = "on" if on else "off"
        if req_id is None:
            return web.json_response(approval.asked(await run_helper_out(HELPER, name, "request", value)))
        await run_helper(HELPER, name, value, "--id", req_id, "--pressed")
        return web.json_response({})

    # The page's Cancel: the request ends at once (and the screen lets go of its code) instead of at its expiry
    @routes.post(f"{base}/ssh/cancel")
    async def post_ssh_cancel(request: web.Request) -> web.Response:
        req_id = (await body_of(request)).get("id")
        if not (isinstance(req_id, str) and approval.ID.fullmatch(req_id)):
            raise BadRequest("The request id is missing or not valid")
        await run_helper(HELPER, "ssh", "cancel", req_id)
        return web.json_response({})

    # What the page shows while it waits for the person: no code in it, and no sudo to read it
    @routes.get(f"{base}/ssh/approval")
    async def get_ssh_approval(_: web.Request) -> web.Response:
        return web.json_response(approval.status())

    app.add_routes(routes)
