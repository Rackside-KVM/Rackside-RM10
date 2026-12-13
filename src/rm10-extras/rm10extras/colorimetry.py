"""The colorimetry the computer says it sends (HDR is BT.2020), from the capture driver's sysfs file.

  GET /api/extras/hdmi/colorimetry              {"word": "bt2020"|"bt709"|"bt601"|"srgb"|"unknown", "hdr": true|false|null}
  GET /api/extras/hdmi/colorimetry?after=<word> the same, but waits up to 25 s for a word other than <word>

The file holds one word and its read does no I2C. The driver announces a change with sysfs_notify, which
poll() reports as POLLPRI | POLLERR after a lseek(0) and a re-read. One thread does that for all the waiting
requests (never one per client); at most MAX_WAITING requests wait, the next ones get 429. The request names
no file: `after` must be one of the five words. Without the file (an older kernel) the word is "unknown",
hdr is null and nothing waits.
"""

import asyncio
import logging
import os
import select
import threading
from collections.abc import Callable

from aiohttp import web

from .errors import BadRequest

BASE = "/api/extras/hdmi/colorimetry"
PATH = "/sys/bus/i2c/devices/1-002b/colorimetry"
WORDS = ("bt2020", "bt709", "bt601", "srgb", "unknown")
MAX_WAITING = 16
WAIT_SECONDS = 25.0
STEP_SECONDS = 1.0  # How often a waiting request looks at its connection
POLL_SECONDS = 10.0  # The thread also looks again this often, in case a notice was missed


def _answer(word: str) -> dict:
    return {"word": word, "hdr": None if word == "unknown" else word == "bt2020"}


def _read(path: str) -> (str | None):
    """The word, "unknown" for anything else; None when the file cannot be read."""
    try:
        with open(path) as file:
            word = file.read(32).strip()
    except OSError:
        return None
    return word if word in WORDS else "unknown"


class Colorimetry:
    def __init__(self, path: str = PATH, wait_seconds: float = WAIT_SECONDS,
                 poll_seconds: float = POLL_SECONDS) -> None:
        self.path = path
        self.wait_seconds = wait_seconds
        self.poll_seconds = poll_seconds
        self.threads_started = 0
        self.waiting = 0
        self._loop: (asyncio.AbstractEventLoop | None) = None
        self._wakers: list[asyncio.Future] = []
        self._thread: (threading.Thread | None) = None
        self._stop_r = self._stop_w = -1

    def answer_now(self) -> dict:
        return _answer(_read(self.path) or "unknown")

    def start(self, loop: asyncio.AbstractEventLoop) -> None:
        """The one watcher thread, if the file is there; later calls do nothing."""
        if self._thread is not None:
            return
        try:
            fd = os.open(self.path, os.O_RDONLY)
        except OSError as ex:
            if os.path.exists(self.path):
                logging.warning("colorimetry: cannot watch %s: %s", self.path, ex)
            return
        self._loop = loop
        if self._stop_w >= 0:  # A watcher that ended by itself left its end
            os.close(self._stop_w)
        self._stop_r, self._stop_w = os.pipe()
        self._thread = threading.Thread(target=self._watch, args=(fd,), name="colorimetry", daemon=True)
        self.threads_started += 1
        self._thread.start()

    def stop(self) -> None:
        """Ends the watcher thread and waits for it."""
        thread = self._thread
        if thread is not None:
            os.write(self._stop_w, b"x")
            thread.join(5)
        if self._stop_w >= 0 and (thread is None or not thread.is_alive()):
            os.close(self._stop_w)  # Here, after the join, so the write above cannot hit a closed fd
            self._stop_w = -1

    def _notify(self) -> None:
        try:
            self._loop.call_soon_threadsafe(self._wake)  # type: ignore[union-attr]
        except RuntimeError:  # The loop is closed: nobody is left to wake
            pass

    def _watch(self, fd: int) -> None:
        poller = select.poll()
        poller.register(fd, select.POLLPRI | select.POLLERR)
        poller.register(self._stop_r, select.POLLIN)
        last = None
        try:
            while True:
                os.lseek(fd, 0, os.SEEK_SET)
                word = os.read(fd, 32).decode(errors="replace").strip()
                if word != last:
                    last = word
                    self._notify()
                if any(f == self._stop_r for f, _ in poller.poll(self.poll_seconds * 1000)):
                    return
        except OSError as ex:
            logging.warning("colorimetry: watch of %s stopped: %s", self.path, ex)
        finally:
            os.close(fd)
            os.close(self._stop_r)
            self._thread = None
            self._notify()  # Waiters see no watcher and answer

    def _wake(self) -> None:
        wakers, self._wakers = self._wakers, []
        for waker in wakers:
            if not waker.done():
                waker.set_result(None)

    async def wait(self, after: str, alive: (Callable[[], bool] | None) = None) -> dict:
        """The answer now if the word is not `after`, else when it changes or after wait_seconds.

        The wait goes in steps of a second so a client that left (alive() false) frees its place: aiohttp
        does not cancel a handler when the connection closes."""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + self.wait_seconds
        self.waiting += 1
        try:
            while True:
                word = _read(self.path)
                if word is None:  # No file: nothing will change
                    return _answer("unknown")
                if word != after or self._thread is None:  # No watcher: nothing would wake us
                    return _answer(word)
                left = deadline - loop.time()
                if left <= 0 or (alive is not None and not alive()):
                    return _answer(word)
                waker = loop.create_future()
                self._wakers.append(waker)
                try:
                    await asyncio.wait_for(waker, min(left, STEP_SECONDS))
                except asyncio.TimeoutError:
                    pass
                finally:
                    if waker in self._wakers:
                        self._wakers.remove(waker)
        finally:
            self.waiting -= 1


def _gone(request: web.Request) -> bool:
    transport = request.transport
    return transport is None or transport.is_closing()


def setup(app: web.Application, col: (Colorimetry | None) = None) -> Colorimetry:
    col = col or Colorimetry()
    routes = web.RouteTableDef()

    @routes.get(BASE)
    async def get_word(request: web.Request) -> web.Response:
        after = request.query.get("after")
        if after is None:
            return web.json_response(col.answer_now())
        if after not in WORDS:
            raise BadRequest("after must be one of: " + ", ".join(WORDS))
        if col.waiting >= MAX_WAITING:
            return web.json_response({"error": "Too many waiting requests"}, status=429)
        col.start(asyncio.get_running_loop())
        return web.json_response(await col.wait(after, lambda: not _gone(request)))

    async def on_cleanup(_: web.Application) -> None:
        col.stop()

    app.on_cleanup.append(on_cleanup)
    app.add_routes(routes)
    return col
