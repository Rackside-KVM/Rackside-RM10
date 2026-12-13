"""Checks of the root helper's validation; runs on the build machine."""

import importlib.machinery
import importlib.util
import os
import subprocess
import tempfile
import unittest
from unittest import mock

_PATH = os.path.join(os.path.dirname(__file__), "..", "helpers", "net-apply")
_LOADER = importlib.machinery.SourceFileLoader("net_apply", _PATH)
_SPEC = importlib.util.spec_from_loader("net_apply", _LOADER)
assert _SPEC is not None
net_apply = importlib.util.module_from_spec(_SPEC)
_LOADER.exec_module(net_apply)


class NetApplyTest(unittest.TestCase):
    def test_static(self) -> None:
        text = net_apply.static_text("192.168.1.50/24", "192.168.1.1", "192.168.1.1, 9.9.9.9")
        self.assertIn("Address=192.168.1.50/24\n", text)
        self.assertIn("Gateway=192.168.1.1\n", text)
        self.assertIn("DNS=9.9.9.9\n", text)
        text = net_apply.static_text("10.0.0.2/8", "-", "-")
        self.assertNotIn("Gateway", text)
        self.assertNotIn("DNS", text)

    def test_refused(self) -> None:
        for args in [
            ("192.168.1.50", "-", "-"),               # No prefix: /32
            ("192.168.1.0/24", "-", "-"),             # Network address
            ("192.168.1.255/24", "-", "-"),           # Broadcast
            ("192.168.1.50/24", "10.0.0.1", "-"),     # Gateway elsewhere
            ("192.168.1.50/24", "192.168.1.50", "-"),  # Gateway is us
            ("192.168.1.50/24", "-", "1.1.1.1,2.2.2.2,3.3.3.3,4.4.4.4"),
            ("192.168.1.50/24\nDNS=6.6.6.6", "-", "-"),
            ("192.168.1.50/24", "-", "1.1.1.1\n[Network]"),
            ("fe80::1/64", "-", "-"),
        ]:
            with self.assertRaises(net_apply.Refused, msg=repr(args)):
                net_apply.static_text(*args)

    def test_dns_scope_id_and_injection(self) -> None:
        payload = "fe80::1%x\n[Match]\nName=*\n[Network]\nDHCPServer=yes"
        for dns in (payload, "fe80::1%eth0", "fe80::1%1", "1.1.1.1,fe80::1%x\nDNS=6.6.6.6", "fe80::1%"):
            with self.assertRaises(net_apply.Refused, msg=repr(dns)):
                net_apply.static_text("192.168.1.50/24", "-", dns)
        text = net_apply.static_text("192.168.1.50/24", "-", "2620:fe::fe,9.9.9.9")
        self.assertIn("DNS=2620:fe::fe\n", text)
        self.assertEqual(text.count("[Match]"), 1)

    def test_the_file_is_canonical(self) -> None:
        text = net_apply.static_text("192.168.1.50/255.255.255.0", "192.168.1.1",
                                      "2001:DB8:0:0:0:0:0:1 , 2001:0db8::0001")
        self.assertIn("Address=192.168.1.50/24\n", text)
        self.assertIn("Gateway=192.168.1.1\n", text)
        self.assertEqual([line for line in text.splitlines() if line.startswith("DNS=")],
                         ["DNS=2001:db8::1", "DNS=2001:db8::1"])
        for line in text.splitlines():
            self.assertRegex(line, r"^(#.*|\[\w+\]|[A-Za-z]+=[0-9a-f.:/]+|[A-Za-z]+=[A-Za-z0-9]+|)$")
        for args in (("192.168.1.50/24", "192.168.1.1%x", "-"), ("192.168.1.50/24", " 192.168.1.1", "-"),
                     ("192.168.1.50/24", "192.168.1.01", "-")):
            with self.assertRaises(net_apply.Refused, msg=repr(args)):
                net_apply.static_text(*args)

    def test_ap(self) -> None:
        self.assertEqual(net_apply.ap_name("rackside", "02:00:00:00:3c:5a"), "RACKSIDE-3C5A")
        for _ in range(50):
            pw = net_apply.ap_password()
            self.assertRegex(pw, r"^[a-km-np-z2-9]{4}-[a-km-np-z2-9]{4}-[a-km-np-z2-9]{4}$")
        self.assertEqual(net_apply.ap_frequency("Connected to x\n\tfreq: 2412.0\n"), 2412)
        self.assertEqual(net_apply.ap_frequency("Connected to x\n\tfreq: 5320.0\n"), 2437)
        self.assertEqual(net_apply.ap_frequency("Not connected.\n"), 2437)
        conf = net_apply.ap_conf("RACKSIDE-3C5A", "k7m2-q9xf-h3pd", 2437)
        self.assertIn("ssid=5241434b534944452d33433541\n", conf)
        self.assertIn('psk="k7m2-q9xf-h3pd"', conf)
        self.assertIn("mode=2", conf)
        with self.assertRaises(net_apply.Refused):
            net_apply.ap(["on"])

    def test_ap_refused_when_the_lan_uses_its_network(self) -> None:
        lan = "2: eth0    inet 10.42.0.77/24 brd 10.42.0.255 scope global eth0\\       valid_lft forever\n"
        for text in (
            lan,
            "3: wlan0    inet 10.42.0.5/16 brd 10.42.255.255 scope global wlan0\n",
            "2: eth0    inet 192.168.1.5/24 scope global eth0\n3: wlan0    inet 10.42.0.9/24 scope global wlan0\n",
            "5: usb0    inet 10.42.0.3/24 scope global usb0\n",  # Any interface but ap0 and lo
            "6: br0    inet 10.42.0.3/24 scope global br0\n",
            "2: eth0    inet 10.0.0.5/8 scope global eth0\n",  # A wider network that holds it
            "2: eth0    inet 10.42.0.200/25 scope global eth0\n",
        ):
            self.assertTrue(net_apply.ap_clash(text), text)
        for text in (
            "",
            "2: eth0    inet 192.168.1.5/24 scope global eth0\n",
            "2: eth0    inet 10.42.1.5/24 scope global eth0\n",
            "4: ap0    inet 10.42.0.1/24 scope global ap0\n",  # Its own, when it is already up
            "1: lo    inet 127.0.0.1/8 scope host lo\n",
        ):
            self.assertFalse(net_apply.ap_clash(text), text)

    def test_ap_refused_when_a_route_overlaps_its_network(self) -> None:
        for text in (
            "10.42.0.0/25 via 192.168.1.1 dev eth0 proto dhcp metric 100\n",
            "10.42.0.0/24 dev usb0 proto kernel scope link src 10.42.0.9\n",
            "10.0.0.0/8 via 192.168.1.1 dev eth0\n",
            "local 10.42.0.5 dev eth0 table local proto kernel scope host src 10.42.0.5\n",
            "broadcast 10.42.0.255 dev eth0 table local proto kernel scope link src 10.42.0.5\n",
            "10.42.0.77 via 192.168.1.1 dev wlan0\n",
            "blackhole 10.42.0.0/24\n",
            "default via 192.168.1.1 dev eth0\n10.42.0.128/25 dev br0 scope link\n",
        ):
            self.assertTrue(net_apply.route_clash(text), text)
        for text in (
            "",
            "default via 192.168.1.1 dev eth0 proto dhcp\n",  # Not a route of that network
            "192.168.1.0/24 dev eth0 proto kernel scope link src 192.168.1.5\n",
            "10.42.1.0/24 dev eth0 scope link\n",
            "10.42.0.0/24 dev ap0 proto kernel scope link src 10.42.0.1\n",  # Its own
            "local 10.42.0.1 dev ap0 table local proto kernel scope host src 10.42.0.1\n",
            "broadcast 10.42.0.255 dev ap0 table local proto kernel scope link src 10.42.0.1\n",
            "local 127.0.0.0/8 dev lo table local\n",
            "nexthop via 192.168.1.1 dev eth0 weight 1\n",
        ):
            self.assertFalse(net_apply.route_clash(text), text)

    def test_ap_start_refuses_on_a_route_before_it_touches_anything(self) -> None:
        def run(cmd: list, **_: object) -> mock.Mock:
            routes = cmd[:3] == ["ip", "-4", "route"]
            return mock.Mock(returncode=0, stdout="10.42.0.0/25 via 192.168.1.1 dev eth0\n" if routes else "")
        with mock.patch.object(net_apply.subprocess, "run", side_effect=run) as shell, \
                mock.patch.object(net_apply.os, "makedirs") as makedirs:
            with self.assertRaisesRegex(net_apply.Refused, "ap-clash: "):
                net_apply.ap(["start"])
        makedirs.assert_not_called()
        self.assertEqual(shell.call_count, 2)  # The addresses, then the routes: no unit restarted

    def test_ap_start_refuses_before_it_touches_anything(self) -> None:
        run = mock.Mock(return_value=mock.Mock(returncode=0, stdout="2: eth0    inet 10.42.0.77/24 scope global eth0\n"))
        with mock.patch.object(net_apply.subprocess, "run", run), \
                mock.patch.object(net_apply.os, "makedirs") as makedirs:
            with self.assertRaisesRegex(net_apply.Refused, "ap-clash: .*already uses"):
                net_apply.ap(["start"])
        makedirs.assert_not_called()
        self.assertEqual(run.call_count, 1)  # Only `ip`: no unit restarted
        run.return_value = mock.Mock(returncode=1, stdout="")
        with mock.patch.object(net_apply.subprocess, "run", run):
            with self.assertRaises(net_apply.Refused):
                net_apply.ap(["start"])

    def test_ntp(self) -> None:
        good = ["a.st1.ntp.br", "200.160.7.186", "2001:12ff::8", "ntp"]
        self.assertEqual(net_apply.ntp_servers(good), good)
        self.assertEqual(net_apply.ntp_servers([]), [])
        self.assertEqual(net_apply.ntp_conf(["a", "b"]).splitlines()[-1], "NTP=a b")
        for bad in (["-x"], ["a b"], ["a\nNTP=evil"], ["x" * 300], ["a_b.com"], good + ["one.more"], [""]):
            with self.assertRaises(net_apply.Refused, msg=repr(bad)):
                net_apply.ntp_servers(bad)

    def test_timezone(self) -> None:
        import tempfile
        with tempfile.TemporaryDirectory() as zi:
            os.makedirs(os.path.join(zi, "America"))
            for name in ("America/Sao_Paulo", "UTC", "America/Nowhere"):
                with open(os.path.join(zi, name), "w") as file:
                    file.write("TZif")
            with open(os.path.join(zi, "zone.tab"), "w") as file:
                file.write("# comment\nBR\t-2332-04637\tAmerica/Sao_Paulo\tBrazil (southeast)\n")
            self.assertEqual(net_apply.zones(zi), ["America/Sao_Paulo", "UTC"])
            self.assertEqual(net_apply.zone_path("America/Sao_Paulo", zi), os.path.join(zi, "America/Sao_Paulo"))
            net_apply.zone_path("UTC", zi)
            for bad in ("America/Nowhere", "../etc/passwd", "America/../UTC", "Europe/Lisbon", "", "UTC\n"):
                with self.assertRaises(net_apply.Refused, msg=repr(bad)):
                    net_apply.zone_path(bad, zi)


