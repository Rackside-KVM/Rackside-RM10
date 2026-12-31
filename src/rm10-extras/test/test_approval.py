"""Checks of the approval helper: request, confirm, the budget of wrong codes, files and the -I load."""

import contextlib
import errno
import grp
import importlib.util
import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

_HELPERS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "helpers")
FP = "SHA256:" + "A" * 43
SUM = "ab" * 32
CODE = "482915"


def load():  # type: ignore[no-untyped-def]
    """A fresh module, as a new process would have it."""
    spec = importlib.util.spec_from_file_location("approval_core", os.path.join(_HELPERS, "approval_core.py"))
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Base(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dirs = {
            "RM10_APPROVAL_RUN": os.path.join(tmp.name, "run"),
            "RM10_APPROVAL_STATUS": os.path.join(tmp.name, "status"),
            "RM10_APPROVAL_STATE": os.path.join(tmp.name, "state"),
        }
        patch = mock.patch.dict(os.environ, self.dirs)
        patch.start()
        self.addCleanup(patch.stop)
        # Not root, whoever runs the tests (the image build runs them as root): root-only paths patch it back
        geteuid = mock.patch("os.geteuid", return_value=1000)
        geteuid.start()
        self.addCleanup(geteuid.stop)
        self.t = 1000.0
        self.boot = "boot-1"
        self.boot_up()

    def boot_up(self) -> None:
        """A new module, as after a restart of the process; same files."""
        self.core = load()
        self.core._now = lambda: self.t
        self.core._boot_id = lambda: self.boot

    def ask(self, kind: str = "ssh-key") -> dict:
        with mock.patch("secrets.randbelow", return_value=int(CODE)):
            return self.core.request(kind, self.subject(kind))

    def subject(self, kind: str = "ssh-key") -> dict:
        return {"fingerprint": FP, "comment": "me@host"} if kind == "ssh-key" else {"sha256": SUM, "size": 1234}

    def confirm(self, req: dict, code: str = CODE, kind: str = "ssh-key") -> bool:
        return self.core.confirm(kind, self.subject(kind), req["id"], code)

    def reason(self, req: dict, code: str = CODE, kind: str = "ssh-key") -> str:
        with self.assertRaises(self.core.Refused) as cm:
            self.confirm(req, code, kind)
        return cm.exception.reason

    def burn(self) -> dict:
        req = self.ask()
        for _ in range(3):
            self.assertIn(self.reason(req, "000000"), ("wrong", "burnt"))
        return req

    def run_path(self, name: str) -> str:
        return os.path.join(self.dirs["RM10_APPROVAL_RUN"], name)


class RequestConfirmTest(Base):
    def test_happy_path_ssh_key(self) -> None:
        req = self.ask()
        self.assertEqual({"id", "kind", "what", "expires_in"}, set(req))
        self.assertEqual(("ssh-key", 300, FP + " me@host"), (req["kind"], req["expires_in"], req["what"]))
        self.assertTrue(self.confirm(req))

    def test_happy_path_install(self) -> None:
        req = self.ask("install")
        self.assertEqual("sha256 abababababababab, 1234 bytes", req["what"])
        self.assertTrue(self.confirm(req, kind="install"))

    def test_single_use(self) -> None:
        req = self.ask()
        self.assertTrue(self.confirm(req))
        self.assertFalse(os.path.exists(self.run_path("request.json")))
        self.assertEqual("done", self.reason(req))

    def test_wrong_code_counts_tries(self) -> None:
        req = self.ask()
        with self.assertRaises(self.core.Refused) as cm:
            self.confirm(req, "000000")
        self.assertEqual(("wrong", "Wrong code: 2 tries left"), (cm.exception.reason, str(cm.exception)))
        self.assertEqual(2, self.core.status()["tries_left"])
        self.assertTrue(self.confirm(req))

    def test_three_wrong_burn_the_request(self) -> None:
        req = self.ask()
        self.assertEqual(["wrong", "wrong", "burnt"], [self.reason(req, "000000") for _ in range(3)])
        self.assertEqual("burnt", self.reason(req))  # The right code too: it is spent
        self.assertEqual("burnt", self.core.status()["state"])
        self.assertFalse(os.path.exists(self.run_path("request.json")))

    def test_expired(self) -> None:
        req = self.ask()
        self.t += 299
        self.assertEqual(1, self.core.status()["expires_in"])
        self.t += 1
        self.assertEqual("expired", self.reason(req))
        self.assertEqual("expired", self.core.status()["state"])
        self.assertFalse(os.path.exists(self.run_path("request.json")))

    def test_expiry_runs_on_the_boot_clock_not_the_wall_clock(self) -> None:
        core = load()  # The real clock this time
        core._boot_id = lambda: self.boot
        want = time.CLOCK_BOOTTIME if sys.platform == "linux" else time.CLOCK_MONOTONIC
        with mock.patch("time.time", return_value=10**10), \
                mock.patch("time.clock_gettime", wraps=time.clock_gettime) as clock:
            req = core.request("ssh-key", self.subject())
            self.assertEqual({want}, {call.args[0] for call in clock.call_args_list})
            with mock.patch("time.time", return_value=0):  # The wall clock jumps back: nothing moves
                self.assertGreaterEqual(core.status()["expires_in"], 299)
                with open(self.run_path("request.json")) as file:
                    code = json.load(file)["code"]
                self.assertTrue(core.confirm("ssh-key", self.subject(), req["id"], code))

    def test_no_request(self) -> None:
        self.assertEqual("none", self.reason({"id": "0" * 16}))

    def test_replaced(self) -> None:
        old = self.ask()
        self.t += 10
        new = self.ask()
        self.assertEqual("replaced", self.reason(old))
        self.assertEqual({"id": old["id"], "state": "replaced"}, self.core.status()["previous"])
        self.assertTrue(self.confirm(new))

    def test_wrong_kind_subject_id_are_refused_without_a_try(self) -> None:
        req = self.ask()
        self.assertEqual("mismatch", self.reason(req, kind="install"))
        with self.assertRaises(self.core.Refused) as cm:
            self.core.confirm("ssh-key", {"fingerprint": "SHA256:" + "B" * 43, "comment": "me@host"}, req["id"], CODE)
        self.assertEqual("mismatch", cm.exception.reason)
        with self.assertRaises(self.core.Refused) as cm:
            self.core.confirm("ssh-key", self.subject(), "1" * 16, CODE)
        self.assertEqual("none", cm.exception.reason)
        self.assertEqual(3, self.core.status()["tries_left"])
        self.assertTrue(self.confirm(req))

    def test_malformed_input(self) -> None:
        req = self.ask()
        for code in ("12345", "1234567", "12345a", "", " 12345"):
            self.assertEqual("malformed", self.reason(req, code))
        with self.assertRaises(self.core.Refused):
            self.core.confirm("ssh-key", self.subject(), "../x", CODE)
        self.assertEqual(3, self.core.status()["tries_left"])

    def test_request_validates_the_subject(self) -> None:
        for kind, info in (
            ("other", {}),
            ("ssh-key", {"fingerprint": "SHA256:short", "comment": ""}),
            ("ssh-key", {"fingerprint": FP, "comment": "x" * 101}),
            ("ssh-key", {"fingerprint": FP, "comment": "café"}),
            ("install", {"sha256": "AB" * 32, "size": 1}),
            ("install", {"sha256": SUM, "size": 0}),
            ("install", {"sha256": SUM, "size": "12a"}),
            ("install", {"sha256": SUM, "size": True}),
        ):
            with self.assertRaises(self.core.Refused, msg=str((kind, info))):
                self.core.request(kind, info)
        self.assertFalse(os.path.exists(self.run_path("request.json")))

    def test_a_comment_is_cleaned_for_the_screen_and_bound_whole(self) -> None:
        self.assertEqual("a?b??c?", self.core.clean_comment('a<b>"c"'))
        self.assertEqual("x" * 64, self.core.clean_comment("x" * 64))
        self.assertEqual("x" * 61 + "...", self.core.clean_comment("x" * 65))
        long = "a<b>" + "y" * 90
        with mock.patch("secrets.randbelow", return_value=int(CODE)):
            req = self.core.request("ssh-key", {"fingerprint": FP, "comment": long})
        self.assertTrue(req["what"].endswith("a?b?" + "y" * 57 + "..."))
        with open(self.run_path("request.json")) as file:
            subject = json.load(file)["subject"]
        self.assertEqual(64, len(subject["comment"]))
        self.assertNotIn(long, json.dumps(subject))
        # Another comment that cleans to the same text is another subject
        with self.assertRaises(self.core.Refused) as cm:
            self.core.confirm("ssh-key", {"fingerprint": FP, "comment": "a:b?" + "y" * 90}, req["id"], CODE)
        self.assertEqual("mismatch", cm.exception.reason)
        self.assertTrue(self.core.confirm("ssh-key", {"fingerprint": FP, "comment": long}, req["id"], CODE))

    def test_a_process_ended_between_the_writes_has_still_paid(self) -> None:
        """Whatever the order, an end between the budget and the request leaves the try spent."""
        req = self.ask()
        real = self.core._write

        def killed(path: str, *args: object) -> None:
            if path.endswith("request.json"):
                raise KeyboardInterrupt  # As if the process was taken away here
            real(path, *args)  # type: ignore[arg-type]
        with mock.patch.object(self.core, "_write", killed):
            with self.assertRaises(KeyboardInterrupt):
                self.confirm(req, "000000")
        # The request file still says 3 tries, the budget says one is gone: the budget is the truth
        self.assertEqual(self.reason(req, "000001"), "wrong")
        with self.assertRaises(self.core.Refused) as cm:
            self.confirm(req, "000002")
        self.assertEqual(cm.exception.reason, "burnt")  # Three guesses made, three spent

    def test_the_last_try_is_burnt_before_it_is_compared(self) -> None:
        req = self.ask()
        self.assertEqual(self.reason(req, "000000"), "wrong")
        self.assertEqual(self.reason(req, "000001"), "wrong")
        seen: list = []
        real = self.core.hmac.compare_digest

        def spy(a: bytes, b: bytes) -> bool:
            seen.append(os.path.exists(self.run_path("request.json")))  # Looked at only after the burn is on disk
            return real(a, b)
        with mock.patch.object(self.core.hmac, "compare_digest", spy):
            self.assertEqual(self.reason(req, "000002"), "burnt")
        self.assertEqual(seen, [False])
        # The right code on the last try still wins, and undoes the burn
        self.t += 10000
        req = self.ask()
        self.assertEqual(self.reason(req, "000000"), "wrong")
        self.assertEqual(self.reason(req, "000001"), "wrong")
        self.assertTrue(self.confirm(req))
        self.t += 10
        self.ask()  # No burn wait

    def test_catchable_signals_wait_during_a_confirm(self) -> None:
        import signal
        req = self.ask()
        seen: list = []
        real = self.core.hmac.compare_digest

        def spy(a: bytes, b: bytes) -> bool:
            seen.append(signal.SIGTERM in signal.pthread_sigmask(signal.SIG_BLOCK, set()))
            return real(a, b)
        with mock.patch.object(self.core.hmac, "compare_digest", spy):
            self.assertTrue(self.confirm(req))
        self.assertEqual(seen, [True])
        self.assertNotIn(signal.SIGTERM, signal.pthread_sigmask(signal.SIG_BLOCK, set()))  # Unblocked after

    def test_signals_are_unblocked_after_a_wrong_code_and_a_burn(self) -> None:
        import signal
        req = self.ask()
        self.assertEqual("wrong", self.reason(req, "000000"))
        self.assertNotIn(signal.SIGTERM, signal.pthread_sigmask(signal.SIG_BLOCK, set()))
        self.assertEqual("wrong", self.reason(req, "000001"))
        self.assertEqual("burnt", self.reason(req, "000002"))  # The last try burns the request
        for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP, signal.SIGQUIT):
            self.assertNotIn(sig, signal.pthread_sigmask(signal.SIG_BLOCK, set()))

    def test_the_guess_is_counted_before_it_is_compared(self) -> None:
        req = self.ask()
        with mock.patch.object(self.core, "_save_budget", side_effect=OSError("disk full")):
            # Even the right code is not accepted when the count cannot be kept
            self.assertEqual("burnt", self.reason(req, CODE))
        self.assertFalse(os.path.exists(self.run_path("request.json")))

    def test_replaced_id_still_answers_replaced_after_the_new_one_ends(self) -> None:
        old = self.ask()
        self.t += 10
        new = self.ask()
        self.assertEqual("wrong", self.reason(new, "000000"))
        self.t += 400
        self.assertEqual("expired", self.reason(new))
        self.assertEqual("replaced", self.reason(old))

    def test_a_failed_write_after_a_wrong_code_closes_the_request(self) -> None:
        req = self.ask()
        with mock.patch.object(self.core, "_save_budget", side_effect=OSError("disk full")):
            self.assertEqual("burnt", self.reason(req, "000000"))
        self.assertFalse(os.path.exists(self.run_path("request.json")))

    def test_corrupt_request_is_dropped(self) -> None:
        self.ask()
        with open(self.run_path("request.json"), "w") as file:
            file.write("{not json")
        self.assertEqual("none", self.core.status()["state"])
        self.assertFalse(os.path.exists(self.run_path("request.json")))


