"""What the web pages know of a request for the front screen's code: root's status file (read only, never a
code in it), what `request` printed, and what a refusal by the helpers means. Shared by the Privacy page's SSH
keys and the System page's install."""

import json
import math
import os
import re
import time

from .errors import HelperError

OS_RELEASE = "/usr/lib/os-release"
BUTTON_BOARDS = ("rm1pe",)  # As in helpers/approval_core.py, which decides; here only for what the page shows
APPROVAL_STATUS = "/run/rm10-approval-status/status.json"  # Root writes it, without the code; 0644
ID = re.compile(r"[0-9a-f]{16}")
CODE = re.compile(r"[0-9]{6}")


def by_button() -> bool:
    """This device has no front screen: its reset button approves what is asked."""
    try:
        with open(OS_RELEASE) as file:
            boards = re.findall(r"^BOARD=(.*)$", file.read(65536), re.M)
    except OSError:
        return False
    return boards[:1] != [] and boards[0] in BUTTON_BOARDS


def asked(out: str) -> dict:
    """What `request` printed: the request's id and what is asked; never a code."""
    try:
        doc = json.loads(out)
        out = {key: doc[key] for key in ("id", "kind", "what", "expires_in")}
        if isinstance(doc.get("presses"), dict):  # No front screen: the reset button approves it
            out["presses"] = doc["presses"]
        return out
    except (ValueError, KeyError, TypeError) as ex:
        raise HelperError("The approval request gave no answer") from ex


def boottime() -> float:
    return time.clock_gettime(time.CLOCK_BOOTTIME)


def boot_id() -> str:
    try:
        with open("/proc/sys/kernel/random/boot_id") as file:
            return file.read().strip()
    except OSError:
        return ""


def status() -> dict:
    """The state of the request on the front screen, from root's status file (read only, no code in it)."""
    try:
        fd = os.open(APPROVAL_STATUS, os.O_RDONLY | os.O_NOFOLLOW)
        with os.fdopen(fd) as file:
            doc = json.loads(file.read(65536))
    except (OSError, ValueError):
        return {"state": "none"}
    if not isinstance(doc, dict):
        return {"state": "none"}
    keys = ("state", "tries_left", "expires_in", "id", "kind", "what", "previous", "wait", "presses", "approved")
    out = {key: doc[key] for key in keys if key in doc}
    # The file was written when the request was made: the time left comes from the boot clock, as root counts it
    if out.get("state") == "waiting":
        (at, boot) = (doc.get("expires_at"), doc.get("boot_id"))
        if isinstance(at, (int, float)) and boot == boot_id():
            out["expires_in"] = max(0, math.ceil(at - boottime()))
            if out["expires_in"] == 0:
                (out["state"], out["tries_left"]) = ("expired", 0)
    return out


# The helpers exit 2 with one line; the line says why. In the order they are tried.
_REASONS = (
    ("Wrong code: no tries left", "burnt"),
    ("Wrong code, and the state could not be saved", "burnt"),
    ("The count could not be saved", "burnt"),
    ("Wrong code", "wrong"),
    ("The request is spent after wrong codes", "burnt"),
    ("The request expired", "expired"),
    ("The request was refused", "refused"),
    ("A newer request replaced", "replaced"),
    ("The request was already used", "done"),
    ("The button was pressed another", "miscounted"),
    ("The button was not pressed yet", "unpressed"),
    ("There is no such request", "none"),
    ("There is no image waiting", "none"),
    ("The waiting image is not as it was left", "none"),
    ("Too many tries or requests", "wait"),
    ("This is not what the screen is showing", "mismatch"),
)


def reason_of(message: str) -> str:
    """Why a helper refused a code: wrong (the request lives on), burnt, expired, refused, replaced, done, none
    (nothing waits for it), wait (asked too often), mismatch,
    miscounted, unpressed (the request lives on); "other" is not about the code (the install failed)."""
    for (start, reason) in _REASONS:
        if message.startswith(start):
            return reason
    return "other"
