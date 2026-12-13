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


class HashCacheTest(unittest.TestCase):
    def test_helper_runs_only_when_shadow_changes(self) -> None:
        import tempfile
        calls = []

        async def helper() -> bool:
            calls.append(1)
            return len(calls) % 2 == 1

        saved = (ports.SHADOW, ports._helper_says_strong, list(ports._hash_seen))
        self.addCleanup(lambda: (setattr(ports, "SHADOW", saved[0]), setattr(ports, "_helper_says_strong", saved[1]),
                                 ports._hash_seen.__setitem__(slice(None), saved[2])))
        ports._helper_says_strong = helper  # type: ignore[assignment]
        ports._hash_seen[:] = []
        with tempfile.TemporaryDirectory() as tmp:
            ports.SHADOW = os.path.join(tmp, "shadow")
            with open(ports.SHADOW, "w") as file:
                file.write("root:*:::\n")
            self.assertTrue(asyncio.run(ports._hash_ok()))
            self.assertTrue(asyncio.run(ports._hash_ok()))  # Same file: no second call
            self.assertEqual(len(calls), 1)
            # A writer replaces the file by rename: a new inode, one more call, and its answer.
            # (the same size and mtime: only the inode tells)
            old = os.stat(ports.SHADOW)
            with open(ports.SHADOW + ".new", "w") as file:
                file.write("root:$6$:::\n")
            os.utime(ports.SHADOW + ".new", ns=(old.st_atime_ns, old.st_mtime_ns))
            os.replace(ports.SHADOW + ".new", ports.SHADOW)
            self.assertEqual(os.stat(ports.SHADOW).st_size, old.st_size)
            self.assertEqual(os.stat(ports.SHADOW).st_mtime_ns, old.st_mtime_ns)
            self.assertFalse(asyncio.run(ports._hash_ok()))
            self.assertFalse(asyncio.run(ports._hash_ok()))
            self.assertEqual(len(calls), 2)
            # A shadow that cannot be stat'ed is not cached.
            ports.SHADOW = os.path.join(tmp, "missing")
            asyncio.run(ports._hash_ok())
            asyncio.run(ports._hash_ok())
            self.assertEqual(len(calls), 4)

    def test_a_failed_helper_is_not_remembered(self) -> None:
        import tempfile
        answers = [None, True]

        async def helper() -> (bool | None):
            return answers.pop(0)

        saved = (ports.SHADOW, ports._helper_says_strong, list(ports._hash_seen))
        self.addCleanup(lambda: (setattr(ports, "SHADOW", saved[0]), setattr(ports, "_helper_says_strong", saved[1]),
                                 ports._hash_seen.__setitem__(slice(None), saved[2])))
        ports._helper_says_strong = helper  # type: ignore[assignment]
        ports._hash_seen[:] = []
        with tempfile.TemporaryDirectory() as tmp:
            ports.SHADOW = os.path.join(tmp, "shadow")
            with open(ports.SHADOW, "w") as file:
                file.write("root:*:::\n")
            self.assertFalse(asyncio.run(ports._hash_ok()))  # No answer: not strong now
            self.assertTrue(asyncio.run(ports._hash_ok()))  # Asked again, though the file is the same