class BudgetTest(Base):
    def test_min_interval(self) -> None:
        self.ask()
        self.t += 9
        with self.assertRaises(self.core.Refused) as cm:
            self.ask()
        self.assertEqual("waiting", cm.exception.reason)
        self.t += 1
        self.ask()

    def test_wrong_codes_carry_over_to_the_next_request(self) -> None:
        first = self.ask()
        self.reason(first, "000000")
        self.reason(first, "000000")
        self.t += 20
        second = self.ask()  # Replaces the first; one try left of the three
        self.assertEqual(1, self.core.status()["tries_left"])
        self.assertEqual("burnt", self.reason(second, "000000"))

    def test_wrong_codes_survive_expiry_and_restart(self) -> None:
        req = self.ask()
        self.reason(req, "000000")
        self.t += 400
        self.core.status()
        self.boot_up()
        again = self.ask()
        self.assertEqual(2, self.core.status()["tries_left"])
        self.assertEqual("wrong", self.reason(again, "000000"))

    def test_right_code_clears_the_count(self) -> None:
        req = self.ask()
        self.reason(req, "000000")
        self.assertTrue(self.confirm(req))
        self.t += 20
        self.ask()
        self.assertEqual(3, self.core.status()["tries_left"])

    def test_burn_wait_grows_to_an_hour(self) -> None:
        waits = []
        for _ in range(8):
            self.t += 100000  # Past any wait
            self.burn()
            waits.append(self.core.status()["wait"])
        self.assertEqual([60, 120, 240, 480, 960, 1920, 3600, 3600], waits)

    def test_request_refused_while_waiting_after_burn(self) -> None:
        self.burn()
        self.t += 59
        with self.assertRaises(self.core.Refused) as cm:
            self.ask()
        self.assertEqual("waiting", cm.exception.reason)
        self.t += 1
        self.ask()

    def test_wait_survives_a_restart_and_a_reboot_resumes_the_time_left(self) -> None:
        self.burn()
        self.t += 100000
        self.burn()  # The second burn: a wait of 120 s
        self.t += 100
        self.boot_up()
        with self.assertRaises(self.core.Refused):  # This look keeps the 20 s that are left
            self.ask()
        # Reboot: the clock starts from near zero, the wait goes on from what was left, not from 120 again
        self.boot = "boot-2"
        self.t = 5.0
        self.boot_up()
        self.assertEqual(20, self.core.status()["wait"])
        self.t += 19
        with self.assertRaises(self.core.Refused):
            self.ask()
        self.t += 1
        self.ask()

    def test_a_look_saves_the_time_left_once_a_minute_not_every_second(self) -> None:
        for _ in range(10):
            self.t += 100000
            self.burn()  # A wait of a day
        saves = []
        real = self.core._save_budget
        with mock.patch.object(self.core, "_save_budget", lambda b: (saves.append(1), real(b))[1]):
            for _ in range(120):
                self.t += 1
                self.core.status()
        self.assertLessEqual(len(saves), 2)
        self.assertGreaterEqual(len(saves), 1)

    def test_after_a_reboot_that_resumed_a_day_the_served_wait_still_lowers_the_burns(self) -> None:
        for _ in range(10):
            self.t += 100000
            self.burn()
        self.t += 80000
        self.core.status()  # Saves the 6400 s left
        self.boot = "boot-2"
        self.t = 5.0
        self.boot_up()
        self.assertEqual(6400, self.core.status()["wait"])
        self.t += 6400 + 1
        self.assertEqual(0, self.core.status()["wait"])
        self.burn()
        self.assertEqual(3600, self.core.status()["wait"])

    def test_a_reboot_never_shortens_a_wait_that_nobody_looked_at(self) -> None:
        self.burn()
        self.t += 50  # No look since the burn: the file still says 60
        self.boot = "boot-2"
        self.t = 5.0
        self.boot_up()
        self.assertEqual(60, self.core.status()["wait"])

    def test_a_served_wait_does_not_come_back_after_a_reboot(self) -> None:
        for _ in range(10):
            self.t += 100000
            self.burn()
        self.assertEqual(86400, self.core.status()["wait"])
        self.t += 86400 + 5
        self.assertEqual(0, self.core.status()["wait"])  # Served, and the look clears it
        self.boot = "boot-2"
        self.t = 20.0
        self.boot_up()
        self.assertEqual(0, self.core.status()["wait"])
        self.ask()

    def test_after_a_served_day_the_next_burn_costs_an_hour(self) -> None:
        for _ in range(10):
            self.t += 100000
            self.burn()
        self.t += 86400 + 1
        self.burn()
        self.assertEqual(3600, self.core.status()["wait"])
        self.t += 3600 + 1
        self.burn()  # The tenth since the day was served: the lock again
        self.assertEqual(86400, self.core.status()["wait"])

    def root_tick(self) -> None:
        with mock.patch("os.geteuid", return_value=0), mock.patch.dict(os.environ):
            os.environ.pop("SUDO_UID", None)
            with mock.patch.object(self.core, "_mkdir"), mock.patch.object(self.core, "_screen_gid", return_value=None):
                with mock.patch("os.fchown"):
                    self.core.tick()

    def test_the_timer_keeps_the_time_left_when_nobody_looks(self) -> None:
        self.burn()
        self.t += 50
        self.root_tick()  # The timer's look, with no page open
        self.boot = "boot-2"
        self.t = 5.0
        self.boot_up()
        self.assertEqual(10, self.core.status()["wait"])

    def test_the_timer_clears_a_served_day_before_a_reboot(self) -> None:
        for _ in range(10):
            self.t += 100000
            self.burn()
        self.t += 86400 + 5
        self.root_tick()
        self.boot = "boot-2"
        self.t = 20.0
        self.boot_up()
        self.assertEqual(0, self.core.status()["wait"])

    def test_tick_is_for_root_without_sudo(self) -> None:
        self.burn()
        with self.assertRaises(self.core.Refused):  # Not root at all
            self.core.tick()
        with mock.patch("os.geteuid", return_value=0), mock.patch.dict(os.environ, {"SUDO_UID": "1000"}):
            with self.assertRaises(self.core.Refused):  # Root through sudo: the pages and the screen
                self.core.tick()

    def test_a_read_error_refuses_the_try_and_writes_nothing(self) -> None:
        self.burn()
        path = os.path.join(self.dirs["RM10_APPROVAL_STATE"], "budget.json")
        with open(path) as file:
            before = file.read()
        real_open = os.open

        def eio(name, *args, **kwargs):  # type: ignore[no-untyped-def]
            if name == path:
                raise OSError(errno.EIO, "Input/output error")
            return real_open(name, *args, **kwargs)

        self.t += 100000
        with mock.patch("os.open", eio):
            with self.assertRaises(self.core.Refused):
                self.ask()
        with open(path) as file:
            self.assertEqual(before, file.read())
        self.assertEqual(0, self.core.status()["wait"])  # Not locked: the next try goes through
        self.ask()

    def test_a_link_in_place_of_the_budget_locks(self) -> None:
        self.burn()
        path = os.path.join(self.dirs["RM10_APPROVAL_STATE"], "budget.json")
        os.unlink(path)
        os.symlink(os.path.join(self.dirs["RM10_APPROVAL_STATE"], "elsewhere"), path)
        self.assertEqual(86400, self.core.status()["wait"])

    def test_ten_burns_lock_for_a_day_and_root_resets(self) -> None:
        for _ in range(10):
            self.t += 100000
            self.burn()
        self.assertEqual(86400, self.core.status()["wait"])
        with mock.patch("os.geteuid", return_value=0), mock.patch.dict(os.environ):
            os.environ.pop("SUDO_UID", None)
            with mock.patch.object(self.core, "_mkdir"), mock.patch.object(self.core, "_screen_gid", return_value=None):
                with mock.patch("os.fchown"):
                    self.core.reset()
        self.assertEqual(0, self.core.status()["wait"])
        self.ask()

    def test_a_damaged_budget_file_locks_instead_of_forgetting(self) -> None:
        self.burn()
        with open(os.path.join(self.dirs["RM10_APPROVAL_STATE"], "budget.json"), "w") as file:
            file.write("{broken")
        self.assertEqual(86400, self.core.status()["wait"])
        self.t += 1000
        self.assertEqual(85400, self.core.status()["wait"])  # Saved: it does not slide

    def test_a_link_in_place_of_a_folder_is_refused(self) -> None:
        os.makedirs(os.path.dirname(self.dirs["RM10_APPROVAL_RUN"]), exist_ok=True)
        os.symlink(self.dirs["RM10_APPROVAL_STATE"], self.dirs["RM10_APPROVAL_RUN"])
        with self.assertRaises(self.core.Refused):
            self.core.status()

    def test_refuse_pauses(self) -> None:
        req = self.ask()
        self.t += 20
        with self.assertRaises(self.core.Refused) as cm:  # Not the request on the screen
            self.core.refuse("0" * 16)
        self.assertEqual("mismatch", cm.exception.reason)
        with self.assertRaises(self.core.Refused):
            self.core.refuse("../x")
        self.assertEqual("waiting", self.core.status()["state"])
        self.assertEqual("refused", self.core.refuse(req["id"])["state"])
        self.assertEqual("refused", self.reason(req))
        self.assertEqual("refused", self.core.status()["state"])
        self.t += 29
        with self.assertRaises(self.core.Refused):
            self.ask()
        self.t += 1
        self.ask()

    def test_cancel_ends_only_its_own_request_and_pauses_nothing(self) -> None:
        req = self.ask("install")
        self.assertFalse(self.core.cancel("ssh-key", req["id"]))  # Another kind
        self.assertFalse(self.core.cancel("install", "0" * 16))  # Another request
        self.assertTrue(os.path.exists(self.run_path("request.json")))
        self.assertTrue(self.core.cancel("install", req["id"]))
        self.assertFalse(os.path.exists(self.run_path("request.json")))  # The code goes with it
        self.assertEqual(self.core.status()["state"], "cancelled")
        self.assertFalse(self.core.cancel("install", req["id"]))  # Once
        self.assertEqual(self.reason(req, kind="install"), "none")
        self.t += 10  # Only the minimum interval between requests, no pause as after a refusal
        self.ask()

    def test_refuse_without_request_changes_nothing(self) -> None:
        self.assertEqual("none", self.core.refuse("0" * 16)["state"])
        self.ask()


