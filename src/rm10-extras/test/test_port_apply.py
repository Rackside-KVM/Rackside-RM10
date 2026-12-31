"""Checks of the privacy and ports helper's validation; runs on the build machine."""

import importlib.machinery
import importlib.util
import os
import unittest

_PATH = os.path.join(os.path.dirname(__file__), "..", "helpers", "port-apply")
_LOADER = importlib.machinery.SourceFileLoader("port_apply", _PATH)
_SPEC = importlib.util.spec_from_loader("port_apply", _LOADER)
assert _SPEC is not None
port_apply = importlib.util.module_from_spec(_SPEC)
_LOADER.exec_module(port_apply)

GETTY_ARG = "kvmd-otg-getty@ttyGS0.service"


class PortApplyTest(unittest.TestCase):
    def test_no_identity_commands(self) -> None:
        # The USB identity and the EDID are not changed from here (as on PiKVM: only root, in kvmd's override).
        self.assertFalse(hasattr(port_apply, "usb"))
        self.assertFalse(hasattr(port_apply, "edid"))

    def test_media(self) -> None:
        import tempfile
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp:
            flag, yaml = os.path.join(tmp, "media"), os.path.join(tmp, "55-media.yaml")
            restarts: list[bool] = []
            with mock.patch.object(port_apply, "MEDIA_FLAG", flag), mock.patch.object(port_apply, "MEDIA_YAML", yaml), \
                    mock.patch.object(port_apply, "_restart_usb", lambda: restarts.append(True) or True):
                port_apply.media(["off"])
                with open(flag) as file:
                    self.assertEqual(file.read(), "0\n")
                with open(yaml) as file:
                    text = file.read()
                self.assertIn("type: disabled", text)
                self.assertEqual(text, port_apply.MEDIA_OFF)
                port_apply.media(["on"])
                with open(flag) as file:
                    self.assertEqual(file.read(), "1\n")
                self.assertFalse(os.path.exists(yaml))
                port_apply.media(["on"])  # Already on: nothing to remove
                self.assertEqual(len(restarts), 3)
                for bad in ([], ["maybe"], ["on", "off"]):
                    with self.assertRaises(port_apply.Refused):
                        port_apply.media(bad)
            # A restart that fails puts the files back as they were (on, then off), and says so.
            for (before, change) in (("on", "off"), ("off", "on")):
                with mock.patch.object(port_apply, "MEDIA_FLAG", flag), \
                        mock.patch.object(port_apply, "MEDIA_YAML", yaml), \
                        mock.patch.object(port_apply, "_restart_usb", lambda: True):
                    port_apply.media([before])
                with mock.patch.object(port_apply, "MEDIA_FLAG", flag), \
                        mock.patch.object(port_apply, "MEDIA_YAML", yaml), \
                        mock.patch.object(port_apply, "_restart_usb", lambda: False):
                    with self.assertRaises(port_apply.Refused):
                        port_apply.media([change])
                with open(flag) as file:
                    self.assertEqual(file.read(), "1\n" if before == "on" else "0\n")
                self.assertEqual(os.path.exists(yaml), before == "off")

    def test_media_text_matches_kvmd_state(self) -> None:
        import re
        repo = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..")
        if not os.path.isdir(os.path.join(repo, "os", "board")):
            # The image build runs these tests on a copy of this folder alone; the repository's own run covers it.
            self.skipTest("outside the repository")
        path = os.path.join(repo, "os", "board", "rm10", "rootfs-overlay", "usr", "libexec", "rm10", "kvmd-state")
        with open(path) as file:
            found = re.search(r"printf '([^']*)' > /etc/kvmd/override.d/55-media.yaml", file.read())
        self.assertIsNotNone(found)
        assert found is not None
        self.assertEqual(found.group(1).replace("\\n", "\n"), port_apply.MEDIA_OFF)

    def test_usb_restart_order(self) -> None:
        from unittest import mock
        calls: list[list[str]] = []

        def run(cmd: list[str], check: bool = False) -> mock.Mock:
            calls.append(cmd[1:])
            return mock.Mock(returncode=0)
        with mock.patch.object(port_apply.subprocess, "run", run):
            self.assertTrue(port_apply._restart_usb())
        # os-commit is started again last: a stop of kvmd must not leave an update trial unconfirmed.
        self.assertEqual(calls, [["stop", "kvmd.service"], ["restart", "kvmd-otg.service"], ["start", "kvmd.service"],
                                 ["restart", "--no-block", "os-commit.service"]])
        calls.clear()

        def fail(cmd: list[str], check: bool = False) -> mock.Mock:
            calls.append(cmd[1:])
            return mock.Mock(returncode=1 if cmd[2] == "kvmd-otg.service" else 0)
        with mock.patch.object(port_apply.subprocess, "run", fail):
            self.assertFalse(port_apply._restart_usb())  # kvmd still starts again, and os-commit runs
        self.assertEqual(calls[-2:], [["start", "kvmd.service"], ["restart", "--no-block", "os-commit.service"]])

    def test_media_kept_on_by_root_override(self) -> None:
        import tempfile
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp:
            flag, yaml = os.path.join(tmp, "media"), os.path.join(tmp, "55-media.yaml")
            with mock.patch.object(port_apply, "MEDIA_FLAG", flag), mock.patch.object(port_apply, "MEDIA_YAML", yaml), \
                    mock.patch.object(port_apply, "_restart_usb", lambda: True), \
                    mock.patch.object(port_apply, "_gadget_has_drive", lambda: True):
                with self.assertRaises(port_apply.Refused) as ctx:
                    port_apply.media(["off"])  # The gadget still has the drive
                self.assertIn("override.yaml", str(ctx.exception))
                with open(flag) as file:
                    self.assertEqual(file.read(), "1\n")  # Back to what it was
                self.assertFalse(os.path.exists(yaml))
            with mock.patch.object(port_apply, "MEDIA_FLAG", flag), mock.patch.object(port_apply, "MEDIA_YAML", yaml), \
                    mock.patch.object(port_apply, "_restart_usb", lambda: True), \
                    mock.patch.object(port_apply, "_gadget_has_drive", lambda: False):
                port_apply.media(["off"])  # The gadget agrees
                self.assertTrue(os.path.exists(yaml))

    def test_serial_restores_on_a_failed_restart(self) -> None:
        import tempfile
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp:
            (flag, yaml, passwd) = (os.path.join(tmp, "serial"), os.path.join(tmp, "50.yaml"), os.path.join(tmp, "pw"))
            open(passwd, "w").close()
            shadow = os.path.join(tmp, "shadow")
            with open(shadow, "w") as file:
                file.write("root:$6$saltsalt$" + "a" * 86 + ":::::::\n")
            notice = os.path.join(tmp, "lockout")
            runs: list[list[str]] = []
            patches = [mock.patch.object(port_apply, "SHADOW", shadow), mock.patch.object(port_apply, "SERIAL_LOCKOUT", notice),
                       mock.patch.object(port_apply, "SERIAL_LOGIN_COUNT", os.path.join(tmp, "count")),
                       mock.patch.object(port_apply, "SERIAL_FLAG", flag), mock.patch.object(port_apply, "SERIAL_YAML", yaml),
                       mock.patch.object(port_apply, "ROOT_PASSWD", passwd),
                       mock.patch.object(port_apply, "DEV_YAML", os.path.join(tmp, "none")),
                       mock.patch.object(port_apply.subprocess, "run", lambda cmd, **_: runs.append(cmd) or mock.Mock(returncode=0))]
            for p in patches:
                p.start()
            try:
                with mock.patch.object(port_apply, "_restart_usb", lambda: False):
                    with self.assertRaises(port_apply.Refused):
                        port_apply.serial(["on"])
                with open(flag) as file:
                    self.assertEqual(file.read(), "0\n")
                self.assertFalse(os.path.exists(yaml))
                self.assertFalse(any("start" in c and "--no-block" in c for c in runs))  # No getty on a failure
                with mock.patch.object(port_apply, "_restart_usb", lambda: True):
                    port_apply.serial(["on"])  # No traceback from the getty start either
                self.assertTrue(os.path.exists(yaml))
                count = os.path.join(tmp, "count")
                # A restart that fails after a rollback or a lockout never gives back the tries or the notice.
                with open(count, "w") as file:
                    file.write("4\n")
                with open(notice, "w") as file:
                    file.write("old\n")
                port_apply.serial(["off"])
                with open(flag, "w") as file:
                    file.write("0\n")
                with mock.patch.object(port_apply, "_restart_usb", lambda: False):
                    with self.assertRaises(port_apply.Refused):
                        port_apply.serial(["on"])
                self.assertTrue(os.path.exists(count) and os.path.exists(notice))
                # Too many failed logins: off, with the notice (only once the gadget is rebuilt).
                with mock.patch.object(port_apply, "_restart_usb", lambda: True):
                    port_apply.serial(["on"])  # Taking effect clears them
                self.assertFalse(os.path.exists(count) or os.path.exists(notice))
                with open(count, "w") as file:
                    file.write("10\n")
                runs.clear()
                with mock.patch.object(port_apply, "_restart_usb", lambda: True):
                    port_apply.serial(["lockout"])
                with open(flag) as file:
                    self.assertEqual(file.read(), "0\n")
                self.assertTrue(os.path.exists(notice))
                self.assertFalse(os.path.exists(yaml))
                # Fails closed: when kvmd does not restart, the console still stays off, with the notice.
                os.unlink(notice)
                with open(flag, "w") as file:
                    file.write("1\n")
                with open(yaml, "w") as file:
                    file.write("x\n")
                runs.clear()
                with mock.patch.object(port_apply, "_restart_usb", lambda: False):
                    with self.assertRaises(port_apply.Refused):
                        port_apply.serial(["lockout"])
                with open(flag) as file:
                    self.assertEqual(file.read(), "0\n")
                self.assertFalse(os.path.exists(yaml))
                self.assertTrue(os.path.exists(count) and os.path.exists(notice))
                self.assertFalse(any("start" in c and GETTY_ARG in c for c in runs))
                # Already off: no rebuild, and a notice only if a login prompt was up.
                os.unlink(notice)
                with mock.patch.object(port_apply, "_restart_usb", lambda: self.fail("rebuilt the gadget")):
                    port_apply.serial(["lockout"])  # The stub says every command succeeded: the getty was up
                    self.assertTrue(os.path.exists(notice))
                    os.unlink(notice)
                    with mock.patch.object(port_apply.subprocess, "run",
                                           lambda cmd, **_: mock.Mock(returncode=3 if "is-active" in cmd else 0)):
                        port_apply.serial(["lockout"])
                    self.assertFalse(os.path.exists(notice))
                # Turning the console off while root's password turned weak: a failed restart does not bring it back.
                with open(flag, "w") as file:
                    file.write("1\n")
                with open(shadow, "w") as file:
                    file.write("root::::::::\n")
                with mock.patch.object(port_apply, "_restart_usb", lambda: False):
                    with self.assertRaises(port_apply.Refused):
                        port_apply.serial(["off"])
                with open(flag) as file:
                    self.assertEqual(file.read(), "0\n")
                with open(shadow, "w") as file:
                    file.write("root:$6$saltsalt$" + "a" * 86 + ":::::::\n")
                # A weak hash is refused before any file is touched.
                with open(shadow, "w") as file:
                    file.write("root:$1$saltsalt$" + "a" * 22 + ":::::::\n")
                with open(flag, "w") as file:
                    file.write("0\n")
                with self.assertRaises(port_apply.Refused):
                    port_apply.serial(["on"])
                self.assertFalse(os.path.exists(yaml))
                with open(flag) as file:
                    self.assertEqual(file.read(), "0\n")
            finally:
                for p in patches:
                    p.stop()

    def test_screen_pin(self) -> None:
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "settings")
            self.assertFalse(port_apply.has_pin(path))
            port_apply.drop_pin(path)  # No file: nothing to do
            lockout = os.path.join(tmp, "lockout")
            with open(lockout, "w") as file:
                file.write("wrong=2\nwaits=1\npending=0\n")
            port_apply.drop_pin(path)  # Without a PIN the failures count for nothing
            self.assertFalse(os.path.exists(lockout))
            with open(path, "w") as file:
                file.write("lang=pt\nbrightness=80\npin=00ff:abc\nsleep=60\n")
            os.chmod(path, 0o600)
            self.assertTrue(port_apply.has_pin(path))
            port_apply.drop_pin(path)
            self.assertFalse(port_apply.has_pin(path))
            with open(path) as file:
                self.assertEqual(file.read(), "lang=pt\nbrightness=80\nsleep=60\n")
            self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
            with self.assertRaises(port_apply.Refused):
                port_apply.screen_pin(["on"])

    def test_drop_pin_does_not_follow_planted_links(self) -> None:
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "settings")
            victim = os.path.join(tmp, "victim")
            with open(victim, "w") as file:
                file.write("root:secret\n")
            with open(path, "w") as file:
                file.write("lang=pt\npin=00ff:abc\n")
            # A link where the temp file goes: replaced, never written through.
            os.symlink(victim, path + ".new")
            port_apply.drop_pin(path)
            with open(victim) as file:
                self.assertEqual(file.read(), "root:secret\n")
            self.assertFalse(os.path.lexists(path + ".new"))
            self.assertFalse(port_apply.has_pin(path))
            # A link where the settings should be: refused, and the target is not touched.
            os.unlink(path)
            os.symlink(victim, path)
            with self.assertRaises(port_apply.Refused):
                port_apply.drop_pin(path)
            with self.assertRaises(port_apply.Refused):
                port_apply.has_pin(path)
            with open(victim) as file:
                self.assertEqual(file.read(), "root:secret\n")
            # Not a plain file either (a directory).
            os.unlink(path)
            os.mkdir(path)
            with self.assertRaises(port_apply.Refused):
                port_apply.drop_pin(path)



