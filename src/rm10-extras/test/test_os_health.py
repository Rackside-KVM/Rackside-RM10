"""Checks of os-health, which decides whether a trial image is confirmed: the script of the image
(os/board/rm10/rootfs-overlay/usr/libexec/rm10) runs here with a fake systemctl and sockets of its own."""

import os
import socket
import subprocess
import tempfile
import time
import threading
import unittest

HERE = os.path.dirname(__file__)
OS_SLOT = os.path.join(HERE, "..", "..", "..", "os", "board", "rm10", "rootfs-overlay", "usr", "libexec", "rm10", "os-slot")
OS_HEALTH = os.path.join(HERE, "..", "..", "..", "os", "board", "rm10", "rootfs-overlay", "usr", "libexec", "rm10", "os-health")
ALWAYS = ["kvmd.service", "kvmd-nginx.service", "rm10-extras.service", "rm10-screen.service", "reset-button.service"]

# systemctl is-active -q <unit>: active unless a file <state>/<unit>.dead exists.
# systemctl show -P NRestarts <unit>: the file <state>/<unit>.restarts, else 0.
FAKE_SYSTEMCTL = """#!/bin/sh
case "$1" in
is-active) [ ! -e "$FAKE_STATE/$3.dead" ] ;;
show) : > "$FAKE_STATE/watching"; cat "$FAKE_STATE/$4.restarts" 2>/dev/null || echo 0 ;;
esac
"""


def serve(path: str, stop: threading.Event, answer: bool = True) -> threading.Thread:
    server = socket.socket(socket.AF_UNIX)
    server.bind(path)
    server.listen(8)
    server.settimeout(0.1)
    held: list = []

    def loop() -> None:
        while not stop.is_set():
            try:
                (conn, _) = server.accept()
            except OSError:
                continue
            conn.recv(100)
            if answer:
                conn.sendall(b"HTTP/1.0 401 Unauthorized\r\n\r\n")
                conn.close()
            else:
                held.append(conn)  # accepts, never answers
        server.close()

    thread = threading.Thread(target=loop, daemon=True)
    thread.start()
    return thread


class OsSlotBoardTest(unittest.TestCase):
    def test_refuses_another_board(self) -> None:
        with open(OS_SLOT) as file:
            script = file.read()
        functions = script[script.index("board_of() {"):script.index("# The kernel is in the boot partition")]
        with tempfile.TemporaryDirectory() as tmp:
            for (mine, image, ok) in (("rm1pe", "rm1pe", True), ("rm1pe", "rm10", False), ("rm1pe", "", False),
                                      ("rm10", "", True), ("", "", True), ("rm10", "rm1pe", False), ("", "rm1pe", False)):
                for (name, board) in (("mine", mine), ("image", image)):
                    path = os.path.join(tmp, name, "usr", "lib")
                    os.makedirs(path, exist_ok=True)
                    with open(os.path.join(path, "os-release"), "w") as file:
                        file.write("ID=x\n" + (f"BOARD={board}\n" if board else ""))
                run = subprocess.run(["sh", "-euc", functions + '\nsame_board "$1"', "sh", os.path.join(tmp, "image")],
                                     env={"PATH": "/usr/bin:/bin", "OS_ROOT": os.path.join(tmp, "mine")},
                                     capture_output=True, text=True, check=False)
                self.assertEqual(run.returncode == 0, ok, (mine, image, run.stderr))


class OsHealthTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = self.tmp.name
        self.state = os.path.join(root, "state")
        os.mkdir(self.state)
        bin_dir = os.path.join(root, "bin")
        os.mkdir(bin_dir)
        path = os.path.join(bin_dir, "systemctl")
        with open(path, "w") as file:
            file.write(FAKE_SYSTEMCTL)
        os.chmod(path, 0o755)
        # os-slot status: this boot is the trial (b) unless a test says otherwise
        slot = os.path.join(bin_dir, "os-slot")
        with open(slot, "w") as file:
            file.write('#!/bin/sh\necho "$FAKE_SLOT"\n')
        os.chmod(slot, 0o755)
        stop = threading.Event()
        self.addCleanup(stop.set)
        # Unix socket paths are short: they live in a directory of their own
        self.socks = tempfile.mkdtemp(prefix="osh")
        self.addCleanup(lambda: [os.unlink(os.path.join(self.socks, n)) for n in os.listdir(self.socks)] and os.rmdir(self.socks))
        self.kvmd = os.path.join(self.socks, "k")
        self.extras = os.path.join(self.socks, "e")
        self.stop = stop
        serve(self.kvmd, stop)
        serve(self.extras, stop)
        self.ssh_enabled = os.path.join(root, "ssh-enabled")
        # The image has the front screen's unit unless a test says otherwise
        self.screen_unit = os.path.join(root, "rm10-screen.service")
        with open(self.screen_unit, "w"):
            pass
        self.osdir = os.path.join(root, "os")
        self.health_failed = os.path.join(self.osdir, "health-failed")
        self.env = {**os.environ, "PATH": bin_dir + ":" + os.environ["PATH"], "FAKE_STATE": self.state,
                    "OS_HEALTH_HOLD": "0.2", "OS_HEALTH_POLL": "0.1", "OS_HEALTH_WAIT": "1", "OS_HEALTH_CHECK_MODULES": "0",
                    "OS_HEALTH_SSH_ENABLED": self.ssh_enabled, "OS_HEALTH_SSH_DEV": os.path.join(root, "no-dev-conf"),
                    "OS_HEALTH_KVMD_SOCK": self.kvmd, "OS_HEALTH_EXTRAS_SOCK": self.extras,
                    "OS_HEALTH_DIR": self.osdir, "OS_HEALTH_SLOT": slot,
                    "OS_HEALTH_SCREEN_UNIT": self.screen_unit,
                    "FAKE_SLOT": "booted=b active=a trial=b tried=1 failed="}

    def mark(self, unit: str, kind: str, text: str = "") -> None:
        with open(os.path.join(self.state, f"{unit}.{kind}"), "w") as file:
            file.write(text)

    def run_health(self) -> subprocess.CompletedProcess:
        return subprocess.run(["sh", OS_HEALTH], env=self.env, capture_output=True, text=True, check=False, timeout=60)

    def test_everything_up_and_no_ssh_confirms(self) -> None:
        # No network address is looked at, and no sshd while SSH is off
        self.mark("sshd.service", "dead")
        self.assertEqual(self.run_health().returncode, 0)

    def test_each_way_in_must_be_active(self) -> None:
        for unit in ALWAYS:
            with self.subTest(unit=unit):
                self.mark(unit, "dead")
                run = self.run_health()
                self.assertEqual(run.returncode, 1)
                self.assertIn(f"{unit} is not active", run.stderr)
                os.unlink(os.path.join(self.state, f"{unit}.dead"))

    def test_a_board_without_the_screen(self) -> None:
        os.unlink(self.screen_unit)
        self.mark("rm10-screen.service", "dead")
        self.assertEqual(self.run_health().returncode, 0)

    def test_sshd_counts_only_when_ssh_is_on(self) -> None:
        self.mark("sshd.service", "dead")
        with open(self.ssh_enabled, "w"):
            pass
        run = self.run_health()
        self.assertEqual(run.returncode, 1)
        self.assertIn("sshd.service is not active", run.stderr)
        os.unlink(os.path.join(self.state, "sshd.service.dead"))
        self.assertEqual(self.run_health().returncode, 0)

    def test_a_restart_while_watched_is_refused(self) -> None:
        # The screen restarts during the hold: the fake's count changes after the first reading
        fake_path = os.path.join(self.tmp.name, "bin", "systemctl")
        with open(fake_path, "w") as file:
            file.write(FAKE_SYSTEMCTL.replace("show) :", """show)
	: > "$FAKE_STATE/watching"
	if [ "$4" = rm10-screen.service ]; then
		n=$(cat "$FAKE_STATE/n" 2>/dev/null || echo 0)
		echo $((n + 1)) > "$FAKE_STATE/n"
		echo "$n"
	else
		echo 0
	fi ;;
x) :"""))
        run = self.run_health()
        self.assertEqual(run.returncode, 1)
        self.assertIn("restarted", run.stderr)
        self.assertEqual(self.recorded(), "rm10-screen.service")

    def wait_watching(self) -> None:
        # The hold has begun once the restart counters were read
        for _ in range(100):
            if os.path.exists(os.path.join(self.state, "watching")):
                return
            time.sleep(0.05)

    def recorded(self) -> str:
        try:
            with open(self.health_failed) as file:
                return file.read().split()[0]
        except OSError:
            return ""

    def test_the_failed_unit_is_recorded_and_a_pass_clears_it(self) -> None:
        self.mark("rm10-extras.service", "dead")
        self.assertEqual(self.run_health().returncode, 1)
        self.assertEqual(self.recorded(), "rm10-extras.service")
        os.unlink(os.path.join(self.state, "rm10-extras.service.dead"))
        self.assertEqual(self.run_health().returncode, 0)
        self.assertEqual(self.recorded(), "")

    def test_a_kill_while_waiting_still_records_the_unit(self) -> None:
        # systemd stops os-health at 8 minutes: a socket that accepts and never answers must not make that silent
        os.unlink(self.kvmd)
        serve(self.kvmd, self.stop, answer=False)
        self.env["OS_HEALTH_WAIT"] = "300"
        proc = subprocess.Popen(["sh", OS_HEALTH], env=self.env, stderr=subprocess.DEVNULL)
        time.sleep(7)  # the first try times out (5 s) and is a real failure
        proc.terminate()
        self.assertEqual(proc.wait(timeout=30), 1)
        self.assertEqual(self.recorded(), "kvmd.service")

    def test_a_kill_that_is_not_a_failure_blames_no_service(self) -> None:
        # The owner restarts during the trial: everything was healthy, so no unit is named
        self.env["OS_HEALTH_HOLD"] = "3"
        proc = subprocess.Popen(["sh", OS_HEALTH], env=self.env, stderr=subprocess.DEVNULL)
        self.wait_watching()
        proc.terminate()
        self.assertEqual(proc.wait(timeout=30), 1)
        self.assertEqual(self.recorded(), "os-health")

    def test_nothing_is_written_when_this_boot_is_no_longer_the_trial(self) -> None:
        # An install or a confirmation cleared the trial while an old os-health was still running
        self.mark("rm10-extras.service", "dead")
        for slot in ("booted=b active=a trial= tried=0 failed=", "booted=b active=a trial=a tried=0 failed=",
                     "booted=dev active=a trial= tried=0 failed="):
            self.env["FAKE_SLOT"] = slot
            self.assertEqual(self.run_health().returncode, 1)
            self.assertFalse(os.path.exists(self.health_failed), slot)

    def test_a_unit_that_comes_up_at_the_deadline_confirms(self) -> None:
        # kvmd is active only from the deadline on: the last look after it passes, goes on to the hold, confirms
        fake_path = os.path.join(self.tmp.name, "bin", "systemctl")
        with open(fake_path, "w") as file:
            file.write(FAKE_SYSTEMCTL.replace("is-active) [", 'is-active) [ "$3" != kvmd.service ] || [ "$(cut -d. -f1 /proc/uptime 2>/dev/null || date +%s)" -ge "$FAKE_AFTER" ] && ['))
        self.env["OS_HEALTH_WAIT"] = "2"
        # The same clock as os-health's (the uptime, else the wall clock), the deadline's own second
        try:
            with open("/proc/uptime") as file:
                clock = int(file.read().split(".")[0])
        except OSError:
            clock = int(time.time())
        self.env["FAKE_AFTER"] = str(clock + 2)
        run = self.run_health()
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertFalse(os.path.exists(self.health_failed))

    def test_the_development_image_requires_sshd_always(self) -> None:
        dev = self.env["OS_HEALTH_SSH_DEV"]
        with open(dev, "w"):
            pass
        self.mark("sshd.service", "dead")
        run = self.run_health()
        self.assertEqual(run.returncode, 1)
        self.assertIn("sshd.service is not active", run.stderr)

    def test_ssh_switched_on_during_the_hold_does_not_roll_back(self) -> None:
        # The owner turns SSH on while the trial is watched: sshd is not part of the comparison, and a
        # restart counter that differs only for sshd changes nothing.
        self.env["OS_HEALTH_HOLD"] = "1"
        proc = subprocess.Popen(["sh", OS_HEALTH], env=self.env, stderr=subprocess.PIPE, text=True)
        self.wait_watching()
        with open(self.ssh_enabled, "w"):
            pass
        self.mark("sshd.service", "dead")
        self.assertEqual(proc.wait(timeout=60), 0, proc.stderr.read())

    def test_ssh_switched_off_during_the_hold_does_not_roll_back(self) -> None:
        with open(self.ssh_enabled, "w"):
            pass
        self.env["OS_HEALTH_HOLD"] = "1"
        proc = subprocess.Popen(["sh", OS_HEALTH], env=self.env, stderr=subprocess.PIPE, text=True)
        self.wait_watching()
        os.unlink(self.ssh_enabled)
        self.mark("sshd.service", "dead")
        self.assertEqual(proc.wait(timeout=60), 0, proc.stderr.read())


