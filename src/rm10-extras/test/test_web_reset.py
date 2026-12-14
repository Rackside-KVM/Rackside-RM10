"""Checks of the web reset: web-reset (a shell script of the image) runs here against a scratch tree, with the
image's own auth-apply and approval helpers pointed at it and a systemctl that only writes down what it was asked.
The script lives in the repository's os/ folder: the image build runs this test from a copy of this folder alone, and
then there is nothing to check, so it skips."""

import importlib.util
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
HELPERS = os.path.join(HERE, "..", "helpers")
OVERLAY = os.path.join(HERE, "..", "..", "..", "os", "board", "rm10", "rootfs-overlay")
SCRIPT = os.path.join(OVERLAY, "usr", "libexec", "rm10", "web-reset")
UNIT = os.path.join(OVERLAY, "usr", "lib", "systemd", "system", "rm10-web-reset.service")
SUDOERS = os.path.join(HERE, "..", "..", "..", "os", "package", "rm10-extras", "sudoers")

# What the shims do with the image's helpers: their paths are constants of the image, so the scratch tree's go in.
SHIM = r'''
import importlib.machinery, importlib.util, os, sys
kind, args = sys.argv[1], sys.argv[2:]  # args: the helper's own arguments, the command first
helpers = os.environ["SHIM_HELPERS"]
if kind == "auth":
    loader = importlib.machinery.SourceFileLoader("auth_apply", os.path.join(helpers, "auth-apply"))
    spec = importlib.util.spec_from_loader("auth_apply", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    kvmd = os.environ["SHIM_KVMD"]
    mod.SECRET = kvmd + "/totp.secret"
    mod.WRONG = kvmd + "/totp.wrong"
    mod.direct_root = lambda: True
    mod.totp_off(args[1:])
else:
    spec = importlib.util.spec_from_file_location("approval_core", os.path.join(helpers, "approval_core.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.is_root_direct = lambda: True
    mod._screen_gid = lambda: None
    assert args == ["reset-web"]
    mod.reset_web()
'''

FAKE_SYSTEMCTL = '''#!/bin/sh
echo "systemctl $* | status=$(cat "$SHIM_STATUS" 2>/dev/null | tr -d ' ') htpasswd=$(wc -c < "$SHIM_KVMD/htpasswd" | tr -d ' ') ipmipasswd=$(wc -c < "$SHIM_KVMD/ipmipasswd" | tr -d ' ') totp=$(wc -c < "$SHIM_KVMD/totp.secret" | tr -d ' ') flag=$([ -e "$SHIM_FLAG" ] && echo 1 || echo 0)" >> "$SHIM_TRACE"
[ "$*" = "start rm10-ap.service" ] && [ -n "${FAKE_AP_FAIL:-}" ] && exit 1
[ -n "${FAKE_FAIL_CMD:-}" ] && [ "$*" = "$FAKE_FAIL_CMD" ] && exit 1
for a; do [ "$a" = "${FAKE_FAIL:-}" ] && exit 1; done
# Time passes while the units stop: the final record's "at" is later than the running one's
[ "$1" = stop ] && [ "$(cut -d. -f1 "$SHIM_UPTIME")" -lt 900 ] && echo "900.5 1.0" > "$SHIM_UPTIME"
if [ "$1" = is-active ]; then
	case "$*" in *rm10-ap.service*) [ -n "${FAKE_AP_ACTIVE:-}" ]; exit;; esac
	[ -n "${FAKE_ACTIVE:-}" ]; exit
fi
exit 0
'''

FAKE_AUTH = '''#!/bin/sh
echo "auth-apply $* | htpasswd=$(wc -c < "$SHIM_KVMD/htpasswd" | tr -d ' ')" >> "$SHIM_TRACE"
[ "${FAKE_FAIL:-}" = auth-apply ] && exit 1
exec python3 -I "$SHIM_PY" auth "$@"
'''

FAKE_APPROVAL = '''#!/bin/sh
echo "approval $*" >> "$SHIM_TRACE"
exec python3 -I "$SHIM_PY" approval "$@"
'''


