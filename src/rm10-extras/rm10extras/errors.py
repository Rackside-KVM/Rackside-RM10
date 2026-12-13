"""Errors the HTTP layer turns into answers, its same-origin check, and the sudo call to the root helpers."""

import asyncio
import ipaddress
from collections.abc import Mapping

# Routes nginx serves without the web login: the first password's and the setup by phone's
OPEN_PATHS = ("/api/extras/setup/", "/api/extras/phone/")


class BadRequest(Exception):
    pass


class Conflict(Exception):
    """The state the page acted on is not the state now (another session changed it): answered 409."""


class HelperError(Exception):
    pass


def same_origin(headers: Mapping[str, str]) -> bool:
    """A change sent by this site's own pages: no Origin (the browser did not say), or one whose host and
    port are the ones the browser asked for. nginx passes that as X-Extras-Host ($http_host): its Host
    header carries $host, without the port, so a page on https://kvm:8443 would never match it."""
    origin = headers.get("Origin")
    if origin is None:
        return True
    host = headers.get("X-Extras-Host") or headers.get("Host")
    return host is not None and origin.split("://", 1)[-1] == host


def own_host(host: (str | None), hostname: str) -> bool:
    """The host the browser asked for (X-Extras-Host: Host with its port) is one of the device's own names:
    an IP address, the device's name, or its name.local. A name that points at the device from outside (DNS
    rebinding: a page of another site whose name resolves to the device) is not."""
    if not host or len(host) > 300:
        return False
    host = host.strip().lower()
    if host.startswith("["):
        (inner, closed, rest) = host[1:].partition("]")
        if not closed or (rest and not (rest.startswith(":") and rest[1:].isdigit())):
            return False
        try:
            return ipaddress.ip_address(inner).version == 6 and "%" not in inner
        except ValueError:
            return False
    (name, colon, port) = host.partition(":")
    if colon and not port.isdigit():
        return False
    name = name.rstrip(".")
    try:
        return ipaddress.ip_address(name).version == 4
    except ValueError:
        pass
    own = hostname.strip().lower().rstrip(".")
    return bool(own) and name in (own, f"{own}.local")


def host_refused(path: str, headers: Mapping[str, str], hostname: str) -> bool:
    """Unauthenticated routes answer only to the device's own names (see own_host)."""
    return path.startswith(OPEN_PATHS) and not own_host(headers.get("X-Extras-Host"), hostname)


async def run_helper_out(path: str, *args: str, stdin: (str | None) = None) -> str:
    """run_helper that returns what the helper printed. A secret goes in stdin, not in the arguments: sudo's
    log and the process list keep the arguments."""
    proc = await asyncio.create_subprocess_exec(
        "sudo", "-n", path, *args,
        stdin=asyncio.subprocess.PIPE if stdin is not None else asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
    )
    (out, err) = await proc.communicate(stdin.encode() if stdin is not None else None)
    text = err.decode("utf-8", "replace").strip().splitlines()
    if proc.returncode == 2:
        raise BadRequest(text[-1] if text else "Refused")
    if proc.returncode != 0:
        raise HelperError(text[-1] if text else f"The helper failed ({proc.returncode})")
    return out.decode("utf-8", "replace")


async def run_helper(path: str, *args: str) -> None:
    """A helper exits 2 with one line when it refuses a value; that line goes back to the page."""
    await run_helper_out(path, *args)
