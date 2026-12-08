"""Loads the service with a small stand-in for aiohttp (absent on the build machine) and calls each GET
handler that needs no device, so a missing name or a broken answer fails the build."""

import asyncio
import os
import sys
import types
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


class _Routes(list):
    def get(self, path):  # type: ignore[no-untyped-def]
        return lambda f: (self.append(("GET", path, f)), f)[1]

    def post(self, path):  # type: ignore[no-untyped-def]
        return lambda f: (self.append(("POST", path, f)), f)[1]


class _App:
    def __init__(self) -> None:
        self.routes: list = []

    def add_routes(self, routes: list) -> None:
        self.routes += routes


web = types.SimpleNamespace(
    RouteTableDef=_Routes, Application=_App, Request=object, Response=dict,
    json_response=(lambda data, status=200: {"status": status, "data": data}),
)
sys.modules["aiohttp"] = types.SimpleNamespace(web=web)  # type: ignore[assignment]

from rm10extras import network, ports  # noqa: E402


class PagesTest(unittest.TestCase):
    def test_privacy_state(self) -> None:
        app = _App()
        ports.setup(app)
        paths = {(m, p) for (m, p, _) in app.routes}
        self.assertEqual(paths, {
            ("GET", "/api/extras/privacy/state"), ("POST", "/api/extras/privacy/hdmi"),
            ("GET", "/api/extras/privacy/serial"), ("POST", "/api/extras/privacy/serial"),
            ("POST", "/api/extras/privacy/usb"), ("POST", "/api/extras/privacy/edid"),
        })
        get = [f for (m, p, f) in app.routes if p == "/api/extras/privacy/state"][0]
        answer = asyncio.run(get(None))
        self.assertEqual(answer["status"], 200)
        data = answer["data"]
        self.assertEqual(data["hdmi"]["mode"], 0)  # No file on the build machine: the default
        self.assertEqual(data["serial"], {"on": False, "forced": False, "root_password": False})
        self.assertEqual(data["usb"]["manufacturer"], "PiKVM")
        self.assertFalse(data["usb"]["custom"])
        self.assertEqual(data["edid"]["name"], "Lontium semi")
        self.assertFalse(data["edid"]["custom"])

    def test_screen_serial_only(self) -> None:
        # The screen's socket gets the serial switch and nothing else of the ports: no HDMI, USB, EDID.
        app = _App()
        ports.setup_serial(app)
        paths = {(m, p) for (m, p, _) in app.routes}
        self.assertEqual(paths, {("GET", "/api/extras/privacy/serial"), ("POST", "/api/extras/privacy/serial")})
        get = [f for (m, _, f) in app.routes if m == "GET"][0]
        self.assertEqual(asyncio.run(get(None))["data"], {"on": False, "forced": False, "root_password": False})

    def test_network_routes(self) -> None:
        app = _App()
        network.setup(app)
        routes = {(m, p) for (m, p, _) in app.routes}
        self.assertIn(("GET", "/api/extras/network/state"), routes)
        self.assertIn(("POST", "/api/extras/network/wifi/join"), routes)
        self.assertEqual(network._cable_settings()["mode"], "dhcp")  # pylint: disable=protected-access


if __name__ == "__main__":
    unittest.main()
