"""The colorimetry route: the kernel's word, the long poll, the cap, and a file that is not there."""

import asyncio
import os
import sys
import tempfile
import types
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


class _Routes(list):
    def get(self, path):  # type: ignore[no-untyped-def]
        return lambda f: (self.append(("GET", path, f)), f)[1]


class _App:
    def __init__(self) -> None:
        self.routes: list = []
        self.on_startup: list = []
        self.on_cleanup: list = []

    def add_routes(self, routes: list) -> None:
        self.routes += routes


web = types.SimpleNamespace(
    RouteTableDef=_Routes, Application=_App, Request=object, Response=dict,
    json_response=(lambda data, status=200: {"status": status, "data": data}),
)
sys.modules.setdefault("aiohttp", types.SimpleNamespace(web=web))  # type: ignore[arg-type]

from rm10extras import colorimetry  # noqa: E402
from rm10extras.errors import BadRequest  # noqa: E402


class _Transport:
    def __init__(self, closing: bool = False) -> None:
        self.closing = closing

    def is_closing(self) -> bool:
        return self.closing


class ColorimetryTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "colorimetry")

    def put(self, word: str) -> None:
        with open(self.path, "w") as file:
            file.write(word + "\n")

    def test_words_and_hdr(self) -> None:
        for word, hdr in [("bt2020", True), ("bt709", False), ("bt601", False), ("srgb", False), ("unknown", None)]:
            self.put(word)
            self.assertEqual(colorimetry.Colorimetry(self.path).answer_now(), {"word": word, "hdr": hdr})

    def test_missing_file_is_unknown_and_never_waits(self) -> None:
        col = colorimetry.Colorimetry(os.path.join(self.tmp.name, "none"))
        self.assertEqual(col.answer_now(), {"word": "unknown", "hdr": None})
        started = asyncio.run(self._timed(col.wait("unknown")))
        self.assertEqual(started[0], {"word": "unknown", "hdr": None})
        self.assertLess(started[1], 1.0)

    def test_a_word_outside_the_five_reads_as_unknown(self) -> None:
        self.put("../../etc/passwd")
        self.assertEqual(colorimetry.Colorimetry(self.path).answer_now()["word"], "unknown")

    @staticmethod
    async def _timed(coro):  # type: ignore[no-untyped-def]
        loop = asyncio.get_running_loop()
        t0 = loop.time()
        return await coro, loop.time() - t0

    def test_long_poll_answers_at_once_when_the_word_differs(self) -> None:
        self.put("bt2020")
        col = colorimetry.Colorimetry(self.path)
        got = asyncio.run(col.wait("bt709"))
        self.assertEqual(got, {"word": "bt2020", "hdr": True})

    def test_long_poll_wakes_on_a_change(self) -> None:
        self.put("bt709")

        async def run() -> dict:
            col = colorimetry.Colorimetry(self.path, poll_seconds=0.05)
            col.start(asyncio.get_running_loop())
            self.addCleanup(col.stop)
            task = asyncio.ensure_future(col.wait("bt709"))
            await asyncio.sleep(0.1)
            self.assertFalse(task.done())
            self.put("bt2020")
            return await asyncio.wait_for(task, 3)

        self.assertEqual(asyncio.run(run()), {"word": "bt2020", "hdr": True})

    def test_long_poll_times_out_with_the_same_word(self) -> None:
        self.put("bt709")
        col = colorimetry.Colorimetry(self.path, wait_seconds=0.1)
        self.assertEqual(asyncio.run(col.wait("bt709")), {"word": "bt709", "hdr": False})

    def test_one_watcher_thread_for_many_waiters(self) -> None:
        self.put("bt709")

        async def run() -> int:
            col = colorimetry.Colorimetry(self.path, poll_seconds=0.05)
            col.start(asyncio.get_running_loop())
            self.addCleanup(col.stop)
            col.start(asyncio.get_running_loop())
            tasks = [asyncio.ensure_future(col.wait("bt709")) for _ in range(5)]
            await asyncio.sleep(0.1)
            self.put("srgb")
            await asyncio.wait_for(asyncio.gather(*tasks), 3)
            return col.threads_started

        self.assertEqual(asyncio.run(run()), 1)

    def test_too_many_waiters_get_429(self) -> None:
        self.put("bt709")

        async def run() -> list:
            col = colorimetry.Colorimetry(self.path, wait_seconds=0.3)
            app = _App()
            colorimetry.setup(app, col)
            handler = [f for _, p, f in app.routes if p == colorimetry.BASE][0]
            req = types.SimpleNamespace(query={"after": "bt709"}, transport=_Transport())
            return await asyncio.gather(*[handler(req) for _ in range(colorimetry.MAX_WAITING + 3)])

        got = asyncio.run(run())
        self.assertEqual(sorted(r["status"] for r in got).count(429), 3)
        self.assertEqual(sum(r["status"] == 200 for r in got), colorimetry.MAX_WAITING)

    def test_an_abandoned_waiter_frees_its_slot(self) -> None:
        self.put("bt709")

        async def run() -> tuple:
            col = colorimetry.Colorimetry(self.path, wait_seconds=30)
            col.start(asyncio.get_running_loop())
            self.addCleanup(col.stop)
            app = _App()
            colorimetry.setup(app, col)
            handler = [f for _, p, f in app.routes if p == colorimetry.BASE][0]
            transport = _Transport()
            task = asyncio.ensure_future(handler(types.SimpleNamespace(query={"after": "bt709"}, transport=transport)))
            await asyncio.sleep(0.1)
            self.assertEqual(col.waiting, 1)
            transport.closing = True  # The browser left; aiohttp does not cancel the handler
            got = await asyncio.wait_for(task, colorimetry.STEP_SECONDS + 2)
            return got, col.waiting, col._wakers

        got, waiting, wakers = asyncio.run(run())
        self.assertEqual(got["status"], 200)
        self.assertEqual((waiting, wakers), (0, []))

    def test_a_cancelled_waiter_frees_its_slot(self) -> None:
        self.put("bt709")

        async def run() -> tuple:
            col = colorimetry.Colorimetry(self.path, wait_seconds=30)
            col.start(asyncio.get_running_loop())
            self.addCleanup(col.stop)
            task = asyncio.ensure_future(col.wait("bt709"))
            await asyncio.sleep(0.1)
            self.assertEqual(col.waiting, 1)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            return col.waiting, col._wakers

        self.assertEqual(asyncio.run(run()), (0, []))

    def test_stop_ends_the_thread_and_a_closed_loop_is_not_an_error(self) -> None:
        self.put("bt709")
        col = colorimetry.Colorimetry(self.path, poll_seconds=30)

        async def run() -> None:
            col.start(asyncio.get_running_loop())

        asyncio.run(run())  # The loop is closed now
        thread = col._thread
        self.assertIsNotNone(thread)
        col.stop()
        self.assertFalse(thread.is_alive())  # type: ignore[union-attr]
        self.assertEqual(col._stop_w, -1)  # Closed once, after the join
        col.stop()  # Twice is fine

    def test_the_app_cleanup_stops_the_watcher(self) -> None:
        self.put("bt709")
        col = colorimetry.Colorimetry(self.path, poll_seconds=30)
        app = _App()
        colorimetry.setup(app, col)

        async def run() -> None:
            col.start(asyncio.get_running_loop())
            thread = col._thread
            await app.on_cleanup[0](app)
            self.assertFalse(thread.is_alive())  # type: ignore[union-attr]

        asyncio.run(run())

    def test_after_must_be_one_of_the_words(self) -> None:
        self.put("bt709")
        col = colorimetry.Colorimetry(self.path)
        app = _App()
        colorimetry.setup(app, col)
        handler = [f for _, p, f in app.routes if p == colorimetry.BASE][0]
        for bad in ("", "BT709", "../x", "bt709\n", "a" * 500):
            with self.assertRaises(BadRequest):
                asyncio.run(handler(types.SimpleNamespace(query={"after": bad}, transport=_Transport())))
        self.assertEqual(asyncio.run(handler(types.SimpleNamespace(query={}, transport=_Transport())))["data"], {"word": "bt709", "hdr": False})


if __name__ == "__main__":
    unittest.main()
