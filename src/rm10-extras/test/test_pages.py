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

from rm10extras import network, phone, ports, setup, system  # noqa: E402
from rm10extras.errors import BadRequest  # noqa: E402


class PagesTest(unittest.TestCase):
    def test_privacy_state(self) -> None:
        app = _App()
        ports.setup(app)
        paths = {(m, p) for (m, p, _) in app.routes}
        self.assertEqual(paths, {
            ("GET", "/api/extras/privacy/state"), ("POST", "/api/extras/privacy/hdmi"),
            ("GET", "/api/extras/privacy/serial"), ("POST", "/api/extras/privacy/serial"),
            ("POST", "/api/extras/privacy/usb"), ("POST", "/api/extras/privacy/edid"),
            ("GET", "/api/extras/privacy/screen-pin"), ("POST", "/api/extras/privacy/screen-pin"),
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

    def test_screen_serial_needs_its_pin(self) -> None:
        # The screen asks for its PIN first; the extras check it too, so the screen's socket alone is not enough.
        app = _App()
        ports.setup_serial(app)
        post = [f for (m, _, f) in app.routes if m == "POST"][0]
        calls: list = []

        async def body(_):  # type: ignore[no-untyped-def]
            return {"on": True}

        async def helper(*args: str) -> None:
            calls.append(args[1:])

        saved = (ports.body_of, ports.run_helper, ports._screen_pin)
        ports.body_of, ports.run_helper = body, helper  # type: ignore[assignment]
        try:
            for (pin, refused) in ((False, True), (True, False)):
                async def has_pin(pin: bool = pin) -> bool:
                    return pin
                ports._screen_pin = has_pin  # type: ignore[assignment]
                if refused:
                    with self.assertRaises(BadRequest):
                        asyncio.run(post(None))
                else:
                    asyncio.run(post(None))
            self.assertEqual(calls, [("serial", "on")])
        finally:
            (ports.body_of, ports.run_helper, ports._screen_pin) = saved

    def test_network_routes(self) -> None:
        app = _App()
        network.setup(app)
        routes = {(m, p) for (m, p, _) in app.routes}
        self.assertIn(("GET", "/api/extras/network/state"), routes)
        self.assertIn(("POST", "/api/extras/network/wifi/join"), routes)
        self.assertEqual(network._cable_settings()["mode"], "dhcp")  # pylint: disable=protected-access

    def test_setup_routes(self) -> None:
        # The code is only ever read on the screen's socket; the web asks for one and sends it back.
        web_app, screen_app = _App(), _App()
        s = setup.setup_web(web_app, None)  # type: ignore[arg-type]
        setup.setup_screen(screen_app, s)
        self.assertEqual({(m, p) for (m, p, _) in web_app.routes}, {
            ("GET", "/api/extras/setup/state"), ("POST", "/api/extras/setup/code"),
            ("POST", "/api/extras/setup/password"),
        })
        self.assertEqual({(m, p) for (m, p, _) in screen_app.routes}, {("GET", "/api/extras/setup/code")})

    def test_phone_routes(self) -> None:
        # The screen starts and stops it and reads the password; the page on the own Wi-Fi never can.
        web_app, screen_app = _App(), _App()
        p = phone.Phone(network.Network(None))  # type: ignore[arg-type]
        phone.setup_web(web_app, p)
        phone.setup_screen(screen_app, p)
        self.assertEqual({(m, r) for (m, r, _) in web_app.routes}, {
            ("GET", "/api/extras/phone/info"), ("POST", "/api/extras/phone/scan"),
            ("POST", "/api/extras/phone/join"), ("GET", "/api/extras/phone/job"),
        })
        self.assertEqual({(m, r) for (m, r, _) in screen_app.routes}, {
            ("GET", "/api/extras/phone/state"), ("POST", "/api/extras/phone/start"),
            ("POST", "/api/extras/phone/stop"),
        })
        state = [f for (m, r, f) in screen_app.routes if r.endswith("/state")][0]
        self.assertEqual(asyncio.run(state(None))["data"], {"on": False})
        for (m, r, f) in web_app.routes:
            if m == "GET":  # Off: every page route refuses
                self.assertEqual(asyncio.run(f(None))["status"], 409, r)

    def test_system_routes(self) -> None:
        app = _App()
        system.setup(app)
        paths = {(m, p) for (m, p, _) in app.routes}
        self.assertEqual(paths, {
            ("GET", "/api/extras/system/state"), ("POST", "/api/extras/system/ntp"),
            ("GET", "/api/extras/system/logs"), ("POST", "/api/extras/system/restart"),
            ("POST", "/api/extras/system/rollback"), ("POST", "/api/extras/system/factory-reset"),
        })
        # Each POST route calls its own command, not the loop's last one.
        handlers = {p: f for (m, p, f) in app.routes if m == "POST" and not p.endswith("/ntp")}
        self.assertEqual({f.__defaults__[0] for f in handlers.values()}, {"restart", "rollback", "factory-reset"})
        self.assertEqual(system.servers_of({"servers": [" a.ntp.br ", "", "1.2.3.4"]}), ["a.ntp.br", "1.2.3.4"])
        for bad in ({}, {"servers": "a"}, {"servers": [1]}):
            with self.assertRaises(BadRequest):
                system.servers_of(bad)
        self.assertEqual(system.properties("Timezone=UTC\nNTPSynchronized=yes\nx"),
                         {"Timezone": "UTC", "NTPSynchronized": "yes"})
        for name in ("index.html", "main.js", "system.css", "icon.svg"):
            self.assertTrue(os.path.isfile(os.path.join(os.path.dirname(__file__), "..", "web", "system", name)))

    def test_posts_send_json(self) -> None:
        # The guard refuses a POST without a JSON body (415): every page must send one, {} at least.
        import re
        web = os.path.join(os.path.dirname(__file__), "..", "web")
        for page in sorted(os.listdir(web)):
            path = os.path.join(web, page, "main.js")
            if os.path.isfile(path):
                with open(path) as file:
                    bare = re.findall(r'call\("POST", [^,)]*\)', file.read())
                self.assertEqual(bare, [], f"{page}/main.js posts without a body")

    def test_setup_code(self) -> None:
        s = setup.Setup(None)
        s._Setup__needed = True  # type: ignore[attr-defined]  # pylint: disable=protected-access
        self.assertEqual(s.shown(), {"code": ""})
        asyncio.run(s.make_code())
        code = s.shown()["code"]
        self.assertRegex(code, r"^[0-9]{6}$")
        asyncio.run(s.make_code())  # Asked again: the same code stays
        self.assertEqual(s.shown()["code"], code)
        wrong = f"{(int(code) + 1) % 1000000:06d}"
        for left in range(setup.TRIES - 1, 0, -1):
            with self.assertRaisesRegex(BadRequest, f"{left} tries left"):
                asyncio.run(s.create(wrong, "password1", ""))
        with self.assertRaisesRegex(BadRequest, "too many"):
            asyncio.run(s.create(wrong, "password1", ""))
        self.assertEqual(s.shown(), {"code": ""})
        with self.assertRaisesRegex(BadRequest, "Wait"):  # A new code only after a minute
            asyncio.run(s.make_code())
        s._Setup__needed = False  # type: ignore[attr-defined]  # pylint: disable=protected-access
        with self.assertRaises(setup.Refused):
            asyncio.run(s.make_code())


if __name__ == "__main__":
    unittest.main()
