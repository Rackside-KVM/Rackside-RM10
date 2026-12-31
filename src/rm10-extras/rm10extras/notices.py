"""The notification center: what the person should know, gathered from the device each time the bell asks.

  - a newer release (from the updates' last check),
  - a new version that did not start, so the device went back (os-slot failed=),
  - the clock not set five minutes after the start (no time server answered),
  - the USB serial console turned off after too many failed logins (port-apply serial lockout).

Each has an id that names its occasion, so a dismissed one stays dismissed until something new happens.

Web socket only (behind the web login):
  GET  /api/extras/notices           {"items": [{"id", "level": "info"|"warn", "title", "text", "link"}]}
  POST /api/extras/notices/dismiss   {"id": "..."}
  POST /api/extras/notices/clear     {}: dismisses all shown now
"""

import json
import os

from aiohttp import web

from .errors import BadRequest
from .network import body_of
from .system import SYS, _out, properties
from .update import Updates

BASE = "/api/extras/notices"
DISMISSED_MAX = 64
CLOCK_GRACE = 300
SERIAL_LOCKOUT = "/userdata/system/kvmd/serial-lockout"  # Made by port-apply; its content names the occasion


def _uptime() -> float:
    try:
        with open("/proc/uptime") as file:
            return float(file.read().split()[0])
    except (OSError, ValueError, IndexError):
        return 0.0


def _boot_id() -> str:
    try:
        with open("/proc/sys/kernel/random/boot_id") as file:
            return file.read().strip()[:8]
    except OSError:
        return ""


def update_notice(updates: Updates) -> (dict | None):
    latest = updates.available()
    if not latest:
        return None
    name = updates.current()["name"] or "The system"
    notes = latest.get("notes") or []
    text = ("Signed. " if latest.get("signed") else "Not signed. ") + (notes[0] if notes else "")
    return {"id": f"update-{latest['version']}", "level": "info",
            "title": f"{name} {latest['version']} is available", "text": text.strip(),
            "link": "/system/#updates", "link_text": "See the update"}


def failed_notice(firmware: dict) -> (dict | None):
    failed = firmware.get("failed", "")
    booted = firmware.get("booted", "")
    if not failed or failed == booted:
        return None
    slots = {s.get("slot"): s for s in firmware.get("slots", [])}
    bad = slots.get(failed, {})
    good = slots.get(booted, {})
    bad_v = bad.get("version") or bad.get("build") or failed.upper()
    good_v = good.get("version") or good.get("build") or booted.upper()
    unit = firmware.get("health_failed", "")
    why = f" ({unit} did not come up)" if unit else ""
    return {"id": f"failed-{failed}-{bad.get('build', '')}", "level": "warn",
            "title": "The last new version did not start",
            "text": f"{bad_v} did not finish starting{why}, so the device went back to {good_v}. "
                    "The log is in System, Logs.",
            "link": "/system/", "link_text": "Open System"}


def clock_notice(synced: bool, uptime: float, boot_id: str) -> (dict | None):
    if synced or uptime < CLOCK_GRACE:
        return None
    return {"id": f"clock-{boot_id}", "level": "warn", "title": "The clock is not set",
            "text": "No time server answered since the start. Two-factor codes and HTTPS dates can fail.",
            "link": "/system/", "link_text": "Time servers"}


def serial_notice(path: str = SERIAL_LOCKOUT) -> (dict | None):
    try:
        with open(path) as file:
            token = file.read(64).strip()
    except OSError:
        return None
    return {"id": f"serial-lockout-{token}", "level": "warn", "title": "The serial console was turned off",
            "text": "The computer plugged into the KVM USB failed to log in too many times. Turn it on "
                    "again on the front screen (Access) or over SSH (without a screen: in Privacy and ports), "
                    "only if you trust that computer, and "
                    "check root's password.",
            "link": "/privacy/", "link_text": "See the state in Privacy and ports"}


class Notices:
    def __init__(self, updates: Updates) -> None:
        self.updates = updates

    def _dismissed(self) -> list:
        try:
            with open(self.updates.path("dismissed.json")) as file:
                data = json.load(file)
            return data if isinstance(data, list) else []
        except (OSError, ValueError):
            return []

    def _save(self, ids: list) -> None:
        path = self.updates.path("dismissed.json")
        with open(path + ".new", "w") as file:
            json.dump(ids[-DISMISSED_MAX:], file)
        os.replace(path + ".new", path)

    async def items(self) -> list:
        found = [update_notice(self.updates)]
        try:
            found.append(failed_notice(json.loads(await _out("sudo", "-n", SYS, "firmware"))))
        except Exception:  # noqa: BLE001: one source failing leaves the others
            pass
        try:
            show = properties((await _out("timedatectl", "show")).decode())
            found.append(clock_notice(show.get("NTPSynchronized") == "yes", _uptime(), _boot_id()))
        except Exception:  # noqa: BLE001
            pass
        found.append(serial_notice())
        gone = set(self._dismissed())
        return [n for n in found if n and n["id"] not in gone]

    def dismiss(self, ids: list) -> None:
        self._save([i for i in self._dismissed() if i not in ids] + ids)


def setup(app: web.Application, updates: Updates) -> Notices:
    notices = Notices(updates)
    routes = web.RouteTableDef()

    @routes.get(BASE)
    async def get_items(_: web.Request) -> web.Response:
        return web.json_response({"items": await notices.items()})

    @routes.post(f"{BASE}/dismiss")
    async def post_dismiss(request: web.Request) -> web.Response:
        body = await body_of(request)
        nid = body.get("id")
        if not isinstance(nid, str) or not nid or len(nid) > 128:
            raise BadRequest("id must be a notice's id")
        notices.dismiss([nid])
        return web.json_response({"items": await notices.items()})

    @routes.post(f"{BASE}/clear")
    async def post_clear(request: web.Request) -> web.Response:
        await body_of(request)
        notices.dismiss([n["id"] for n in await notices.items()])
        return web.json_response({"items": []})

    app.add_routes(routes)
    return notices
