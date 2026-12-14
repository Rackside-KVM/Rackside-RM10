"""Checks of the first-password helper's validation; runs on the build machine."""

import importlib.machinery
import importlib.util
import io
import json
import os
import stat
import tempfile
import unittest
from unittest import mock

_PATH = os.path.join(os.path.dirname(__file__), "..", "helpers", "auth-apply")
_LOADER = importlib.machinery.SourceFileLoader("auth_apply", _PATH)
_SPEC = importlib.util.spec_from_loader("auth_apply", _LOADER)
assert _SPEC is not None
auth_apply = importlib.util.module_from_spec(_SPEC)
_LOADER.exec_module(auth_apply)


class AuthApplyTest(unittest.TestCase):
    def test_has_password(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "htpasswd")
            self.assertFalse(auth_apply.has_password(path))
            for text, has in [("", False), ("\n# comment: x\n", False), ("admin:$apr1$x$y\n", True)]:
                with open(path, "w") as file:
                    file.write(text)
                self.assertEqual(auth_apply.has_password(path), has, repr(text))

    def test_has_removes_the_setup_flag_once_there_is_a_password(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            flag = os.path.join(tmp, "web-setup")
            with mock.patch.object(auth_apply, "FLAG", flag):
                open(flag, "w").close()
                with mock.patch.object(auth_apply, "has_password", lambda: False):
                    out = io.StringIO()
                    with mock.patch.object(auth_apply.sys, "stdout", out):
                        self.assertEqual(auth_apply.has(), 1)
                    self.assertEqual("none\n", out.getvalue())  # exit 1 alone could be a crash
                self.assertTrue(os.path.exists(flag))  # Still no password: the setup page stays
                with mock.patch.object(auth_apply, "has_password", lambda: True):
                    out = io.StringIO()
                    with mock.patch.object(auth_apply.sys, "stdout", out):
                        self.assertEqual(auth_apply.has(), 0)
                    self.assertEqual("set\n", out.getvalue())
                    self.assertFalse(os.path.exists(flag))
                    out = io.StringIO()
                    with mock.patch.object(auth_apply.sys, "stdout", out):
                        self.assertEqual(auth_apply.has(), 0)  # No flag left is fine
                    self.assertEqual("set\n", out.getvalue())

    def test_password(self) -> None:
        auth_apply.check_password("correct horse")
        auth_apply.check_password("x" * 128)
        for bad in ("short", "x" * 129, "senhação!", "tab\there1", "line\nbreak1"):
            with self.assertRaises(auth_apply.Refused, msg=repr(bad)):
                auth_apply.check_password(bad)

    def test_first_refuses_other_users(self) -> None:
        for args in ([], ["root"], ["admin", "x"]):
            with self.assertRaises(auth_apply.Refused, msg=repr(args)):
                auth_apply.first(args)


# RFC 6238 appendix B, HMAC-SHA1, secret "12345678901234567890", last 6 of the 8 digits
RFC_SECRET = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
RFC_VECTORS = [(59, "287082"), (1111111109, "081804"), (1111111111, "050471"),
               (1234567890, "005924"), (2000000000, "279037"), (20000000000, "353130")]


class TotpTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = os.path.join(tmp.name, "totp.secret")
        for (name, value) in (("SECRET", self.path), ("OWNER", None)):
            patch = mock.patch.object(auth_apply, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.now = 1111111109.0
        (self.mono, self.boot) = (1000.0, "boot-1")
        for (name, value) in (("WRONG", os.path.join(tmp.name, "totp.wrong")),):
            patch = mock.patch.object(auth_apply, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        for (name, fake) in (("_now", lambda: self.mono), ("_boot_id", lambda: self.boot)):
            patch = mock.patch.object(auth_apply, name, fake)
            patch.start()
            self.addCleanup(patch.stop)
        clock = mock.patch.object(auth_apply.time, "time", lambda: self.now)
        clock.start()
        self.addCleanup(clock.stop)

    def run_set(self, secret: str, code: str) -> None:
        with mock.patch.object(auth_apply.sys, "stdin", io.StringIO(f"{secret}\n{code}\n")):
            auth_apply.totp_set([])

    def write(self, text: str) -> None:
        with open(self.path, "w") as file:
            file.write(text)

    def test_rfc_6238_vectors(self) -> None:
        for (at, code) in RFC_VECTORS:
            self.assertEqual(auth_apply.totp_code(RFC_SECRET, at // 30), code, at)

    def test_window_is_one_step_each_way(self) -> None:
        self.assertTrue(auth_apply.totp_matches(RFC_SECRET, "081804", 1111111109))
        self.assertTrue(auth_apply.totp_matches(RFC_SECRET, "081804", 1111111109 + 30))
        self.assertTrue(auth_apply.totp_matches(RFC_SECRET, "081804", 1111111109 - 30))
        self.assertFalse(auth_apply.totp_matches(RFC_SECRET, "081804", 1111111109 + 60))
        self.assertFalse(auth_apply.totp_matches(RFC_SECRET, "081804", 1111111109 - 60))

    def test_has(self) -> None:
        self.assertFalse(auth_apply.has_totp())  # No file
        self.write("")
        self.assertFalse(auth_apply.has_totp())
        self.write("\n")
        self.assertFalse(auth_apply.has_totp())
        self.write(RFC_SECRET + "\n")
        self.assertTrue(auth_apply.has_totp())

    def test_set_writes_the_secret_for_kvmd_only(self) -> None:
        self.write("")
        os.chmod(self.path, 0o644)
        self.run_set(RFC_SECRET, "081804")
        with open(self.path) as file:
            self.assertEqual(file.read().strip(), RFC_SECRET)
        self.assertEqual(stat.S_IMODE(os.stat(self.path).st_mode), 0o600)
        self.assertEqual(os.listdir(os.path.dirname(self.path)), ["totp.secret"])  # No temp file left
        self.assertTrue(auth_apply.has_totp())

    def test_set_without_a_file_yet(self) -> None:
        self.run_set(RFC_SECRET, "081804")
        self.assertTrue(auth_apply.has_totp())

    def test_set_refusals_write_nothing(self) -> None:
        for (secret, code) in [("short", "081804"), (RFC_SECRET.lower(), "081804"), (RFC_SECRET[:-1] + "1", "081804"),
                               (RFC_SECRET + "A", "081804"), (RFC_SECRET, "08180"), (RFC_SECRET, "0818040"),
                               (RFC_SECRET, "08180a"), (RFC_SECRET, "000000")]:
            with self.assertRaises(auth_apply.Refused, msg=(secret, code)):
                self.run_set(secret, code)
            self.assertFalse(auth_apply.has_totp())

    def test_set_refuses_when_already_on(self) -> None:
        self.write("OTHERSECRETOTHERSECRETOTHERSECRE\n")
        with self.assertRaisesRegex(auth_apply.Refused, "already on"):
            self.run_set(RFC_SECRET, "081804")
        with open(self.path) as file:
            self.assertEqual(file.read().strip(), "OTHERSECRETOTHERSECRETOTHERSECRE")

    def test_set_with_a_missing_line(self) -> None:
        with mock.patch.object(auth_apply.sys, "stdin", io.StringIO(RFC_SECRET + "\n")):
            with self.assertRaises(auth_apply.Refused):
                auth_apply.totp_set([])

    def test_off_empties_in_place(self) -> None:
        self.write(RFC_SECRET + "\n")
        os.chmod(self.path, 0o600)
        inode = os.stat(self.path).st_ino
        with mock.patch.object(auth_apply, "direct_root", lambda: True):
            auth_apply.totp_off([])
        self.assertEqual(os.stat(self.path).st_size, 0)
        self.assertEqual(os.stat(self.path).st_ino, inode)
        self.assertEqual(stat.S_IMODE(os.stat(self.path).st_mode), 0o600)
        self.assertFalse(auth_apply.has_totp())
        os.unlink(self.path)
        auth_apply.totp_off([])  # Nothing to empty is fine, and nothing to ask for

    def test_off_as_root_forgets_the_count_even_when_the_key_is_empty(self) -> None:
        self.write("")  # No key, but a count left behind
        with open(auth_apply.WRONG, "w") as file:
            file.write('{"wrong": 3}\n')
        with mock.patch.object(auth_apply, "direct_root", lambda: True):
            auth_apply.totp_off([])
        self.assertFalse(os.path.exists(auth_apply.WRONG))
        self.assertTrue(os.path.exists(auth_apply.WRONG + ".lock"))  # Taken, as the count's own writers do

    def off_through_sudo(self, stdin: str) -> None:
        with mock.patch.object(auth_apply, "direct_root", lambda: False), \
                mock.patch.object(auth_apply.sys, "stdin", io.StringIO(stdin)):
            auth_apply.totp_off([])

    def test_off_through_sudo_needs_the_current_code(self) -> None:
        self.write(RFC_SECRET + "\n")
        for stdin in ("", "\n", "000000\n", "08180\n"):  # The first FREE_TRIES wrong ones
            with self.assertRaisesRegex(auth_apply.WrongCode, "Wrong code, \\d tries before a wait", msg=repr(stdin)):
                self.off_through_sudo(stdin)
            self.assertTrue(auth_apply.has_totp(), repr(stdin))
        self.now = 1111111109.0 + 120  # An old code
        with self.assertRaises(auth_apply.WrongCode):
            self.off_through_sudo("081804\n")
        self.assertTrue(auth_apply.has_totp())
        self.now = 1111111109.0
        self.off_through_sudo("081804\n")
        self.assertFalse(auth_apply.has_totp())

    def test_the_count_is_kept_between_calls_and_a_wait_compares_nothing(self) -> None:
        self.write(RFC_SECRET + "\n")
        for tries_left in (4, 3, 2, 1, 0):
            with self.assertRaisesRegex(auth_apply.WrongCode, f"Wrong code, {tries_left} tries"):
                self.off_through_sudo("000000\n")
        with self.assertRaises(auth_apply.WrongCode):  # The sixth is wrong too, and starts the wait
            self.off_through_sudo("000000\n")
        for stdin in ("000000\n", "081804\n"):  # The right one waits as well: it is not compared
            with self.assertRaisesRegex(auth_apply.MustWait, r"Wait 30 s"):
                self.off_through_sudo(stdin)
        self.assertTrue(auth_apply.has_totp())
        self.assertEqual(stat.S_IMODE(os.stat(auth_apply.WRONG).st_mode), 0o600)
        self.mono += 29
        with self.assertRaisesRegex(auth_apply.MustWait, r"Wait 1 s"):
            self.off_through_sudo("081804\n")
        self.mono += 2
        with self.assertRaises(auth_apply.WrongCode):  # Wrong again: the wait doubles
            self.off_through_sudo("000000\n")
        with self.assertRaisesRegex(auth_apply.MustWait, r"Wait 60 s"):
            self.off_through_sudo("081804\n")
        self.mono += 61
        self.off_through_sudo("081804\n")  # Right: off, and the count is gone
        self.assertFalse(auth_apply.has_totp())
        self.assertFalse(os.path.exists(auth_apply.WRONG))

    def test_the_wait_stops_growing(self) -> None:
        self.write(RFC_SECRET + "\n")
        for _ in range(auth_apply.FREE_TRIES + 8):
            self.mono += 1000
            with self.assertRaises(auth_apply.WrongCode):
                self.off_through_sudo("000000\n")
        with self.assertRaisesRegex(auth_apply.MustWait, r"Wait 300 s"):
            self.off_through_sudo("081804\n")

    def test_a_reboot_keeps_the_count_and_resumes_the_time_left(self) -> None:
        self.write(RFC_SECRET + "\n")
        for _ in range(auth_apply.FREE_TRIES + 4):  # The fourth wait: 240 s
            self.mono += 1000
            with self.assertRaises(auth_apply.WrongCode):
                self.off_through_sudo("000000\n")
        self.mono += 200
        with self.assertRaisesRegex(auth_apply.MustWait, r"Wait 40 s"):  # This look keeps the 40 s
            self.off_through_sudo("081804\n")
        (self.boot, self.mono) = ("boot-2", 3.0)  # Rebooted: the clock started again
        with self.assertRaisesRegex(auth_apply.MustWait, r"Wait 40 s"):
            self.off_through_sudo("081804\n")
        self.mono += 4
        with self.assertRaisesRegex(auth_apply.MustWait, r"Wait 36 s"):  # Kept from the first look
            self.off_through_sudo("081804\n")
        self.mono += 37
        with self.assertRaises(auth_apply.WrongCode):  # The count came through: the 10th, wait 300 s
            self.off_through_sudo("000000\n")
        with self.assertRaisesRegex(auth_apply.MustWait, r"Wait 300 s"):
            self.off_through_sudo("081804\n")

    def test_a_look_saves_the_time_left_once_a_minute_not_every_second(self) -> None:
        self.write(RFC_SECRET + "\n")
        for _ in range(auth_apply.FREE_TRIES + 4):  # A wait of 240 s
            self.mono += 1000
            with self.assertRaises(auth_apply.WrongCode):
                self.off_through_sudo("000000\n")
        saves = []
        real = auth_apply._save_wrong
        with mock.patch.object(auth_apply, "_save_wrong", lambda s: (saves.append(1), real(s))[1]):
            for _ in range(120):
                self.mono += 1
                with self.assertRaises(auth_apply.MustWait):
                    self.off_through_sudo("081804\n")
        self.assertLessEqual(len(saves), 2)
        self.assertGreaterEqual(len(saves), 1)

    def test_a_reboot_never_shortens_a_wait_nobody_looked_at(self) -> None:
        self.write(RFC_SECRET + "\n")
        for _ in range(auth_apply.FREE_TRIES + 1):
            self.mono += 1000
            with self.assertRaises(auth_apply.WrongCode):
                self.off_through_sudo("000000\n")
        self.mono += 20  # No look since the wait began
        (self.boot, self.mono) = ("boot-2", 3.0)
        with self.assertRaisesRegex(auth_apply.MustWait, r"Wait 30 s"):
            self.off_through_sudo("081804\n")

    def test_a_served_wait_is_cleared_at_the_look_and_does_not_come_back(self) -> None:
        with open(auth_apply.WRONG, "w") as file:
            json.dump({"wrong": 6, "until": self.mono - 1, "span": 30.0, "boot_id": "boot-1"}, file)
        state = auth_apply._load_wrong()
        self.assertEqual((state["wrong"], state["span"], state["until"]), (6, 0.0, 0.0))
        with open(auth_apply.WRONG) as file:
            saved = json.load(file)
        self.assertEqual((saved["wrong"], saved["span"], saved["until"]), (6, 0.0, 0.0))
        (self.boot, self.mono) = ("boot-2", 1.0)
        self.assertEqual(0.0, auth_apply._load_wrong()["span"])  # A reboot finds nothing to resume

    def tick(self, root: bool = True) -> None:
        with mock.patch.object(auth_apply, "direct_root", lambda: root):
            auth_apply.totp_tick([])

    def test_the_timer_keeps_the_time_left_when_nobody_looks(self) -> None:
        self.write(RFC_SECRET + "\n")
        for _ in range(auth_apply.FREE_TRIES + 2):  # A wait of 60 s
            self.mono += 1000
            with self.assertRaises(auth_apply.WrongCode):
                self.off_through_sudo("000000\n")
        self.mono += 50
        self.tick()
        (self.boot, self.mono) = ("boot-2", 3.0)
        with self.assertRaisesRegex(auth_apply.MustWait, r"Wait 10 s"):
            self.off_through_sudo("081804\n")

    def test_the_timer_clears_a_served_wait_before_a_reboot(self) -> None:
        with open(auth_apply.WRONG, "w") as file:
            json.dump({"wrong": 6, "until": self.mono - 1, "span": 30.0, "boot_id": "boot-1"}, file)
        self.tick()
        (self.boot, self.mono) = ("boot-2", 1.0)
        self.assertEqual(0.0, auth_apply._load_wrong()["span"])

    def test_tick_is_for_root_without_sudo_and_does_nothing_without_a_count(self) -> None:
        self.tick()  # No file: no file is made
        self.assertFalse(os.path.exists(auth_apply.WRONG))
        with open(auth_apply.WRONG, "w") as file:
            json.dump({"wrong": 6, "until": self.mono + 30, "span": 30.0, "boot_id": "boot-1"}, file)
        with self.assertRaises(auth_apply.Refused):
            self.tick(root=False)

    def test_a_damaged_counter_is_the_longest_wait(self) -> None:
        self.write(RFC_SECRET + "\n")
        for text in ("", "not json", "[1]", '{"wrong": -1, "until": 0, "span": 0, "boot_id": ""}',
                     '{"wrong": true}'):
            with open(auth_apply.WRONG, "w") as file:
                file.write(text)
            with self.assertRaisesRegex(auth_apply.MustWait, r"Wait 300 s", msg=text):
                self.off_through_sudo("081804\n")
            os.unlink(auth_apply.WRONG)

    def test_direct_root_needs_no_code_and_is_not_counted(self) -> None:
        self.write(RFC_SECRET + "\n")
        with open(auth_apply.WRONG, "w") as file:
            file.write('{"wrong": 9, "until": 99999, "span": 300, "boot_id": "boot-1"}')
        with mock.patch.object(auth_apply, "direct_root", lambda: True):
            auth_apply.totp_off([])
        self.assertFalse(auth_apply.has_totp())
        self.assertFalse(os.path.exists(auth_apply.WRONG))  # The recovery leaves no old count behind

    def test_a_new_key_starts_with_a_clean_count(self) -> None:
        self.write("")
        with open(auth_apply.WRONG, "w") as file:
            file.write('{"wrong": 9, "until": 99999, "span": 300, "boot_id": "boot-1"}')
        self.run_set(RFC_SECRET, "081804")
        self.assertTrue(auth_apply.has_totp())
        self.assertFalse(os.path.exists(auth_apply.WRONG))

    def test_a_wait_that_ran_out_is_cleared_when_the_next_try_is_written(self) -> None:
        self.write(RFC_SECRET + "\n")
        with open(auth_apply.WRONG, "w") as file:
            json.dump({"wrong": 2, "until": self.mono - 1, "span": 30.0, "boot_id": "boot-1"}, file)
        with self.assertRaisesRegex(auth_apply.WrongCode, "Wrong code, 2 tries before a wait"):
            self.off_through_sudo("000000\n")
        with open(auth_apply.WRONG) as file:
            saved = json.load(file)
        self.assertEqual((saved["wrong"], saved["span"], saved["until"]), (3, 0.0, 0.0))
        (self.boot, self.mono) = ("boot-2", 1.0)  # A reboot finds no wait to start again
        with self.assertRaisesRegex(auth_apply.WrongCode, "Wrong code, 1 tries"):
            self.off_through_sudo("000000\n")

    def test_the_sixth_wrong_code_says_the_wait(self) -> None:
        self.write(RFC_SECRET + "\n")
        for _ in range(auth_apply.FREE_TRIES):
            with self.assertRaisesRegex(auth_apply.WrongCode, "tries before a wait"):
                self.off_through_sudo("000000\n")
        with self.assertRaisesRegex(auth_apply.WrongCode, r"^Wrong code\. Wait 30 s$"):
            self.off_through_sudo("000000\n")

    def test_a_try_that_cannot_be_written_down_compares_nothing(self) -> None:
        self.write(RFC_SECRET + "\n")
        with mock.patch.object(auth_apply, "_save_wrong", side_effect=OSError(28, "No space left on device")):
            with self.assertRaisesRegex(auth_apply.CannotCount, "Could not keep the count.*No space"):
                self.off_through_sudo("081804\n")  # The right code, and still not off
            self.assertTrue(auth_apply.has_totp())
            with mock.patch.object(auth_apply.sys, "stdin", io.StringIO("081804\n")), \
                    mock.patch.object(auth_apply, "direct_root", lambda: False):
                self.assertEqual(self.run_main("totp-off"), 1)
        self.assertTrue(auth_apply.has_totp())

    def test_the_count_is_written_before_the_code_is_compared(self) -> None:
        self.write(RFC_SECRET + "\n")
        seen = []
        real = auth_apply.totp_matches
        with mock.patch.object(auth_apply, "totp_matches",
                               lambda *a: seen.append(os.path.exists(auth_apply.WRONG)) or real(*a)):
            with self.assertRaises(auth_apply.WrongCode):
                self.off_through_sudo("000000\n")
        self.assertEqual(seen, [True])

    def test_exit_codes(self) -> None:
        self.write(RFC_SECRET + "\n")
        with mock.patch.object(auth_apply, "direct_root", lambda: False), \
                mock.patch.object(auth_apply.sys, "stdin", io.StringIO("000000\n" * 8)):
            self.assertEqual(self.run_main("totp-off"), 4)
            for _ in range(auth_apply.FREE_TRIES):
                self.run_main("totp-off")
            self.assertEqual(self.run_main("totp-off"), 5)

    def test_off_with_a_broken_secret_file_refuses_cleanly(self) -> None:
        self.write("not base32\n")
        with self.assertRaises(auth_apply.WrongCode):
            self.off_through_sudo("081804\n")
        self.assertTrue(auth_apply.has_totp())

    def test_direct_root_is_root_without_sudo(self) -> None:
        for (uid, env, expected) in ((0, {}, True), (0, {"SUDO_UID": "1000"}, False), (1000, {}, False)):
            with mock.patch.object(auth_apply.os, "geteuid", lambda uid=uid: uid), \
                    mock.patch.dict(auth_apply.os.environ, env, clear=True):
                self.assertEqual(auth_apply.direct_root(), expected, (uid, env))

    def run_main(self, *argv: str) -> int:
        with mock.patch.object(auth_apply.sys, "argv", ["auth-apply", *argv]):
            with mock.patch.object(auth_apply.sys, "stderr", io.StringIO()):
                try:
                    auth_apply.main()
                except SystemExit as ex:
                    return int(ex.code or 0)
        return -1

    def test_has_exit_codes(self) -> None:
        self.assertEqual(self.run_main("totp-has"), 3)  # No file: off
        self.write("")
        self.assertEqual(self.run_main("totp-has"), 3)
        self.write(RFC_SECRET + "\n")
        self.assertEqual(self.run_main("totp-has"), 0)
        self.assertEqual(self.run_main("totp-has", "extra"), 2)  # Refused: usage
        self.assertEqual(self.run_main("nonsense"), 2)

    def test_set_fails_clean(self) -> None:
        # Whatever fails before the rename leaves no temp file behind
        with mock.patch.object(auth_apply.os, "rename", side_effect=OSError("disk")):
            with self.assertRaises(OSError):
                self.run_set(RFC_SECRET, "081804")
        self.assertEqual(os.listdir(os.path.dirname(self.path)), [])
        self.assertFalse(auth_apply.has_totp())

    def test_commands_take_no_arguments(self) -> None:
        for fn in (auth_apply.totp_set, auth_apply.totp_off):
            with self.assertRaises(auth_apply.Refused):
                fn(["x"])


class ClaimTest(unittest.TestCase):
    """Button recovery: the window, the claims, and the first password with a confirmed claim."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        self.presence = os.path.join(self.tmp, "presence.json")
        self.flag = os.path.join(self.tmp, "web-setup")
        self.dir = os.path.join(self.tmp, "presence")
        self.mono = 1000.0
        for (name, value) in (("PRESENCE", self.presence), ("FLAG", self.flag), ("PRESENCE_DIR", self.dir),
                              ("CLAIMS", os.path.join(self.dir, "claims.json")),
                              ("CLAIMS_LOCK", os.path.join(self.dir, "lock"))):
            patch = mock.patch.object(auth_apply, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        patch = mock.patch.object(auth_apply, "_now", lambda: self.mono)
        patch.start()
        self.addCleanup(patch.stop)
        open(self.flag, "w").close()  # No password yet
        self.password_set: list[str] = []
        patch = mock.patch.object(auth_apply, "_set_first", self.fake_set)
        patch.start()
        self.addCleanup(patch.stop)
        self.sudo = False

    def fake_set(self, password: str) -> None:
        self.password_set.append(password)
        os.unlink(self.flag)
        auth_apply._close_window()

    def window(self, seconds: float = 600.0) -> None:
        with open(self.presence, "w") as file:
            json.dump({"until": self.mono + seconds}, file)

    def run_cmd(self, *argv: str, stdin: str = "") -> tuple[int, str, str]:
        out = io.StringIO()
        err = io.StringIO()
        env = {"SUDO_UID": "1000"} if self.sudo else {}
        with mock.patch.object(auth_apply.sys, "argv", ["auth-apply", *argv]), \
                mock.patch.object(auth_apply.sys, "stdin", io.StringIO(stdin)), \
                mock.patch.object(auth_apply.sys, "stdout", out), mock.patch.object(auth_apply.sys, "stderr", err), \
                mock.patch.object(auth_apply.os, "geteuid", lambda: os.stat(self.tmp).st_uid), \
                mock.patch.object(auth_apply, "direct_root", lambda: not self.sudo), \
                mock.patch.dict(auth_apply.os.environ, env, clear=True):
            try:
                auth_apply.main()
            except SystemExit as ex:
                return (int(ex.code or 0), out.getvalue(), err.getvalue())
        return (0, out.getvalue(), err.getvalue())

    def claim(self, source: str = "") -> dict:
        (code, out, _) = self.run_cmd("claim", stdin=source + "\n")
        self.assertEqual(code, 0)
        return json.loads(out)

    def state(self, token: str) -> str:
        (code, out, _) = self.run_cmd("claim-state", stdin=token + "\n")
        self.assertEqual(code, 0)
        return json.loads(out)["state"]

    def reason(self, token: str) -> (str | None):
        (_, out, _) = self.run_cmd("claim-state", stdin=token + "\n")
        return json.loads(out).get("reason")

    def full(self, token: str) -> dict:
        (_, out, _) = self.run_cmd("claim-state", stdin=token + "\n")
        return json.loads(out)

    def confirmed(self, got: dict) -> None:
        """Both stages, as the owner at the device does it."""
        self.assertEqual(self.confirm(got["n"]), "second")
        self.assertEqual(self.confirm(self.full(got["token"])["n2"]), "confirmed")

    def confirm(self, count: int) -> str:
        (code, out, _) = self.run_cmd("claim-confirm", str(count))
        self.assertEqual(code, 0)
        return json.loads(out)["result"]

    def test_claim_is_refused_without_a_window(self) -> None:
        self.assertEqual(self.run_cmd("claim")[0], 2)
        self.window(-1)  # Past
        self.assertEqual(self.run_cmd("claim")[0], 2)
        self.assertFalse(os.path.exists(self.dir))  # Nothing written

    def test_claim_is_refused_with_a_damaged_window(self) -> None:
        for text in ("", "nonsense", "[]", '{"until": "soon"}', '{"until": true}', '{"until": -5}'):
            with open(self.presence, "w") as file:
                file.write(text)
            self.assertEqual(self.run_cmd("claim")[0], 2, text)

    def test_claim_is_refused_with_a_symlinked_window(self) -> None:
        real = os.path.join(self.tmp, "real.json")
        with open(real, "w") as file:
            json.dump({"until": self.mono + 600}, file)
        os.symlink(real, self.presence)
        self.assertEqual(self.run_cmd("claim")[0], 2)
        self.assertFalse(os.path.exists(self.dir))

    def test_claim_is_refused_when_there_is_a_password(self) -> None:
        self.window()
        os.unlink(self.flag)
        self.assertEqual(self.run_cmd("claim")[0], 2)

    def test_claim_with_a_window(self) -> None:
        self.window()
        got = self.claim()
        self.assertEqual(len(got["token"]), 43)
        self.assertIn(got["n"], range(4, 10))
        self.assertEqual(got["expires_in"], 120)
        self.assertEqual(oct(os.stat(self.dir).st_mode & 0o777), "0o700")
        self.assertEqual(oct(os.stat(os.path.join(self.dir, "claims.json")).st_mode & 0o777), "0o600")
        with open(os.path.join(self.dir, "claims.json")) as file:
            self.assertNotIn(got["token"], file.read())  # Only its hash is kept

    def test_n_takes_every_value_from_4_to_9(self) -> None:
        self.window()
        seen = set()
        for _ in range(200):
            seen.add(self.claim()["n"])
            self.mono += auth_apply.CLAIM_SECONDS + 1  # Let each expire
            self.window()
        self.assertEqual(seen, set(range(4, 10)))  # Never 3, the gesture's own count

    def test_claim_state_by_token(self) -> None:
        self.window()
        got = self.claim()
        (_, out, _) = self.run_cmd("claim-state", stdin=got["token"] + "\n")
        self.assertEqual(json.loads(out), {"state": "pending", "window": 600})
        self.assertIsNone(self.reason(got["token"]))  # A reason only comes with a refusal
        self.assertEqual(self.state("A" * 43), "unknown")
        self.assertEqual(self.state("short"), "unknown")
        self.assertEqual(self.state(""), "unknown")

    def test_claim_state_without_any_claim(self) -> None:
        (code, out, _) = self.run_cmd("claim-state", stdin="x\n")
        self.assertEqual((code, json.loads(out)), (0, {"state": "unknown", "window": 0}))
        self.assertFalse(os.path.exists(self.dir))

    def test_two_stages_confirm_one_claim(self) -> None:
        self.window()
        got = self.claim()
        self.assertEqual(self.confirm(got["n"]), "second")
        second = self.full(got["token"])
        self.assertEqual(second["state"], "second")
        self.assertIn(second["n2"], range(4, 10))
        self.assertEqual(self.confirm(second["n2"]), "confirmed")
        self.assertEqual(self.state(got["token"]), "confirmed")

    def test_n2_goes_only_to_the_holder_in_the_second_stage(self) -> None:
        self.window()
        got = self.claim()
        self.assertNotIn("n2", self.full(got["token"]))
        self.confirm(got["n"])
        self.assertNotIn("n2", self.full("A" * 43))

    def test_a_wrong_count_at_either_stage_refuses(self) -> None:
        self.window()
        first = self.claim()
        self.assertEqual(self.confirm(first["n"] % 6 + 4), "refused")  # Not its n
        self.assertEqual((self.state(first["token"]), self.reason(first["token"])), ("refused", "count"))
        self.assertEqual(self.confirm(first["n"]), "none")  # Refused is final: it must ask again
        second = self.claim()
        self.confirm(second["n"])
        n2 = self.full(second["token"])["n2"]
        self.assertEqual(self.confirm(n2 % 6 + 4), "refused")
        self.assertEqual((self.state(second["token"]), self.reason(second["token"])), ("refused", "count"))

    def test_the_gestures_own_three_never_matches(self) -> None:
        self.window()
        for _ in range(30):
            got = self.claim()
            self.assertEqual(self.confirm(3), "refused")
            self.assertEqual(self.state(got["token"]), "refused")

    def test_two_claims_are_both_refused_whatever_the_count(self) -> None:
        self.window()
        (one, two) = (self.claim(), self.claim())
        self.assertEqual(self.confirm(one["n"]), "refused")
        self.assertEqual((self.state(one["token"]), self.state(two["token"])), ("refused", "refused"))
        self.assertEqual((self.reason(one["token"]), self.reason(two["token"])), ("two", "two"))

    def test_two_contenders_at_the_second_stage_are_both_refused(self) -> None:
        self.window()
        one = self.claim()
        self.confirm(one["n"])
        two = self.claim()  # Another browser arrives after the first stage
        n2 = self.full(one["token"])["n2"]
        self.assertEqual(self.confirm(n2), "refused")
        self.assertEqual((self.state(one["token"]), self.state(two["token"])), ("refused", "refused"))
        self.assertEqual(self.reason(one["token"]), "two")

    def test_an_owner_burst_just_after_the_owners_claim_expired_does_not_confirm_a_stranger(self) -> None:
        self.window()
        owner = self.claim()
        self.mono += 30
        stranger = self.claim()
        self.mono += 91  # The owner's claim is 121 s old (in its grace); the stranger's is live
        self.assertEqual(self.confirm(stranger["n"]), "refused")
        self.assertEqual((self.state(stranger["token"]), self.reason(stranger["token"])), ("refused", "two"))
        self.assertNotEqual(self.state(owner["token"]), "confirmed")

    def test_a_lone_claim_that_expired_is_refused_not_advanced(self) -> None:
        self.window()
        got = self.claim()
        self.mono += 130
        self.assertEqual(self.confirm(got["n"]), "refused")
        self.assertEqual(self.full(got["token"])["state"], "expired")

    def test_a_burst_from_someone_without_a_claim_confirms_nobody(self) -> None:
        # The owner re-presses 3 to be sure the gesture took, while a stranger's claim is the only one
        self.window()
        stranger = self.claim()
        self.assertEqual(self.confirm(3), "refused")
        self.assertEqual(self.state(stranger["token"]), "refused")
        # And one stray burst that happens to match is not enough: it takes two
        other = self.claim()
        self.assertEqual(self.confirm(other["n"]), "second")
        self.assertNotEqual(self.state(other["token"]), "confirmed")

    def test_confirm_with_no_claim_or_no_window_does_nothing(self) -> None:
        self.window()
        self.assertEqual(self.confirm(3), "none")
        got = self.claim()
        os.unlink(self.presence)
        self.assertEqual(self.confirm(got["n"]), "none")
        self.window()
        self.assertEqual(self.state(got["token"]), "pending")

    def test_confirm_is_refused_through_sudo(self) -> None:
        self.window()
        got = self.claim()
        self.sudo = True
        self.assertEqual(self.run_cmd("claim-confirm", str(got["n"]))[0], 2)
        self.sudo = False
        self.assertEqual(self.state(got["token"]), "pending")
        for bad in ((), ("x",), ("1", "2"), ("-1",)):
            self.assertEqual(self.run_cmd("claim-confirm", *bad)[0], 2, bad)

    def test_no_new_claim_once_one_is_confirmed(self) -> None:
        self.window()
        got = self.claim()
        self.confirmed(got)
        self.assertEqual(self.run_cmd("claim")[0], 2)
        self.assertEqual(self.state(got["token"]), "confirmed")

    def test_a_confirmed_claim_that_was_not_used_frees_the_way_after_120_seconds(self) -> None:
        self.window()
        got = self.claim()
        self.confirmed(got)
        self.mono += 121  # The owner reloaded and lost the token: asking again must work
        self.assertEqual(self.state(got["token"]), "expired")
        self.claim()
        self.assertEqual(self.run_cmd("first", "admin", stdin=f"correct horse\n{got['token']}\n")[0], 2)

    def test_the_busy_refusal_is_the_same_for_a_confirmed_claim_and_a_full_cap(self) -> None:
        self.window()
        for _ in range(auth_apply.CLAIM_MAX):
            self.claim()
        (_, _, full) = self.run_cmd("claim")
        self.confirm(3)
        got = self.claim()
        self.confirmed(got)
        (code, _, busy) = self.run_cmd("claim", stdin="10.0.0.9\n")
        self.assertEqual(code, 2)
        self.assertEqual(busy, full)  # A stranger learns nothing about the owner from it

    def test_asking_again_waits_while_the_earlier_number_of_the_same_source_is_still_counted(self) -> None:
        self.window()
        old = self.claim("10.0.0.5")
        self.assertEqual(old["grace"], auth_apply.CLAIM_GRACE)
        self.mono += 121
        (code, _, err) = self.run_cmd("claim", stdin="10.0.0.5\n")
        self.assertEqual(code, 2)
        self.assertIn("Wait 59 s", err)
        self.mono += 60  # The grace is over and the old claim is gone
        new = self.claim("10.0.0.5")
        self.assertEqual(self.confirm(new["n"]), "second")  # Not refused as two browsers

    def test_claim_states_tells_every_claim_by_the_hash_of_its_token_and_never_a_token(self) -> None:
        self.window()
        one = self.claim()
        self.confirm(one["n"])
        (code, out, _) = self.run_cmd("claim-states")
        self.assertEqual(code, 0)
        self.assertNotIn(one["token"], out)
        data = json.loads(out)
        self.assertEqual(data["window"], 600)
        entry = data["claims"][auth_apply._hash(one["token"])]
        self.assertEqual((entry["state"], entry["n"]), ("second", one["n"]))
        self.assertIn(entry["n2"], range(4, 10))
        self.assertEqual(entry["left"], 120)
        self.mono += 130
        entry = json.loads(self.run_cmd("claim-states")[1])["claims"][auth_apply._hash(one["token"])]
        self.assertEqual(entry["state"], "expired")
        self.assertNotIn("n2", entry)
        self.assertEqual(self.run_cmd("claim-states", "x")[0], 2)

    def test_refused_and_expired_claims_are_out_of_the_cap_and_a_source_holds_two(self) -> None:
        self.window()
        for _ in range(auth_apply.CLAIM_MAX):
            self.claim()
        self.assertEqual(self.run_cmd("claim")[0], 2)
        self.confirm(3)  # All refused: the cap is free
        self.claim("10.0.0.1")
        self.claim("10.0.0.1")
        self.assertEqual(self.run_cmd("claim", stdin="10.0.0.1\n")[0], 2)
        self.claim("10.0.0.2")
        self.assertEqual(self.run_cmd("claim", stdin="not an address\n")[0], 2)

    def test_first_with_a_confirmed_token_sets_the_password_and_closes_everything(self) -> None:
        self.window()
        got = self.claim()
        self.confirmed(got)
        (code, _, _) = self.run_cmd("first", "admin", stdin=f"correct horse\n{got['token']}\n")
        self.assertEqual(code, 0)
        self.assertEqual(self.password_set, ["correct horse"])
        self.assertFalse(os.path.exists(self.presence))
        self.assertFalse(os.path.exists(os.path.join(self.dir, "claims.json")))

    def test_first_with_a_token_that_is_not_confirmed_is_refused(self) -> None:
        self.window()
        pending = self.claim()
        self.mono += 1
        refused = self.claim()
        self.confirm(pending["n"])  # Two pending: both refused
        self.mono += auth_apply.CLAIM_SECONDS  # Only the third is left asking
        third = self.claim()
        for token in (third["token"], refused["token"], "A" * 43, "", "short"):
            (code, _, _) = self.run_cmd("first", "admin", stdin=f"correct horse\n{token}\n")
            self.assertEqual(code, 2, token)
        self.assertEqual(self.password_set, [])
        self.assertTrue(os.path.exists(self.presence))

    def test_first_with_a_confirmed_token_needs_the_window(self) -> None:
        self.window()
        got = self.claim()
        self.confirmed(got)
        os.unlink(self.presence)
        self.assertEqual(self.run_cmd("first", "admin", stdin=f"correct horse\n{got['token']}\n")[0], 2)
        self.window(-1)
        self.assertEqual(self.run_cmd("first", "admin", stdin=f"correct horse\n{got['token']}\n")[0], 2)
        self.assertEqual(self.password_set, [])

    def test_first_takes_one_extra_line_at_most(self) -> None:
        self.assertEqual(self.run_cmd("first", "admin", stdin="correct horse\na\nb\n")[0], 2)
        self.assertEqual(self.password_set, [])

    def test_first_by_the_old_path_works_and_closes_the_window(self) -> None:
        self.window()
        self.claim()
        self.assertEqual(self.run_cmd("first", "admin", stdin="correct horse\n")[0], 0)
        self.assertEqual(self.password_set, ["correct horse"])
        self.assertFalse(os.path.exists(self.presence))
        self.assertFalse(os.path.exists(os.path.join(self.dir, "claims.json")))

    def test_the_ninth_claim_is_refused(self) -> None:
        self.window()
        for _ in range(auth_apply.CLAIM_MAX):
            self.claim()
        self.assertEqual(self.run_cmd("claim")[0], 2)
        self.mono += auth_apply.CLAIM_SECONDS + 1  # They expire, and there is room again
        self.window()
        self.claim()

    def test_claims_expire_after_120_seconds(self) -> None:
        self.window()
        got = self.claim()
        self.mono += 119
        self.assertEqual(self.state(got["token"]), "pending")
        self.mono += 2
        self.assertEqual(self.state(got["token"]), "expired")
        self.assertEqual(self.state(got["token"]), "expired")
        self.mono += auth_apply.CLAIM_GRACE
        self.assertEqual(self.state(got["token"]), "unknown")  # Pruned

    def test_a_confirmed_claim_is_gone_when_the_window_ends(self) -> None:
        self.window(100)
        got = self.claim()
        self.confirmed(got)
        self.mono += 101
        self.assertEqual(self.state(got["token"]), "unknown")


if __name__ == "__main__":
    unittest.main()