class CableTest(unittest.TestCase):
    """A cable change is never live without its rollback timer (issue #3)."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = os.path.join(tmp.name, "network")
        self.run_dir = os.path.join(tmp.name, "run")
        self.cur = os.path.join(self.dir, net_apply.CABLE)
        for name, value in (("DIR", self.dir), ("RUN", self.run_dir),
                            ("PREV", self.cur + ".prev"), ("NONE", self.cur + ".prev-none")):
            patcher = mock.patch.object(net_apply, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.calls: list[str] = []

    @staticmethod
    def read(path: str) -> str:
        with open(path) as file:
            return file.read()

    def fake_run(self, fail_timer: bool = False):
        def run(cmd, check=False, **_):
            self.calls.append(cmd[0] + " " + cmd[1])
            if cmd[0] == "systemd-run":
                # The change must not be written yet when the timer is armed.
                self.calls.append("file:" + (self.read(self.cur).split("\n")[0] if os.path.exists(self.cur) else "none"))
                if fail_timer:
                    raise subprocess.CalledProcessError(1, cmd)
            return subprocess.CompletedProcess(cmd, 0)
        return run

    def test_timer_before_change(self) -> None:
        with mock.patch.object(net_apply.subprocess, "run", self.fake_run()):
            net_apply.cable(["static", "192.168.1.50/24", "-", "-"])
        self.assertIn("file:none", self.calls)
        self.assertLess(self.calls.index("systemd-run --quiet"), self.calls.index("networkctl reload"))
        self.assertIn("Address=192.168.1.50/24", self.read(self.cur))
        self.assertTrue(os.path.exists(net_apply.NONE))

    def test_no_timer_no_change(self) -> None:
        os.makedirs(self.dir)
        with open(self.cur, "w") as file:
            file.write("confirmed\n")
        with mock.patch.object(net_apply.subprocess, "run", self.fake_run(fail_timer=True)):
            with self.assertRaises(subprocess.CalledProcessError):
                net_apply.cable(["dhcp"])
        self.assertEqual(self.read(self.cur), "confirmed\n")
        self.assertFalse(os.path.exists(net_apply.PREV))
        self.assertFalse(os.path.exists(net_apply.NONE))

    def test_second_try_keeps_first_state(self) -> None:
        os.makedirs(self.dir)
        with open(self.cur, "w") as file:
            file.write("confirmed\n")
        with mock.patch.object(net_apply.subprocess, "run", self.fake_run()):
            net_apply.cable(["static", "192.168.1.50/24", "-", "-"])
            net_apply.cable(["static", "192.168.1.60/24", "-", "-"])
        self.assertEqual(self.read(net_apply.PREV), "confirmed\n")
        with mock.patch.object(net_apply.subprocess, "run", self.fake_run(fail_timer=True)):
            with self.assertRaises(subprocess.CalledProcessError):
                net_apply.cable(["dhcp"])
        self.assertEqual(self.read(self.cur), "confirmed\n")


if __name__ == "__main__":
    unittest.main()
