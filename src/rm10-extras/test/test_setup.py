"""First password: the setup code's guess limit. Wrong guesses never burn the code the owner reads off the
screen; they make everybody wait, longer each time, until the right code comes."""

import asyncio
import os
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

if "aiohttp" not in sys.modules:
    sys.modules["aiohttp"] = types.SimpleNamespace(web=types.SimpleNamespace(  # type: ignore[assignment]
        RouteTableDef=list, Application=object, Request=object, Response=dict,
    ))

from rm10extras import setup  # noqa: E402
from rm10extras.errors import BadRequest  # noqa: E402


class _Proc:
    returncode = 0

    async def communicate(self, _: bytes = b"") -> tuple[bytes, bytes]:
        return (b"", b"")


async def _helper(*_: object, **__: object) -> _Proc:
    return _Proc()


class SetupCodeTest(unittest.TestCase):
    def setUp(self) -> None:
        self.now = 1000.0
        clock = mock.patch.object(setup.time, "monotonic", lambda: self.now)
        clock.start()
        self.addCleanup(clock.stop)
        # A long-lived code, so that the tests can sit out the waits.
        life = mock.patch.object(setup, "CODE_SECONDS", 10 ** 6)
        life.start()
        self.addCleanup(life.stop)
        spawn = mock.patch("asyncio.create_subprocess_exec", _helper)
        spawn.start()
        self.addCleanup(spawn.stop)
        self.s = setup.Setup(None)
        self.s._Setup__needed = True  # type: ignore[attr-defined]
        asyncio.run(self.s.make_code())
        self.code = self.s.shown()["code"]
        self.assertEqual(len(self.code), 6)
        self.wrong = "000000" if self.code != "000000" else "111111"

    def guess(self, code: str) -> str:
        try:
            asyncio.run(self.s.create(code, "a-long-enough-password", ""))
        except BadRequest as ex:
            return str(ex)
        return ""

    def test_wrong_guesses_keep_the_code(self) -> None:
        for _ in range(setup.FREE_TRIES + 3):
            self.guess(self.wrong)
            self.now += setup.MAX_WAIT_SECONDS + 1
        self.assertEqual(self.s.shown()["code"], self.code)
        self.assertEqual(self.guess(self.code), "")

    def test_free_tries_then_growing_wait(self) -> None:
        for left in range(setup.FREE_TRIES - 1, -1, -1):
            self.assertIn(f"{left} tries", self.guess(self.wrong))
        waits = []
        for _ in range(7):
            now = self.now
            msg = self.guess(self.wrong)  # The guess that makes the wait
            waits.append(int(msg.split("wait ")[1].split(" ")[0]))
            self.assertIn("Too many", self.guess(self.code))  # During it even the right code is not taken
            self.now = now + waits[-1] + 1
        self.assertEqual(waits[:4], [30, 60, 120, 240])
        self.assertEqual(waits[4:], [setup.MAX_WAIT_SECONDS] * 3)

    def test_wait_ends(self) -> None:
        for _ in range(setup.FREE_TRIES + 1):
            self.guess(self.wrong)
        self.assertIn("Too many", self.guess(self.code))
        self.now += setup.FIRST_WAIT_SECONDS + 1
        self.assertEqual(self.guess(self.code), "")

    def test_success_resets_the_wait(self) -> None:
        for _ in range(setup.FREE_TRIES + 2):
            self.guess(self.wrong)
            self.now += setup.MAX_WAIT_SECONDS + 1
        self.assertEqual(self.guess(self.code), "")
        self.assertEqual(self.s._Setup__wrong, 0)  # type: ignore[attr-defined]
        self.assertEqual(self.s._Setup__wait_until, 0.0)  # type: ignore[attr-defined]

    def test_old_misses_are_forgotten(self) -> None:
        for _ in range(setup.FREE_TRIES + 1):
            self.guess(self.wrong)
        self.now += setup.FORGET_SECONDS + 1
        self.assertIn(f"{setup.FREE_TRIES - 1} tries", self.guess(self.wrong))

    def test_new_code_request_keeps_the_current_one(self) -> None:
        self.now += setup.NEW_CODE_SECONDS + 5
        before = self.s.shown()["expires_in"]
        answer = asyncio.run(self.s.make_code())
        self.assertEqual(self.s.shown()["code"], self.code)
        self.assertEqual(answer["expires_in"], before)
        # Wrong guesses do not make a request replace it either.
        for _ in range(setup.FREE_TRIES + 2):
            self.guess(self.wrong)
        self.now += setup.NEW_CODE_SECONDS + 5
        asyncio.run(self.s.make_code())
        self.assertEqual(self.s.shown()["code"], self.code)

    def test_expired_code_asks_for_a_new_one(self) -> None:
        self.now += setup.CODE_SECONDS + 1
        self.assertIn("new one", self.guess(self.code))
        asyncio.run(self.s.make_code())
        self.assertEqual(len(self.s.shown()["code"]), 6)


if __name__ == "__main__":
    unittest.main()
