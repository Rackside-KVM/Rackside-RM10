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

        patch = mock.patch.object(phone, "_helper_out", helper)
        patch.start()
        self.addCleanup(patch.stop)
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
