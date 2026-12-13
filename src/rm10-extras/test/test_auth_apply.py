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
                    self.assertEqual(auth_apply.has(), 1)
                self.assertTrue(os.path.exists(flag))  # Still no password: the setup page stays
                with mock.patch.object(auth_apply, "has_password", lambda: True):
                    self.assertEqual(auth_apply.has(), 0)
                    self.assertFalse(os.path.exists(flag))
                    self.assertEqual(auth_apply.has(), 0)  # No flag left is fine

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


if __name__ == "__main__":
    unittest.main()
