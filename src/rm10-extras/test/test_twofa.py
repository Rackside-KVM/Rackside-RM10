"""Two-factor login service: the pending setup in memory, the code checked before the root helper is
called, and the helper's calls. The helper, timedatectl and qrcode are stubbed."""

import asyncio
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

if "aiohttp" not in sys.modules:
    sys.modules["aiohttp"] = types.SimpleNamespace(web=types.SimpleNamespace(  # type: ignore[assignment]
        RouteTableDef=list, Application=object, Request=object, Response=dict,
    ))

from rm10extras import twofa  # noqa: E402
from rm10extras.errors import BadRequest, HelperError  # noqa: E402

RFC_SECRET = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
RFC_VECTORS = [(59, "287082"), (1111111109, "081804"), (1111111111, "050471"),
               (1234567890, "005924"), (2000000000, "279037"), (20000000000, "353130")]


class _QRCode:
    made: list = []

    def __init__(self, **kwargs: object) -> None:
        self.kwargs = kwargs
        self.data = ""
        self.fit = None

    def add_data(self, data: str) -> None:
        self.data = data

    def make(self, fit: bool = True) -> None:
        self.fit = fit  # type: ignore[assignment]
        _QRCode.made.append(self)

    def get_matrix(self) -> list:
        return [[True, False], [False, True]]