class RootDirectTest(Base):
    def test_is_root_direct(self) -> None:
        env = {k: v for k, v in os.environ.items() if k != "SUDO_UID"}
        with mock.patch.dict(os.environ, env, clear=True):
            with mock.patch("os.geteuid", return_value=0):
                self.assertTrue(self.core.is_root_direct())
            with mock.patch("os.geteuid", return_value=1000):
                self.assertFalse(self.core.is_root_direct())
            with mock.patch("os.geteuid", return_value=0), mock.patch.dict(os.environ, {"SUDO_UID": "1000"}):
                self.assertFalse(self.core.is_root_direct())

    def test_reset_is_refused_through_sudo_or_unprivileged(self) -> None:
        with mock.patch("os.geteuid", return_value=1000):
            with self.assertRaises(self.core.Refused):
                self.core.reset()
        with mock.patch("os.geteuid", return_value=0), mock.patch.dict(os.environ, {"SUDO_UID": "1000"}):
            with self.assertRaises(self.core.Refused):
                self.core.reset()


class FilesTest(Base):
    def test_modes_and_atomic_names(self) -> None:
        self.ask()
        mode = lambda p: stat.S_IMODE(os.stat(p).st_mode)  # noqa: E731
        self.assertEqual(0o640, mode(self.run_path("request.json")))
        self.assertEqual(0o750, mode(self.dirs["RM10_APPROVAL_RUN"]))
        self.assertEqual(0o644, mode(os.path.join(self.dirs["RM10_APPROVAL_STATUS"], "status.json")))
        self.assertEqual(0o755, mode(self.dirs["RM10_APPROVAL_STATUS"]))
        self.assertEqual(0o700, mode(self.dirs["RM10_APPROVAL_STATE"]))
        self.assertEqual(0o600, mode(os.path.join(self.dirs["RM10_APPROVAL_STATE"], "budget.json")))
        for d in self.dirs.values():
            self.assertFalse([n for n in os.listdir(d) if n.endswith(".new")])

    def test_a_planted_link_is_not_followed(self) -> None:
        self.ask()
        target = os.path.join(self.dirs["RM10_APPROVAL_STATE"], "victim")
        os.symlink(target, self.run_path("request.json.new"))
        self.t += 20
        with mock.patch("os.unlink"):  # Without the clean-up that would remove the link first
            with self.assertRaises(OSError):
                self.ask()
        self.assertFalse(os.path.exists(target))

    def test_request_file_holds_the_code_status_does_not(self) -> None:
        req = self.ask()
        with open(self.run_path("request.json")) as file:
            stored = json.load(file)
        self.assertEqual((CODE, req["id"]), (stored["code"], stored["id"]))
        with open(os.path.join(self.dirs["RM10_APPROVAL_STATUS"], "status.json")) as file:
            public = file.read()
        self.assertNotIn(CODE, public)
        self.assertNotIn("code", json.loads(public))
        self.assertNotIn(CODE, json.dumps(self.core.status()))