class SshKeysTest(unittest.TestCase):
    """SSH keys pasted on the page: what is taken, what is refused, and add and remove on a scratch folder."""

    # A real ed25519 public key (made for this test, its private half thrown away) and its fingerprint as
    # ssh-keygen -l prints it.
    KEY = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIKpCCLJwpx/7silpSArlMeQE5JjXyfjT0eDpyox/wBVa"

    def setUp(self) -> None:
        import tempfile
        self.dir = tempfile.mkdtemp()
        self.saved = (port_apply.SSH_DIR, port_apply.SSH_KEYS, port_apply.SSH_FLAG, port_apply.SSH_DEV,
                      port_apply.subprocess.run)
        port_apply.SSH_DIR = self.dir
        port_apply.SSH_KEYS = os.path.join(self.dir, "authorized_keys")
        port_apply.SSH_FLAG = os.path.join(self.dir, "enabled")
        port_apply.SSH_DEV = os.path.join(self.dir, "not-dev")
        self.runs: list = []
        port_apply.subprocess.run = lambda cmd, **_: self.runs.append(cmd)  # type: ignore[assignment]
        # Root at a console: adds without a code (SshApprovalTest has the code's cases)
        self.approval = port_apply._approval
        port_apply._approval = lambda: __import__("types").SimpleNamespace(is_root_direct=lambda: True)

    def tearDown(self) -> None:
        port_apply._approval = self.approval
        (port_apply.SSH_DIR, port_apply.SSH_KEYS, port_apply.SSH_FLAG, port_apply.SSH_DEV,
         port_apply.subprocess.run) = self.saved

    def test_parse(self) -> None:
        key = port_apply.parse_key(self.KEY + " me@laptop\n")
        self.assertEqual((key["type"], key["comment"]), ("ssh-ed25519", "me@laptop"))
        self.assertTrue(key["fp"].startswith("SHA256:") and "=" not in key["fp"])
        self.assertEqual(port_apply.parse_key(self.KEY)["comment"], "")

    def test_refused(self) -> None:
        (kind, blob) = self.KEY.split()
        bad = [
            "", "hello", blob, f"ssh-dss {blob}", f"ssh-rsa {blob}",  # the blob says ed25519, not rsa
            f"{kind} {blob[:-8]}", f"{kind} {blob}!", f'command="sh" {self.KEY}',
            f"{self.KEY} me\nssh-ed25519 {blob}", f"{self.KEY} café", f"{self.KEY} {'x' * 101}",
            "-----BEGIN OPENSSH PRIVATE KEY-----",
        ]
        for line in bad:
            with self.assertRaises(port_apply.Refused, msg=repr(line)):
                port_apply.parse_key(line)

    def test_add_on_remove(self) -> None:
        with self.assertRaises(port_apply.Refused):
            port_apply.ssh(["on"])  # No key yet
        port_apply.ssh(["add", self.KEY + " me@laptop"])
        with self.assertRaises(port_apply.Refused):
            port_apply.ssh(["add", self.KEY])  # The same key twice
        self.assertEqual(os.stat(port_apply.SSH_KEYS).st_mode & 0o777, 0o600)
        port_apply.ssh(["on"])
        state = port_apply.ssh_status()
        self.assertTrue(state["on"])
        self.assertEqual([k["comment"] for k in state["keys"]], ["me@laptop"])
        self.assertIn(["systemctl", "start", "sshd.service"], self.runs)
        port_apply.ssh(["remove", state["keys"][0]["fp"]])  # The last key: SSH goes off with it
        self.assertFalse(os.path.exists(port_apply.SSH_FLAG))
        self.assertEqual(port_apply.ssh_status(), {"on": False, "forced": False, "keys": []})
        self.assertIn(["systemctl", "stop", "sshd.service"], self.runs)

    def test_lines_written_by_hand_stay(self) -> None:
        with open(port_apply.SSH_KEYS, "w") as file:
            file.write("# mine\n" + 'from="10.0.0.0/8" ' + self.KEY + " admin\n")
        self.assertEqual([k["comment"] for k in port_apply.read_keys()], ["admin"])
        port_apply.ssh(["remove", port_apply.read_keys()[0]["fp"]])
        with open(port_apply.SSH_KEYS) as file:
            self.assertEqual(file.read(), "# mine\n")


