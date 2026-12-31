"""Checks of the System page helper's parsing; runs on the build machine."""

import ast
import contextlib
import grp
import hashlib
import importlib.machinery
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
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

    def test_health_failed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "health-failed")
            self.assertEqual(sys_apply.health_failed(path), "")
            for (text, want) in (("sshd.service 41\n", "sshd.service"), ("", ""), ("a b;rm 1\n", "a"),
                                 ("x;y 1\n", ""), ("modules 7\n", "modules")):
                with open(path, "w") as file:
                    file.write(text)
                self.assertEqual(sys_apply.health_failed(path), want)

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
                mock.patch.object(sys_apply, "soon", lambda _path: run_log.append(["soon"])), \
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
        self.assertNotIn(["soon"], log)
        log = []
        self.assertEqual(self._main(["rollback"], state, {"NAME": "x", "ACCESS_POLICY": "1"}, log), 0)
        self.assertIn([sys_apply.OS_SLOT, "try"], log)
        self.assertIn(["soon"], log)

    def test_restart_refused_during_a_trial_of_a_newer_policy(self) -> None:
        trial = "booted=b active=a trial=b tried=1 failed=\n"
        log: list = []
        self.assertEqual(self._main(["restart"], trial, {"NAME": "x"}, log), 2)  # Active image is level 0
        self.assertNotIn(["soon"], log)
        log = []
        self.assertEqual(self._main(["restart"], trial, {"NAME": "x", "ACCESS_POLICY": "1"}, log), 0)
        self.assertIn(["soon"], log)
        log = []  # Not a trial: nothing to wait for
        self.assertEqual(self._main(["restart"], "booted=a active=a trial= tried=0 failed=\n", {"NAME": "x"}, log), 0)
        # The web's factory reset waits the same way; it execs the reset only when allowed
        log = []
        self.assertEqual(self._main(["factory-reset"], trial, {"NAME": "x"}, log), 2)
        self.assertNotIn(["soon"], log)
        log = []
        self.assertEqual(self._main(["factory-reset"], trial, {"NAME": "x", "ACCESS_POLICY": "1"}, log), 0)
        self.assertIn(["soon"], log)
        self.assertEqual(sys_apply.restart_refusal(sys_apply.slot_state(trial.replace("trial=b", "trial="))), "")
        with mock.patch.object(sys_apply, "_release_of", mock.Mock(side_effect=OSError)), \
                mock.patch.object(sys_apply, "_running_level", lambda: 1):
            self.assertEqual(sys_apply.restart_refusal(sys_apply.slot_state(trial)), sys_apply.RESTART_WAIT)

    def test_restart_waits_for_the_answer_to_leave(self) -> None:
        execv = mock.Mock()
        with mock.patch.object(sys_apply.os, "execv", execv):
            for (result, now) in ((mock.Mock(returncode=0), False), (mock.Mock(returncode=1), True)):
                with mock.patch.object(sys_apply.subprocess, "run", return_value=result) as run:
                    sys_apply.soon(sys_apply.REBOOT)
                self.assertEqual(run.call_args.args[0], [*sys_apply.LATER, sys_apply.REBOOT])
                self.assertEqual(execv.called, now)  # At once only when systemd refused it
            for error in (OSError, sys_apply.subprocess.TimeoutExpired("systemd-run", 10)):
                execv.reset_mock()
                with mock.patch.object(sys_apply.subprocess, "run", side_effect=error):
                    sys_apply.soon(sys_apply.RESET)
                execv.assert_called_once_with(sys_apply.RESET, [sys_apply.RESET])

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


ALG = "ML-DSA-65"
_HELPER = os.path.abspath(_PATH)


def _has_mldsa() -> bool:
    try:
        proc = subprocess.run(["openssl", "list", "-signature-algorithms"], capture_output=True, text=True)
    except OSError:
        return False
    return ALG in proc.stdout


def _openssl(*args: str) -> None:
    subprocess.run(["openssl", *args], check=True, capture_output=True)