class CodeSecrecyTest(Base):
    def test_the_code_never_reaches_output_or_messages(self) -> None:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            req = self.ask()
            self.core.status()
            seen = []
            for code in ("000000", "111111", "222222"):
                try:
                    self.confirm(req, code)
                except self.core.Refused as ex:
                    seen.append(str(ex))
            seen.append(json.dumps(self.core.status()))
        self.assertNotIn(CODE, out.getvalue() + err.getvalue() + json.dumps(req) + "".join(seen))


class CliTest(Base):
    def cli(self, *args: str, **extra: str) -> "subprocess.CompletedProcess[str]":
        group = grp.getgrgid(os.getgid()).gr_name  # The screen's group does not exist where the tests run
        env = {**self.dirs, "RM10_APPROVAL_GROUP": group, "PATH": os.environ.get("PATH", "")}
        env.update(extra)
        # -I as on the device: the script's folder is not on sys.path, so the module must load by its path
        return subprocess.run([sys.executable, "-I", os.path.join(_HELPERS, "approval"), *args],
                              capture_output=True, text=True, env=env, check=False)

    def real_clock(self) -> None:
        """The helper in the other process counts in the real boot clock."""
        self.t = load()._now()

    def test_cli_under_dash_i(self) -> None:
        self.real_clock()
        res = self.cli("status")
        self.assertEqual((0, "none"), (res.returncode, json.loads(res.stdout)["state"]))
        with mock.patch("secrets.randbelow", return_value=int(CODE)):
            req = self.ask()
        res = self.cli("status")
        self.assertEqual("waiting", json.loads(res.stdout)["state"])
        self.assertNotIn(CODE, res.stdout + res.stderr)
        res = self.cli("refuse", req["id"])
        self.assertEqual(("refused", 0), (json.loads(res.stdout)["state"], res.returncode))
        self.assertNotIn(CODE, res.stdout + res.stderr)

    def test_cli_refusals(self) -> None:
        # request and confirm are not commands: their subjects are for port-apply and sys-apply to check
        for args in (("request", "ssh-key", FP, "c"), ("request", "install", SUM, "1234"), ("confirm", "x"),
                     ("refuse",), ("refuse", "x"), ("refuse", "0" * 16, "x"), ("status\n",), ("refuse", "0" * 15 + "\n"), ()):
            res = self.cli(*args)
            self.assertEqual((2, ""), (res.returncode, res.stdout), args)
            self.assertNotEqual("", res.stderr)
        res = self.cli("reset", SUDO_UID="1000")  # Through sudo, or not root: never
        self.assertEqual(2, res.returncode)

    def test_cli_refuse_of_another_id_changes_nothing(self) -> None:
        self.real_clock()
        req = self.ask()
        res = self.cli("refuse", "f" * 16)
        self.assertEqual(2, res.returncode)
        self.assertIn("not the request on the screen", res.stderr)
        self.assertEqual("waiting", self.core.status()["state"])
        self.assertEqual(0, self.cli("refuse", req["id"]).returncode)