class PagesTest(unittest.TestCase):
    def test_privacy_state(self) -> None:
        app = _App()
        ports.setup(app)
        paths = {(m, p) for (m, p, _) in app.routes}
        self.assertEqual(paths, {
            ("GET", "/api/extras/privacy/state"), ("POST", "/api/extras/privacy/hdmi"),
            ("GET", "/api/extras/privacy/ssh"), ("POST", "/api/extras/privacy/ssh"),
            ("POST", "/api/extras/privacy/ssh/keys"),
            ("GET", "/api/extras/privacy/screen-pin"), ("POST", "/api/extras/privacy/screen-pin"),
        })
        get = [f for (m, p, f) in app.routes if p == "/api/extras/privacy/state"][0]
        ssh = {"on": False, "forced": False, "keys": [], "has_keys": False}

        async def ssh_state() -> dict:  # The real one asks the root helper
            return ssh
        saved = ports._ssh
        ports._ssh = ssh_state  # type: ignore[assignment]
        try:
            answer = asyncio.run(get(None))
        finally:
            ports._ssh = saved  # type: ignore[assignment]
        self.assertEqual(answer["status"], 200)
        data = answer["data"]
        self.assertEqual(data["hdmi"]["mode"], 0)  # No file on the build machine: the default
        self.assertEqual(data["serial"], {"on": False, "forced": False, "root_password": False,
                                                       "weak_password": False})
        self.assertEqual(data["ssh"], ssh)
        self.assertTrue(data["media"]["on"])  # No file: on, as it always was
        self.assertIsNone(data["media"]["gadget"])  # No gadget on the build machine
        # The USB identity and the EDID are not on the web (as on PiKVM), and the serial console and virtual
        # media are read only here.
        self.assertNotIn("usb", data)
        self.assertNotIn("edid", data)

    def test_media_reports_the_gadget(self) -> None:
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            saved = (ports.GADGET_DIR, ports.GADGET_DRIVES, ports.MEDIA_FLAG)
            (ports.GADGET_DIR, ports.GADGET_DRIVES) = (d, d + "/*/functions/mass_storage.*")
            ports.MEDIA_FLAG = d + "/flag"
            try:
                self.assertIsNone(ports._media()["gadget"])  # No gadget yet
                os.makedirs(d + "/g/functions/hid.usb0")
                self.assertEqual(ports._media(), {"on": True, "gadget": False})
                os.makedirs(d + "/g/functions/mass_storage.usb0")
                with open(ports.MEDIA_FLAG, "w") as file:
                    file.write("0\n")
                # The flag says off, the gadget still has the drive: both are reported.
                self.assertEqual(ports._media(), {"on": False, "gadget": True})
            finally:
                (ports.GADGET_DIR, ports.GADGET_DRIVES, ports.MEDIA_FLAG) = saved

    def test_screen_access_only(self) -> None:
        # The screen's socket gets the SSH, serial and virtual media switches and nothing else of the ports: no
        # HDMI and no keys (pasted on the web only).
        app = _App()
        ports.setup_screen(app)
        paths = {(m, p) for (m, p, _) in app.routes}
        self.assertEqual(paths, {("GET", "/api/extras/privacy/serial"), ("POST", "/api/extras/privacy/serial"),
                                 ("GET", "/api/extras/privacy/media"), ("POST", "/api/extras/privacy/media"),
                                 ("GET", "/api/extras/privacy/ssh"), ("POST", "/api/extras/privacy/ssh")})
        get = [f for (m, p, f) in app.routes if m == "GET" and p.endswith("/serial")][0]
        self.assertEqual(asyncio.run(get(None))["data"], {"on": False, "forced": False, "root_password": False,
                                                       "weak_password": False})

    def test_screen_switches_need_its_pin(self) -> None:
        # The screen asks for its PIN first; the extras check it too, so the screen's socket alone is not enough.
        for (path, name) in (("/serial", "serial"), ("/media", "media"), ("/ssh", "ssh")):
            self._needs_pin(path, name)

    def _needs_pin(self, path: str, name: str) -> None:
        app = _App()
        ports.setup_screen(app)
        post = [f for (m, p, f) in app.routes if m == "POST" and p.endswith(path)][0]
        calls: list = []

        async def body(_):  # type: ignore[no-untyped-def]
            return {"on": True}

        async def helper(*args: str) -> None:
            calls.append(args[1:])

        async def ssh_state() -> dict:
            return {}

        saved = (ports.body_of, ports.run_helper, ports._screen_pin, ports._ssh)
        ports.body_of, ports.run_helper, ports._ssh = body, helper, ssh_state  # type: ignore[assignment]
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
            self.assertEqual(calls, [(name, "on")])
        finally:
            (ports.body_of, ports.run_helper, ports._screen_pin, ports._ssh) = saved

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
        with self.assertRaisesRegex(BadRequest, "Wrong code"):
            asyncio.run(s.create(wrong, "password1", ""))
        self.assertEqual(s.shown()["code"], code)  # A wrong guess does not burn the code
        s._Setup__needed = False  # type: ignore[attr-defined]  # pylint: disable=protected-access
        with self.assertRaises(setup.Refused):
            asyncio.run(s.make_code())


if __name__ == "__main__":
    unittest.main()