class VersionRuleTest(unittest.TestCase):
    def test_same_rule_as_the_service(self) -> None:
        # The helper cannot import the service's module (python3 -I), so the rule is written twice: it must agree
        path = os.path.join(os.path.dirname(__file__), "..", "rm10extras", "update.py")
        with open(path) as file:
            tree = ast.parse(file.read())
        node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "parse_version")
        space: dict = {"re": re}
        exec(compile(ast.Module([node], []), path, "exec"), space)
        versions = ["0.2.0", "0.2.0-dev.4", "v1.0.0", "1.0.0", "1.10.0", "1.9.9", "10.0.0-rc1", "", "x", "1.2", "1.2.3.4",
                    " 0.3.1 ", "v0.3.1-", "0.3.1-a-b", "1.2.3+build", "01.02.03", "٣.٤.٥"]
        for text in versions:
            self.assertEqual(sys_apply.parse_version(text), space["parse_version"](text), repr(text))


class InstallBase(unittest.TestCase):
    """install-update and install-request in a folder of their own, with os-slot, the approval state and the clock faked."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        self.os_dir = os.path.join(self.tmp, "os")
        self.update_dir = os.path.join(self.tmp, "update")
        os.makedirs(self.update_dir)
        self.slot = os.path.join(self.tmp, "os-slot")
        with open(self.slot, "w") as file:  # Moves the image as the real one does and says where it put it
            file.write(f'#!/bin/sh\n[ "$1" = install ] || exit 1\nmv "$2" "{self.tmp}/installed.squashfs"\n')
        os.chmod(self.slot, 0o755)
        self.env = {
            "RM10_APPROVAL_RUN": os.path.join(self.tmp, "run"),
            "RM10_APPROVAL_STATUS": os.path.join(self.tmp, "status"),
            "RM10_APPROVAL_STATE": os.path.join(self.tmp, "state"),
            "RM10_APPROVAL_GROUP": grp.getgrgid(os.getgid()).gr_name,
        }
        self.release = {"ACCESS_POLICY": "1"}  # What _release_of finds in any image
        self.key = os.path.join(self.tmp, "no-key.pem")
        self.t = 1000.0
        patches = [
            mock.patch.dict(os.environ, self.env),
            mock.patch.object(sys_apply, "OS_DIR", self.os_dir),
            mock.patch.object(sys_apply, "PENDING", os.path.join(self.os_dir, "incoming.squashfs")),
            mock.patch.object(sys_apply, "PENDING_INFO", os.path.join(self.os_dir, "incoming.json")),
            mock.patch.object(sys_apply, "PENDING_NEW", os.path.join(self.os_dir, "incoming.new")),
            mock.patch.object(sys_apply, "LOCK", os.path.join(self.os_dir, ".incoming.lock")),
            mock.patch.object(sys_apply, "UPDATE_DIR", self.update_dir),
            mock.patch.object(sys_apply, "OS_SLOT", self.slot),
            mock.patch.object(sys_apply, "RELEASE_KEY", self.key),
            mock.patch.object(sys_apply, "_extras_uid", lambda: os.getuid()),
            mock.patch.object(sys_apply, "_running_version", lambda: "0.2.0"),
            mock.patch.object(sys_apply, "_running_level", lambda: 1),
            mock.patch.object(sys_apply, "_release_of", lambda _p: self.release),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        self.core = sys_apply._approval()
        self.core._now = lambda: self.t
        self.core.is_root_direct = lambda: False
        patch = mock.patch.object(sys_apply, "_approval", lambda: self.core)
        patch.start()
        self.addCleanup(patch.stop)

    # helpers

    def stage(self, data: bytes | None = None, manifest: bytes | None = None, sig: bytes | None = None) -> bytes:
        data = data if data is not None else b"hsqs" + os.urandom(5000)
        for (name, content) in (("image.squashfs", data), ("manifest.json", manifest), ("manifest.json.sig", sig)):
            if content is not None:
                with open(os.path.join(self.update_dir, name), "wb") as file:
                    file.write(content)
        return data

    def staged(self, name: str = "image.squashfs") -> str:
        return os.path.join(self.update_dir, name)

    def run_main(self, *args: str, stdin: str = "") -> tuple[int, str, str]:
        (out, err) = (io.StringIO(), io.StringIO())
        code = 0
        with mock.patch.object(sys_apply.sys, "argv", ["sys-apply", *args]), mock.patch.object(sys, "stdin", io.StringIO(stdin)), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                sys_apply.main()
            except SystemExit as ex:
                code = int(ex.code or 0)
        return (code, out.getvalue(), err.getvalue())

    def installed(self) -> bytes | None:
        try:
            with open(os.path.join(self.tmp, "installed.squashfs"), "rb") as file:
                return file.read()
        except FileNotFoundError:
            return None

    def code(self) -> str:
        with open(os.path.join(self.env["RM10_APPROVAL_RUN"], "request.json")) as file:
            return json.load(file)["code"]

    def wrong_code(self) -> str:
        return "000000" if self.code() != "000000" else "111111"

    def request(self) -> dict:
        (rc, out, err) = self.run_main("install-request")
        self.assertEqual(rc, 0, err)
        return json.loads(out)

    def info(self) -> dict:
        with open(sys_apply.PENDING_INFO) as file:
            return json.load(file)

    def incoming(self) -> list[str]:
        return sorted(n for n in os.listdir(self.os_dir) if n.startswith("incoming"))


class TakeTest(InstallBase):
    def test_the_copy_is_not_the_staged_file(self) -> None:
        data = self.stage()
        writer = os.open(self.staged(), os.O_WRONLY)  # The service keeps its descriptor
        self.addCleanup(os.close, writer)
        before = os.stat(self.staged())
        (path, digest, size) = sys_apply.take_update(os.path.join(self.os_dir, "copy"))
        os.write(writer, b"XXXXXXXX")  # Written through the old descriptor after the take
        with open(path, "rb") as file:
            self.assertEqual(file.read(), data)
        info = os.stat(path)
        self.assertEqual(info.st_nlink, 1)
        self.assertNotEqual(info.st_ino, before.st_ino)
        self.assertEqual(info.st_mode & 0o777, 0o600)
        self.assertEqual(digest, hashlib.sha256(data).hexdigest())
        self.assertEqual(size, len(data))
        self.assertFalse(os.path.exists(self.staged()))  # The source is gone

    def test_keep_source(self) -> None:
        self.stage()
        sys_apply.take_update(os.path.join(self.os_dir, "copy"), keep_source=True)
        self.assertTrue(os.path.exists(self.staged()))

    def test_a_link_is_refused(self) -> None:
        elsewhere = os.path.join(self.tmp, "elsewhere")
        with open(elsewhere, "wb") as file:
            file.write(b"hsqs")
        os.symlink(elsewhere, self.staged())
        with self.assertRaises(sys_apply.Refused):
            sys_apply.take_update(os.path.join(self.os_dir, "copy"))
        self.assertFalse(os.path.exists(os.path.join(self.os_dir, "copy")))

    def test_a_file_that_is_not_the_services_is_refused(self) -> None:
        self.stage()
        with mock.patch.object(sys_apply, "_extras_uid", lambda: os.getuid() + 1):
            with self.assertRaises(sys_apply.Refused):
                sys_apply.take_update(os.path.join(self.os_dir, "copy"))
            self.assertEqual(sys_apply._take_small("manifest.json", 10), b"")

    def test_nothing_staged_and_not_a_plain_file(self) -> None:
        with self.assertRaises(sys_apply.Refused):
            sys_apply.take_update(os.path.join(self.os_dir, "copy"))
        os.mkfifo(self.staged())
        with self.assertRaises(sys_apply.Refused):
            sys_apply.take_update(os.path.join(self.os_dir, "copy"))

    def test_too_large_leaves_no_copy(self) -> None:
        self.stage(b"hsqs" + b"0" * 100)
        with mock.patch.object(sys_apply, "IMAGE_MAX", 50), self.assertRaises(sys_apply.Refused):
            sys_apply.take_update(os.path.join(self.os_dir, "copy"))
        self.assertFalse(os.path.exists(os.path.join(self.os_dir, "copy")))

    def test_small_files_have_a_limit(self) -> None:
        self.stage(manifest=b"x" * 10)
        self.assertEqual(sys_apply._take_small("manifest.json", 10), b"x" * 10)
        self.assertEqual(sys_apply._take_small("manifest.json", 9), b"")


class UnsignedTest(InstallBase):
    def test_install_update_without_a_code_refuses_an_unsigned_image(self) -> None:
        self.stage()
        (rc, _, err) = self.run_main("install-update")
        self.assertEqual(rc, 2)
        self.assertIn("code", err)
        self.assertIsNone(self.installed())
        self.assertTrue(os.path.exists(self.staged()))  # Left for install-request
        self.assertEqual(self.incoming(), [])

    def test_request_without_an_image_does_not_bother_anyone(self) -> None:
        (rc, _, err) = self.run_main("install-request")
        self.assertEqual(rc, 2)
        self.assertIn("no image", err)
        self.assertFalse(os.path.exists(os.path.join(self.env["RM10_APPROVAL_RUN"], "request.json")))

    def test_request_keeps_the_copy_and_never_prints_the_code(self) -> None:
        data = self.stage()
        (rc, out, err) = self.run_main("install-request")
        self.assertEqual(rc, 0, err)
        doc = json.loads(out)
        self.assertEqual(sorted(doc), ["expires_in", "id", "kind", "what"])
        self.assertEqual(doc["kind"], "install")
        self.assertIn(hashlib.sha256(data).hexdigest()[:16], doc["what"])
        self.assertNotIn(self.code(), out + err)
        self.assertFalse(os.path.exists(self.staged()))
        self.assertEqual(self.incoming(), ["incoming.json", "incoming.squashfs"])
        with open(sys_apply.PENDING, "rb") as file:
            self.assertEqual(file.read(), data)
        self.assertEqual(os.stat(sys_apply.PENDING).st_mode & 0o777, 0o600)
        self.assertEqual(self.info()["id"], doc["id"])

    def test_the_policy_is_not_read_before_approval(self) -> None:
        self.stage()
        with mock.patch.object(sys_apply, "_release_of", mock.Mock(side_effect=AssertionError("mounted"))):
            self.request()

    def test_wrong_code_installs_nothing_and_the_right_one_installs_the_same_copy(self) -> None:
        data = self.stage()
        req = self.request()
        wrong = self.wrong_code()
        (rc, out, err) = self.run_main("install-update", "--id", req["id"], "--code", "-", stdin=wrong + "\n")
        self.assertEqual(rc, 2)
        self.assertIn("Wrong code", err)
        self.assertNotIn(wrong, out + err)
        self.assertNotIn(self.code(), out + err)
        self.assertIsNone(self.installed())
        self.assertIn("incoming.squashfs", self.incoming())  # Still waiting: two tries left
        (rc, out, err) = self.run_main("install-update", "--id", req["id"], "--code", "-", stdin=self.code() + "\n")
        self.assertEqual(rc, 0, err)
        self.assertEqual(self.installed(), data)
        self.assertEqual(self.incoming(), [])
        # The code is spent
        self.stage()
        (rc, _, err) = self.run_main("install-update", "--id", req["id"], "--code", "000000")
        self.assertEqual(rc, 2)

    def test_the_reset_button_approves_on_a_board_without_a_screen(self) -> None:
        data = self.stage()
        with mock.patch.object(self.core, "by_button", lambda: True):
            req = self.request()
        (rc, _, err) = self.run_main("install-update", "--id", req["id"], "--pressed")
        self.assertEqual(rc, 2)
        self.assertIn("not pressed yet", err)
        self.assertIsNone(self.installed())
        self.assertIn("incoming.squashfs", self.incoming())
        with mock.patch.object(self.core, "is_root_direct", lambda: True):
            self.core.press(req["presses"]["n"])
            self.core.press(self.core.status()["presses"]["n"])
        (rc, _, err) = self.run_main("install-update", "--id", req["id"], "--pressed")
        self.assertEqual(rc, 0, err)
        self.assertEqual(self.installed(), data)
        self.assertEqual(self.incoming(), [])

    def test_pressed_does_not_pass_where_the_code_is_asked(self) -> None:
        self.stage()
        req = self.request()
        (rc, _, _) = self.run_main("install-update", "--id", req["id"], "--pressed")
        self.assertEqual(rc, 2)
        self.assertIsNone(self.installed())

    def test_install_update_needs_both_the_id_and_the_code(self) -> None:
        self.stage()
        req = self.request()
        (rc, _, _) = self.run_main("install-update", "--id", req["id"])
        self.assertEqual(rc, 2)
        (rc, _, _) = self.run_main("install-update", "--code", self.code())
        self.assertEqual(rc, 2)
        self.assertIsNone(self.installed())

    def test_the_code_as_an_argument_is_refused_through_sudo(self) -> None:
        self.stage()
        req = self.request()
        with mock.patch.dict(os.environ, {"SUDO_UID": "1000"}):  # As through sudo
            (rc, _, err) = self.run_main("install-update", "--id", req["id"], "--code", self.code())
        self.assertEqual(rc, 2)
        self.assertIn("--code -", err)
        self.assertIsNone(self.installed())
        self.assertIn("incoming.squashfs", self.incoming())  # Not even tried: the request keeps its tries
        self.assertEqual(self.core.status()["tries_left"], 3)

    def test_another_id_does_not_install(self) -> None:
        self.stage()
        self.request()
        (rc, _, _) = self.run_main("install-update", "--id", "0" * 16, "--code", "-", stdin=self.code() + "\n")
        self.assertEqual(rc, 2)
        self.assertIsNone(self.installed())

    def test_a_copy_that_changed_is_not_what_was_approved(self) -> None:
        self.stage()
        req = self.request()
        with open(sys_apply.PENDING, "ab") as file:
            file.write(b"more")
        (rc, _, err) = self.run_main("install-update", "--id", req["id"], "--code", "-", stdin=self.code() + "\n")
        self.assertEqual(rc, 2)
        self.assertIn("not what the screen is showing", err)
        self.assertIsNone(self.installed())

    def test_a_copy_with_another_link_is_not_installed(self) -> None:
        self.stage()
        req = self.request()
        os.link(sys_apply.PENDING, os.path.join(self.tmp, "second-name"))
        (rc, _, _) = self.run_main("install-update", "--id", req["id"], "--code", "-", stdin=self.code() + "\n")
        self.assertEqual(rc, 2)
        self.assertIsNone(self.installed())

    def test_a_failed_install_after_the_code_asks_again(self) -> None:
        self.stage()
        req = self.request()
        with open(self.slot, "w") as file:
            file.write("#!/bin/sh\necho nope >&2\nexit 1\n")
        (rc, _, err) = self.run_main("install-update", "--id", req["id"], "--code", "-", stdin=self.code() + "\n")
        self.assertEqual(rc, 2)
        self.assertIn("nope", err)
        self.assertEqual(self.incoming(), [])  # No copy kept; the code is spent

    def test_root_directly_installs_without_a_code(self) -> None:
        data = self.stage()
        self.core.is_root_direct = lambda: True
        (rc, _, err) = self.run_main("install-update")
        self.assertEqual(rc, 0, err)
        self.assertEqual(self.installed(), data)
        self.assertFalse(os.path.exists(self.staged()))

    def test_bad_arguments(self) -> None:
        self.stage()
        for args in (["install-update", "--code", "-"], ["install-update", "x"], ["install-request", "x"]):
            self.assertEqual(self.run_main(*args)[0], 2, args)


class SweepTest(InstallBase):
    def test_expired_request_takes_its_copy(self) -> None:
        self.stage()
        self.request()
        self.t += self.core.LIFETIME + 1
        self.assertEqual(self.run_main("firmware-nothing")[0], 2)  # Any call sweeps, even a refused one
        self.assertEqual(self.incoming(), [])

    def test_waiting_request_keeps_its_copy(self) -> None:
        self.stage()
        self.request()
        self.t += 20
        sys_apply.sweep()
        self.assertEqual(self.incoming(), ["incoming.json", "incoming.squashfs"])

    def test_refused_and_replaced_requests(self) -> None:
        self.stage()
        self.core.refuse(self.request()["id"])
        sys_apply.sweep()
        self.assertEqual(self.incoming(), [])
        self.t += 100
        self.stage()
        first = self.request()
        self.t += 20
        self.core.request("ssh-key", {"fingerprint": "SHA256:" + "A" * 43, "comment": ""})  # Replaces it
        sys_apply.sweep()
        self.assertEqual(self.incoming(), [])
        (rc, _, _) = self.run_main("install-update", "--id", first["id"], "--code", "-", stdin="000000\n")
        self.assertEqual(rc, 2)

    def test_leftovers_without_a_request_are_dropped(self) -> None:
        os.makedirs(self.os_dir)
        for name in ("incoming.squashfs", "incoming.new", "incoming.squashfs.release", "incoming.json"):
            with open(os.path.join(self.os_dir, name), "w") as file:
                file.write("old")
        self.assertEqual(self.run_main("sweep")[0], 0)
        self.assertEqual(self.incoming(), [])

    def test_a_copy_without_its_info_is_dropped(self) -> None:
        self.stage()
        self.request()
        os.unlink(sys_apply.PENDING_INFO)
        sys_apply.sweep()
        self.assertEqual(self.incoming(), [])

    def test_install_cancel_drops_the_copy_and_ends_the_request(self) -> None:
        self.stage()
        req = self.request()
        self.t += 20
        self.assertEqual(self.run_main("install-cancel")[0], 0)
        self.assertEqual(self.incoming(), [])
        self.assertEqual(self.core.status()["state"], "cancelled")
        self.assertFalse(os.path.exists(os.path.join(self.env["RM10_APPROVAL_RUN"], "request.json")))  # The screen lets go
        # Nobody refused: no pause for the next request, only the minimum interval
        self.t += 10
        self.stage()
        self.request()
        self.assertEqual(self.run_main("install-cancel")[0], 0)
        self.assertEqual(self.run_main("install-cancel")[0], 0)  # Nothing to drop is not an error
        (rc, _, _) = self.run_main("install-update", "--id", req["id"], "--code", "-", stdin="000000\n")
        self.assertEqual(rc, 2)

    def test_install_cancel_leaves_another_kind_of_request(self) -> None:
        self.stage()
        self.request()
        self.t += 20
        self.core.request("ssh-key", {"fingerprint": "SHA256:" + "A" * 43, "comment": ""})  # Replaces it
        self.run_main("install-cancel")
        self.assertEqual(self.core.status()["state"], "waiting")  # The key's request is not the install's to end

    def test_a_new_request_replaces_the_old_copy(self) -> None:
        self.stage(b"hsqs-one")
        self.request()
        self.t += 20
        two = self.stage(b"hsqs-two")
        req = self.request()
        with open(sys_apply.PENDING, "rb") as file:
            self.assertEqual(file.read(), two)
        self.assertEqual(self.info()["id"], req["id"])

    def test_a_refused_request_leaves_the_earlier_copy_alone(self) -> None:
        one = self.stage(b"hsqs-one")
        self.request()
        self.stage(b"hsqs-two")  # Asking again at once is too soon
        (rc, _, err) = self.run_main("install-request")
        self.assertEqual(rc, 2)
        self.assertIn("wait", err)
        with open(sys_apply.PENDING, "rb") as file:
            self.assertEqual(file.read(), one)
        self.assertEqual(self.incoming(), ["incoming.json", "incoming.squashfs"])


@unittest.skipUnless(_has_mldsa(), "this OpenSSL has no ML-DSA (needs 3.5 or newer)")
class SignedTest(InstallBase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.keys = tempfile.TemporaryDirectory()
        cls.private = os.path.join(cls.keys.name, "key.pem")
        cls.public = os.path.join(cls.keys.name, "pub.pem")
        cls.other = os.path.join(cls.keys.name, "other.pem")
        _openssl("genpkey", "-algorithm", ALG, "-out", cls.private)
        _openssl("pkey", "-in", cls.private, "-pubout", "-out", cls.public)
        _openssl("genpkey", "-algorithm", ALG, "-out", cls.other)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.keys.cleanup()

    def setUp(self) -> None:
        super().setUp()
        patch = mock.patch.object(sys_apply, "RELEASE_KEY", self.public)
        patch.start()
        self.addCleanup(patch.stop)

    def sign(self, data: bytes, key: str | None = None) -> bytes:
        path = os.path.join(self.tmp, "m")
        with open(path, "wb") as file:
            file.write(data)
        _openssl("pkeyutl", "-sign", "-inkey", key or self.private, "-rawin", "-in", path, "-out", path + ".sig")
        with open(path + ".sig", "rb") as file:
            return file.read()

    def stage_signed(self, version: str = "0.3.0", key: str | None = None, lie: bool = False) -> bytes:
        data = b"hsqs" + os.urandom(5000)
        digest = hashlib.sha256(data if not lie else b"other").hexdigest()
        manifest = json.dumps({"version": version, "build": "abc", "sha256": digest, "size": len(data)}).encode()
        return self.stage(data, manifest, self.sign(manifest, key))

    def test_signed_valid_and_newer_installs_without_a_code(self) -> None:
        data = self.stage_signed()
        (rc, _, err) = self.run_main("install-update")
        self.assertEqual(rc, 0, err)
        self.assertEqual(self.installed(), data)
        self.assertEqual(sorted(os.listdir(self.update_dir)), [])  # Image, manifest and signature are all taken
        self.assertEqual(self.incoming(), [])
        self.assertFalse(os.path.exists(os.path.join(self.env["RM10_APPROVAL_RUN"], "request.json")))

    def test_a_signature_by_another_key_needs_the_code(self) -> None:
        self.stage_signed(key=self.other)
        (rc, _, err) = self.run_main("install-update")
        self.assertEqual(rc, 2)
        self.assertIn("does not match the project key", err)
        self.assertIsNone(self.installed())
        self.assertTrue(os.path.exists(self.staged()))

    def test_a_manifest_that_was_changed_needs_the_code(self) -> None:
        data = self.stage_signed()
        with open(self.staged("manifest.json"), "ab") as file:
            file.write(b" ")
        self.assertEqual(self.run_main("install-update")[0], 2)
        self.assertIsNone(self.installed())
        self.assertTrue(data)

    def test_an_image_that_is_not_the_signed_one_needs_the_code(self) -> None:
        self.stage_signed(lie=True)
        (rc, _, err) = self.run_main("install-update")
        self.assertEqual(rc, 2)
        self.assertIn("does not match its signed manifest", err)
        self.assertIsNone(self.installed())

    def test_an_older_or_equal_signed_version_needs_the_code(self) -> None:
        for version in ("0.1.9", "0.2.0", "0.2.0-dev.1", "x"):
            self.stage_signed(version)
            (rc, _, err) = self.run_main("install-update")
            self.assertEqual(rc, 2, version)
            self.assertIn("not newer", err)
            self.assertIsNone(self.installed())

    def test_a_pre_release_of_the_running_version_is_not_newer_but_its_release_is(self) -> None:
        with mock.patch.object(sys_apply, "_running_version", lambda: "0.3.0-dev.2"):
            self.stage_signed("0.3.0")
            self.assertEqual(self.run_main("install-update")[0], 0)

    def test_a_lower_access_policy_needs_the_code(self) -> None:
        for release in ({"ACCESS_POLICY": "0"}, {}):
            self.release = release
            self.stage_signed()
            (rc, _, err) = self.run_main("install-update")
            self.assertEqual(rc, 2)
            self.assertIn("lower access rules", err)
            self.assertIsNone(self.installed())
        self.release = {"ACCESS_POLICY": "2"}
        self.stage_signed()
        self.assertEqual(self.run_main("install-update")[0], 0)

    def test_an_unreadable_image_counts_as_a_lower_policy(self) -> None:
        self.stage_signed()
        with mock.patch.object(sys_apply, "_release_of", mock.Mock(side_effect=OSError)):
            self.assertEqual(self.run_main("install-update")[0], 2)
        self.assertIsNone(self.installed())

    def test_a_missing_or_oversized_signature_needs_the_code(self) -> None:
        self.stage_signed()
        os.unlink(self.staged("manifest.json.sig"))
        self.assertEqual(self.run_main("install-update")[0], 2)
        self.stage_signed()
        with open(self.staged("manifest.json.sig"), "ab") as file:
            file.write(b"0" * sys_apply.SIG_MAX)
        self.assertEqual(self.run_main("install-update")[0], 2)
        self.assertIsNone(self.installed())

    def test_the_signed_image_is_not_asked_about(self) -> None:
        self.stage_signed()
        (rc, _, err) = self.run_main("install-request")
        self.assertEqual(rc, 2)
        self.assertIn("needs no code", err)
        self.assertEqual(self.incoming(), [])
        self.assertTrue(os.path.exists(self.staged()))
        self.assertFalse(os.path.exists(os.path.join(self.env["RM10_APPROVAL_RUN"], "request.json")))

    def test_a_signed_image_of_a_lower_policy_asks_and_installs_with_the_code(self) -> None:
        self.release = {"ACCESS_POLICY": "0"}
        data = self.stage_signed()
        req = self.request()
        (rc, _, err) = self.run_main("install-update", "--id", req["id"], "--code", "-", stdin=self.code() + "\n")
        self.assertEqual(rc, 0, err)
        self.assertEqual(self.installed(), data)

    def test_a_signed_image_that_is_staged_again_without_a_signature_is_not_trusted(self) -> None:
        # The service staged a signed pair, then a different image: the manifest no longer fits it
        self.stage_signed()
        self.stage(b"hsqs" + os.urandom(100))
        (rc, _, _) = self.run_main("install-update")
        self.assertEqual(rc, 2)


class SmokeTest(InstallBase):
    def test_it_loads_the_approval_module_under_dash_i(self) -> None:
        # python3 -I leaves the helper's folder off sys.path: the shared module must load by its path. The
        # constants point at the temp folders (the helper takes no environment: sudo resets it).
        data = self.stage()
        script = (
            "import importlib.machinery, importlib.util, os, sys\n"
            "path = sys.argv[1]\n"
            "loader = importlib.machinery.SourceFileLoader('sys_apply', path)\n"
            "spec = importlib.util.spec_from_loader('sys_apply', loader)\n"
            "m = importlib.util.module_from_spec(spec); loader.exec_module(m)\n"
            "d = os.environ['T_OS']\n"
            "m.OS_DIR = d; m.PENDING = d + '/incoming.squashfs'; m.PENDING_INFO = d + '/incoming.json'\n"
            "m.PENDING_NEW = d + '/incoming.new'; m.LOCK = d + '/.incoming.lock'; m.UPDATE_DIR = os.environ['T_UPDATE']\n"
            "m._extras_uid = lambda: os.getuid()\n"
            "sys.argv = ['sys-apply'] + sys.argv[2:]\n"
            "m.main()\n"
        )
        env = {**os.environ, **self.env, "T_OS": self.os_dir, "T_UPDATE": self.update_dir}
        done = subprocess.run([sys.executable, "-I", "-c", script, _HELPER, "install-request"], env=env,
                              capture_output=True, text=True, check=False)
        self.assertEqual(done.returncode, 0, done.stderr)
        req = json.loads(done.stdout)
        self.assertEqual(req["kind"], "install")
        self.assertNotIn(self.code(), done.stdout + done.stderr)
        with open(os.path.join(self.os_dir, "incoming.squashfs"), "rb") as file:
            self.assertEqual(file.read(), data)
        wrong = subprocess.run([sys.executable, "-I", "-c", script, _HELPER, "install-update", "--id", req["id"], "--code", "-"],
                               env=env, input=self.wrong_code() + "\n", capture_output=True, text=True, check=False)
        self.assertEqual(wrong.returncode, 2)
        self.assertIn("Wrong code", wrong.stderr)
        cancel = subprocess.run([sys.executable, "-I", "-c", script, _HELPER, "install-cancel"], env=env,
                                capture_output=True, text=True, check=False)
        self.assertEqual(cancel.returncode, 0, cancel.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.os_dir, "incoming.squashfs")))


if __name__ == "__main__":
    unittest.main()