class TotpTest(unittest.TestCase):
    def test_rfc_6238_vectors(self) -> None:
        for (at, code) in RFC_VECTORS:
            self.assertEqual(twofa.totp_code(RFC_SECRET, at // 30), code, at)

    def test_window(self) -> None:
        self.assertTrue(twofa.totp_matches(RFC_SECRET, "081804", 1111111109 + 30))
        self.assertFalse(twofa.totp_matches(RFC_SECRET, "081804", 1111111109 + 60))

    def test_secret_and_uri(self) -> None:
        secret = twofa.new_secret()
        self.assertRegex(secret, r"^[A-Z2-7]{32}$")
        self.assertNotEqual(secret, twofa.new_secret())
        self.assertEqual(twofa.provisioning_uri("ABC", "kvm 1", "Some OS"),
                         "otpauth://totp/Some%20OS:kvm%201?secret=ABC&issuer=Some%20OS")


class _Proc:
    def __init__(self, code: int, err: bytes = b"") -> None:
        self.returncode = code
        self.err = err

    async def communicate(self, _: (bytes | None) = None) -> tuple[bytes, bytes]:
        return (b"", self.err)


class HelperExitTest(unittest.TestCase):
    def call(self, code: int, *args: str, err: bytes = b"") -> int:
        async def spawn(*_: object, **__: object) -> _Proc:
            return _Proc(code, err)
        with mock.patch("asyncio.create_subprocess_exec", spawn):
            return asyncio.run(twofa._helper(*args))

    def test_has_is_on_at_0_and_off_at_3(self) -> None:
        self.assertEqual(self.call(0, "totp-has"), 0)
        self.assertEqual(self.call(3, "totp-has"), 3)

    def test_has_errors_are_not_off(self) -> None:
        for code in (1, 4, 127):  # 1 is also what a failing sudo and a traceback give
            with self.assertRaises(HelperError, msg=code):
                self.call(code, "totp-has")

    def test_a_refusal_is_a_bad_request_with_its_line(self) -> None:
        with self.assertRaisesRegex(BadRequest, "already on"):
            self.call(2, "totp-set", err=b"Two-factor login is already on\n")

    def test_set_and_off_take_only_0(self) -> None:
        for command in ("totp-set", "totp-off"):
            self.assertEqual(self.call(0, command), 0)
            for code in (1, 3):
                with self.assertRaises(HelperError):
                    self.call(code, command)


class TwoFactorTest(unittest.TestCase):
    def setUp(self) -> None:
        self.on = False
        self.calls: list = []
        self.secret = ""
        self.wrong = False
        self.now = 5000.0
        self.wall = 1111111109.0
        _QRCode.made = []

        async def helper(*args: str, stdin: (str | None) = None) -> int:
            self.calls.append((args, stdin))
            if args == ("totp-has",):
                return 0 if self.on else 3
            if args == ("totp-set",):
                self.on = True
            if args == ("totp-off",):
                if self.wrong:
                    raise BadRequest(twofa.WRONG_CODE)
                self.on = False
            return 0

        async def synced() -> bool:
            return True

        for patch in (
            mock.patch.object(twofa, "_helper", helper),
            mock.patch.object(twofa, "_clock_synced", synced),
            mock.patch.object(twofa.time, "monotonic", lambda: self.now),
            mock.patch.object(twofa.time, "time", lambda: self.wall),
            mock.patch.object(twofa.socket, "gethostname", lambda: "kvm-1"),
            mock.patch.object(twofa, "OS_RELEASE", "/nonexistent"),
            mock.patch.dict(sys.modules, {"qrcode": types.SimpleNamespace(QRCode=_QRCode)}),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.two = twofa.TwoFactor()

    def run_(self, coro):  # type: ignore[no-untyped-def]
        return asyncio.run(coro)

    def code_for(self, secret: str) -> str:
        return twofa.totp_code(secret, int(self.wall // 30))

    def test_state(self) -> None:
        self.assertEqual(self.run_(self.two.state()), {"on": False, "clock_synced": True})
        self.on = True
        self.assertTrue(self.run_(self.two.state())["on"])

    def test_start_answers_the_setup(self) -> None:
        answer = self.run_(self.two.start())
        self.assertRegex(answer["secret"], r"^[A-Z2-7]{32}$")
        self.assertEqual(answer["name"], "kvm-1")
        self.assertEqual(answer["issuer"], "kvm-1")  # No os-release NAME: the host name
        self.assertEqual(answer["uri"], f"otpauth://totp/kvm-1:kvm-1?secret={answer['secret']}&issuer=kvm-1")
        self.assertEqual(answer["qr"], ["10", "01"])
        made = _QRCode.made[0]
        self.assertEqual((made.kwargs, made.data, made.fit), ({"border": 0}, answer["uri"], True))

    def test_issuer_is_the_os_name(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "os-release")
            with open(path, "w") as file:
                file.write('ID=thing\nNAME="Some OS"\n')
            with mock.patch.object(twofa, "OS_RELEASE", path):
                answer = self.run_(self.two.start())
        self.assertEqual(answer["issuer"], "Some OS")
        self.assertIn("otpauth://totp/Some%20OS:kvm-1?", answer["uri"])

    def test_start_is_refused_while_on(self) -> None:
        self.on = True
        with self.assertRaises(BadRequest):
            self.run_(self.two.start())

    def test_a_new_start_replaces_the_pending_key(self) -> None:
        one = self.run_(self.two.start())
        two = self.run_(self.two.start())
        (first, first_id, second, second_id) = (one["secret"], one["id"], two["secret"], two["id"])
        self.assertNotEqual(first, second)
        self.assertNotEqual(first_id, second_id)
        with self.assertRaisesRegex(BadRequest, "Start again"):
            self.run_(self.two.confirm(self.code_for(first), first_id))
        self.assertEqual(self.run_(self.two.confirm(self.code_for(second), second_id)), {"on": True})

    def test_confirm_without_a_start(self) -> None:
        with self.assertRaisesRegex(BadRequest, "Start again"):
            self.run_(self.two.confirm("123456", "x"))

    def test_the_pending_key_expires(self) -> None:
        started = self.run_(self.two.start())
        self.now += twofa.PENDING_SECONDS + 1
        with self.assertRaisesRegex(BadRequest, "Start again"):
            self.run_(self.two.confirm(self.code_for(started["secret"]), started["id"]))

    def test_wrong_code_does_not_call_the_helper(self) -> None:
        started = self.run_(self.two.start())
        good = self.code_for(started["secret"])
        bad = "000000" if good != "000000" else "111111"
        for code in (bad, "12345", "abcdef", ""):
            self.assertEqual(self.run_(self.two.confirm(code, started["id"])), {"on": False, "wrong": True}, code)
        self.assertNotIn("totp-set", [args[0] for (args, _) in self.calls if args])
        # The setup is still pending after a wrong code
        self.assertEqual(self.run_(self.two.confirm(good, started["id"])), {"on": True})

    def test_right_code_calls_the_helper_with_key_and_code_on_stdin(self) -> None:
        started = self.run_(self.two.start())
        secret = started["secret"]
        code = self.code_for(secret)
        self.assertEqual(self.run_(self.two.confirm(f" {code[:3]} {code[3:]} ", started["id"])), {"on": True})
        self.assertIn((("totp-set",), f"{secret}\n{code}\n"), self.calls)
        with self.assertRaisesRegex(BadRequest, "Start again"):  # The pending setup is gone
            self.run_(self.two.confirm(code, started["id"]))

    def test_a_stale_id_asks_to_start_again(self) -> None:
        # Another tab started again: this page's key is gone, and a right code for it is no "wrong code"
        mine = self.run_(self.two.start())
        other = self.run_(self.two.start())
        for setup_id in (mine["id"], "", "nope"):
            with self.assertRaisesRegex(BadRequest, "Start again"):
                self.run_(self.two.confirm(self.code_for(mine["secret"]), setup_id))
        self.assertEqual(self.run_(self.two.confirm(self.code_for(other["secret"]), other["id"])), {"on": True})

    def test_off(self) -> None:
        self.on = True
        self.secret = "KEY"
        self.assertEqual(self.run_(self.two.off(" 123 456 ")), {"on": False})
        self.assertIn((("totp-off",), "123456\n"), self.calls)
        self.assertFalse(self.on)

    def test_off_with_a_wrong_code(self) -> None:
        self.on = True
        self.wrong = True
        self.assertEqual(self.run_(self.two.off("000000")), {"on": True, "wrong": True})
        self.assertTrue(self.on)

    def test_off_without_a_code_shape_never_reaches_the_helper(self) -> None:
        self.on = True
        for code in ("", "12345", "1234567", "abcdef", "١٢٣٤٥٦"):
            with self.assertRaises(BadRequest, msg=code):
                self.run_(self.two.off(code))
        self.assertNotIn(("totp-off",), [c[0] for c in self.calls])

    def test_wrong_codes_make_the_next_ones_wait(self) -> None:
        self.on = True
        self.wrong = True
        for _ in range(twofa.FREE_TRIES + 1):  # The last one starts the wait
            self.assertEqual(self.run_(self.two.off("000000")), {"on": True, "wrong": True})
        before = len(self.calls)
        with self.assertRaisesRegex(BadRequest, "wait"):
            self.run_(self.two.off("000000"))
        self.assertEqual(len(self.calls), before)  # Not compared during the wait, so the right one waits too
        self.wrong = False
        with self.assertRaisesRegex(BadRequest, "wait"):
            self.run_(self.two.off("123456"))
        self.now += twofa.FIRST_WAIT_SECONDS + 1
        self.assertEqual(self.run_(self.two.off("123456")), {"on": False})

    def test_a_right_code_forgets_the_wrong_ones(self) -> None:
        self.on = True
        self.wrong = True
        for _ in range(twofa.FREE_TRIES - 1):
            self.run_(self.two.off("000000"))
        self.wrong = False
        self.assertEqual(self.run_(self.two.off("123456")), {"on": False})
        self.on = True
        self.wrong = True
        for _ in range(twofa.FREE_TRIES):
            self.assertEqual(self.run_(self.two.off("000000")), {"on": True, "wrong": True})

    def test_routes(self) -> None:
        app = types.SimpleNamespace(add_routes=lambda routes: setattr(app, "routes", routes))
        # The stand-in aiohttp of a lone run has a plain list for the table; test_pages' has the decorators
        if isinstance(twofa.web.RouteTableDef(), list) and not hasattr(twofa.web.RouteTableDef(), "get"):
            self.skipTest("no route table in this stand-in")
        twofa.setup(app)  # type: ignore[arg-type]
        paths = {(m, p) for (m, p, _) in app.routes}  # type: ignore[attr-defined]
        base = "/api/extras/privacy/twofa"
        self.assertEqual(paths, {("GET", base), ("POST", f"{base}/start"), ("POST", f"{base}/confirm"),
                                 ("POST", f"{base}/off")})


if __name__ == "__main__":
    unittest.main()
