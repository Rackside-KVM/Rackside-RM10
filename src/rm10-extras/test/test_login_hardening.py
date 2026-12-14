"""Checks of the serial console's login guard and of root's password handling: the shell scripts of the image
(os/board/rm10/rootfs-overlay/usr/libexec/rm10) run here against a scratch tree, and port-apply's checks."""

import importlib.machinery
import importlib.util
import os
import shutil
import stat
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(__file__)
LIBEXEC = os.path.join(HERE, "..", "..", "..", "os", "board", "rm10", "rootfs-overlay", "usr", "libexec", "rm10")
_PATH = os.path.join(HERE, "..", "helpers", "port-apply")
_LOADER = importlib.machinery.SourceFileLoader("port_apply_login", _PATH)
_SPEC = importlib.util.spec_from_loader("port_apply_login", _LOADER)
assert _SPEC is not None
port_apply = importlib.util.module_from_spec(_SPEC)
_LOADER.exec_module(port_apply)

SHA512 = "$6$" + "saltsalt" + "$" + "a" * 86
SHA256 = "$5$rounds=5000$saltsalt$" + "b" * 43
MD5 = "$1$saltsalt$" + "c" * 22


def script(name: str) -> str:
    return os.path.join(LIBEXEC, name)


def fake(directory: str, name: str, body: str) -> None:
    path = os.path.join(directory, name)
    with open(path, "w") as file:
        file.write("#!/bin/sh\n" + body)
    os.chmod(path, 0o755)