class TimerFilesTest(unittest.TestCase):
    """The image's wiring of the tick. These files are outside src/rm10-extras: skipped on a copy of the folder."""

    PKG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "os")

    def text(self, *parts: str) -> str:
        path = os.path.join(self.PKG, *parts)
        if not os.path.exists(path):
            self.skipTest("not in the repository")
        with open(path) as file:
            return file.read()

    def test_the_timer_runs_both_ticks_and_is_installed_and_enabled(self) -> None:
        service = self.text("package", "rm10-extras", "rm10-extras-tick.service")
        self.assertIn("ExecStart=-/usr/libexec/rm10-extras/approval tick\n", service)
        self.assertIn("ExecStart=-/usr/libexec/rm10-extras/auth-apply totp-tick\n", service)
        self.assertIn("OnUnitActiveSec=10min", self.text("package", "rm10-extras", "rm10-extras-tick.timer"))
        self.assertIn("rm10-extras-tick.timer", self.text("package", "rm10-extras", "rm10-extras.mk"))
        preset = self.text("board", "rm10", "rootfs-overlay", "usr", "lib", "systemd", "system-preset", "20-rm10.preset")
        self.assertIn("enable rm10-extras-tick.timer\n", preset)

    def test_the_screen_may_only_refuse(self) -> None:
        sudoers = self.text("package", "rm10-screen", "sudoers")
        self.assertNotIn("tick", sudoers)
        self.assertEqual(1, sudoers.count("rm10-extras/approval"))


