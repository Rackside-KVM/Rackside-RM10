"""Errors the HTTP layer turns into answers, and the sudo call to the root helpers."""

import asyncio


class BadRequest(Exception):
    pass


class HelperError(Exception):
    pass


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
