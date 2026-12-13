"""Checks of the System page helper's parsing; runs on the build machine."""

import importlib.machinery
import importlib.util
import os
import tempfile
from unittest import mock
import unittest

_PATH = os.path.join(os.path.dirname(__file__), "..", "helpers", "sys-apply")
_LOADER = importlib.machinery.SourceFileLoader("sys_apply", _PATH)
_SPEC = importlib.util.spec_from_loader("sys_apply", _LOADER)
assert _SPEC is not None
sys_apply = importlib.util.module_from_spec(_SPEC)
_LOADER.exec_module(sys_apply)


class SysApplyTest(unittest.TestCase):
    def test_os_release(self) -> None:
        text = 'NAME="Some OS"\nID=some\nBUILD_ID=abc123+\n# comment\n'
        self.assertEqual(sys_apply.os_release(text), {"NAME": "Some OS", "ID": "some", "BUILD_ID": "abc123+"})

    def test_slot_state(self) -> None:
        self.assertEqual(sys_apply.slot_state("booted=a active=a trial= tried=0 failed=b\n"),
                         {"booted": "a", "active": "a", "trial": "", "tried": "0", "failed": "b"})

    def test_policy_level(self) -> None:
        self.assertEqual(sys_apply.policy_level({"ACCESS_POLICY": "1"}), 1)
        for bad in ({}, {"ACCESS_POLICY": ""}, {"ACCESS_POLICY": "x"}, {"ACCESS_POLICY": "-3"}):
            self.assertEqual(sys_apply.policy_level(bad), 0)

    def test_rollback_policy(self) -> None:
        with mock.patch.object(sys_apply, "_running_level", lambda: 1):
            self.assertEqual(sys_apply.rollback_refusal("a", {"NAME": "x", "ACCESS_POLICY": "1"}), "")
            self.assertEqual(sys_apply.rollback_refusal("a", {"NAME": "x", "ACCESS_POLICY": "2"}), "")
            self.assertIn("older", sys_apply.rollback_refusal("a", {"NAME": "x", "ACCESS_POLICY": "0"}))
            self.assertIn("older", sys_apply.rollback_refusal("b", {"NAME": "x"}))  # Missing level: an older image
            self.assertEqual(sys_apply.rollback_refusal("b", {}), "Could not read this image")  # Unreadable
            self.assertEqual(sys_apply.rollback_refusal("", {}), "")  # Development path: os-slot decides
        with mock.patch.object(sys_apply, "_running_level", lambda: 0):
            self.assertEqual(sys_apply.rollback_refusal("a", {"NAME": "x"}), "")  # Running one is old too

    def test_rollback_unreadable_image_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as d, mock.patch.object(sys_apply, "OS_DIR", d):
            with self.assertRaises(sys_apply.Refused):  # No image in it: cannot be read
                sys_apply._other_release("a")

    def _main(self, args: list[str], state: str, other: dict, run_log: list) -> int:
        """Runs main() with os-slot, the other image's release and the running level faked."""
        def run(cmd: list[str], **_: object) -> mock.Mock:
            run_log.append(cmd)
            return mock.Mock(returncode=0, stdout=state, stderr="")
        with mock.patch.object(sys_apply.sys, "argv", ["sys-apply"] + args), \
                mock.patch.object(sys_apply.subprocess, "run", run), \
                mock.patch.object(sys_apply, "_release_of", lambda _image: other), \
                mock.patch.object(sys_apply, "_running_level", lambda: 1), \
                mock.patch.object(sys_apply.os, "execv", lambda *_: run_log.append(["execv"])), \
                mock.patch.object(sys_apply.os, "stat", lambda _p: mock.Mock(st_mtime_ns=1, st_size=1, st_ino=1)):
            try:
                sys_apply.main()
            except SystemExit as ex:
                return int(ex.code or 0)
        return 0

    def test_rollback_main_refuses_before_os_slot_try(self) -> None:
        state = "booted=a active=a trial= tried=0 failed=\n"
        log: list = []
        self.assertEqual(self._main(["rollback"], state, {"NAME": "x"}, log), 2)  # Older image
        self.assertFalse(any(c[:2] == [sys_apply.OS_SLOT, "try"] for c in log))
        self.assertNotIn(["execv"], log)
        log = []
        self.assertEqual(self._main(["rollback"], state, {"NAME": "x", "ACCESS_POLICY": "1"}, log), 0)
        self.assertIn([sys_apply.OS_SLOT, "try"], log)
        self.assertIn(["execv"], log)

    def test_restart_refused_during_a_trial_of_a_newer_policy(self) -> None:
        trial = "booted=b active=a trial=b tried=1 failed=\n"
        log: list = []
        self.assertEqual(self._main(["restart"], trial, {"NAME": "x"}, log), 2)  # Active image is level 0
        self.assertNotIn(["execv"], log)
        log = []
        self.assertEqual(self._main(["restart"], trial, {"NAME": "x", "ACCESS_POLICY": "1"}, log), 0)
        self.assertIn(["execv"], log)
        log = []  # Not a trial: nothing to wait for
        self.assertEqual(self._main(["restart"], "booted=a active=a trial= tried=0 failed=\n", {"NAME": "x"}, log), 0)
        # The web's factory reset waits the same way; it execs the reset only when allowed
        log = []
        self.assertEqual(self._main(["factory-reset"], trial, {"NAME": "x"}, log), 2)
        self.assertNotIn(["execv"], log)
        log = []
        self.assertEqual(self._main(["factory-reset"], trial, {"NAME": "x", "ACCESS_POLICY": "1"}, log), 0)
        self.assertIn(["execv"], log)
        self.assertEqual(sys_apply.restart_refusal(sys_apply.slot_state(trial.replace("trial=b", "trial="))), "")
        with mock.patch.object(sys_apply, "_release_of", mock.Mock(side_effect=OSError)), \
                mock.patch.object(sys_apply, "_running_level", lambda: 1):
            self.assertEqual(sys_apply.restart_refusal(sys_apply.slot_state(trial)), sys_apply.RESTART_WAIT)

    def test_firmware_reports_why_a_rollback_is_refused(self) -> None:
        def release(image: str) -> dict:
            return {} if image.endswith("b.squashfs") else {"NAME": "x", "ACCESS_POLICY": "0"}
        with tempfile.TemporaryDirectory() as d, mock.patch.object(sys_apply, "OS_DIR", d), \
                mock.patch.object(sys_apply, "_release_of", release), \
                mock.patch.object(sys_apply, "_running_level", lambda: 1), \
                mock.patch.object(sys_apply, "open", mock.mock_open(read_data='NAME="x"\nACCESS_POLICY=1\n'), create=True), \
                mock.patch.object(sys_apply.subprocess, "run",
                                  lambda *_a, **_k: mock.Mock(stdout="booted=a active=a trial= tried=0 failed=\n")):
            with mock.patch.object(sys_apply.os.path, "exists", lambda _p: True):
                fw = sys_apply.firmware()
        slots = {s["slot"]: s for s in fw["slots"]}
        self.assertEqual(slots["a"]["rollback_refused"], "")  # The running one
        self.assertEqual(slots["b"]["rollback_refused"], "Could not read this image")
        self.assertEqual(fw["restart_refused"], "")

    def test_read_release_file_stays_inside_the_image(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "usr/lib"))
            path = os.path.join(d, "usr/lib/os-release")
            with open(path, "w") as file:
                file.write("NAME=x\n" + "#" * 70000)
            self.assertEqual(len(sys_apply._read_release_file(d)), 64 * 1024)  # At most 64 KiB
            os.unlink(path)
            with tempfile.TemporaryDirectory() as elsewhere:
                outside = os.path.join(elsewhere, "outside")
                with open(outside, "w") as file:
                    file.write("NAME=evil\n")
                os.symlink(outside, path)
                with self.assertRaises(OSError):
                    sys_apply._read_release_file(d)  # A link that leaves the image is refused
            os.unlink(path)
            os.mkfifo(path)
            with self.assertRaises(OSError):
                sys_apply._read_release_file(d)  # Not a plain file

    def test_a_failed_cache_write_keeps_the_read(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            image = os.path.join(d, "a.squashfs")
            with open(image, "w") as file:
                file.write("one")
            real = tempfile.TemporaryDirectory
            with mock.patch.object(sys_apply, "_read_release_file", lambda _m: "NAME=x\n"), \
                    mock.patch.object(sys_apply.subprocess, "run", lambda *_a, **_k: mock.Mock()), \
                    mock.patch.object(sys_apply.tempfile, "TemporaryDirectory", lambda dir=None: real()), \
                    mock.patch.object(sys_apply.tempfile, "mkstemp", mock.Mock(side_effect=OSError("disk full"))):
                self.assertEqual(sys_apply._release_of(image), {"NAME": "x"})  # Not "unreadable"
            self.assertEqual([n for n in os.listdir(d) if n != "a.squashfs"], [])

    def test_release_cache_uses_its_own_temp_file(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            image = os.path.join(d, "a.squashfs")
            with open(image, "w") as file:
                file.write("one")
            real = tempfile.TemporaryDirectory
            seen: list[str] = []
            replace = os.replace
            with mock.patch.object(sys_apply, "_read_release_file", lambda _m: "NAME=x\n"), \
                    mock.patch.object(sys_apply.subprocess, "run", lambda *_a, **_k: mock.Mock()), \
                    mock.patch.object(sys_apply.tempfile, "TemporaryDirectory", lambda dir=None: real()), \
                    mock.patch.object(sys_apply.os, "replace", lambda a, b: seen.append(a) or replace(a, b)):
                sys_apply._release_of(image)
            self.assertEqual(len(seen), 1)
            self.assertNotEqual(seen[0], image + ".release.new")  # Not a name two calls would share
            self.assertTrue(os.path.exists(image + ".release"))

    def test_release_cache_key_follows_the_file(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            image = os.path.join(d, "a.squashfs")
            with open(image, "w") as file:
                file.write("one")
            mounts: list[int] = []
            real = tempfile.TemporaryDirectory
            with mock.patch.object(sys_apply, "_read_release_file", lambda _m: mounts.append(1) or "NAME=x\n"), \
                    mock.patch.object(sys_apply.subprocess, "run", lambda *_a, **_k: mock.Mock()), \
                    mock.patch.object(sys_apply.tempfile, "TemporaryDirectory", lambda dir=None: real()):
                sys_apply._release_of(image)
                sys_apply._release_of(image)
                self.assertEqual(len(mounts), 1)  # Cached
                with open(image, "w") as file:
                    file.write("other")  # Same second, new size: the cache is stale
                sys_apply._release_of(image)
                self.assertEqual(len(mounts), 2)

    def test_take_update(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            (image, slots) = (os.path.join(d, "image.squashfs"), os.path.join(d, "os"))
            saved = (sys_apply.UPDATE_IMAGE, sys_apply.OS_DIR, sys_apply.os.fchown)
            (sys_apply.UPDATE_IMAGE, sys_apply.OS_DIR) = (image, slots)
            sys_apply.os.fchown = lambda *_: None  # Root's step; the test is not root
            try:
                # A link the service planted is refused, not followed.
                target = os.path.join(d, "secret")
                with open(target, "wb") as file:
                    file.write(b"root's")
                os.symlink(target, image)
                with self.assertRaises(sys_apply.Refused):
                    sys_apply.take_update()
                os.unlink(image)
                with open(image, "wb") as file:
                    file.write(b"hsqs" + b"x" * 100)
                staged = sys_apply.take_update()
                with open(staged, "rb") as file:
                    self.assertEqual(file.read(4), b"hsqs")
                self.assertFalse(os.path.exists(image))
                self.assertEqual(os.stat(staged).st_mode & 0o777, 0o644)
            finally:
                (sys_apply.UPDATE_IMAGE, sys_apply.OS_DIR, sys_apply.os.fchown) = saved


if __name__ == "__main__":
    unittest.main()