def load_core():  # type: ignore[no-untyped-def]
    spec = importlib.util.spec_from_file_location("approval_core", os.path.join(HELPERS, "approval_core.py"))
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def put(path: str, text: str, mode: int = 0o600) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as file:
        file.write(text)
    os.chmod(path, mode)


@unittest.skipUnless(os.path.exists(SCRIPT), "the image's overlay is not beside this folder")
class WebResetTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        t = self.tmp
        self.kvmd = f"{t}/userdata/system/kvmd"
        self.flag = f"{t}/run/rm10/web-setup"
        self.status_file = f"{t}/run/rm10/web-reset.json"
        self.trace = f"{t}/trace"
        self.bin = f"{t}/bin"
        self.approval_run = f"{t}/run/rm10-approval"
        self.approval_state = f"{t}/userdata/system/approval"
        for name, body in (("systemctl", FAKE_SYSTEMCTL), ("auth-apply", FAKE_AUTH), ("approval", FAKE_APPROVAL)):
            put(f"{self.bin}/{name}", body, 0o755)
        put(f"{self.bin}/shim.py", SHIM)
        put(f"{t}/proc/uptime", "812.34 100.00\n")
        # What is cleared
        put(f"{self.kvmd}/htpasswd", "admin:$apr1$x\n", 0o600)
        put(f"{self.kvmd}/ipmipasswd", "admin:secret\n", 0o640)
        put(f"{self.kvmd}/vncpasswd", "secret\n", 0o600)
        put(f"{self.kvmd}/totp.secret", "A" * 32 + "\n", 0o600)
        put(f"{self.kvmd}/totp.wrong", '{"wrong": 2}\n')
        # What stays
        self.kept = {
            "userdata/system/network/eth0.network": "[Match]\n",
            "userdata/system/network/hostname": "box\n",
            "userdata/system/wifi/wpa_supplicant-wlan0.conf": "network={ssid=\"x\"}\n",
            "userdata/system/ssh/enabled": "",
            "userdata/system/ssh/authorized_keys": "ssh-ed25519 AAAA me\n",
            "userdata/system/ssh/ssh_host_ed25519_key": "hostkey\n",
            "userdata/system/kvmd/ssl/server.key": "key\n",
            "userdata/system/kvmd/ssl/server.crt": "crt\n",
            "userdata/system/kvmd/override.yaml": "{}\n",
            "userdata/system/screen/settings": "brightness=3\n",
            "userdata/system/screen/pin": "hash\n",
            "userdata/system/root-passwd": "$6$hash\n",
            "userdata/os/a/rootfs.squashfs": "slot a\n",
            "userdata/os/b/rootfs.squashfs": "slot b\n",
            "userdata/os/state": "active=a\n",
        }
        for rel, text in self.kept.items():
            put(f"{t}/{rel}", text)
        # The approval: a live request and a budget with a wait
        self.env_approval = {"RM10_APPROVAL_RUN": self.approval_run, "RM10_APPROVAL_STATUS": f"{t}/run/rm10-approval-status",
                             "RM10_APPROVAL_STATE": self.approval_state, "RM10_APPROVAL_GROUP": "no-such-group-here"}
        patch = mock.patch.dict(os.environ, self.env_approval)
        patch.start()
        self.addCleanup(patch.stop)
        core = load_core()
        with mock.patch("os.geteuid", return_value=1000):
            core.request("ssh-key", {"fingerprint": "SHA256:" + "A" * 43, "comment": "me"})
            core._save_budget({"wrong": 2, "burns": 3, "until": core._now() + 1000, "span": 1000.0, "boot_id": core._boot_id()})
        self.assertTrue(os.path.exists(f"{self.approval_run}/request.json"))
        self.assertTrue(os.path.exists(f"{self.approval_state}/budget.json"))

    def run_script(self, shell: str = "sh", **extra: str) -> subprocess.CompletedProcess:
        env = {
            "PATH": os.environ["PATH"], "RESET_ROOT": self.tmp,
            "WEB_RESET_SYSTEMCTL": f"{self.bin}/systemctl", "WEB_RESET_AUTH_APPLY": f"{self.bin}/auth-apply",
            "WEB_RESET_APPROVAL": f"{self.bin}/approval", "SHIM_KVMD": self.kvmd, "SHIM_FLAG": self.flag,
            "SHIM_TRACE": self.trace, "SHIM_UPTIME": f"{self.tmp}/proc/uptime", "SHIM_STATUS": self.status_file, "SHIM_PY": f"{self.bin}/shim.py", "SHIM_HELPERS": HELPERS,
            "PYTHONDONTWRITEBYTECODE": "1", **self.env_approval, **extra,
        }
        args = [env.pop("WEB_RESET_ARGS")] if "WEB_RESET_ARGS" in env else []
        return subprocess.run([shell, SCRIPT, *args], env=env, capture_output=True, text=True, check=False)

    def tree(self, *under: str) -> dict[str, bytes]:
        out: dict[str, bytes] = {}
        for top in under:
            for base, _dirs, files in os.walk(os.path.join(self.tmp, top)):
                for name in files:
                    path = os.path.join(base, name)
                    with open(path, "rb") as file:
                        out[os.path.relpath(path, self.tmp)] = file.read()
        return out

    def lines(self) -> list[str]:
        with open(self.trace) as file:
            return file.read().splitlines()

    def status(self) -> dict:
        with open(self.status_file) as file:
            return json.load(file)

    def test_clears_web_access_and_keeps_owner_and_mode(self) -> None:
        before = {n: os.stat(f"{self.kvmd}/{n}") for n in ("htpasswd", "ipmipasswd", "vncpasswd", "totp.secret")}
        res = self.run_script()
        self.assertEqual((0, ""), (res.returncode, res.stderr), res.stderr)
        for name, old in before.items():
            new = os.stat(f"{self.kvmd}/{name}")
            self.assertEqual(0, new.st_size, name)
            self.assertEqual((old.st_ino, old.st_uid, old.st_gid, stat.S_IMODE(old.st_mode)),
                             (new.st_ino, new.st_uid, new.st_gid, stat.S_IMODE(new.st_mode)), name)  # In place
        self.assertFalse(os.path.exists(f"{self.kvmd}/totp.wrong"))
        self.assertTrue(os.path.exists(self.flag))
        self.assertEqual(0, os.stat(self.flag).st_size)
        self.assertEqual(0o644, stat.S_IMODE(os.stat(self.flag).st_mode))
        self.assertFalse(os.path.exists(f"{self.approval_state}/budget.json"))
        self.assertFalse(os.path.exists(f"{self.approval_run}/request.json"))
        with open(f"{self.tmp}/run/rm10-approval-status/status.json") as file:
            self.assertEqual("none", json.load(file)["state"])

    def test_keeps_the_rest_byte_for_byte(self) -> None:
        before = self.tree("userdata/system/network", "userdata/system/wifi", "userdata/system/ssh",
                           "userdata/system/kvmd/ssl", "userdata/system/screen", "userdata/os")
        self.assertEqual(0, self.run_script().returncode)
        after = self.tree("userdata/system/network", "userdata/system/wifi", "userdata/system/ssh",
                          "userdata/system/kvmd/ssl", "userdata/system/screen", "userdata/os")
        self.assertEqual(before, after)
        for rel, text in self.kept.items():
            with open(f"{self.tmp}/{rel}") as file:
                self.assertEqual(text, file.read(), rel)

    def test_status_file_is_ok_public_and_has_no_secret(self) -> None:
        self.assertEqual(0, self.run_script().returncode)
        self.assertEqual(0o644, stat.S_IMODE(os.stat(self.status_file).st_mode))
        doc = self.status()
        self.assertEqual({"result", "step", "started", "at"}, set(doc))
        self.assertEqual(("ok", "os-commit"), (doc["result"], doc["step"]))
        self.assertIsInstance(doc["at"], int)
        # "started" is the boot second of the run's own running record, in the final record too
        self.assertIsInstance(doc["started"], int)
        self.assertLessEqual(doc["started"], doc["at"])
        with open(self.status_file) as file:
            text = file.read()
        for secret in ("secret", "admin", "A" * 32):
            self.assertNotIn(secret, text)

    def test_started_is_the_second_of_the_running_record_in_the_final_one(self) -> None:
        self.assertEqual(0, self.run_script().returncode)
        # The running record, as the fake systemctl saw it while the web was cut (spaces removed by the trace)
        running = json.loads(re.search(r"status=(\{.*?\}) htpasswd", self.lines()[1]).group(1))
        self.assertEqual(("running", 812, 812), (running["result"], running["started"], running["at"]))
        doc = self.status()
        self.assertEqual(("ok", 812, 900), (doc["result"], doc["started"], doc["at"]))
        # A run that fails half way keeps it too, in the final record: it started at 1000, and the stop made no earlier time
        put(f"{self.tmp}/proc/uptime", "1000.0 1.0\n")
        res = self.run_script(FAKE_FAIL="kvmd.service")
        self.assertEqual(1, res.returncode)
        doc = self.status()
        self.assertEqual(("failed", "restart-kvmd", 1000, 1000), (doc["result"], doc["step"], doc["started"], doc["at"]))

    STOP = "systemctl stop kvmd-nginx.service rm10-extras.socket rm10-extras-screen.socket rm10-extras.service"
    CUT = "systemctl is-active -q kvmd-nginx.service rm10-extras.socket rm10-extras-screen.socket rm10-extras.service"
    AP = "systemctl is-active -q rm10-ap.service"
    TAIL = ["systemctl start rm10-extras.socket rm10-extras-screen.socket", "systemctl restart rm10-extras.service",
            "systemctl start kvmd-nginx.service"]
    OS_COMMIT = "systemctl restart --no-block os-commit.service"
    ORDER = [AP, STOP, CUT, "approval reset-web", "auth-apply totp-off", "systemctl restart kvmd.service",
             "systemctl try-restart kvmd-janus.service kvmd-vnc.service kvmd-ipmi.service", *TAIL, OS_COMMIT]

    def names(self) -> list[str]:
        return [ln.split(" |")[0] for ln in self.lines()]

    def test_the_order(self) -> None:
        self.assertEqual(0, self.run_script().returncode)
        lines = self.lines()
        self.assertEqual(self.ORDER, [ln.split(" |")[0] for ln in lines])
        # The web is cut while every file is still whole, and the status already says running
        self.assertIn("status={\"result\":\"running\",\"step\":\"start\"", lines[1])
        self.assertIn("htpasswd=14 ipmipasswd=13 totp=33", lines[1])
        # The key is emptied while the password still exists: the key goes first
        self.assertNotIn("htpasswd=0", lines[4])
        # Every restart, and the start of the web, comes after every file change
        for ln in lines[5:]:
            self.assertIn("htpasswd=0 ipmipasswd=0 totp=0 flag=1", ln)
        self.assertEqual("ok", self.status()["result"])

    def test_a_second_run_gives_the_same(self) -> None:
        self.assertEqual(0, self.run_script().returncode)
        first = self.tree("userdata", "run/rm10")
        modes = {p: stat.S_IMODE(os.stat(f"{self.tmp}/{p}").st_mode) for p in first}
        first_status = self.status()
        os.unlink(self.trace)
        res = self.run_script()
        self.assertEqual((0, ""), (res.returncode, res.stderr))
        second = self.tree("userdata", "run/rm10")
        self.assertEqual({k: v for k, v in first.items() if not k.endswith("web-reset.json")},
                         {k: v for k, v in second.items() if not k.endswith("web-reset.json")})
        self.assertEqual(modes, {p: stat.S_IMODE(os.stat(f"{self.tmp}/{p}").st_mode) for p in second})
        self.assertEqual((first_status["result"], first_status["step"]), (self.status()["result"], self.status()["step"]))
        self.assertEqual(len(self.ORDER), len(self.lines()))

    def test_a_kvmd_that_does_not_restart_is_named_and_the_rest_runs(self) -> None:
        res = self.run_script(FAKE_FAIL="kvmd.service")
        self.assertEqual(1, res.returncode)
        self.assertIn("restart-kvmd failed", res.stderr)
        doc = self.status()
        self.assertEqual(("failed", "restart-kvmd"), (doc["result"], doc["step"]))
        self.assertLessEqual(doc["started"], doc["at"])
        self.assertEqual(self.ORDER, [ln.split(" |")[0] for ln in self.lines()])  # The rest still runs
        self.assertTrue(os.path.exists(self.flag))
        self.assertEqual(0, os.stat(f"{self.kvmd}/htpasswd").st_size)

    def down_result(self, **env: str) -> tuple[str, str]:
        self.assertEqual(1, self.run_script(**env).returncode)
        doc = self.status()
        return doc["result"], doc["step"]

    def test_a_web_that_does_not_come_back_is_named_over_an_earlier_failure(self) -> None:
        start_web = "start kvmd-nginx.service"
        # (name, environment of the fake, whether htpasswd is a directory, the step the record names)
        cases = [
            # totp failed, then the web did not start: the web is what the owner must know
            ("totp and start-web", {"FAKE_FAIL": "auth-apply", "FAKE_FAIL_CMD": start_web}, False, "start-web"),
            # kvmd-nginx fails both its stop and its start
            ("stop-web and start-web", {"FAKE_FAIL": "kvmd-nginx.service"}, False, "start-web"),
            ("passwords and start-web", {"FAKE_FAIL_CMD": start_web}, True, "start-web"),
            ("totp and restart-extras", {"FAKE_FAIL": "auth-apply", "FAKE_FAIL_CMD": "restart rm10-extras.service"},
             False, "restart-extras"),
            ("totp and start-sockets",
             {"FAKE_FAIL": "auth-apply", "FAKE_FAIL_CMD": "start rm10-extras.socket rm10-extras-screen.socket"},
             False, "start-sockets"),
            # Without a web step failing, the first failure still names the result
            ("totp alone", {"FAKE_FAIL": "auth-apply"}, False, "totp"),
        ]
        for name, env, passwords_fail, step in cases:
            with self.subTest(name):
                path = f"{self.kvmd}/htpasswd"
                if os.path.isdir(path):
                    os.rmdir(path)
                put(path, "admin:x\n", 0o600)
                if passwords_fail:
                    os.unlink(path)
                    os.mkdir(path)
                self.assertEqual(("failed", step), self.down_result(**env))

    def test_a_file_that_cannot_be_emptied_is_named_and_the_rest_runs(self) -> None:
        # A directory where htpasswd should be: the redirection fails for root too. A POSIX shell (dash) would end the
        # script at a failed ": >", so every shell that is here runs it.
        for shell in dict.fromkeys(("sh", "dash", "bash")):
            if shutil.which(shell) is None:
                continue
            with self.subTest(shell=shell):
                for name in ("htpasswd", "ipmipasswd", "vncpasswd"):
                    path = f"{self.kvmd}/{name}"
                    if os.path.isdir(path):
                        os.rmdir(path)
                    put(path, "x\n")
                os.unlink(f"{self.kvmd}/htpasswd")
                os.mkdir(f"{self.kvmd}/htpasswd")
                for stale in (self.trace, self.flag):
                    if os.path.exists(stale):
                        os.unlink(stale)
                res = self.run_script(shell)
                self.assertEqual(1, res.returncode, res.stderr)
                self.assertIn("step passwords failed", res.stderr)
                doc = self.status()
                self.assertEqual(("failed", "passwords"), (doc["result"], doc["step"]))
                self.assertEqual(0, os.stat(f"{self.kvmd}/ipmipasswd").st_size)  # The others are still emptied
                self.assertEqual(0, os.stat(f"{self.kvmd}/vncpasswd").st_size)
                self.assertTrue(os.path.exists(self.flag))  # Harmless: setup asks htpasswd, which says there is a password
                names = [ln.split(" |")[0] for ln in self.lines()]
                self.assertEqual(self.ORDER, names)

    def expected_tail(self) -> list[str]:
        return [self.AP, self.STOP, *self.TAIL, self.OS_COMMIT]

    def check_the_web_is_cut_and_nothing_changes(self, cut: bool = False, **env: str) -> None:
        res = self.run_script(**env)
        self.assertEqual(1, res.returncode)
        self.assertEqual(("failed", "stop-web"), (self.status()["result"], self.status()["step"]))
        # No file and no approval changed; the web is started again
        self.assertEqual(self.expected_tail() if not cut else [self.AP, self.STOP, self.CUT, *self.TAIL, self.OS_COMMIT],
                         self.names())
        for name in ("htpasswd", "ipmipasswd", "vncpasswd", "totp.secret", "totp.wrong"):
            self.assertGreater(os.stat(f"{self.kvmd}/{name}").st_size, 0, name)
        self.assertFalse(os.path.exists(self.flag))
        self.assertTrue(os.path.exists(f"{self.approval_run}/request.json"))
        self.assertTrue(os.path.exists(f"{self.approval_state}/budget.json"))

    def test_the_setup_hotspot_comes_back_only_if_it_was_on(self) -> None:
        self.assertEqual(0, self.run_script().returncode)
        self.assertNotIn("systemctl start rm10-ap.service", self.names())
        os.unlink(self.trace)
        res = self.run_script(FAKE_AP_ACTIVE="1")
        self.assertEqual(0, res.returncode)
        names = self.names()
        self.assertEqual(self.ORDER[:-1] + ["systemctl start rm10-ap.service", self.OS_COMMIT], names)
        self.assertLess(names.index("systemctl restart rm10-extras.service"), names.index("systemctl start rm10-ap.service"))

    def test_a_hotspot_that_does_not_start_is_logged_and_the_result_stays_ok(self) -> None:
        res = self.run_script(FAKE_AP_ACTIVE="1", FAKE_AP_FAIL="1")
        self.assertEqual(0, res.returncode)
        self.assertIn("rm10-ap", res.stderr)
        self.assertEqual("ok", self.status()["result"])

    def test_the_cut_names_all_four_units(self) -> None:
        self.assertEqual(0, self.run_script().returncode)
        self.assertIn(self.CUT, self.names())
        self.assertEqual({"kvmd-nginx.service", "rm10-extras.socket", "rm10-extras-screen.socket", "rm10-extras.service"},
                         set(self.CUT.split()[3:]))

    def test_when_the_stop_fails_no_file_changes_and_the_web_starts_again(self) -> None:
        self.check_the_web_is_cut_and_nothing_changes(FAKE_FAIL="stop")

    def test_when_the_web_is_still_active_no_file_changes(self) -> None:
        self.check_the_web_is_cut_and_nothing_changes(FAKE_ACTIVE="1", cut=True)

    def after(self, text: str | None, result: str = "exit-code") -> str | None:
        if text is None:
            if os.path.exists(self.status_file):
                os.unlink(self.status_file)
        else:
            put(self.status_file, text, 0o644)
        res = self.run_script("sh", WEB_RESET_ARGS="--after", SERVICE_RESULT=result)
        self.assertEqual((0, ""), (res.returncode, res.stderr))
        if not os.path.exists(self.status_file):
            return None
        with open(self.status_file) as file:
            return file.read()

    def test_after_turns_a_dead_run_into_killed_and_leaves_the_rest(self) -> None:
        running = '{"result":"running","step":"start","started":5,"at":5}\n'
        doc = json.loads(self.after(running, "timeout"))
        self.assertEqual(("failed", "killed", 5), (doc["result"], doc["step"], doc["started"]))
        self.assertEqual(0o644, stat.S_IMODE(os.stat(self.status_file).st_mode))
        for other in ('{"result":"ok","step":"os-commit","started":4,"at":5}\n',
                      '{"result":"failed","step":"totp","started":4,"at":5}\n'):
            self.assertEqual(other, self.after(other, "timeout"))
        self.assertEqual(running, self.after(running, "success"))
        self.assertIsNone(self.after(None))  # Nothing was run: nothing to say
        self.assertEqual([], [ln for ln in self.lines() if ln.startswith("systemctl")] if os.path.exists(self.trace) else [])

    def test_a_key_that_stays_leaves_the_password_alone(self) -> None:
        res = self.run_script(FAKE_FAIL="auth-apply")
        self.assertEqual(1, res.returncode)
        self.assertEqual(("failed", "totp"), (self.status()["result"], self.status()["step"]))
        self.assertGreater(os.stat(f"{self.kvmd}/htpasswd").st_size, 0)
        self.assertFalse(os.path.exists(self.flag))
        # No file changed after it, and the web was stopped and is started again
        self.assertEqual([self.ORDER[i] for i in (0, 1, 2, 3, 4, *range(7, 11))], self.names())


class ApprovalResetWebTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.env = {"RM10_APPROVAL_RUN": f"{tmp.name}/run", "RM10_APPROVAL_STATUS": f"{tmp.name}/status",
                    "RM10_APPROVAL_STATE": f"{tmp.name}/state", "RM10_APPROVAL_GROUP": "no-such-group-here"}
        patch = mock.patch.dict(os.environ, self.env)
        patch.start()
        self.addCleanup(patch.stop)
        self.core = load_core()
        with mock.patch("os.geteuid", return_value=1000):
            self.core.request("ssh-key", {"fingerprint": "SHA256:" + "A" * 43, "comment": "me"})
            self.core._save_budget({"wrong": 2, "burns": 3, "until": self.core._now() + 1000, "span": 1000.0, "boot_id": ""})
        self.request = f"{tmp.name}/run/request.json"
        self.budget = f"{tmp.name}/state/budget.json"

    def test_through_sudo_it_is_refused_and_changes_nothing(self) -> None:
        with mock.patch("os.geteuid", return_value=0), mock.patch.dict(os.environ, {"SUDO_UID": "1000"}):
            with self.assertRaises(self.core.Refused):
                self.core.reset_web()
        self.assertTrue(os.path.exists(self.request))
        self.assertTrue(os.path.exists(self.budget))

    @unittest.skipUnless(os.geteuid() == 0, "as another user the helper refuses for that reason alone")
    def test_the_command_through_sudo_exits_2_and_changes_nothing(self) -> None:
        res = subprocess.run([sys.executable, "-I", os.path.join(HELPERS, "approval"), "reset-web"], capture_output=True,
                             text=True, env={**os.environ, "SUDO_UID": "1000"}, check=False)
        self.assertEqual((2, ""), (res.returncode, res.stdout))
        self.assertTrue(os.path.exists(self.request))
        self.assertTrue(os.path.exists(self.budget))

    def test_root_directly_drops_the_request_and_the_budget(self) -> None:
        env = {k: v for k, v in os.environ.items() if k != "SUDO_UID"}
        with mock.patch("os.geteuid", return_value=0), mock.patch.dict(os.environ, env, clear=True):
            with mock.patch.object(self.core, "_screen_gid", return_value=None), mock.patch("os.fchown"), mock.patch("os.chown"):
                self.core.reset_web()
        self.assertFalse(os.path.exists(self.request))
        self.assertFalse(os.path.exists(self.budget))
        with mock.patch.object(self.core, "_screen_gid", return_value=None):  # Root in a container has no such group
            status = self.core.status()
        self.assertEqual(("none", 0), (status["state"], status["wait"]))


