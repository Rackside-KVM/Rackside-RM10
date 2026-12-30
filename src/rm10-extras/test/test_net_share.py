"""Checks of the Wi-Fi bridge service and its button; runs on the build machine."""

import importlib.machinery
import importlib.util
import ipaddress
import os
import socket
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))


def load(name: str):
    loader = importlib.machinery.SourceFileLoader(name.replace("-", "_"), os.path.join(HERE, "..", "helpers", name))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


net_share = load("net-share")
net_apply = load("net-apply")


class DecideTest(unittest.TestCase):
    def decide(self, **kw: object) -> str:
        args = {"sharing": False, "fixed": False, "wifi": True, "carrier": True, "lease": False, "waited": 60.0}
        return net_share.decide(**{**args, **kw})

    def test_shares_only_after_no_router_answered(self) -> None:
        self.assertEqual(self.decide(waited=0.0), "checking")
        self.assertEqual(self.decide(), "on")
        self.assertEqual(self.decide(lease=True), "router")
        self.assertEqual(self.decide(lease=True, wifi=False), "router")

    def test_needs_wifi_and_a_cable(self) -> None:
        self.assertEqual(self.decide(wifi=False), "no-wifi")
        self.assertEqual(self.decide(carrier=False), "no-cable")

    def test_only_a_short_wifi_drop_keeps_sharing(self) -> None:
        self.assertEqual(self.decide(sharing=True, wifi=False, offline=5.0), "on")
        self.assertEqual(self.decide(sharing=True, wifi=False, offline=20.0), "no-wifi")
        self.assertEqual(self.decide(sharing=True, offline=0.0), "on")

    def test_an_unplugged_cable_stops_sharing(self) -> None:
        self.assertEqual(self.decide(sharing=True, carrier=False), "no-cable")

    def test_a_fixed_cable_address_is_never_shared(self) -> None:
        self.assertEqual(self.decide(fixed=True), "fixed")
        self.assertEqual(self.decide(fixed=True, sharing=True), "fixed")


class BootTest(unittest.TestCase):
    """No adapter, or no Wi-Fi within 5 minutes of the device's start, turns the saved choice off."""

    def test_only_without_wifi_and_only_after_five_minutes(self) -> None:
        self.assertEqual(net_share.boot_check(False, False, 299.0, 0.0), "wait")
        self.assertEqual(net_share.boot_check(False, False, 300.0, 0.0), "give-up")
        self.assertEqual(net_share.boot_check(False, True, 300.0, 0.0), "settled")
        self.assertEqual(net_share.boot_check(True, False, 9999.0, 9999.0), "settled")  # A later drop keeps the choice

    def test_a_missing_adapter(self) -> None:
        self.assertEqual(net_share.boot_check(False, False, 29.0, 29.0), "wait")
        self.assertEqual(net_share.boot_check(False, False, 30.0, 30.0), "give-up")
        self.assertEqual(net_share.boot_check(False, False, 200.0, 5.0), "wait")  # It came back

    def test_the_choice_is_removed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            (choice, settled) = (os.path.join(tmp, "share"), os.path.join(tmp, "settled"))
            with open(choice, "w"):
                pass
            with mock.patch.object(net_share, "CHOICE", choice), mock.patch.object(net_share, "SETTLED", settled):
                net_share._give_up()  # pylint: disable=protected-access
                net_share._give_up()  # pylint: disable=protected-access
            self.assertFalse(os.path.exists(choice))
            with open(settled) as file:
                self.assertEqual(file.read(), net_share.GAVE_UP)

    def test_the_paths_are_the_same_everywhere(self) -> None:
        self.assertEqual(net_share.CHOICE, os.path.join(net_apply.DIR, "share"))
        self.assertEqual(net_share.SETTLED, net_apply.SHARE_SETTLED)


def dhcp(op: int, giaddr: str = "0.0.0.0", yiaddr: str = "0.0.0.0", kind: int = 1, hops: int = 0) -> bytes:
    head = bytes([op, 1, 6, hops]) + b"XID!" + bytes(4) + bytes(4) + socket.inet_aton(yiaddr) + bytes(4)
    return head + socket.inet_aton(giaddr) + bytes(16 + 192) + b"\x63\x82\x53\x63" + bytes([0, 53, 1, kind, 255])


