"""Checks of os-health, which decides whether a trial image is confirmed: the script of the image
(os/board/rm10/rootfs-overlay/usr/libexec/rm10) runs here with a fake systemctl and sockets of its own."""

import os
import socket
import subprocess
import tempfile
import threading
import unittest

HERE = os.path.dirname(__file__)
OS_HEALTH = os.path.join(HERE, "..", "..", "..", "os", "board", "rm10", "rootfs-overlay", "usr", "libexec", "rm10", "os-health")
ALWAYS = ["kvmd.service", "kvmd-nginx.service", "rm10-extras.service", "rm10-screen.service", "reset-button.service"]

# systemctl is-active -q <unit>: active unless a file <state>/<unit>.dead exists.
# systemctl show -P NRestarts <unit>: the file <state>/<unit>.restarts, else 0.
FAKE_SYSTEMCTL = """#!/bin/sh
case "$1" in
is-active) [ ! -e "$FAKE_STATE/$3.dead" ] ;;
show) cat "$FAKE_STATE/$4.restarts" 2>/dev/null || echo 0 ;;
esac
"""


def serve(path: str, stop: threading.Event) -> threading.Thread:
    server = socket.socket(socket.AF_UNIX)
    server.bind(path)
    server.listen(8)
    server.settimeout(0.1)

    def loop() -> None:
        while not stop.is_set():
            try:
                (conn, _) = server.accept()
            except OSError:
                continue
            conn.recv(100)
            conn.sendall(b"HTTP/1.0 401 Unauthorized\r\n\r\n")
            conn.close()
        server.close()

    thread = threading.Thread(target=loop, daemon=True)
    thread.start()
    return thread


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
        stop = threading.Event()
        self.addCleanup(stop.set)
        # Unix socket paths are short: they live in a directory of their own
        self.socks = tempfile.mkdtemp(prefix="osh")
        self.addCleanup(lambda: [os.unlink(os.path.join(self.socks, n)) for n in os.listdir(self.socks)] and os.rmdir(self.socks))
        self.kvmd = os.path.join(self.socks, "k")
        self.extras = os.path.join(self.socks, "e")
        serve(self.kvmd, stop)
        serve(self.extras, stop)
        self.ssh_enabled = os.path.join(root, "ssh-enabled")
        self.env = {**os.environ, "PATH": bin_dir + ":" + os.environ["PATH"], "FAKE_STATE": self.state,
                    "HOLD": "0.2", "POLL": "0", "TRIES": "2", "CHECK_MODULES": "0", "SSH_ENABLED": self.ssh_enabled,
                    "KVMD_SOCK": self.kvmd, "EXTRAS_SOCK": self.extras}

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
            file.write(FAKE_SYSTEMCTL.replace("show) cat", """show)
	if [ "$4" = rm10-screen.service ]; then
		n=$(cat "$FAKE_STATE/n" 2>/dev/null || echo 0)
		echo $((n + 1)) > "$FAKE_STATE/n"
		echo "$n"
	else
		echo 0
	fi ;;
x) cat"""))
        run = self.run_health()
        self.assertEqual(run.returncode, 1)
        self.assertIn("restarted", run.stderr)


if __name__ == "__main__":
    unittest.main()