class FactoryResetTest(unittest.TestCase):
    def test_the_totp_off_count_goes_with_the_key(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            kvmd = os.path.join(tmp, "userdata", "system", "kvmd")
            os.makedirs(kvmd)
            for name in ("totp.secret", "totp.wrong", "totp.wrong.lock"):
                with open(os.path.join(kvmd, name), "w") as file:
                    file.write("x\n")
            out = subprocess.run(["sh", script("factory-reset"), "--dry-run"], env={"RESET_ROOT": tmp, "PATH": os.environ["PATH"]},
                                 capture_output=True, text=True, check=True).stdout
        self.assertIn("empty kvmd/totp.secret", out)
        self.assertIn("erase kvmd/totp.wrong\n", out)
        self.assertIn("erase kvmd/totp.wrong.lock", out)

    def test_a_failing_erase_is_logged_and_the_restart_still_happens(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            system = os.path.join(tmp, "userdata", "system")
            os.makedirs(os.path.join(system, "wifi"))
            for name in ("root-passwd", "wifi/wpa_supplicant-wlan0.conf"):
                with open(os.path.join(system, name), "w") as file:
                    file.write("x\n")
            bin_dir = os.path.join(tmp, "bin")
            os.mkdir(bin_dir)
            marker = os.path.join(tmp, "rebooted")
            fake(bin_dir, "rm", 'case "$*" in *root-passwd*) exit 1;; esac\nexec /bin/rm "$@"\n')
            fake(bin_dir, "reboot-self", f'echo yes > {marker}\n')
            env = {"RESET_ROOT": tmp, "RESET_REBOOT": os.path.join(bin_dir, "reboot-self"),
                   "PATH": bin_dir + ":" + os.environ["PATH"]}
            run = subprocess.run(["sh", script("factory-reset")], env=env, capture_output=True, text=True, check=False)
            self.assertEqual(run.returncode, 0)
            self.assertTrue(os.path.exists(marker))
            self.assertIn("could not erase root-passwd", run.stderr)
            # The erase went on past the failure
            self.assertFalse(os.path.exists(os.path.join(system, "wifi", "wpa_supplicant-wlan0.conf")))

    def reset_tree(self, tmp: str, files: list) -> tuple:
        system = os.path.join(tmp, "userdata", "system")
        for name in files:
            path = os.path.join(system, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as file:
                file.write("x\n")
        bin_dir = os.path.join(tmp, "bin")
        os.mkdir(bin_dir)
        fake(bin_dir, "reboot-self", f"echo yes > {tmp}/rebooted\n")
        env = {"RESET_ROOT": tmp, "RESET_REBOOT": os.path.join(bin_dir, "reboot-self"),
               "RESET_KMSG": os.path.join(tmp, "kmsg"), "PATH": bin_dir + ":" + os.environ["PATH"]}
        return (system, bin_dir, env)

    def test_an_emptied_step_that_fails_does_not_end_the_script_in_any_shell(self) -> None:
        # A redirection that fails on a special builtin (: > file) ends a POSIX shell: dash does, and so does
        # bash in POSIX mode (macOS sh; the device's /bin/sh is bash). The script must reach the restart in all.
        if os.geteuid() == 0:
            self.skipTest("root writes to a read-only file")
        shells = [s for s in ("sh", "dash", "bash") if shutil.which(s)]
        for shell in shells:
            with self.subTest(shell=shell), tempfile.TemporaryDirectory() as tmp:
                (system, _, env) = self.reset_tree(tmp, ["kvmd/htpasswd", "kvmd/ipmipasswd"])
                os.chmod(os.path.join(system, "kvmd", "htpasswd"), 0o444)
                run = subprocess.run([shell, script("factory-reset")], env=env, capture_output=True, text=True, check=False)
                self.assertEqual(run.returncode, 0, run.stderr)
                self.assertTrue(os.path.exists(os.path.join(tmp, "rebooted")))
                self.assertIn("could not empty kvmd/htpasswd", run.stderr)
                # ...and went on to the next one
                self.assertEqual(os.path.getsize(os.path.join(system, "kvmd", "ipmipasswd")), 0)
                # The password is still there: the device says so
                self.assertTrue(os.path.exists(os.path.join(system, "reset-incomplete")))
                self.assertIn("incomplete", open(env["RESET_KMSG"]).read())

    def test_a_credential_left_behind_is_marked_and_a_clean_reset_clears_it(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            (system, bin_dir, env) = self.reset_tree(tmp, ["root-passwd", "wifi/wpa_supplicant-wlan0.conf"])
            fake(bin_dir, "rm", 'case "$*" in *root-passwd*) exit 1;; esac\nexec /bin/rm "$@"\n')
            subprocess.run(["sh", script("factory-reset")], env=env, capture_output=True, check=False)
            marker = os.path.join(system, "reset-incomplete")
            with open(marker) as file:
                self.assertIn("root-passwd", file.read())
            self.assertTrue(os.path.exists(os.path.join(tmp, "rebooted")))
            os.unlink(os.path.join(bin_dir, "rm"))
            subprocess.run(["sh", script("factory-reset")], env=env, capture_output=True, check=False)
            self.assertFalse(os.path.exists(marker))

    def test_a_step_that_fails_once_is_tried_again(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            (system, bin_dir, env) = self.reset_tree(tmp, ["root-passwd"])
            fake(bin_dir, "rm", f'[ -e {tmp}/once ] || {{ : > {tmp}/once; exit 1; }}\nexec /bin/rm "$@"\n')
            subprocess.run(["sh", script("factory-reset")], env=env, capture_output=True, check=False)
            self.assertFalse(os.path.exists(os.path.join(system, "root-passwd")))
            self.assertFalse(os.path.exists(os.path.join(system, "reset-incomplete")))

    def test_a_failing_restart_is_forced(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "userdata", "system"))
            bin_dir = os.path.join(tmp, "bin")
            os.mkdir(bin_dir)
            marker = os.path.join(tmp, "forced")
            fake(bin_dir, "reboot-self", "exit 1\n")
            fake(bin_dir, "reboot", f'echo "$*" > {marker}\n')
            env = {"RESET_ROOT": tmp, "RESET_REBOOT": os.path.join(bin_dir, "reboot-self"),
                   "PATH": bin_dir + ":" + os.environ["PATH"]}
            subprocess.run(["sh", script("factory-reset")], env=env, capture_output=True, text=True, check=False)
            with open(marker) as file:
                self.assertEqual(file.read().strip(), "-f")


class KvmdStateTest(unittest.TestCase):
    def test_the_state_directory_is_root_s(self) -> None:
        with open(script("kvmd-state")) as file:
            lines = [line.strip() for line in file]
        # Every boot, after the directory exists: a directory an older image left with another owner is fixed
        self.assertIn('chown root:root "$D"', lines)
        self.assertLess(lines.index('mkdir -p "$D/ssl"'), lines.index('chown root:root "$D"'))


class SerialLoginTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.bin = os.path.join(self.tmp.name, "bin")
        os.mkdir(self.bin)
        self.log = os.path.join(self.tmp.name, "log")
        self.state = os.path.join(self.tmp.name, "state")
        # The programs serial-login calls: login (what it was given, and the hook it was told), systemctl, sleep.
        fake(self.bin, "login", f'echo "login $* hook=$LOGIN_PRE_SUID_SCRIPT" >> {self.log}\n')
        fake(self.bin, "systemctl", f'echo "systemctl $*" >> {self.log}\n')
        fake(self.bin, "sleep", f'echo "sleep $*" >> {self.log}\n')
        self.env = {**os.environ, "PATH": self.bin + ":" + os.environ["PATH"], "SERIAL_LOGIN_STATE": self.state,
                    "SERIAL_LOGIN_PROGRAM": os.path.join(self.bin, "login"), "SERIAL_LOGIN_HOOK": "/hook",
                    "SERIAL_LOGIN_CHECK": "true"}

    def run_login(self) -> int:
        return subprocess.run([script("serial-login"), "--", "root"], env=self.env, check=False,
                              stderr=subprocess.DEVNULL).returncode

    def lines(self) -> list[str]:
        try:
            with open(self.log) as file:
                return file.read().splitlines()
        except OSError:
            return []

    def count(self) -> str:
        with open(os.path.join(self.state, "count")) as file:
            return file.read().strip()

    def test_counts_and_hands_over_to_login(self) -> None:
        self.assertEqual(self.run_login(), 0)
        self.assertEqual(self.lines(), ["login -- root hook=/hook"])
        self.assertEqual(self.count(), "1")

    def test_backoff_grows_from_the_third_session(self) -> None:
        for _ in range(5):
            self.run_login()
        sleeps = [line for line in self.lines() if line.startswith("sleep")]
        self.assertEqual(sleeps, ["sleep 5", "sleep 10", "sleep 15"])

    def test_locks_out_after_ten_sessions(self) -> None:
        for _ in range(10):
            self.run_login()
        self.assertEqual(len([ln for ln in self.lines() if ln.startswith("login")]), 10)
        self.assertEqual(self.run_login(), 1)
        self.assertEqual(self.lines()[-1], "systemctl --no-block start rm10-serial-lockout.service")
        # Still locked while nobody turns the console on again.
        self.assertEqual(self.run_login(), 1)
        self.assertEqual(len([ln for ln in self.lines() if ln.startswith("login")]), 10)

    def test_right_password_starts_over(self) -> None:
        for _ in range(9):
            self.run_login()
        subprocess.run([script("serial-login-ok")], env=self.env, check=True)
        self.assertFalse(os.path.exists(os.path.join(self.state, "count")))
        for _ in range(10):
            self.assertEqual(self.run_login(), 0)

    def test_weak_root_password_hands_nothing_over(self) -> None:
        # No hash check passing (passwd -d root, a weak hash): busybox login would let root in with no password.
        self.env["SERIAL_LOGIN_CHECK"] = "false"
        self.assertEqual(self.run_login(), 1)
        self.assertEqual(self.lines(), [])
        self.assertFalse(os.path.exists(os.path.join(self.state, "count")))

    def test_no_place_for_the_count_means_no_login(self) -> None:
        self.env["SERIAL_LOGIN_STATE"] = "/proc/nonexistent/serial-login"
        self.assertEqual(self.run_login(), 1)
        self.assertEqual(self.lines(), [])

    def test_says_how_long_the_wait_is(self) -> None:
        for _ in range(2):
            self.run_login()
        done = subprocess.run([script("serial-login")], env=self.env, check=False, capture_output=True, text=True)
        self.assertIn("Wait 5 s", done.stderr)

    def test_unwritable_state_says_why(self) -> None:
        self.env["SERIAL_LOGIN_STATE"] = "/proc/nonexistent/serial-login"
        done = subprocess.run([script("serial-login")], env=self.env, check=False, capture_output=True, text=True)
        self.assertEqual(done.returncode, 1)
        self.assertIn("log in over SSH", done.stderr)

    def test_broken_count_is_zero(self) -> None:
        os.makedirs(self.state)
        with open(os.path.join(self.state, "count"), "w") as file:
            file.write("x9\n")
        self.assertEqual(self.run_login(), 0)
        self.assertEqual(self.count(), "1")


class RootPasswdTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = self.tmp.name
        os.makedirs(os.path.join(self.root, "etc"))
        os.makedirs(os.path.join(self.root, "userdata", "system"))
        self.saved = os.path.join(self.root, "userdata", "system", "root-passwd")
        self.shadow = os.path.join(self.root, "etc", "shadow")
        fake(self.root, "port-apply", f'echo "port-apply $*" >> {self.root}/log\n')
        self.env = {**os.environ, "ROOT_PASSWD_ROOT": self.root,
                    "ROOT_PASSWD_PORT_APPLY": os.path.join(self.root, "port-apply")}

    def applied(self) -> list[str]:
        try:
            with open(os.path.join(self.root, "log")) as file:
                return file.read().splitlines()
        except OSError:
            return []

    def put_shadow(self, h: str) -> None:
        with open(self.shadow, "w") as file:
            file.write(f"root:{h}:::::::\ndaemon:*:::::::\n")

    def put_saved(self, h: str) -> None:
        with open(self.saved, "w") as file:
            file.write(h + "\n")

    def run_cmd(self, cmd: str) -> None:
        subprocess.run([script("root-passwd"), cmd], env=self.env, check=True, stderr=subprocess.DEVNULL)

    def root_field(self) -> str:
        with open(self.shadow) as file:
            return file.readline().split(":")[1]

    def test_load_puts_back_strong_hashes(self) -> None:
        for h in (SHA512, SHA256):
            self.put_shadow("*")
            self.put_saved(h)
            self.run_cmd("load")
            self.assertEqual(self.root_field(), h)
            self.assertEqual(stat.S_IMODE(os.stat(self.shadow).st_mode), 0o600)

    def test_load_refuses_weak_or_odd_values(self) -> None:
        for h in (MD5, "$y$j9T$x$y", "$", "$6$", "$5$", "plain", "$6$a b"):
            self.put_shadow("*")
            self.put_saved(h)
            self.run_cmd("load")
            self.assertEqual(self.root_field(), "*", msg=h)

    def test_save_keeps_strong_and_forgets_weak(self) -> None:
        self.put_shadow(SHA512)
        self.run_cmd("save")
        with open(self.saved) as file:
            self.assertEqual(file.read().strip(), SHA512)
        self.put_shadow(MD5)
        self.run_cmd("save")
        self.assertFalse(os.path.exists(self.saved))
        self.put_shadow(SHA512)
        self.run_cmd("save")
        self.put_shadow("!" + SHA512)  # a locked hash is not kept either
        self.run_cmd("save")
        self.assertFalse(os.path.exists(self.saved))
        self.put_shadow(SHA256)
        self.run_cmd("save")
        self.put_shadow("*")
        self.run_cmd("save")
        self.assertFalse(os.path.exists(self.saved))


    def test_save_of_a_weak_hash_turns_serial_off_only_while_on(self) -> None:
        flag = os.path.join(self.root, "userdata", "system", "kvmd")
        os.makedirs(flag)
        self.put_shadow("")  # passwd -d root
        self.run_cmd("save")
        self.assertEqual(self.applied(), [])
        with open(os.path.join(flag, "serial-console"), "w") as file:
            file.write("1\n")
        self.run_cmd("save")
        self.assertEqual(self.applied(), ["port-apply serial off"])
        self.put_shadow(SHA512)
        self.run_cmd("save")
        self.assertEqual(self.applied(), ["port-apply serial off"])


class SetRootPasswordTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = self.tmp.name
        os.makedirs(os.path.join(self.root, "etc"))
        self.shadow = os.path.join(self.root, "etc", "shadow")
        with open(self.shadow, "w") as file:
            file.write("root:*:::::::\ndaemon:*:::::::\n")
        # /bin/busybox is the real one on the image; here a stand-in that prints what mkpasswd was asked.
        self.fake = os.path.join(self.root, "busybox")
        with open(self.fake, "w") as file:
            file.write('#!/bin/sh\n[ "$1" = mkpasswd ] && { read -r p; echo "$HASH"; exit 0; }\necho "busybox $*"\n')
        os.chmod(self.fake, 0o755)
        # The script calls /bin/busybox and id: only the former needs a stand-in.
        with open(script("set-root-password")) as file:
            text = file.read().replace("/bin/busybox", self.fake)
        self.script = os.path.join(self.root, "set-root-password")
        with open(self.script, "w") as file:
            file.write(text)
        os.chmod(self.script, 0o755)
        # The script hands over to busybox passwd unless root runs it: id says who.
        fake(self.root, "id", "echo 0\n")
        self.env = {**os.environ, "SET_ROOT_PASSWORD_ROOT": self.root, "HASH": SHA512,
                    "PATH": self.root + ":" + os.environ["PATH"]}

    def run_pw(self, stdin: str) -> subprocess.CompletedProcess:
        return subprocess.run([self.script], input=stdin, text=True, env=self.env, check=False,
                              capture_output=True)

    def root_field(self) -> str:
        with open(self.shadow) as file:
            return file.readline().split(":")[1]

    def test_sets_a_long_password(self) -> None:
        done = self.run_pw("a-long-enough-password\na-long-enough-password\n")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.root_field(), SHA512)

    def test_refuses_short_and_mismatched(self) -> None:
        for text in ("elevenchars\nelevenchars\n", "a-long-enough-password\nanother-long-password\n"):
            self.assertEqual(self.run_pw(text).returncode, 1)
            self.assertEqual(self.root_field(), "*")

    def test_refuses_a_hash_that_is_not_sha512(self) -> None:
        self.env["HASH"] = MD5
        self.assertEqual(self.run_pw("a-long-enough-password\na-long-enough-password\n").returncode, 1)
        self.assertEqual(self.root_field(), "*")

    def test_other_users_go_to_busybox(self) -> None:
        fake(self.root, "id", "echo 1000\n")
        done = self.run_pw("")
        self.assertEqual(done.stdout.strip(), "busybox passwd")

    def test_other_options_are_refused_for_root(self) -> None:
        for args in (["-a", "sha512"], ["-a", "md5", "root"], ["-x"]):
            done = subprocess.run([self.script, *args], env=self.env, text=True, capture_output=True, check=False)
            self.assertEqual(done.returncode, 1, msg=args)
            self.assertEqual(done.stdout, "")
            self.assertEqual(self.root_field(), "*")

    def test_root_with_an_extra_argument_is_refused(self) -> None:
        for args in (["root", "x"], ["x", "root"]):
            done = subprocess.run([self.script, *args], env=self.env, text=True, capture_output=True, check=False)
            self.assertEqual(done.returncode, 1, msg=args)
            self.assertEqual(done.stdout, "")

    def test_locking_root_is_refused_and_deleting_is_not(self) -> None:
        # "!" before the hash makes OpenSSH refuse root's keys too.
        for args in (["-l"], ["-l", "root"], ["-u"], ["-u", "root"]):
            done = subprocess.run([self.script, *args], env=self.env, text=True, capture_output=True, check=False)
            self.assertEqual(done.returncode, 1, msg=args)
            self.assertEqual(done.stdout, "")
            self.assertIn("passwd -d", done.stderr)
        for (args, said) in ((["-d"], "busybox passwd -d"), (["-d", "root"], "busybox passwd -d root"),
                             (["-l", "daemon"], "busybox passwd -l daemon")):
            done = subprocess.run([self.script, *args], env=self.env, text=True, capture_output=True, check=False)
            self.assertEqual(done.stdout.strip(), said)


class PortApplyHashTest(unittest.TestCase):
    def shadow(self, h: str) -> str:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = os.path.join(directory.name, "shadow")
        with open(path, "w") as file:
            file.write(f"daemon:*:::::::\nroot:{h}:20000:0:99999:7:::\n")
        return path

    def test_root_hash_ok(self) -> None:
        self.assertTrue(port_apply.root_hash_ok(self.shadow(SHA512)))
        self.assertTrue(port_apply.root_hash_ok(self.shadow(SHA256)))
        for h in (MD5, "*", "!", "", "!" + SHA512, "!" + SHA256, "$6$short$" + "a" * 20, "$y$j9T$salt$" + "a" * 43, SHA512 + "x"):
            self.assertFalse(port_apply.root_hash_ok(self.shadow(h)), msg=h)
        self.assertFalse(port_apply.root_hash_ok("/nonexistent/shadow"))

    def test_serial_on_needs_a_strong_hash(self) -> None:
        saved = (port_apply.DEV_YAML, port_apply.ROOT_PASSWD, port_apply.SHADOW)
        self.addCleanup(lambda: [setattr(port_apply, n, v) for (n, v) in
                                 zip(("DEV_YAML", "ROOT_PASSWD", "SHADOW"), saved)])
        with tempfile.NamedTemporaryFile() as present:
            port_apply.DEV_YAML = "/nonexistent/dev.yaml"
            port_apply.ROOT_PASSWD = present.name
            port_apply.SHADOW = self.shadow(MD5)
            with self.assertRaises(port_apply.Refused):
                port_apply.serial(["on"])


if __name__ == "__main__":
    unittest.main()
