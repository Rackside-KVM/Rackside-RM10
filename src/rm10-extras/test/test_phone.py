"""Setup by phone: the own Wi-Fi's on flag follows what the root helper really did."""

import asyncio
import os
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

if "aiohttp" not in sys.modules:
    sys.modules["aiohttp"] = types.SimpleNamespace(web=types.SimpleNamespace(  # type: ignore[assignment]
        RouteTableDef=list, Application=object, Request=object, Response=dict,
    ))

from rm10extras import network, phone  # noqa: E402

_REAL_HELPER_OUT = phone._helper_out
from rm10extras.errors import HelperError  # noqa: E402


class PhoneFlagTest(unittest.TestCase):
    def setUp(self) -> None:
        self.calls: list[tuple[str, ...]] = []
        self.fail_stop = False

        async def helper(*args: str, json_out: bool = True) -> dict:
            self.calls.append(args)
            if args == ("ap", "stop") and self.fail_stop:
                raise HelperError("systemctl failed")
            return {"ssid": "RACK-1", "password": "pw"} if json_out else {}

        self.addrs: dict[str, list[dict]] = {"eth0": [{"address": "192.168.1.5", "prefix": 24, "dhcp": True}]}

        async def addresses() -> dict[str, list[dict]]:
            return self.addrs

        self.routes = "192.168.1.0/24 dev eth0 proto kernel scope link src 192.168.1.5\n"

        async def routes() -> str:
            return self.routes

        for patch in (mock.patch.object(phone, "_helper_out", helper), mock.patch.object(phone, "_addresses", addresses),
                      mock.patch.object(phone, "_routes", routes)):
            patch.start()
            self.addCleanup(patch.stop)
        self._real = _REAL_HELPER_OUT
        self.phone = phone.Phone(network.Network(None))  # type: ignore[arg-type]

    def test_failed_stop_keeps_it_on(self) -> None:
        async def run() -> None:
            await self.phone.start()
            self.assertTrue(self.phone.state()["on"])
            self.fail_stop = True
            with self.assertRaises(HelperError):
                await self.phone.stop()
            self.assertTrue(self.phone.state()["on"])  # The screen must not say off while it is up
            self.fail_stop = False
            await self.phone.stop()
            self.assertEqual(self.phone.state(), {"on": False})
            await asyncio.sleep(0)  # The cancelled watcher ends

        asyncio.run(run())
        self.assertEqual(self.calls, [("ap", "start"), ("ap", "stop"), ("ap", "stop")])

    def test_watcher_retries_a_failed_close(self) -> None:
        async def run() -> None:
            with mock.patch.object(phone, "WATCH_EVERY", 0.01), mock.patch.object(phone, "RETRY_STOP_EVERY", 0.01), \
                    mock.patch.object(phone, "ON_SECONDS", 0):
                self.fail_stop = True
                with mock.patch.object(phone.Phone, "_Phone__count_phones", mock.AsyncMock(return_value=0)):
                    await self.phone.start()
                    await asyncio.sleep(0.1)
                    self.assertTrue(self.phone.state()["on"])  # Failing: still on
                    self.fail_stop = False
                    await asyncio.sleep(0.1)
            self.assertEqual(self.phone.state(), {"on": False})

        asyncio.run(run())
        self.assertGreaterEqual(self.calls.count(("ap", "stop")), 3)

    def test_watcher_closes_it_when_the_network_uses_its_addresses(self) -> None:
        async def run() -> None:
            with mock.patch.object(phone, "WATCH_EVERY", 0.01), \
                    mock.patch.object(phone.Phone, "_Phone__count_phones", mock.AsyncMock(return_value=0)):
                await self.phone.start()
                await asyncio.sleep(0.05)
                self.assertTrue(self.phone.state()["on"])  # Nothing in the way: stays up
                self.addrs["wlan0"] = [{"address": "10.42.0.77", "prefix": 24, "dhcp": True}]  # A network joined
                await asyncio.sleep(0.1)
            self.assertEqual(self.phone.state(), {"on": False})

        asyncio.run(run())
        self.assertEqual(self.calls, [("ap", "start"), ("ap", "stop")])

    def test_watcher_closes_it_when_a_route_overlaps_its_network(self) -> None:
        async def run() -> None:
            with mock.patch.object(phone, "WATCH_EVERY", 0.01), \
                    mock.patch.object(phone.Phone, "_Phone__count_phones", mock.AsyncMock(return_value=0)):
                await self.phone.start()
                await asyncio.sleep(0.05)
                self.routes += "10.42.0.0/24 dev ap0 proto kernel scope link src 10.42.0.1\n"  # Its own
                await asyncio.sleep(0.05)
                self.assertTrue(self.phone.state()["on"])
                self.routes += "10.42.0.0/25 via 192.168.1.1 dev eth0\n"
                await asyncio.sleep(0.1)
            self.assertEqual(self.phone.state(), {"on": False})

        asyncio.run(run())
        self.assertEqual(self.calls, [("ap", "start"), ("ap", "stop")])

    def test_route_clash(self) -> None:
        for text in ("10.42.0.0/25 via 192.168.1.1 dev eth0 proto dhcp\n", "local 10.42.0.5 dev eth0 table local\n",
                     "broadcast 10.42.0.255 dev usb0 table local\n", "10.0.0.0/8 dev br0 scope link\n",
                     "unreachable 10.42.0.0/24\n"):
            self.assertTrue(phone.route_clash(text), text)
        for text in ("", "default via 10.42.0.1 dev eth0\n", "10.42.1.0/24 dev eth0\n",
                     "10.42.0.0/24 dev ap0 proto kernel scope link src 10.42.0.1\n",
                     "local 10.42.0.1 dev ap0 table local\n", "broadcast 10.42.0.255 dev ap0 table local\n"):
            self.assertFalse(phone.route_clash(text), text)

    def test_clash(self) -> None:
        def one(name: str, address: str, prefix: int = 24) -> dict:
            return {name: [{"address": address, "prefix": prefix, "dhcp": False}]}

        for found in (one("eth0", "10.42.0.9"), one("wlan0", "10.42.0.9", 16), one("usb0", "10.42.0.200", 25),
                      one("br0", "10.0.0.5", 8)):
            self.assertTrue(phone.clash(found), found)
        for found in ({}, one("eth0", "192.168.1.5"), one("eth0", "10.42.1.5"), one("ap0", "10.42.0.1"),
                      one("lo", "127.0.0.1", 8), {"eth0": [{"address": "bad", "prefix": 24}]}):
            self.assertFalse(phone.clash(found), found)

    def test_start_refused_by_the_clash_is_told_apart(self) -> None:
        class Proc:
            def __init__(self, code: int, err: bytes) -> None:
                (self.returncode, self.err) = (code, err)

            async def communicate(self) -> tuple[bytes, bytes]:
                return (b"", self.err)

        async def spawn_clash(*_a: object, **_k: object) -> Proc:
            return Proc(2, b"ap-clash: The own Wi-Fi needs 10.42.0.x\n")

        async def spawn_other(*_a: object, **_k: object) -> Proc:
            return Proc(2, b"Something else\n")

        with mock.patch("asyncio.create_subprocess_exec", spawn_clash):
            with self.assertRaises(phone.ApClash):
                asyncio.run(self._real("ap", "start"))
        with mock.patch("asyncio.create_subprocess_exec", spawn_other):
            with self.assertRaises(HelperError) as ctx:
                asyncio.run(self._real("ap", "start"))
            self.assertNotIsInstance(ctx.exception, phone.ApClash)

    def test_startup_closes_a_leftover_own_wifi(self) -> None:
        asyncio.run(self.phone.close_stale())
        self.assertEqual(self.calls, [("ap", "stop")])
        self.assertEqual(self.phone.state(), {"on": False})
        self.fail_stop = True
        asyncio.run(self.phone.close_stale())  # A failure is logged, the service still starts

    def test_unit_limits(self) -> None:
        path = os.path.join(os.path.dirname(__file__), "..", "..", "..", "os", "board", "rm10", "rootfs-overlay",
                            "usr", "lib", "systemd", "system", "rm10-ap.service")
        with open(path) as file:
            text = file.read()
        self.assertIn("StopPropagatedFrom=rm10-extras.service", text)
        self.assertNotIn("PartOf=", text)
        self.assertIn("RuntimeMaxSec=660", text)
        self.assertGreater(660, phone.ON_SECONDS + phone.WATCH_EVERY)


if __name__ == "__main__":
    unittest.main()
