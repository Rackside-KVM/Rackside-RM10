"""First password: the setup code's guess limits. Wrong guesses wait per source (address), never for everybody;
a shared budget of wrong guesses burns the code, and each burn makes the next code come later."""

import asyncio
import json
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

    async def wait(self) -> int:
        return self.returncode

    async def communicate(self, _: bytes = b"") -> tuple[bytes, bytes]:
        return (b"", b"")


async def _helper(*_: object, **__: object) -> _Proc:
    return _Proc()


class _Answers:
    """create_subprocess_exec stand-in: `auth-apply has` answers with the next exit code."""

    def __init__(self, *codes: int) -> None:
        self.codes = list(codes)
        self.calls = 0

    async def __call__(self, *_: object, **__: object) -> "_Proc":
        self.calls += 1
        proc = _Proc()
        proc.returncode = self.codes.pop(0) if self.codes else self.codes_last
        return proc

    codes_last = 0


class NeededTest(unittest.TestCase):
    def test_a_password_set_another_way_ends_the_setup(self) -> None:
        answers = _Answers(1, 1, 0)
        now = [100.0]
        with mock.patch("asyncio.create_subprocess_exec", answers), mock.patch.object(setup.time, "monotonic", lambda: now[0]):
            s = setup.Setup(None)
            self.assertTrue(asyncio.run(s.needed()))
            self.assertTrue(asyncio.run(s.needed()))  # Within 2 s: from the cache
            self.assertEqual(answers.calls, 1)
            now[0] += setup.NO_PASSWORD_CACHE_SECONDS + 0.1
            self.assertTrue(asyncio.run(s.needed()))  # Asked again, not cached for good
            self.assertEqual(answers.calls, 2)
            now[0] += 3
            self.assertFalse(asyncio.run(s.needed()))  # A password appeared over SSH
            self.assertFalse(asyncio.run(s.needed()))  # And it stays so without asking again
        self.assertEqual(answers.calls, 3)

    def test_a_failing_helper_is_an_error(self) -> None:
        with mock.patch("asyncio.create_subprocess_exec", _Answers(5)):
            with self.assertRaises(setup.HelperError):
                asyncio.run(setup.Setup(None).needed())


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
        self.s.needed = mock.AsyncMock(return_value=True)  # type: ignore[method-assign]
        asyncio.run(self.s.make_code())
        self.code = self.s.shown()["code"]
        self.assertEqual(len(self.code), 6)
        self.wrong = "000000" if self.code != "000000" else "111111"

    def guess(self, code: str, source: str = "10.0.0.1") -> str:
        try:
            asyncio.run(self.s.create(code, "a-long-enough-password", "", source))
        except BadRequest as ex:
            return str(ex)
        return ""

    def test_wrong_guesses_keep_the_code(self) -> None:
        for _ in range(setup.FREE_TRIES + 3):
            self.guess(self.wrong)
            self.now += setup.MAX_WAIT_SECONDS + 1
        self.assertEqual(self.s.shown()["code"], self.code)
        self.assertEqual(self.guess(self.code), "")

    @mock.patch.object(setup, "SOURCE_BUDGET_MAX", 100)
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
        # The wait and the count are gone: with a new code (as if the password were unset again) the free tries are back.
        self.now += setup.NEW_CODE_SECONDS + 1
        asyncio.run(self.s.make_code())
        self.assertIn(f"{setup.FREE_TRIES - 1} tries", self.guess(self.wrong))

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

    def burn(self) -> str:
        """CODE_WRONG_MAX wrong guesses, each from another address (so that none is ever in a wait)."""
        msg = ""
        for i in range(setup.CODE_WRONG_MAX):
            msg = self.guess(self.wrong, f"10.1.{i // 200}.{i % 200}")
        return msg

    def new_code(self) -> None:
        asyncio.run(self.s.make_code())
        self.code = self.s.shown()["code"]
        self.wrong = "000000" if self.code != "000000" else "111111"

    def test_other_source_is_not_delayed(self) -> None:
        for _ in range(setup.FREE_TRIES + 1):
            self.guess(self.wrong, "10.0.0.9")
        self.assertIn("Too many", self.guess(self.code, "10.0.0.9"))
        self.assertEqual(self.guess(self.code, "10.0.0.2"), "")

    def test_same_source_waits_and_other_sources_count_apart(self) -> None:
        for _ in range(setup.FREE_TRIES):
            self.guess(self.wrong, "10.0.0.9")
        self.assertIn(f"{setup.FREE_TRIES - 1} tries", self.guess(self.wrong, "10.0.0.2"))
        self.assertIn("wait 30 s", self.guess(self.wrong, "10.0.0.9"))

    def test_slow_attacker_does_not_lock_the_owner(self) -> None:
        for _ in range(setup.FREE_TRIES + 10):
            self.guess(self.wrong, "10.0.0.9")
            self.now += setup.MAX_WAIT_SECONDS + 1
        self.assertEqual(self.guess(self.code, "10.0.0.2"), "")

    def test_cap_burns_the_code(self) -> None:
        for i in range(setup.CODE_WRONG_MAX - 1):
            self.assertNotIn("new one", self.guess(self.wrong, f"10.1.0.{i}"))
        burning = self.guess(self.wrong, "10.1.1.1")
        self.assertIn("new one", burning)
        self.assertNotIn("expired", burning)
        self.assertEqual(self.s.shown()["code"], "")
        for source in ("10.1.1.2", "10.1.0.0"):  # Later guesses get the same text, not "expired"
            self.assertEqual(self.guess(self.code, source), burning)
        self.now += setup.NEW_CODE_SECONDS
        self.new_code()
        self.assertEqual(self.guess(self.code, "10.1.1.2"), "")

    def test_new_codes_after_burns_come_slower_and_success_resets(self) -> None:
        for expected in (60, 120, 240, 480, 960, 1920, 3600, 3600):
            self.burn()
            self.now += expected - 1
            with self.assertRaises(BadRequest) as ctx:
                asyncio.run(self.s.make_code())
            self.assertIn("for a new code", str(ctx.exception))
            self.now += 1
            self.new_code()
        self.assertEqual(self.guess(self.code, "10.9.9.9"), "")
        self.burn()
        self.now += setup.NEW_CODE_SECONDS
        self.new_code()

    def test_source_table_is_bounded(self) -> None:
        with mock.patch.object(setup, "MAX_SOURCES", 4):
            for _ in range(setup.FREE_TRIES + 1):
                self.guess(self.wrong, "10.0.0.9")
            self.assertIn("Too many", self.guess(self.code, "10.0.0.9"))
            for i in range(4):
                self.now += 1
                self.guess(self.wrong, f"10.0.2.{i}")
            self.assertEqual(self.guess(self.code, "10.0.0.9"), "")  # The stalest one was dropped

    def test_budget_is_not_refilled_by_an_expired_code(self) -> None:
        with mock.patch.object(setup, "CODE_SECONDS", 600):
            self.now += 10 ** 6 + 1  # Past the long-lived code of setUp
            self.new_code()  # Not the long-lived one from setUp: this one really expires
            for i in range(setup.CODE_WRONG_MAX - 1):
                self.assertNotIn("new one", self.guess(self.wrong, f"10.3.0.{i}"))
            self.now += 601
            self.assertIn("new one", self.guess(self.code, "10.3.1.1"))  # Expired
            self.new_code()
            self.assertIn("new one", self.guess(self.wrong, "10.3.1.2"))  # The 30th wrong guess burns this one
            self.assertEqual(self.s.shown()["code"], "")
            self.now += setup.NEW_CODE_SECONDS - 1
            with self.assertRaises(BadRequest):
                asyncio.run(self.s.make_code())
            self.now += 1
            self.new_code()
            self.assertEqual(self.guess(self.code, "10.3.1.3"), "")

    def test_burning_source_keeps_its_wait(self) -> None:
        for _ in range(7):
            self.guess(self.wrong, "10.0.0.9")
            self.now += setup.MAX_WAIT_SECONDS + 1
        for i in range(setup.CODE_WRONG_MAX - 8):
            self.guess(self.wrong, f"10.4.0.{i}")
        self.assertIn("new one", self.guess(self.wrong, "10.0.0.9"))  # The burning guess
        self.now += setup.NEW_CODE_SECONDS
        self.new_code()
        self.assertIn("Too many", self.guess(self.code, "10.0.0.9"))
        self.assertEqual(self.guess(self.code, "10.0.0.2"), "")

    def spend(self, source: str, n: int) -> str:
        msg = ""
        for _ in range(n):
            msg = self.guess(self.wrong, source)
            self.now += setup.MAX_WAIT_SECONDS + 1  # Sit out the source's own wait
        return msg

    def test_one_source_cannot_burn_a_code(self) -> None:
        self.spend("10.5.0.1", setup.SOURCE_BUDGET_MAX)
        for _ in range(setup.CODE_WRONG_MAX * 2):
            self.assertIn("from this address", self.guess(self.wrong, "10.5.0.1"))
        self.assertIn("from this address", self.guess(self.code, "10.5.0.1"))  # Refused before comparing
        self.assertEqual(self.s.shown()["code"], self.code)
        self.assertEqual(self.guess(self.code, "10.5.0.2"), "")

    def test_three_sources_can_burn_a_code(self) -> None:
        for i in range(3):
            msg = self.spend(f"10.5.1.{i}", setup.SOURCE_BUDGET_MAX)
        self.assertIn("new one", msg)
        self.assertEqual(self.s.shown()["code"], "")

    def test_source_shares_are_refilled_by_a_burn_and_by_success(self) -> None:
        for i in range(3):
            self.spend(f"10.5.2.{i}", setup.SOURCE_BUDGET_MAX)
        self.now += setup.NEW_CODE_SECONDS
        self.new_code()
        self.assertIn("tries", self.guess(self.wrong, "10.5.2.0"))
        self.spend("10.5.2.0", setup.SOURCE_BUDGET_MAX - 1)
        self.assertIn("from this address", self.guess(self.wrong, "10.5.2.0"))
        self.assertEqual(self.guess(self.code, "10.5.2.1"), "")
        self.now += setup.NEW_CODE_SECONDS
        self.new_code()
        self.assertIn("tries", self.guess(self.wrong, "10.5.2.0"))

    def test_the_guess_that_uses_the_share_says_so(self) -> None:
        msg = self.spend("10.6.0.1", setup.SOURCE_BUDGET_MAX)
        self.assertIn("from this address", msg)
        self.assertIn("min", msg)
        self.assertNotIn("before the next try", msg)

    def test_owner_who_used_the_share_gets_back_in_with_time(self) -> None:
        self.spend("10.6.1.1", setup.SOURCE_BUDGET_MAX)
        self.assertIn("try again in", self.guess(self.code, "10.6.1.1"))  # Even the right code
        self.now += setup.FORGET_SECONDS - 1000
        self.assertIn("try again in", self.guess(self.code, "10.6.1.1"))
        self.now += 1001
        # The shared budget is not given back: 10 + 10 + 10 burns, though the first share is forgotten.
        self.spend("10.6.1.2", setup.SOURCE_BUDGET_MAX)
        self.assertIn("new one", self.spend("10.6.1.3", setup.SOURCE_BUDGET_MAX))
        self.assertEqual(self.s.shown()["code"], "")

    def test_owner_who_used_the_share_can_enter_the_right_code_later(self) -> None:
        self.spend("10.6.2.1", setup.SOURCE_BUDGET_MAX)
        self.now += setup.FORGET_SECONDS + 1
        self.assertEqual(self.guess(self.code, "10.6.2.1"), "")

    def test_post_password_takes_the_source_from_x_real_ip(self) -> None:
        class Routes:
            def __init__(self) -> None:
                self.handlers: dict = {}

            def get(self, path: str):  # type: ignore[no-untyped-def]
                return lambda fn: self.handlers.setdefault(("GET", path), fn)

            def post(self, path: str):  # type: ignore[no-untyped-def]
                return lambda fn: self.handlers.setdefault(("POST", path), fn)

        routes = Routes()
        fake_web = types.SimpleNamespace(RouteTableDef=lambda: routes, json_response=lambda data, status=200: data)
        app = types.SimpleNamespace(add_routes=lambda _: None)

        async def json() -> dict:
            return {"code": "123456", "password": "a-long-enough-password"}

        with mock.patch.object(setup, "web", fake_web):
            s = setup.setup_web(app, None)  # type: ignore[arg-type]
            s.create = mock.AsyncMock()  # type: ignore[method-assign]
            handler = routes.handlers[("POST", f"{setup.BASE}/password")]
            for headers, source in (({"X-Real-IP": "::ffff:10.0.0.7"}, "10.0.0.7"), ({}, setup.UNKNOWN_SOURCE)):
                s.create.reset_mock()
                asyncio.run(handler(types.SimpleNamespace(headers=headers, json=json)))
                s.create.assert_awaited_once_with("123456", "a-long-enough-password", "", source)

    def test_source_comes_from_x_real_ip(self) -> None:
        self.assertEqual(setup.source_of_request({"X-Real-IP": "::ffff:10.0.0.7"}), "10.0.0.7")
        self.assertEqual(setup.source_of_request({}), setup.UNKNOWN_SOURCE)
        self.assertEqual(setup.source_of_request({"X-Forwarded-For": "10.0.0.7"}), setup.UNKNOWN_SOURCE)

    def test_source_of(self) -> None:
        unknown = setup.UNKNOWN_SOURCE
        for raw in (None, "", "  ", "garbage", "1.2.3", "1.2.3.4, 5.6.7.8", "999.1.1.1"):
            self.assertEqual(setup.source_of(raw), unknown, raw)
        self.assertEqual(setup.source_of("192.168.1.5"), "192.168.1.5")
        self.assertEqual(setup.source_of(" 192.168.1.5 "), "192.168.1.5")
        self.assertEqual(setup.source_of("2001:0db8:0:0:0:0:0:1"), "2001:db8::1")
        self.assertNotEqual(setup.source_of("2001:db8::1"), setup.source_of("2001:db8::2"))  # Full address, no /64
        self.assertEqual(setup.source_of("::ffff:192.168.1.5"), "192.168.1.5")
        self.assertEqual(setup.source_of("::ffff:c0a8:105"), "192.168.1.5")