class OsSlotHealthFileTest(unittest.TestCase):
    """os/health-failed says why the last trial was rolled back; every way of moving on from that clears it."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = os.path.join(self.tmp.name, "userdata", "system", "os")
        os.makedirs(self.dir)
        self.marker = os.path.join(self.dir, "health-failed")

    def slot(self, booted: str, state: str, *args: str) -> subprocess.CompletedProcess:
        with open(os.path.join(self.dir, "state"), "w") as file:
            file.write(state)
        with open(self.marker, "w") as file:
            file.write("sshd.service 41\n")
        env = {**os.environ, "OS_ROOT": self.tmp.name, "OS_SLOT_BOOTED": booted}
        return subprocess.run(["sh", OS_SLOT, *args], env=env, capture_output=True, text=True, check=False)

    def test_install_clears_it(self) -> None:
        image = os.path.join(self.tmp.name, "new.squashfs")
        with open(image, "wb") as file:
            file.write(b"hsqs" + bytes(100))
        run = self.slot("a", "active=a\nfailed=b\n", "install", image)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertFalse(os.path.exists(self.marker))

    def test_a_manual_commit_clears_it(self) -> None:
        run = self.slot("b", "active=a\ntrial=b\ntried=1\nfailed=b\n", "commit")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("confirmed", run.stdout)
        self.assertFalse(os.path.exists(self.marker))

    def test_try_clears_it(self) -> None:
        with open(os.path.join(self.dir, "b.squashfs"), "wb") as file:
            file.write(b"hsqs" + bytes(100))
        run = self.slot("a", "active=a\nfailed=b\n", "try")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertFalse(os.path.exists(self.marker))

    def test_status_alone_keeps_it(self) -> None:
        self.slot("a", "active=a\nfailed=b\n", "status")
        self.assertTrue(os.path.exists(self.marker))


if __name__ == "__main__":
    unittest.main()