class PressTest(Base):
    """A board without a front screen: the reset button approves a request, two numbers in a row."""

    def setUp(self) -> None:
        super().setUp()
        self.board("rm1pe")

    def board(self, name: str) -> None:
        path = os.path.join(os.path.dirname(self.dirs["RM10_APPROVAL_RUN"]), "os-release")
        with open(path, "w") as file:
            file.write(f"NAME=x\nBOARD={name}\n")
        self.core.OS_RELEASE = path
        self.core.is_root_direct = lambda: True

    def ask(self, kind: str = "install") -> dict:
        with mock.patch("secrets.randbelow", side_effect=[int(CODE), 1, 3]):  # 6, then 8
            return self.core.request(kind, self.subject(kind))

    def pressed(self, req: dict) -> str:
        try:
            self.core.confirm_pressed("install", self.subject("install"), req["id"])
        except self.core.Refused as ex:
            return ex.reason
        return "ok"

    def test_both_numbers_approve_once(self) -> None:
        req = self.ask()
        self.assertEqual({"step": 1, "n": 6}, req["presses"])
        self.assertEqual("unpressed", self.pressed(req))
        self.assertEqual("next", self.core.press(6))
        self.assertEqual({"step": 2, "n": 8}, self.core.status()["presses"])
        self.assertEqual("unpressed", self.pressed(req))
        self.assertEqual("approved", self.core.press(8))
        self.assertTrue(self.core.status()["approved"])
        self.assertEqual("none", self.core.press(8))
        self.assertEqual("ok", self.pressed(req))
        self.assertNotEqual("ok", self.pressed(req))

    def test_the_second_number_is_not_told_early(self) -> None:
        req = self.ask()
        self.assertNotIn("8", json.dumps(req["presses"]))
        self.assertEqual({"step": 1, "n": 6}, self.core.status()["presses"])

    def test_another_number_ends_the_request(self) -> None:
        for first in (True, False):
            req = self.ask()
            if first:
                self.assertEqual("next", self.core.press(6))
            self.assertEqual("miscounted", self.core.press(5))
            self.assertEqual("miscounted", self.pressed(req))
            self.assertEqual("none", self.core.press(6))
            self.t += 3600

    def test_the_code_is_not_taken_there(self) -> None:
        req = self.ask()
        self.assertEqual("mismatch", self.reason(req, CODE, "install"))

    def test_another_image_is_not_approved(self) -> None:
        req = self.ask()
        self.core.press(6)
        self.core.press(8)
        with self.assertRaises(self.core.Refused):
            self.core.confirm_pressed("install", {"sha256": "cd" * 32, "size": 1234}, req["id"])

    def test_it_expires(self) -> None:
        req = self.ask()
        self.core.press(6)
        self.core.press(8)
        self.t += 301
        self.assertEqual("expired", self.pressed(req))

    def test_the_web_cannot_press(self) -> None:
        self.ask()
        self.core.is_root_direct = lambda: False
        with self.assertRaises(self.core.Refused):
            self.core.press(6)
        self.assertEqual({"step": 1, "n": 6}, self.core.status()["presses"])

    def test_an_ssh_key_is_approved_the_same_way(self) -> None:
        req = self.ask("ssh-key")
        self.assertEqual({"step": 1, "n": 6}, req["presses"])
        self.assertEqual("mismatch", self.reason(req, CODE, "ssh-key"))
        self.core.press(6)
        self.core.press(8)
        with self.assertRaises(self.core.Refused):  # Not for an install
            self.core.confirm_pressed("install", self.subject("install"), req["id"])
        self.assertTrue(self.core.confirm_pressed("ssh-key", self.subject("ssh-key"), req["id"]))

    def test_a_board_with_a_screen_keeps_the_code(self) -> None:
        self.board("rm10")
        with mock.patch("secrets.randbelow", return_value=int(CODE)):
            key = self.core.request("ssh-key", self.subject("ssh-key"))
        self.assertNotIn("presses", key)
        self.t += 3600
        with mock.patch("secrets.randbelow", return_value=int(CODE)):
            req = self.core.request("install", self.subject("install"))
        self.assertNotIn("presses", req)
        self.assertEqual("none", self.core.press(6))
        self.assertEqual("unpressed", self.pressed(req))
        self.assertTrue(self.confirm(req, CODE, "install"))

    def test_the_numbers_stay_clear_of_the_recovery_gesture(self) -> None:
        for _ in range(40):
            req = self.core.request("install", self.subject("install"))
            self.assertIn(req["presses"]["n"], range(5, 10))
            self.t += 3600


if __name__ == "__main__":
    unittest.main()
