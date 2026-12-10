"""Errors the HTTP layer turns into answers, its same-origin check, and the sudo call to the root helpers."""

import asyncio
from collections.abc import Mapping


class BadRequest(Exception):
    pass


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


async def run_helper(path: str, *args: str) -> None:
    """A helper exits 2 with one line when it refuses a value; that line goes back to the page."""
    proc = await asyncio.create_subprocess_exec(
        "sudo", "-n", path, *args,
        stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE,
    )
    (_, err) = await proc.communicate()
    text = err.decode("utf-8", "replace").strip().splitlines()
    if proc.returncode == 2:
        raise BadRequest(text[-1] if text else "Refused")
    if proc.returncode != 0:
        raise HelperError(text[-1] if text else f"The helper failed ({proc.returncode})")