class SshApprovalTest(unittest.TestCase):
    """Adding a key needs the code from the front screen: request, add with a code, root's shortcut, stdin."""

    KEY = SshKeysTest.KEY + " me@laptop"
    OTHER = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8g"

    def setUp(self) -> None:
        import tempfile
        from unittest import mock
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = os.path.join(tmp.name, "ssh")
        self.env = {
            "RM10_APPROVAL_RUN": os.path.join(tmp.name, "run"),
            "RM10_APPROVAL_STATUS": os.path.join(tmp.name, "status"),
            "RM10_APPROVAL_STATE": os.path.join(tmp.name, "state"),
            "RM10_APPROVAL_GROUP": __import__("grp").getgrgid(os.getgid()).gr_name,
        }
        for patch in (
            mock.patch.dict(os.environ, self.env),
            mock.patch("os.geteuid", return_value=1000),  # Not root, whoever runs the tests
            mock.patch.object(port_apply, "SSH_DIR", self.dir),
            mock.patch.object(port_apply, "SSH_KEYS", os.path.join(self.dir, "authorized_keys")),
            mock.patch.object(port_apply, "SSH_FLAG", os.path.join(self.dir, "enabled")),
            mock.patch.object(port_apply, "SSH_DEV", os.path.join(tmp.name, "not-dev")),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.core = port_apply._approval()
        self.core.is_root_direct = lambda: False
        patch = mock.patch.object(port_apply, "_approval", lambda: self.core)
        patch.start()
        self.addCleanup(patch.stop)

    def request(self, key: str = "") -> dict:
        import contextlib
        import io
        import json
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            port_apply.ssh(["request", key or self.KEY])
        return json.loads(out.getvalue())

    def add(self, key: str, req_id: str, code: str) -> None:
        """What the page does: the code on stdin."""
        import io
        from unittest import mock
        with mock.patch.object(port_apply.sys, "stdin", io.StringIO(code + "\n")):
            port_apply.ssh(["add", key, "--id", req_id, "--code", "-"])

    def code(self) -> str:
        import json
        with open(os.path.join(self.env["RM10_APPROVAL_RUN"], "request.json")) as file:
            return json.load(file)["code"]

    def keys(self) -> list:
        return port_apply.read_keys()

    def test_request_prints_what_is_asked_and_never_the_code(self) -> None:
        import contextlib
        import io
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            port_apply.ssh(["request", self.KEY])
        text = out.getvalue()
        import json
        doc = json.loads(text)
        self.assertEqual(sorted(doc), ["expires_in", "id", "kind", "what"])
        self.assertEqual(doc["kind"], "ssh-key")
        self.assertTrue(doc["what"].startswith("SHA256:") and doc["what"].endswith(" me@laptop"))
        self.assertNotIn(self.code(), text)
        self.assertEqual(self.keys(), [])  # Asking changes nothing

    def test_request_refuses_before_bothering_anyone(self) -> None:
        from unittest import mock
        run = self.env["RM10_APPROVAL_RUN"]
        for bad in ("", "hello", f'command="sh" {self.KEY}', self.KEY + " café"):
            with self.assertRaises(port_apply.Refused, msg=repr(bad)):
                port_apply.ssh(["request", bad])
        self.assertFalse(os.path.exists(os.path.join(run, "request.json")))
        self.add(self.KEY, self.request()["id"], self.code())
        with self.assertRaises(port_apply.Refused) as cm:  # Already there
            port_apply.ssh(["request", self.KEY])
        self.assertIn("already", str(cm.exception))
        with mock.patch.object(port_apply, "SSH_MAX_KEYS", 1):
            with self.assertRaises(port_apply.Refused) as cm:
                port_apply.ssh(["request", self.OTHER])
            self.assertIn("At most", str(cm.exception))

    def test_add_without_a_code_through_sudo_is_refused(self) -> None:
        self.request()
        for args in (["add", self.KEY], ["add", self.KEY, "--code", self.code()], ["add", self.KEY, "--id", "x"]):
            with self.assertRaises(port_apply.Refused, msg=args):
                port_apply.ssh(args)
        self.assertEqual(self.keys(), [])

    def test_wrong_code_writes_nothing(self) -> None:
        req = self.request()
        wrong = "000000" if self.code() != "000000" else "111111"
        with self.assertRaises(port_apply.Refused) as cm:
            self.add(self.KEY, req["id"], wrong)
        self.assertIn("Wrong code", str(cm.exception))
        self.assertEqual(self.keys(), [])
        self.assertFalse(os.path.exists(port_apply.SSH_KEYS))

    def test_the_right_code_writes_once(self) -> None:
        req = self.request()
        code = self.code()
        self.add(self.KEY, req["id"], code)
        self.assertEqual([k["comment"] for k in self.keys()], ["me@laptop"])
        self.assertEqual(os.stat(port_apply.SSH_KEYS).st_mode & 0o777, 0o600)
        # The same code again, for another key: spent
        with self.assertRaises(port_apply.Refused):
            self.add(self.OTHER, req["id"], code)
        self.assertEqual(len(self.keys()), 1)

    def test_the_reset_button_approves_a_key_without_a_code(self) -> None:
        self.core.by_button = lambda: True
        req = self.request()
        self.assertIn("presses", req)

        def add(key: str) -> None:
            port_apply.ssh(["add", key, "--id", req["id"], "--pressed"])

        def press(count: int) -> None:  # The button's daemon is root itself, not through sudo
            self.core.is_root_direct = lambda: True
            self.core.press(count)
            self.core.is_root_direct = lambda: False

        for _ in range(2):
            with self.assertRaises(port_apply.Refused) as cm:
                add(self.KEY)
            self.assertIn("not pressed yet", str(cm.exception))
            self.assertEqual(self.keys(), [])
            press(self.core.status()["presses"]["n"])
        with self.assertRaises(port_apply.Refused):  # Another key than the one asked for
            add(self.OTHER)
        self.assertEqual(self.keys(), [])
        add(self.KEY)
        self.assertEqual([k["comment"] for k in self.keys()], ["me@laptop"])
        with self.assertRaises(port_apply.Refused):  # Once
            add(self.OTHER)

    def test_pressed_does_not_pass_where_the_code_is_asked(self) -> None:
        req = self.request()
        with self.assertRaises(port_apply.Refused):
            port_apply.ssh(["add", self.KEY, "--id", req["id"], "--pressed"])
        self.assertEqual(self.keys(), [])

    def test_the_switches_need_the_button_where_there_is_no_screen(self) -> None:
        import contextlib
        import io
        import json
        from unittest import mock
        done: list = []

        def run(*args: str) -> str:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                (port_apply.serial if args[0] == "serial" else port_apply.media)(list(args[1:]))
            return out.getvalue()

        def press() -> None:
            self.core.is_root_direct = lambda: True
            self.core.press(self.core.status()["presses"]["n"])
            self.core.is_root_direct = lambda: False

        with mock.patch.object(port_apply, "_restart_usb", lambda: True), \
                mock.patch.object(port_apply, "_gadget_has_drive", lambda: None), \
                mock.patch.object(port_apply, "_set_media", done.append), \
                mock.patch.object(port_apply, "ROOT_PASSWD", "/nonexistent"), \
                mock.patch.object(port_apply, "DEV_YAML", "/nonexistent"):
            # A board with a screen: as before, and no button there
            self.core.by_button = lambda: False
            run("media", "off")
            self.assertEqual([False], done)
            for args in (("request", "off"), ("off", "--id", "0" * 16, "--pressed")):
                with self.assertRaises(port_apply.Refused):
                    run("media", *args)
            done.clear()
            self.core.by_button = lambda: True
            with self.assertRaises(port_apply.Refused):
                run("media", "off")
            with self.assertRaises(port_apply.Refused) as cm:  # No root password: nobody is asked to press
                run("serial", "request", "on")
            self.assertIn("root password", str(cm.exception))
            req = json.loads(run("media", "request", "off"))
            self.assertIn("presses", req)
            press()
            with self.assertRaises(port_apply.Refused):
                run("media", "off", "--id", req["id"], "--pressed")
            press()
            for args in (("media", "on"), ("serial", "off")):  # Not what was approved
                with self.assertRaises(port_apply.Refused):
                    run(*args, "--id", req["id"], "--pressed")
            self.assertEqual([], done)
            run("media", "off", "--id", req["id"], "--pressed")
            self.assertEqual([False], done)
            with self.assertRaises(port_apply.Refused):  # Once
                run("media", "off", "--id", req["id"], "--pressed")
            self.core.is_root_direct = lambda: True  # Root over SSH needs no button
            run("media", "on")
            self.assertEqual([False, True], done)

    def test_the_code_is_for_that_key_only(self) -> None:
        req = self.request()
        with self.assertRaises(port_apply.Refused) as cm:
            self.add(self.OTHER, req["id"], self.code())
        self.assertIn("not what the screen is showing", str(cm.exception))
        self.assertEqual(self.keys(), [])

    def test_the_code_is_spent_even_when_the_write_fails(self) -> None:
        from unittest import mock
        req = self.request()
        code = self.code()
        with mock.patch.object(port_apply, "_write_keys", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                self.add(self.KEY, req["id"], code)
        with self.assertRaises(port_apply.Refused):  # Ask again
            self.add(self.KEY, req["id"], code)
        self.assertEqual(self.keys(), [])

    def test_the_code_as_an_argument_is_refused_through_sudo(self) -> None:
        req = self.request()
        with self.assertRaises(port_apply.Refused) as cm:
            port_apply.ssh(["add", self.KEY, "--id", req["id"], "--code", self.code()])
        self.assertIn("--code -", str(cm.exception))
        self.assertEqual(self.keys(), [])
        self.assertTrue(os.path.exists(os.path.join(self.env["RM10_APPROVAL_RUN"], "request.json")))  # Not even tried
        self.core.is_root_direct = lambda: True  # Root at a console may
        port_apply.ssh(["add", self.KEY, "--id", req["id"], "--code", self.code()])
        self.assertEqual(len(self.keys()), 1)

    def test_a_comment_is_shown_cleaned_and_bound_whole(self) -> None:
        import contextlib
        import io
        import json
        head = " ".join(self.KEY.split()[:2])
        key = head + " a;b" + "x" * 80  # Not on the screen's alphabet, and long
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            port_apply.ssh(["request", key])
        asked = json.loads(out.getvalue())
        shown = asked["what"].split(" ", 1)[1]
        self.assertEqual(shown, "a?b" + "x" * 58 + "...")
        self.assertEqual(len(shown), 64)
        with open(os.path.join(self.env["RM10_APPROVAL_RUN"], "request.json")) as file:
            self.assertEqual(json.load(file)["subject"]["comment"], shown)
        # The same key with another comment that cleans to the same text is not what was asked
        other = head + " a:b" + "x" * 80
        with self.assertRaises(port_apply.Refused) as cm:
            self.add(other, asked["id"], self.code())
        self.assertIn("not what the screen is showing", str(cm.exception))
        self.add(key, asked["id"], self.code())
        self.assertEqual(self.keys()[0]["comment"], "a;b" + "x" * 80)

    def test_cancel_ends_the_request(self) -> None:
        req = self.request()
        port_apply.ssh(["cancel", req["id"]])
        self.assertFalse(os.path.exists(os.path.join(self.env["RM10_APPROVAL_RUN"], "request.json")))
        self.assertEqual(self.core.status()["state"], "cancelled")

    def test_root_direct_adds_without_a_code(self) -> None:
        self.core.is_root_direct = lambda: True
        port_apply.ssh(["add", self.KEY])
        self.assertEqual(len(self.keys()), 1)
        with self.assertRaises(port_apply.Refused):  # Still the same checks
            port_apply.ssh(["add", self.KEY])

    def test_the_code_is_read_from_stdin(self) -> None:
        import io
        from unittest import mock
        req = self.request()
        with mock.patch.object(port_apply.sys, "stdin", io.StringIO(self.code() + "\n")):
            port_apply.ssh(["add", self.KEY, "--id", req["id"], "--code", "-"])
        self.assertEqual(len(self.keys()), 1)

    def test_it_loads_under_dash_i_as_a_new_process(self) -> None:
        # The helper runs as python3 -I (no folder on sys.path): the shared module must load by its path
        import subprocess
        import sys
        helper = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "helpers", "port-apply")
        env = {**os.environ, **self.env, "SUDO_UID": "1000"}  # As through sudo: not root's own shortcut
        run = lambda *a, **k: subprocess.run([sys.executable, "-I", helper, *a], env=env, capture_output=True,  # noqa: E731
                                             text=True, check=False, **k)
        done = run("ssh", "request", self.KEY)
        self.assertEqual(done.returncode, 0, done.stderr)
        import json
        req = json.loads(done.stdout)
        self.assertNotIn(self.code(), done.stdout + done.stderr)
        wrong = run("ssh", "add", self.KEY, "--id", req["id"], "--code", "-", input="000000\n" if self.code() != "000000" else "111111\n")
        self.assertEqual(wrong.returncode, 2)
        self.assertIn("Wrong code", wrong.stderr)
        none = run("ssh", "add", self.KEY)
        self.assertEqual(none.returncode, 2)
        self.assertFalse(os.path.exists(port_apply.SSH_KEYS))


if __name__ == "__main__":
    unittest.main()