class _Helper:
    """create_subprocess_exec stand-in that answers each auth-apply command from a table and notes the stdin."""

    def __init__(self, **answers: tuple[int, str, str]) -> None:
        self.answers = answers
        self.calls: list[tuple[str, bytes]] = []

    async def __call__(self, *argv: object, **_: object) -> "_Proc":
        helper = self
        command = str(argv[3])
        (code, out, err) = self.answers.get(command, (0, "", ""))

        class Proc(_Proc):
            returncode = code

            async def communicate(self, data: bytes = b"") -> tuple[bytes, bytes]:
                helper.calls.append((command, data or b""))
                return (out.encode(), err.encode())

        return Proc()


class ButtonClaimTest(unittest.TestCase):
    def setUp(self) -> None:
        self.now = 1000.0
        clock = mock.patch.object(setup.time, "monotonic", lambda: self.now)
        clock.start()
        self.addCleanup(clock.stop)
        self.s = setup.Setup(None)
        self.s.needed = mock.AsyncMock(return_value=True)  # type: ignore[method-assign]

    def run_with(self, helper: _Helper, coro):  # type: ignore[no-untyped-def]
        with mock.patch("asyncio.create_subprocess_exec", helper):
            return asyncio.run(coro)

    WINDOW = (0, '{"state":"unknown","window":540}', "")
    CLAIM = (0, '{"token":"' + "t" * 43 + '","n":3,"expires_in":120}', "")

    def test_the_window_is_in_the_state_as_seconds_left(self) -> None:
        helper = _Helper(**{"claim-state": self.WINDOW})
        self.assertEqual(self.run_with(helper, self.s.window()), 540)
        self.now += 1
        self.assertEqual(self.run_with(helper, self.s.window()), 539)  # Read 1 s ago: counted down, not read again
        self.assertEqual(len(helper.calls), 1)
        self.now += 5
        helper.answers = {"claim-state": (0, '{"state":"unknown","window":0}', "")}
        self.assertEqual(self.run_with(helper, self.s.window()), 0)

    def test_a_helper_that_fails_means_no_window(self) -> None:
        self.assertEqual(self.run_with(_Helper(**{"claim-state": (1, "", "boom")}), self.s.window()), 0)
        self.assertEqual(self.run_with(_Helper(**{"claim-state": (0, "not json", "")}), self.s.window()), 0)

    def test_a_claim_gives_the_token_and_the_number(self) -> None:
        helper = _Helper(**{"claim-state": self.WINDOW, "claim": self.CLAIM})
        self.assertEqual(self.run_with(helper, self.s.claim()), {"token": "t" * 43, "n": 3, "expires_in": 120, "grace": 0})

    def test_a_claim_without_a_window_is_a_conflict(self) -> None:
        helper = _Helper(**{"claim-state": (0, '{"state":"unknown","window":0}', "")})
        with self.assertRaises(setup.Refused):
            self.run_with(helper, self.s.claim())
        self.assertNotIn("claim", [c for (c, _) in helper.calls])  # The helper was not even asked

    def test_a_claim_with_a_password_is_a_conflict(self) -> None:
        self.s.needed = mock.AsyncMock(return_value=False)  # type: ignore[method-assign]
        with self.assertRaises(setup.Refused):
            self.run_with(_Helper(), self.s.claim())

    def test_the_helper_refusing_at_the_cap_is_a_429_and_a_closed_window_a_409(self) -> None:
        full = _Helper(**{"claim-state": self.WINDOW, "claim": (2, "", "Too many browsers are asking")})
        with self.assertRaises(setup.Limited):
            self.run_with(full, self.s.claim())
        self.now += 5
        closed = _Helper(**{"claim-state": (0, '{"state":"unknown","window":0}', ""), "claim": (2, "", "no")})
        self.s = setup.Setup(None)
        self.s.needed = mock.AsyncMock(return_value=True)  # type: ignore[method-assign]
        with self.assertRaises(setup.Refused):
            self.run_with(closed, self.s.claim())

    def test_a_source_that_asks_too_often_is_limited_and_others_are_not(self) -> None:
        helper = _Helper(**{"claim-state": self.WINDOW, "claim": self.CLAIM})
        for _ in range(setup.CLAIMS_PER_SOURCE):
            self.run_with(helper, self.s.claim("10.0.0.1"))
        with self.assertRaises(setup.Limited):
            self.run_with(helper, self.s.claim("10.0.0.1"))
        self.run_with(helper, self.s.claim("10.0.0.2"))
        self.now += setup.CLAIM_PERIOD_SECONDS + 1
        self.run_with(helper, self.s.claim("10.0.0.1"))

    def test_claim_state_goes_by_stdin_not_argv(self) -> None:
        helper = _Helper(**{"claim-state": (0, '{"state":"pending","window":500}', "")})
        self.assertEqual(self.run_with(helper, self.s.claim_state("tok")), {"state": "pending", "window": 500})
        self.assertEqual(helper.calls, [("claim-state", b"tok\n")])
        self.assertEqual(self.run_with(helper, self.s.claim_state(""))["state"], "unknown")  # Not asked
        self.assertEqual(helper.calls[1:], [("claim-state", b"\n")])  # Only the window was read: no token to look up

    def test_a_refusal_carries_its_reason(self) -> None:
        for (given, expected) in (("two", "two"), ("count", "count"), ("expired", "expired"), (None, "count")):
            body = {"state": "refused", "window": 9, **({"reason": given} if given else {})}
            helper = _Helper(**{"claim-state": (0, json.dumps(body), "")})
            self.now += 1.1  # Past the limit on looks
            self.assertEqual(self.run_with(helper, self.s.claim_state("tok")),
                             {"state": "refused", "window": 9, "reason": expected})
        helper = _Helper(**{"claim-state": (0, '{"state":"pending","window":9,"reason":"two"}', "")})
        self.assertNotIn("reason", self.run_with(helper, self.s.claim_state("tok")))

    def test_a_source_that_looks_too_often_is_limited(self) -> None:
        helper = _Helper(**{"claim-state": (0, '{"state":"pending","window":500}', "")})
        for _ in range(setup.LOOKS_PER_SECOND):
            self.run_with(helper, self.s.claim_state("tok", "10.0.0.1"))
        with self.assertRaises(setup.Limited):
            self.run_with(helper, self.s.claim_state("tok", "10.0.0.1"))
        self.run_with(helper, self.s.claim_state("tok", "10.0.0.2"))  # Others are not
        self.now += 1.1
        self.run_with(helper, self.s.claim_state("tok", "10.0.0.1"))

    def test_the_claim_tells_the_page_how_long_the_device_keeps_counting_it(self) -> None:
        body = '{"token":"' + "t" * 43 + '","n":5,"expires_in":120,"grace":60}'
        helper = _Helper(**{"claim-state": self.WINDOW, "claim": (0, body, "")})
        self.assertEqual(self.run_with(helper, self.s.claim())["grace"], 60)

    def test_the_second_number_comes_only_in_the_second_stage(self) -> None:
        helper = _Helper(**{"claim-state": (0, '{"state":"second","window":9,"n2":7}', "")})
        self.assertEqual(self.run_with(helper, self.s.claim_state("tok")), {"state": "second", "window": 9, "n2": 7})
        helper = _Helper(**{"claim-state": (0, '{"state":"pending","window":9,"n2":7}', "")})
        self.assertNotIn("n2", self.run_with(helper, self.s.claim_state("tok")))

    def test_the_source_goes_to_the_helper_as_a_tag_on_stdin(self) -> None:
        helper = _Helper(**{"claim-state": self.WINDOW, "claim": self.CLAIM})
        self.run_with(helper, self.s.claim("10.0.0.1"))
        self.assertIn(("claim", b"10.0.0.1\n"), helper.calls)

    def test_the_password_with_a_token_goes_to_the_helper_without_the_screens_code(self) -> None:
        helper = _Helper()
        self.run_with(helper, self.s.create("", "a-long-enough-password", "", "10.0.0.1", token="tok"))
        self.assertEqual(helper.calls, [("first", b"a-long-enough-password\ntok\n")])

    def test_the_old_path_still_sends_the_password_alone(self) -> None:
        helper = _Helper()
        with mock.patch("asyncio.create_subprocess_exec", helper):
            asyncio.run(self.s.make_code())
            asyncio.run(self.s.create(self.s.shown()["code"], "a-long-enough-password", "", "10.0.0.1"))
        self.assertEqual(helper.calls, [("first", b"a-long-enough-password\n")])

    def test_a_token_the_helper_refuses_is_a_bad_request(self) -> None:
        helper = _Helper(first=(2, "", "This browser was not confirmed at the device"))
        with self.assertRaises(BadRequest):
            self.run_with(helper, self.s.create("", "a-long-enough-password", "", "10.0.0.1", token="tok"))
        with self.assertRaises(BadRequest):
            self.run_with(helper, self.s.create("", "a-long-enough-password", "", "10.0.0.1", token="x" * 200))

    def test_the_routes(self) -> None:
        class Routes:
            def __init__(self) -> None:
                self.handlers: dict = {}

            def get(self, path: str):  # type: ignore[no-untyped-def]
                return lambda fn: self.handlers.setdefault(("GET", path), fn)

            def post(self, path: str):  # type: ignore[no-untyped-def]
                return lambda fn: self.handlers.setdefault(("POST", path), fn)

        routes = Routes()
        fake_web = types.SimpleNamespace(RouteTableDef=lambda: routes, json_response=lambda data, status=200: (status, data))
        app = types.SimpleNamespace(add_routes=lambda _: None)

        def request(body: dict, headers: (dict | None) = None):  # type: ignore[no-untyped-def]
            async def json() -> dict:
                return body
            return types.SimpleNamespace(headers=headers or {}, json=json)

        with mock.patch.object(setup, "web", fake_web):
            s = setup.setup_web(app, None)  # type: ignore[arg-type]
            s.needed = mock.AsyncMock(return_value=True)  # type: ignore[method-assign]
            s.window = mock.AsyncMock(return_value=540)  # type: ignore[method-assign]
            get = routes.handlers[("GET", f"{setup.BASE}/state")]
            self.assertEqual(asyncio.run(get(request({}))), (200, {"needed": True, "button": {"window": 540}}))
            s.needed = mock.AsyncMock(return_value=False)  # type: ignore[method-assign]
            self.assertEqual(asyncio.run(get(request({}))), (200, {"needed": False, "button": {"window": 0}}))

            claim = routes.handlers[("POST", f"{setup.BASE}/claim")]
            s.claim = mock.AsyncMock(return_value={"token": "t", "n": 2, "expires_in": 120})  # type: ignore[method-assign]
            self.assertEqual(asyncio.run(claim(request({}, {"X-Real-IP": "10.0.0.7"}))),
                             (200, {"token": "t", "n": 2, "expires_in": 120}))
            s.claim.assert_awaited_once_with("10.0.0.7")
            s.claim = mock.AsyncMock(side_effect=setup.Refused("no window"))  # type: ignore[method-assign]
            self.assertEqual(asyncio.run(claim(request({})))[0], 409)
            s.claim = mock.AsyncMock(side_effect=setup.Limited("slow down"))  # type: ignore[method-assign]
            self.assertEqual(asyncio.run(claim(request({})))[0], 429)

            state = routes.handlers[("POST", f"{setup.BASE}/claim-state")]
            s.claim_state = mock.AsyncMock(return_value={"state": "pending", "window": 5})  # type: ignore[method-assign]
            self.assertEqual(asyncio.run(state(request({"token": "t"}))), (200, {"state": "pending", "window": 5}))
            s.claim_state.assert_awaited_once_with("t", setup.UNKNOWN_SOURCE)
            with self.assertRaises(BadRequest):
                asyncio.run(state(request({})))  # A token is text

            password = routes.handlers[("POST", f"{setup.BASE}/password")]
            s.create = mock.AsyncMock()  # type: ignore[method-assign]
            asyncio.run(password(request({"token": "t", "password": "a-long-enough-password"}, {"X-Real-IP": "10.0.0.7"})))
            s.create.assert_awaited_once_with("", "a-long-enough-password", "", "10.0.0.7", token="t")


if __name__ == "__main__":
    unittest.main()