@unittest.skipUnless(os.path.exists(SUDOERS), "the image's package folder is not beside this folder")
class NotFromTheWebTest(unittest.TestCase):
    def test_no_sudoers_line_of_the_web_side_names_the_reset(self) -> None:
        with open(SUDOERS) as file:
            text = file.read()
        code = "\n".join(ln for ln in text.splitlines() if not ln.lstrip().startswith("#"))
        self.assertIn("rm10-extras ALL=(root) NOPASSWD:", code)  # The file was read
        for word in ("web-reset", "rm10-web-reset", "systemctl", "ALL=(ALL)", "NOPASSWD: ALL"):
            self.assertNotIn(word, code)

    def test_the_unit_has_no_install_section(self) -> None:
        with open(UNIT) as file:
            text = file.read()
        self.assertNotIn("[Install]", text)
        self.assertIn("Type=oneshot", text)
        self.assertIn("RequiresMountsFor=/userdata", text)
        self.assertIn("ExecStart=/usr/libexec/rm10/web-reset", text)
        self.assertIn("TimeoutStartSec=5min", text)
        # If the script dies after it stopped the web, the web comes back and the status stops saying running
        self.assertIn("ExecStopPost=-/usr/libexec/rm10/web-reset --after", text)
        match = re.search(r"^ExecStopPost=-/usr/bin/systemctl --no-block start (.*)$", text, re.M)
        assert match is not None
        self.assertEqual({"rm10-extras.socket", "rm10-extras-screen.socket", "rm10-extras.service", "kvmd-nginx.service"},
                         set(match.group(1).split()))


if __name__ == "__main__":
    unittest.main()
