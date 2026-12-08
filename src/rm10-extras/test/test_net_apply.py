"""Checks of the root helper's validation; runs on the build machine."""

import importlib.machinery
import importlib.util
import os
import unittest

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

    def test_ap(self) -> None:
        self.assertEqual(net_apply.ap_name("rackside", "02:00:00:00:3c:5a"), "RACKSIDE-3C5A")
        for _ in range(50):
            pw = net_apply.ap_password()
            self.assertRegex(pw, r"^[a-km-np-z2-9]{4}-[a-km-np-z2-9]{4}$")
        self.assertEqual(net_apply.ap_frequency("Connected to x\n\tfreq: 2412.0\n"), 2412)
        self.assertEqual(net_apply.ap_frequency("Connected to x\n\tfreq: 5320.0\n"), 2437)
        self.assertEqual(net_apply.ap_frequency("Not connected.\n"), 2437)
        conf = net_apply.ap_conf("RACKSIDE-3C5A", "k7m2-q9xf", 2437)
        self.assertIn("ssid=5241434b534944452d33433541\n", conf)
        self.assertIn('psk="k7m2-q9xf"', conf)
        self.assertIn("mode=2", conf)
        with self.assertRaises(net_apply.Refused):
            net_apply.ap(["on"])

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


if __name__ == "__main__":
    unittest.main()
