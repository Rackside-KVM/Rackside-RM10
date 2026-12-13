"""The device's own Wi-Fi (setup by phone) reaches the phone page and nothing else: no SSH, no web login page.

The image has no packet filter, so the gate is in the services' own configuration. These tests read the files
that go into the image."""

import os
import re
import unittest

HERE = os.path.dirname(__file__)
EXTRAS = os.path.join(HERE, "..", "extras", "network")
OVERLAY = os.path.join(HERE, "..", "..", "..", "os", "board", "rm10", "rootfs-overlay")
AP_NET = "10.42.0.0/24"


def read(*parts: str) -> str:
    with open(os.path.join(*parts), encoding="utf-8") as f:
        return f.read()


def directives(text: str) -> list:
    return [re.sub(r"\s+", " ", line.strip()) for line in text.splitlines()
            if line.strip() and not line.strip().startswith("#")]


class ApAccessTest(unittest.TestCase):
    def test_ap_network_is_the_one_ap0_serves(self) -> None:
        self.assertIn("Address=10.42.0.1/24", read(OVERLAY, "usr", "lib", "systemd", "network", "30-ap0.network"))

    def test_nginx_login_server_refuses_the_ap_network(self) -> None:
        # In the server context, before any location: it covers :80 and :443 of every address.
        lines = directives(read(EXTRAS, "nginx.ctx-server.conf"))
        self.assertEqual(lines[0], "deny " + AP_NET + ";")
        self.assertNotIn("allow all;", lines)

    def test_nginx_phone_server_takes_only_the_ap_network(self) -> None:
        lines = directives(read(EXTRAS, "nginx.ctx-http.conf"))
        self.assertIn("listen 10.42.0.1:80;", lines)
        self.assertIn("allow " + AP_NET + ";", lines)
        self.assertIn("deny all;", lines)

    def test_sshd_refuses_every_user_from_the_ap_network(self) -> None:
        drop_ins = sorted(os.listdir(os.path.join(OVERLAY, "etc", "ssh", "sshd_config.d")))
        mine = [n for n in drop_ins if n.endswith("-rm10-ap.conf")]
        self.assertEqual(len(mine), 1)
        # Last in order: a Match block runs to the end of its file, and a later file may be read inside it.
        self.assertEqual(drop_ins[-1], mine[0])
        lines = directives(read(OVERLAY, "etc", "ssh", "sshd_config.d", mine[0]))
        self.assertEqual(lines, ["Match Address " + AP_NET, "DenyUsers *"])


if __name__ == "__main__":
    unittest.main()