class RelayTest(unittest.TestCase):
    OWN = "192.0.2.204"

    def test_a_request_is_marked_as_ours(self) -> None:
        sent = net_share.relay_request(dhcp(1), self.OWN)
        self.assertEqual(sent, dhcp(1, giaddr=self.OWN, hops=1)[:10] + b"\x80" + dhcp(1, giaddr=self.OWN)[11:])
        for bad in (b"", dhcp(2), dhcp(1, giaddr="10.0.0.1"), dhcp(1, hops=4), dhcp(1)[:100]):
            self.assertIsNone(net_share.relay_request(bad, self.OWN))

    def test_only_an_ack_gives_an_address(self) -> None:
        reply = net_share.reply_address
        self.assertEqual(reply(dhcp(2, self.OWN, "192.0.2.50", 5), self.OWN), "192.0.2.50")
        self.assertEqual(reply(dhcp(2, self.OWN, "192.0.2.50", 2), self.OWN), "")  # An offer
        self.assertIsNone(reply(dhcp(2, "192.0.2.9", "192.0.2.50", 5), self.OWN))
        self.assertIsNone(reply(dhcp(1, self.OWN), self.OWN))
        for cut in range(238, 246):  # Truncated options
            reply(dhcp(2, self.OWN, "192.0.2.50", 5)[:cut], self.OWN)

    def test_arp(self) -> None:
        head = b"\x00\x01\x08\x00\x06\x04\x00\x01" + b"MACMAC"
        self.assertEqual(net_share.arp_sender(head + socket.inet_aton("192.0.2.50") + bytes(10)), "192.0.2.50")
        self.assertIsNone(net_share.arp_sender(head + bytes(14)))  # A probe
        self.assertIsNone(net_share.arp_sender(b"short"))

    def test_addresses_the_wired_side_may_have(self) -> None:
        wifi = ipaddress.IPv4Interface(self.OWN + "/24")
        self.assertTrue(net_share.acceptable("192.0.2.50", wifi, "192.0.2.1"))
        for bad in (self.OWN, "192.0.2.1", "192.0.2.0", "192.0.2.255", "198.51.100.5", "169.254.1.1"):
            self.assertFalse(net_share.acceptable(bad, wifi, "192.0.2.1"), bad)

    def test_the_file_wins_over_the_cable_settings(self) -> None:
        self.assertLess(os.path.basename(net_share.CONF), net_apply.CABLE)


class ButtonTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name

    def test_the_button_saves_the_choice(self) -> None:
        saved = os.path.join(self.dir, "share")
        with mock.patch.object(net_apply, "DIR", self.dir), \
                mock.patch.object(net_apply, "SHARE_SETTLED", os.path.join(self.dir, "settled")), mock.patch.object(net_apply.subprocess, "run") as run:
            net_apply.share(["on"])
            self.assertTrue(os.path.exists(saved))
            self.assertTrue(os.path.exists(os.path.join(self.dir, "settled")))
            self.assertIn("restart", run.call_args.args[0])
            net_apply.share(["off"])
            self.assertFalse(os.path.exists(saved))
            self.assertIn("stop", run.call_args.args[0])
            for bad in ([], ["maybe"], ["on", "off"]):
                with self.assertRaises(net_apply.Refused):
                    net_apply.share(bad)

    # In a run of all tests another one may have put its stand-in there, which find_spec refuses
    @unittest.skipUnless("aiohttp" in sys.modules or importlib.util.find_spec("aiohttp"), "no aiohttp here")
    def test_what_the_page_shows(self) -> None:
        from rm10extras import network
        status = os.path.join(self.dir, "status.json")
        with mock.patch.object(network, "SETTINGS", self.dir), mock.patch.object(network, "SHARE_STATUS", status), \
                mock.patch.object(network, "SHARE_SETTLED", os.path.join(self.dir, "settled")), \
                mock.patch.object(network, "_has_wifi", return_value=False) as has_wifi:
            share = network._share_settings  # pylint: disable=protected-access
            self.assertEqual(share(), {"on": False, "state": "off", "devices": []})  # The default
            with open(os.path.join(self.dir, "settled"), "w") as file:
                file.write(net_share.GAVE_UP)
            self.assertEqual(share(), {"on": False, "state": "gave-up", "devices": []})
            with open(os.path.join(self.dir, "share"), "w"):
                pass
            self.assertEqual(share()["state"], "no-adapter")
            has_wifi.return_value = True
            self.assertEqual(share()["state"], "starting")
            with open(status, "w") as file:
                file.write('{"state": "on", "devices": ["192.0.2.50"]}')
            self.assertEqual(share(), {"on": True, "state": "on", "devices": ["192.0.2.50"]})


class UnitTest(unittest.TestCase):
    """The service follows the adapter: gone with it, back with it, and only when the choice is saved."""

    OVERLAY = os.path.join(HERE, "..", "..", "..", "os", "board", "rm10", "rootfs-overlay", "usr", "lib")

    def read(self, *path: str) -> str:
        with open(os.path.join(self.OVERLAY, *path)) as file:
            return file.read()

    @unittest.skipUnless(os.path.isdir(OVERLAY), "outside the repository (Buildroot's copy)")
    def test_bound_to_the_adapter(self) -> None:
        device = "sys-subsystem-net-devices-wlan0.device"
        unit = self.read("systemd", "system", "rm10-share.service")
        self.assertIn(f"BindsTo={device}", unit)
        self.assertIn("ConditionPathExists=/userdata/system/network/share", unit)
        self.assertIn("ExecStopPost=/usr/libexec/rm10-extras/net-share clear", unit)
        self.assertIn("BindsTo=sys-subsystem-net-devices-%i.device",
                      self.read("systemd", "system", "wpa_supplicant@.service.d", "30-replug.conf"))
        rule = self.read("udev", "rules.d", "70-rm10-wifi.rules")
        for name in ("wpa_supplicant@wlan0.service", "rm10-share.service"):
            self.assertIn(name, rule)

    @unittest.skipUnless(os.path.isdir(OVERLAY), "outside the repository (Buildroot's copy)")
    def test_the_check_after_the_start_runs_without_the_adapter(self) -> None:
        unit = self.read("systemd", "system", "rm10-share-boot.service")
        self.assertNotIn("wlan0", unit)
        self.assertIn("ExecStart=/usr/libexec/rm10-extras/net-share boot", unit)
        self.assertIn("enable rm10-share-boot.service", self.read("systemd", "system-preset", "20-rm10.preset"))


if __name__ == "__main__":
    unittest.main()
