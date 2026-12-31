"""One-time approval of root actions asked from the web, shared by the root helpers.

The helpers run as `python3 -I`, which keeps their own folder off sys.path, so they load this file by its
absolute path (see helpers/approval). It is made, stored and checked by root; the unprivileged extras
service never sees the code: it asks (request), shows the person's answer from status and relays what was
typed. The person reads the code on the front screen, which reads request.json through its group.

  /run/rm10-approval/request.json         0640 root:rm10-screen   id, kind, what, subject, code, expires_at, tries
  /run/rm10-approval-status/status.json   0644 root               the same without the code, for the pages
  /userdata/system/approval/budget.json   0600 root               wrong codes and waits, across requests and boots
  /userdata/system/approval/lock          0600 root               flock around every read-modify-write

On a board without a front screen (BUTTON_BOARDS) a request is approved with the reset button instead: the page
shows a number, the person presses the button that many times, twice over, and the button's daemon reports the
count (press). The number is no secret, the presses are the proof; a code is not taken there.

Times are CLOCK_BOOTTIME seconds, so a changed wall clock (NTP, the web's own time zone page) moves nothing.
"""

import contextlib
import errno
import fcntl
import grp
import hashlib
import hmac
import json
import math
import os
import re
import secrets
import signal
import stat
import sys
import time
from typing import Any

# Test overrides only. The helpers run through sudo, which resets the environment.
RUN_DIR = "/run/rm10-approval"
STATUS_DIR = "/run/rm10-approval-status"
STATE_DIR = "/userdata/system/approval"
SCREEN_GROUP = "rm10-screen"  # RM10_APPROVAL_GROUP overrides it, for tests

KINDS = ("ssh-key", "install", "serial", "media")  # The last two only where the reset button approves
OS_RELEASE = "/usr/lib/os-release"
BUTTON_BOARDS = ("rm1pe",)  # BOARD of the devices without a front screen; any other asks for the code
PRESS_MIN = 5  # Never 3, the recovery gesture's count, nor one press away from it
PRESS_MAX = 9
LIFETIME = 300  # Seconds a request can be answered
TRIES = 3  # Wrong codes that burn a request
MIN_INTERVAL = 10  # Seconds between two requests
REFUSE_PAUSE = 30  # Seconds after the person refuses on the screen
BURN_WAIT = 60  # First wait after a burn; doubles with each burn up to BURN_WAIT_MAX
BURN_WAIT_MAX = 3600
LOCK_BURNS = 10  # From this many burns in a row (no right code between) every wait is LOCK_WAIT
LOCK_WAIT = 86400

_FINGERPRINT = re.compile(r"SHA256:[A-Za-z0-9+/]{43}")
_COMMENT = re.compile(r"[ -~]{0,100}")  # What port-apply takes: printable ASCII
_SHA256 = re.compile(r"[0-9a-f]{64}")
_SIZE = re.compile(r"[1-9][0-9]{0,11}")
_CODE = re.compile(r"[0-9]{6}")
_ID = re.compile(r"[0-9a-f]{16}")


class Refused(Exception):
    """The reason is one of: invalid, waiting, none, expired, refused, replaced, burnt, done, wrong, mismatch, malformed,
    miscounted, unpressed."""

    def __init__(self, message: str, reason: str = "invalid") -> None:
        super().__init__(message)
        self.reason = reason


def _path(env: str, default: str) -> str:
    return os.environ.get(env) or default


def run_dir() -> str:
    return _path("RM10_APPROVAL_RUN", RUN_DIR)


def status_dir() -> str:
    return _path("RM10_APPROVAL_STATUS", STATUS_DIR)


def state_dir() -> str:
    return _path("RM10_APPROVAL_STATE", STATE_DIR)


def is_root_direct() -> bool:
    """Root itself (SSH, console), not root through sudo: sudo sets SUDO_UID for what rm10-extras runs."""
    return os.geteuid() == 0 and "SUDO_UID" not in os.environ


def _now() -> float:
    # Only Linux has CLOCK_BOOTTIME; elsewhere (a developer's machine) the tests use a fake clock anyway
    return time.clock_gettime(time.CLOCK_BOOTTIME if sys.platform == "linux" else time.CLOCK_MONOTONIC)


