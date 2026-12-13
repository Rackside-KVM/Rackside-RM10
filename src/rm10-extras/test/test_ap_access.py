"""The device's own Wi-Fi (setup by phone) reaches the phone page and nothing else: no SSH, no web login page.

The image has no packet filter, so the gate is in the services' own configuration. These tests read the files
that go into the image."""

import glob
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


def ap_gate_problems(text: str, is_network: bool) -> list:
    """What in an extra's nginx server snippet would let 10.42.0.0/24 in: it must have, in the server context
    (the network extra), `deny 10.42.0.0/24;`, and nowhere an allow or satisfy at that level (or another deny).
    A block with an allow, deny or satisfy of its own (even on one line) replaces the server's, so none may."""
    problems = []
    top = []
    depth = 0
    for line in directives(text):
        if depth == 0 and "{" not in line:
            top.append(line)
            if re.match(r"(allow|satisfy)\b", line) or (re.match(r"deny\b", line) and (not is_network or line != "deny " + AP_NET + ";")):
                problems.append("server level: " + line)
        elif re.search(r"(^|[{;]\s*)(allow|deny|satisfy)\b", line):
            problems.append("block: " + line)
        depth += line.count("{") - line.count("}")
    if is_network and "deny " + AP_NET + ";" not in top:
        problems.append("no deny " + AP_NET)
    return problems


class ApAccessTest(unittest.TestCase):
    def test_ap_network_is_the_one_ap0_serves(self) -> None:
        self.assertIn("Address=10.42.0.1/24", read(OVERLAY, "usr", "lib", "systemd", "network", "30-ap0.network"))

    def test_nginx_login_server_refuses_the_ap_network(self) -> None:
        # In the server context: it covers the login web's servers that include the extras' ctx-server (the
        # :443 one of every address; with HTTPS on, the :80 server only redirects and has none of it).
        files = sorted(glob.glob(os.path.join(HERE, "..", "extras", "*", "nginx.ctx-server.conf")))
        self.assertGreaterEqual(len(files), 3)
        for path in files:
            problems = ap_gate_problems(read(path), path.startswith(EXTRAS))
            self.assertEqual(problems, [], os.path.basename(os.path.dirname(path)))

    def test_the_nginx_check_catches_what_lets_ap0_back_in(self) -> None:
        deny = "deny 10.42.0.0/24;\n"
        self.assertEqual(ap_gate_problems(deny + "location /x {\n\tproxy_pass http://u;\n}\n", True), [])
        # What is wrong, each one alone.
        for text, is_network in (
            (deny + "allow all;\n", True),                            # server level, the network extra
            ("allow all;\n", False),                                  # server level, another extra
            ("satisfy any;\n", False),
            ("deny 1.2.3.4;\n", False),                               # a deny of its own is not the ap's
            ("location /y {\n\tallow all;\n}\n", False),             # a location of its own
            ("location /y {\n\tsatisfy any;\n}\n", False),
            ("location /y { allow all; }\n", False),                  # on one line
            ("location /y { proxy_pass http://u; satisfy any; }\n", False),
            ("location /y {\n\tif ($a) { deny all; }\n}\n", False),  # in a block of a block
            ("location /x {\n}\n", True),                            # the network extra without the deny
        ):
            self.assertNotEqual(ap_gate_problems(text, is_network), [], text)

    def test_nginx_phone_server_takes_only_the_ap_network(self) -> None:
        lines = directives(read(EXTRAS, "nginx.ctx-http.conf"))
        self.assertIn("listen 10.42.0.1:80;", lines)
        self.assertIn("allow " + AP_NET + ";", lines)
        self.assertIn("deny all;", lines)

    def test_sshd_refuses_every_user_from_the_ap_network(self) -> None:
        drop_ins = os.listdir(os.path.join(OVERLAY, "etc", "ssh", "sshd_config.d"))
        mine = [n for n in drop_ins if n.endswith("-rm10-ap.conf")]
        self.assertEqual(len(mine), 1)
        # A Match lasts to the end of its file (and no further: sshd ends it with the included file), so the
        # file holds only it.
        lines = directives(read(OVERLAY, "etc", "ssh", "sshd_config.d", mine[0]))
        self.assertEqual(lines, ["Match Address " + AP_NET, "DenyUsers *"])

    def test_sshd_reads_the_drop_ins(self) -> None:
        # Buildroot's sshd_config has no Include: post-build.sh puts one on its first line, and the drop-ins
        # (this one and the settings of 10-rm10.conf) only work with it.
        text = read(HERE, "..", "..", "..", "os", "board", "rm10", "post-build.sh")
        self.assertIn("sed -i '1i Include /etc/ssh/sshd_config.d/*.conf'", text)

    def test_ap0_has_no_ipv6(self) -> None:
        # The gates above are IPv4. The key is for udev's run of systemd-sysctl when ap0 appears (and boot);
        # ap-iface also writes it, before ap0 comes up.
        self.assertIn("net.ipv6.conf.ap0.disable_ipv6 = 1",
                      [re.sub(r"^-", "", line) for line in directives(read(OVERLAY, "usr", "lib", "sysctl.d", "60-ap0.conf"))])
        iface = read(OVERLAY, "usr", "libexec", "rm10", "ap-iface")
        self.assertLess(iface.index("iw dev wlan0 interface add ap0"), iface.index("ipv6/conf/ap0/disable_ipv6"))


if __name__ == "__main__":
    unittest.main()