def _boot_id() -> str:
    try:
        with open("/proc/sys/kernel/random/boot_id") as file:
            return file.read().strip()
    except OSError:
        return ""


def by_button() -> bool:
    """Whether the reset button approves requests here. In doubt it is the code."""
    try:
        with open(OS_RELEASE) as file:
            boards = re.findall(r"^BOARD=(.*)$", file.read(65536), re.M)
    except OSError:
        return False
    return boards[:1] != [] and boards[0] in BUTTON_BOARDS


def _presses(req: dict[str, Any]) -> dict[str, Any]:
    """What the page is told of the presses: the number of this step only, or that both steps are done."""
    if "presses" not in req:
        return {}
    if req["step"] >= len(req["presses"]):
        return {"approved": True}
    return {"presses": {"step": req["step"] + 1, "n": req["presses"][req["step"]]}}


def _screen_gid() -> int | None:
    try:
        name = os.environ.get("RM10_APPROVAL_GROUP") or SCREEN_GROUP
        return grp.getgrnam(name).gr_gid
    except KeyError:
        if os.geteuid() == 0:
            raise Refused("The screen's group does not exist", "invalid") from None
        return None  # A test, not root: nothing to hand over


@contextlib.contextmanager
def _signals_blocked() -> Any:
    """Catchable signals wait while a guess is being counted, so a caller cannot end its own process between the
    writes and the answer. (SIGKILL cannot be blocked: the order of the writes covers it.)"""
    old = signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGTERM, signal.SIGINT, signal.SIGHUP, signal.SIGQUIT})
    try:
        yield
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, old)


# Files and folders

def _mkdir(path: str, mode: int, gid: int | None) -> None:
    os.makedirs(path, mode=mode, exist_ok=True)
    if not stat.S_ISDIR(os.lstat(path).st_mode):  # A link or file in its place: do not chown or chmod through it
        raise Refused("An approval folder is not a plain folder", "invalid")
    if os.geteuid() == 0:
        os.chown(path, 0, gid if gid is not None else 0)
    os.chmod(path, mode)


def _write(path: str, text: str, mode: int, gid: int | None) -> None:
    """Whole file or none: a new file made by us (never a link), owner and mode set before the rename."""
    tmp = path + ".new"
    try:
        os.unlink(tmp)
    except FileNotFoundError:
        pass
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        if os.geteuid() == 0:
            os.fchown(fd, 0, gid if gid is not None else 0)
        os.fchmod(fd, mode)
        os.write(fd, text.encode())
        os.fsync(fd)
    finally:
        os.close(fd)
    os.replace(tmp, path)


def _read(path: str) -> dict[str, Any] | None:
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError:
        return None
    try:
        with os.fdopen(fd) as file:
            data = json.loads(file.read(65536))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _remove(path: str) -> None:
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass


class _Lock:
    def __enter__(self) -> "_Lock":
        gid = _screen_gid()
        _mkdir(state_dir(), 0o700, None)
        _mkdir(run_dir(), 0o750, gid)
        _mkdir(status_dir(), 0o755, None)
        self._fd = os.open(os.path.join(state_dir(), "lock"), os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        fcntl.flock(self._fd, fcntl.LOCK_EX)
        return self

    def __exit__(self, *_: object) -> None:
        os.close(self._fd)  # Closing drops the lock


# Budget: what a wrong guess costs, kept across requests, expiry and boots

def _read_budget(path: str) -> tuple[dict[str, Any] | None, bool]:
    """(data, damaged). Damaged is a link in the file's place or text that does not parse: tampering or a broken
    write, never a way to forget. A read that fails (EIO) says nothing about the file: it is refused, and
    nothing is written."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    except FileNotFoundError:
        return (None, False)
    except OSError as ex:
        if ex.errno == errno.ELOOP:
            return (None, True)
        raise Refused("The wait file could not be read: try again in a moment") from None
    try:
        with os.fdopen(fd) as file:
            data = json.loads(file.read(65536))
    except ValueError:
        return (None, True)
    except OSError as ex:
        if ex.errno == errno.EISDIR:
            return (None, True)
        raise Refused("The wait file could not be read: try again in a moment") from None
    return (data, False) if isinstance(data, dict) else (None, True)


SAVE_EVERY = 60  # A look during a wait saves the time left only when this many seconds went by (flash wear)


def _budget(always: bool = False) -> dict[str, Any]:
    """The budget as it stands now. Always: the timer's look, which saves the time left whatever the change."""
    path = os.path.join(state_dir(), "budget.json")
    (data, damaged) = _read_budget(path)
    if damaged:
        # Damaged or replaced: not a way to forget the wrong codes. Lock, as after too many burns.
        data = {"wrong": 0, "burns": LOCK_BURNS, "until": _now() + LOCK_WAIT, "span": LOCK_WAIT, "boot_id": _boot_id()}
        _save_budget(data)  # Kept, or the lock would slide forward at every look
    data = data or {}
    out: dict[str, Any] = {"wrong": 0, "burns": 0, "until": 0.0, "span": 0.0, "boot_id": ""}
    for key in ("wrong", "burns"):
        if isinstance(data.get(key), int) and 0 <= data[key] < 10**6:
            out[key] = data[key]
    for key in ("until", "span"):
        if isinstance(data.get(key), (int, float)) and 0 <= data[key] < 10**9:
            out[key] = float(data[key])
    if isinstance(data.get("boot_id"), str):
        out["boot_id"] = data["boot_id"]
    if out["boot_id"] != _boot_id():
        if out["span"] > 0:
            # First look after a reboot: the wait goes on from the time that was left at the last look
            # (never less than what was really left), and is kept from now on
            out["until"] = _now() + out["span"]
            out["boot_id"] = _boot_id()
            _save_budget(out)
    elif out["until"] > 0 or out["span"] > 0:
        left = out["until"] - _now()
        if left <= 0:
            # Served: it must not come back at a reboot. After the day's wait the next burn costs an hour
            (out["until"], out["span"]) = (0.0, 0.0)
            if out["burns"] >= LOCK_BURNS:
                out["burns"] = LOCK_BURNS - 2  # The next burn is the ninth: one hour
            _keep_budget(out)
        elif out["span"] - left >= (0 if always else SAVE_EVERY):
            out["span"] = left  # The time left, for a reboot to resume
            _keep_budget(out)
    return out


def _keep_budget(budget: dict[str, Any]) -> None:
    """A save made only to tidy up at a look: when it fails, the look still answers."""
    try:
        _save_budget(budget)
    except OSError:
        pass


def _save_budget(budget: dict[str, Any]) -> None:
    _write(os.path.join(state_dir(), "budget.json"), json.dumps(budget) + "\n", 0o600, None)


def _wait_left(budget: dict[str, Any]) -> float:
    """Seconds still to wait. After a reboot the clock restarted, so the time left at the last look goes on:
    a reboot never clears a wait."""
    if budget["boot_id"] == _boot_id():
        return max(0.0, budget["until"] - _now())
    return budget["span"]


def _block(budget: dict[str, Any], seconds: float) -> None:
    left = max(_wait_left(budget), float(seconds))
    budget["until"] = _now() + left
    budget["span"] = left
    budget["boot_id"] = _boot_id()


def _burn_wait(burns: int) -> int:
    if burns >= LOCK_BURNS:
        return LOCK_WAIT
    return min(BURN_WAIT_MAX, BURN_WAIT * 2 ** (burns - 1))


def clean_comment(comment: str) -> str:
    """What may be shown of a key's comment: letters, digits and @ . _ - and space, anything else as ?, and at most 64
    characters (the last three dots when it was cut)."""
    text = re.sub(r"[^A-Za-z0-9@._ -]", "?", comment)
    return text if len(text) <= 64 else text[:61] + "..."


# Subject: what the person is asked to approve, computed by the caller (and again by root at confirm)

def _subject(kind: str, info: dict[str, Any]) -> tuple[dict[str, Any], str]:
    if kind == "ssh-key":
        (fp, comment) = (info.get("fingerprint"), info.get("comment", ""))
        if not (isinstance(fp, str) and _FINGERPRINT.fullmatch(fp)):
            raise Refused("The fingerprint must be SHA256: and 43 base64 characters")
        if not (isinstance(comment, str) and _COMMENT.fullmatch(comment)):
            raise Refused("The comment must be printable ASCII, up to 100 characters")
        # The whole comment is bound by its hash; the screen and the page show a cleaned one (it may be written by
        # a stranger), which is also what goes in the subject the screen reads.
        shown = clean_comment(comment)
        return ({"fingerprint": fp, "comment": shown, "comment_sha256": hashlib.sha256(comment.encode()).hexdigest()},
                fp + (" " + shown if shown else ""))
    if kind == "install":
        (digest, size) = (info.get("sha256"), info.get("size"))
        if not (isinstance(digest, str) and _SHA256.fullmatch(digest)):
            raise Refused("The sha256 must be 64 lowercase hex digits")
        if isinstance(size, int) and not isinstance(size, bool):
            size = str(size)
        if not (isinstance(size, str) and _SIZE.fullmatch(size)):
            raise Refused("The size must be a positive number of bytes")
        return ({"sha256": digest, "size": int(size)}, f"sha256 {digest[:16]}, {size} bytes")
    if kind in ("serial", "media"):
        on = info.get("on")
        if not isinstance(on, bool):
            raise Refused("on must be true or false")
        name = "Serial console over USB" if kind == "serial" else "Virtual media over USB"
        return ({"on": on}, f"{name}: turn {'on' if on else 'off'}")
    raise Refused("The kind must be ssh-key, install, serial or media")


# Status

def _publish(doc: dict[str, Any]) -> None:
    _write(os.path.join(status_dir(), "status.json"), json.dumps(doc) + "\n", 0o644, None)


def _public(req: dict[str, Any], state: str, previous: dict[str, Any] | None = None) -> dict[str, Any]:
    left = max(0, math.ceil(req["expires_at"] - _now())) if state == "waiting" else 0
    doc: dict[str, Any] = {
        "id": req["id"], "kind": req["kind"], "what": req["what"], "subject": req["subject"],
        "state": state, "tries_left": req["tries"] if state == "waiting" else 0,
        "expires_in": left, "expires_at": req["expires_at"], "boot_id": _boot_id(),
    }
    if state == "waiting":
        doc.update(_presses(req))
    if previous:
        doc["previous"] = previous
    return doc


def _current() -> dict[str, Any] | None:
    req = _read(os.path.join(run_dir(), "request.json"))
    if not req:
        return None
    ok = (
        isinstance(req.get("id"), str) and _ID.fullmatch(req["id"])
        and req.get("kind") in KINDS and isinstance(req.get("what"), str)
        and isinstance(req.get("subject"), dict) and isinstance(req.get("code"), str)
        and _CODE.fullmatch(req["code"]) and isinstance(req.get("expires_at"), (int, float))
        and isinstance(req.get("tries"), int) and req["tries"] > 0
        and ("presses" not in req or (
            isinstance(req["presses"], list) and len(req["presses"]) == 2 and all(type(n) is int for n in req["presses"])
            and type(req.get("step")) is int and 0 <= req["step"] <= 2))
    )
    return req if ok else None


def _end(req: dict[str, Any], state: str) -> None:
    """The request is over: the code goes away and the pages are told how it ended."""
    _remove(os.path.join(run_dir(), "request.json"))
    previous = (_read(os.path.join(status_dir(), "status.json")) or {}).get("previous")
    _publish(_public(req, state, previous))


def _sweep() -> dict[str, Any] | None:
    """The live request, after dropping one that expired (or a damaged file). Run first in every call."""
    path = os.path.join(run_dir(), "request.json")
    req = _current()
    if req is None:
        if os.path.lexists(path):
            _remove(path)
        if (_read(os.path.join(status_dir(), "status.json")) or {}).get("state") == "waiting":
            _publish({"state": "none"})  # The file went away under us
        return None
    if _now() >= req["expires_at"]:
        _end(req, "expired")
        return None
    return req


def status() -> dict[str, Any]:
    """The pages' view: no code. state is waiting, expired, refused, cancelled, replaced, burnt,
    miscounted, done or none."""
    with _Lock():
        req = _sweep()
        doc = _read(os.path.join(status_dir(), "status.json")) or {"state": "none"}
        if req and doc.get("id") != req["id"]:
            doc = _public(req, "waiting")
        doc.pop("code", None)
        doc.pop("boot_id", None)
        if doc.get("state") == "waiting":
            doc["expires_in"] = max(0, math.ceil(doc["expires_at"] - _now()))
        doc["wait"] = math.ceil(_wait_left(_budget()))
        return doc


# Operations

def request(kind: str, info: dict[str, Any]) -> dict[str, Any]:
    (subject, what) = _subject(kind, info)
    with _Lock():
        old = _sweep()
        budget = _budget()
        left = _wait_left(budget)
        if left > 0:
            raise Refused(f"Too many tries or requests: wait {math.ceil(left)} seconds", "waiting")
        code = f"{secrets.randbelow(10**6):06d}"
        req = {
            "id": secrets.token_hex(8), "kind": kind, "what": what, "subject": subject, "code": code,
            "expires_at": _now() + LIFETIME, "tries": TRIES - budget["wrong"] % TRIES,
        }
        if by_button():
            req["presses"] = [PRESS_MIN + secrets.randbelow(PRESS_MAX - PRESS_MIN + 1) for _ in range(2)]
            req["step"] = 0
        previous = {"id": old["id"], "state": "replaced"} if old else None
        _block(budget, MIN_INTERVAL)
        _save_budget(budget)
        _write(os.path.join(run_dir(), "request.json"), json.dumps(req) + "\n", 0o640, _screen_gid())
        _publish(_public(req, "waiting", previous))
    return {"id": req["id"], "kind": kind, "what": what, "expires_in": LIFETIME, **_presses(req)}


def refuse(req_id: str) -> dict[str, Any]:
    """The person says no on the front screen, to the request the screen shows (its id). The next request waits a
    little. Another id is not the one shown: refused, and nothing changes."""
    if not (isinstance(req_id, str) and _ID.fullmatch(req_id)):
        raise Refused("The request id is not valid", "malformed")
    with _Lock():
        req = _sweep()
        if req and req["id"] != req_id:
            raise Refused("That is not the request on the screen", "mismatch")
        if req:
            budget = _budget()
            _block(budget, REFUSE_PAUSE)
            _save_budget(budget)
            _end(req, "refused")
    return {"state": "refused", "id": req["id"]} if req else {"state": "none"}


def cancel(kind: str, req_id: str) -> bool:
    """The page that asked drops its own request (its Cancel button). Nobody refused, so no pause follows.
    False when that request is not the live one (it ended, or another replaced it)."""
    with _Lock():
        req = _sweep()
        if req is None or req["id"] != req_id or req["kind"] != kind:
            return False
        _end(req, "cancelled")
    return True


def _asked_for(kind: str, want: dict[str, Any], req_id: str) -> dict[str, Any]:
    """The live request, when it is this very one; else Refused with how that one ended."""
    req = _sweep()
    if req is None or req["id"] != req_id:
        doc = _read(os.path.join(status_dir(), "status.json")) or {}
        reason = "none"
        if doc.get("id") == req_id and doc.get("state") in ("expired", "refused", "burnt", "miscounted", "done"):
            reason = doc["state"]
        elif req_id in ((doc.get("previous") or {}).get("id"),):
            reason = "replaced"
        raise Refused({
            "none": "There is no such request: ask again",
            "expired": "The request expired: ask again",
            "refused": "The request was refused on the screen",
            "burnt": "The request is spent after wrong codes: wait, then ask again",
            "miscounted": "The button was pressed another number of times: ask again",
            "done": "The request was already used",
            "replaced": "A newer request replaced this one",
        }[reason], reason)
    if req["kind"] != kind or req["subject"] != want:
        raise Refused("This is not what the screen is showing", "mismatch")
    return req


def press(count: int) -> str:
    """The button's daemon counted a burst while a request waits for presses. The right number takes the request a
    step further (next, then approved); another one ends it, as a refusal does. "none": nothing waits for presses.
    Root without sudo only: the service that asks must not be able to answer."""
    if not is_root_direct():
        raise Refused("press is for root, directly", "invalid")
    with _Lock():
        req = _sweep()
        if req is None or "presses" not in req or req["step"] >= len(req["presses"]):
            return "none"
        if count != req["presses"][req["step"]]:
            budget = _budget()
            _block(budget, REFUSE_PAUSE)
            _save_budget(budget)
            _end(req, "miscounted")
            return "miscounted"
        req["step"] += 1
        _write(os.path.join(run_dir(), "request.json"), json.dumps(req) + "\n", 0o640, _screen_gid())
        _publish(_public(req, "waiting", (_read(os.path.join(status_dir(), "status.json")) or {}).get("previous")))
        return "approved" if req["step"] >= len(req["presses"]) else "next"


def confirm_pressed(kind: str, subject: dict[str, Any], req_id: str) -> bool:
    """As confirm, for a request the reset button approved: True once, and the request is gone."""
    (want, _) = _subject(kind, subject)
    if not (isinstance(req_id, str) and _ID.fullmatch(req_id)):
        raise Refused("The request id is not valid", "malformed")
    with _signals_blocked(), _Lock():
        req = _asked_for(kind, want, req_id)
        if "presses" not in req or req["step"] < len(req["presses"]):
            raise Refused("The button was not pressed yet", "unpressed")
        _end(req, "done")
    return True


def confirm(kind: str, subject: dict[str, Any], req_id: str, code: str) -> bool:
    """True once, when the code is right for this very request; the request is gone before this returns, so
    a second call cannot reuse it. Anything else raises Refused with the reason."""
    (want, _) = _subject(kind, subject)
    if not (isinstance(req_id, str) and _ID.fullmatch(req_id)):
        raise Refused("The request id is not valid", "malformed")
    if not (isinstance(code, str) and _CODE.fullmatch(code)):
        raise Refused("The code is six digits", "malformed")
    with _signals_blocked(), _Lock():
        req = _asked_for(kind, want, req_id)
        if "presses" in req:
            raise Refused("This device takes presses of its reset button, not a code", "mismatch")
        # The guess is paid for before the code is looked at: the decremented request (or, on the last try, the
        # burn and its wait) is written first, together with the budget, and only then compared. A process killed
        # anywhere has then either spent the try or never learned anything. The budget is the truth for the tries.
        budget = _budget()
        before = dict(budget)
        req["tries"] = min(req["tries"], TRIES - budget["wrong"] % TRIES)
        budget["wrong"] += 1
        req["tries"] -= 1
        path = os.path.join(run_dir(), "request.json")
        last = req["tries"] <= 0
        try:
            if last:
                budget["burns"] += 1
                _block(budget, _burn_wait(budget["burns"]))
                _remove(path)  # First: removing needs no space, so a full disk cannot keep a spent request alive
                _save_budget(budget)
            else:
                _save_budget(budget)
                _write(path, json.dumps(req) + "\n", 0o640, _screen_gid())
        except OSError:
            _remove(path)
            raise Refused("The count could not be saved, so the code was not checked: this request is closed", "burnt") from None
        if hmac.compare_digest(code.encode(), req["code"].encode()):
            try:  # The right code: the guess costs nothing and the burn, if it was the last try, is undone
                _save_budget({**before, "wrong": 0, "burns": 0})
            except OSError:
                pass  # The count stays; the code is spent either way
            _end(req, "done")
            return True
        if last:
            _end(req, "burnt")
            raise Refused("Wrong code: no tries left, this request is spent", "burnt")
        try:
            _publish(_public(req, "waiting", (_read(os.path.join(status_dir(), "status.json")) or {}).get("previous")))
        except OSError:
            pass  # The page reads the tries from the request's own file at the next look
        raise Refused(f"Wrong code: {req['tries']} tries left", "wrong")


def tick() -> None:
    """The timer's look at the budget, so the time left of a wait is on disk at least every few minutes (a reboot
    resumes from it). Root typing or running it (no sudo): the pages and the screen never get to call it."""
    if not is_root_direct():
        raise Refused("tick is for root, directly", "invalid")
    with _Lock():
        _budget(always=True)


def reset() -> None:
    """Forget the wrong codes and every wait. Root typing it (SSH, console) only: never through sudo."""
    if not is_root_direct():
        raise Refused("reset is for root, directly", "invalid")
    with _Lock():
        _save_budget({"wrong": 0, "burns": 0, "until": 0.0, "span": 0.0, "boot_id": ""})


def reset_web() -> None:
    """Web access is being reset: drop the live request (and tell the pages) and delete the budget, so no wrong
    code or wait follows the owner into the first setup. Root typing it, or the web reset: never through sudo."""
    if not is_root_direct():
        raise Refused("reset-web is for root, directly", "invalid")
    with _Lock():
        _remove(os.path.join(run_dir(), "request.json"))
        _publish({"state": "none"})
        _remove(os.path.join(state_dir(), "budget.json"))
