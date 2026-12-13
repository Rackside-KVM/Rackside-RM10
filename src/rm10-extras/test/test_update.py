"""Updates and notifications: versions, the signature check with openssl, the notices, the routes."""

import asyncio
import json
import os
import subprocess
import sys
import tempfile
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
        self.on_startup: list = []

    def add_routes(self, routes: list) -> None:
        self.routes += routes


if "aiohttp" not in sys.modules:
    web = types.SimpleNamespace(
        RouteTableDef=_Routes, Application=_App, Request=object, Response=dict,
        json_response=(lambda data, status=200: {"status": status, "data": data}),
    )
    sys.modules["aiohttp"] = types.SimpleNamespace(web=web)  # type: ignore[assignment]

from rm10extras import notices, update  # noqa: E402
from rm10extras.errors import BadRequest  # noqa: E402


ALG = "ML-DSA-65"  # The project key's algorithm (post-quantum, FIPS 204)


def _has_mldsa() -> bool:
    """OpenSSL 3.5 or newer. The device and the Buildroot container have it; an older CI runner may not."""
    proc = subprocess.run(["openssl", "list", "-signature-algorithms"], capture_output=True, text=True)
    return ALG in proc.stdout


def _openssl(*args: str) -> None:
    subprocess.run(["openssl", *args], check=True, capture_output=True)


class VersionTest(unittest.TestCase):
    def test_order(self) -> None:
        self.assertTrue(update.is_newer("0.3.0", "0.2.9"))
        self.assertTrue(update.is_newer("v1.0.0", "0.9.0"))
        self.assertTrue(update.is_newer("0.2.0", "0.2.0-dev.4"))  # A release after its own dev builds
        self.assertFalse(update.is_newer("0.2.0", "0.2.0"))
        self.assertFalse(update.is_newer("0.1.9", "0.2.0"))
        self.assertFalse(update.is_newer("garbage", "0.0.0-dev"))

    def test_pick_release(self) -> None:
        def rel(tag: str, files: list, **kw: bool) -> dict:
            return {"tag_name": tag, "assets": [{"name": f} for f in files], **kw}
        notes_only = rel("v0.9.0", [])
        image = rel("v0.8.0", ["os-0.8.0.squashfs", "manifest.json"])
        older = rel("v0.7.0", ["os-0.7.0.squashfs"])
        self.assertIs(update.pick_release([notes_only, image, older]), image)
        self.assertIs(update.pick_release([older, image]), image)  # by version, not by order
        self.assertIsNone(update.pick_release([notes_only]))
        self.assertIsNone(update.pick_release([rel("v1.0.0", ["a.squashfs"], draft=True),
                                               rel("v1.0.1", ["a.squashfs"], prerelease=True),
                                               rel("nightly", ["a.squashfs"])]))
        with self.assertRaises(ValueError):
            update.pick_release({"message": "Not Found"})  # type: ignore[arg-type]

    def test_repo(self) -> None:
        self.assertEqual(update.repo_of("https://github.com/Owner/Repo-1"), "Owner/Repo-1")
        self.assertEqual(update.repo_of("https://github.com/Owner/Repo.git"), "Owner/Repo")
        self.assertEqual(update.repo_of("https://example.com/Owner/Repo"), "")
        self.assertEqual(update.repo_of("https://github.com/Owner"), "")

    def test_notes(self) -> None:
        body = ("## 0.3.0 (2026-12-10)\n\n### Features\n\n"
                "* **screen:** flags on the languages ([abc1234](https://github.com/o/r/commit/abc1234))\n"
                "* [web](https://x) notification center\n\nnot a bullet\n")
        self.assertEqual(update.notes_of(body), ["screen: flags on the languages", "web notification center"])


@unittest.skipUnless(_has_mldsa(), "this OpenSSL has no ML-DSA (needs 3.5 or newer)")
class SignatureTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        d = self.tmp.name
        self.key = os.path.join(d, "key.pem")
        self.pub = os.path.join(d, "pub.pem")
        _openssl("genpkey", "-algorithm", ALG, "-out", self.key)
        _openssl("pkey", "-in", self.key, "-pubout", "-out", self.pub)
        self.image = os.path.join(d, "image.squashfs")
        with open(self.image, "wb") as file:
            file.write(b"hsqs" + os.urandom(5000))
        (digest, size) = update.sha256_of(self.image)
        self.manifest = json.dumps({"version": "0.3.0", "build": "abc", "sha256": digest, "size": size}).encode()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def sign(self, data: bytes, key: str) -> bytes:
        path = os.path.join(self.tmp.name, "m")
        with open(path, "wb") as file:
            file.write(data)
        _openssl("pkeyutl", "-sign", "-inkey", key, "-rawin", "-in", path, "-out", path + ".sig")
        with open(path + ".sig", "rb") as file:
            return file.read()

    def test_good(self) -> None:
        result = update.verify(self.manifest, self.sign(self.manifest, self.key), self.image, self.pub)
        self.assertTrue(result["signed"], result)
        self.assertEqual(result["manifest"]["version"], "0.3.0")
        self.assertEqual(sorted(os.listdir(self.tmp.name)), ["image.squashfs", "key.pem", "m", "m.sig", "pub.pem"])

    def test_other_key(self) -> None:
        other = os.path.join(self.tmp.name, "other.pem")
        _openssl("genpkey", "-algorithm", ALG, "-out", other)
        result = update.verify(self.manifest, self.sign(self.manifest, other), self.image, self.pub)
        self.assertEqual(result, {"signed": False, "why": "The signature does not match the project key"})

    def test_changed_image(self) -> None:
        sig = self.sign(self.manifest, self.key)
        with open(self.image, "ab") as file:
            file.write(b"x")
        result = update.verify(self.manifest, sig, self.image, self.pub)
        self.assertEqual(result["why"], "The image does not match its signed manifest")

    def test_no_key(self) -> None:
        result = update.verify(self.manifest, b"x" * 64, self.image, "/nonexistent.pem")
        self.assertFalse(result["signed"])

    def test_manifest_not_an_object(self) -> None:
        result = update.verify(b"[1]", self.sign(b"[1]", self.key), self.image, self.pub)
        self.assertEqual(result, {"signed": False, "why": "The manifest is not a JSON object"})

    def _staged(self, release: str, current: str) -> dict:
        """The staged image checked against a release named `release` on a system at `current`."""
        up = update.Updates(self.tmp.name)
        up.release = {"VERSION_ID": current}
        latest = {"version": release, "manifest": self.manifest.decode(), "sig": self.sign(self.manifest, self.key).hex()}
        saved = update.verify
        update.verify = lambda m, sig, image: saved(m, sig, image, self.pub)  # type: ignore[assignment]
        try:
            asyncio.run(up._verify_staged(latest, required=True))
        finally:
            update.verify = saved
        return up.job

    def test_signed_for_this_release(self) -> None:
        job = self._staged("0.3.0", "0.2.0")
        self.assertEqual((job["state"], job["signed"], job["version"]), ("ready", True, "0.3.0"))
        # Root takes the manifest and its signature beside the image and checks them itself
        with open(os.path.join(self.tmp.name, "manifest.json"), "rb") as file:
            self.assertEqual(file.read(), self.manifest)
        with open(os.path.join(self.tmp.name, "manifest.json.sig"), "rb") as file:
            self.assertEqual(len(file.read()), 3309)  # ML-DSA-65

    def test_signed_for_another_release(self) -> None:
        # An old signed image attached to a new tag: refused, nothing staged.
        job = self._staged("0.4.0", "0.2.0")
        self.assertEqual(job["state"], "error")
        self.assertIn("for version 0.3.0, not 0.4.0", job["error"])
        self.assertFalse(os.path.exists(self.image))
        self.assertEqual(sorted(n for n in os.listdir(self.tmp.name) if n.startswith("manifest")), [])

    def test_no_signature_stages_no_manifest(self) -> None:
        for name in ("manifest.json", "manifest.json.sig"):
            with open(os.path.join(self.tmp.name, name), "wb") as file:
                file.write(b"old")
        up = update.Updates(self.tmp.name)
        up.release = {"VERSION_ID": "0.2.0"}
        asyncio.run(up._verify_staged({"version": "0.3.0"}, required=False))
        self.assertEqual(sorted(n for n in os.listdir(self.tmp.name) if n.startswith("manifest")), [])

    def test_signed_but_not_newer(self) -> None:
        job = self._staged("0.3.0", "0.3.0")
        self.assertEqual(job["state"], "error")
        self.assertIn("not newer than this system", job["error"])


class UpdatesTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.up = update.Updates(self.tmp.name)
        self.up.release = {"NAME": "Test OS", "VERSION_ID": "0.2.0", "BUILD_ID": "x",
                           "HOME_URL": "https://github.com/o/r"}

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_available(self) -> None:
        self.assertIsNone(self.up.available())
        self.up._write_json("check.json", {"checked_at": 1, "latest": {"version": "0.3.0", "signed": True,
                                                                        "notes": ["flags"]}})
        self.assertEqual(self.up.available()["version"], "0.3.0")
        n = notices.update_notice(self.up)
        self.assertEqual((n["id"], n["title"], n["text"]), ("update-0.3.0", "Test OS 0.3.0 is available",
                                                            "Signed. flags"))
        self.up.release["VERSION_ID"] = "0.3.0"
        self.assertIsNone(self.up.available())

    def test_settings(self) -> None:
        self.assertEqual(self.up.state()["auto"], True)
        self.up.save_settings({"auto": False, "token": "github_pat_ABC_123"})
        state = self.up.state()
        self.assertEqual((state["auto"], state["token"], state["repo"]), (False, True, "o/r"))
        self.assertEqual(os.stat(self.up.path("token")).st_mode & 0o777, 0o600)
        self.up.save_settings({"token": ""})
        self.assertFalse(self.up.state()["token"])
        for bad in ({"auto": "yes"}, {"token": "a b"}, {"token": "x\ny"}):
            with self.assertRaises(BadRequest):
                self.up.save_settings(bad)

    def test_install_needs_confirmation(self) -> None:
        with open(self.up.path("image.squashfs"), "wb") as file:
            file.write(b"hsqs")
        self.up.job = {"state": "ready", "signed": False}
        with self.assertRaises(BadRequest):
            asyncio.run(self.up.install(False))
        self.up.job = {"state": "idle"}
        with self.assertRaises(BadRequest):
            asyncio.run(self.up.install(True))
        self.up.discard()
        self.assertFalse(os.path.exists(self.up.path("image.squashfs")))

    def test_no_room(self) -> None:
        saved = update.shutil.disk_usage
        update.shutil.disk_usage = lambda _: types.SimpleNamespace(free=100 << 20)  # type: ignore[assignment]
        try:
            self.up._room_for(10 << 20)  # The file and root's copy of it: 20 + 64 of 100
            with self.assertRaises(BadRequest) as ctx:
                self.up._room_for(20 << 20)
            self.assertIn("free 4 MB more", str(ctx.exception))
        finally:
            update.shutil.disk_usage = saved

    def test_dismiss(self) -> None:
        n = notices.Notices(self.up)
        n.dismiss(["a", "b"])
        n.dismiss(["a"])
        self.assertEqual(n._dismissed(), ["b", "a"])

    def test_routes(self) -> None:
        app = _App()
        up = update.setup(app, self.up)
        notices.setup(app, up)
        self.assertEqual({(m, p) for (m, p, _) in app.routes}, {
            ("GET", "/api/extras/update/state"), ("POST", "/api/extras/update/check"),
            ("POST", "/api/extras/update/download"), ("POST", "/api/extras/update/upload"),
            ("POST", "/api/extras/update/install"), ("POST", "/api/extras/update/discard"),
            ("POST", "/api/extras/update/settings"),
            ("GET", "/api/extras/notices"), ("POST", "/api/extras/notices/dismiss"),
            ("POST", "/api/extras/notices/clear"),
        })
        self.assertEqual(len(app.on_startup), 1)
        get = [f for (m, p, f) in app.routes if p == "/api/extras/update/state"][0]
        self.assertEqual(asyncio.run(get(None))["data"]["current"]["version"], "0.2.0")

    def test_screen_state(self) -> None:
        self.up._write_json("check.json", {"checked_at": 5, "error": "No release found (a private repository needs a token)"})
        state = self.up.screen_state()
        self.assertEqual((state["current"], state["needs_token"], state["available"]), ("0.2.0", True, None))
        self.up.save_settings({"token": "github_pat_ABC"})
        self.assertFalse(self.up.screen_state()["needs_token"])  # A token that does not reach it is another error
        self.up._write_json("check.json", {"checked_at": 6, "latest": {
            "version": "0.3.0", "signed": True, "image": {"name": "i.squashfs", "size": 52, "url": "u"}}})
        self.assertEqual(self.up.screen_state()["available"], {"version": "0.3.0", "signed": True, "image": True, "size": 52})
        self.assertNotIn("github_pat_ABC", json.dumps(self.up.screen_state()))  # The token never goes to the screen

    def _apply(self, signed: bool, unsigned: bool, install_fails: bool = False) -> list:
        calls: list = []

        async def download() -> None:
            calls.append("download")
            self.up.job = {"state": "ready", "signed": signed, "version": "0.3.0", "source": "release"}

        async def install(unsigned_ok: bool) -> None:
            calls.append(("install", unsigned_ok))
            if install_fails:
                self.up.job = {"state": "error", "error": "The install failed; the running version stays"}
                raise RuntimeError("helper")

        async def helper(*args: str) -> None:
            calls.append(args[1:])

        self.up.download, self.up.install = download, install  # type: ignore[method-assign]
        saved = update.run_helper
        update.run_helper = helper  # type: ignore[assignment]
        try:
            asyncio.run(self.up.apply(unsigned))
        finally:
            update.run_helper = saved
        return calls

    def test_apply_signed_restarts(self) -> None:
        self.assertEqual(self._apply(True, False), ["download", ("install", False), ("restart",)])
        self.assertEqual(self.up.job["state"], "restarting")

    def test_apply_unsigned_waits_for_a_second_yes(self) -> None:
        self.assertEqual(self._apply(False, False), ["download"])
        self.assertEqual((self.up.job["state"], self.up.job["signed"]), ("ready", False))
        # The second hold: the image is ready, so no download again.
        self.assertEqual(self._apply(False, True), [("install", True), ("restart",)])

    def test_apply_install_failure_does_not_restart(self) -> None:
        self.assertEqual(self._apply(True, False, install_fails=True), ["download", ("install", False)])
        self.assertEqual(self.up.job["state"], "error")

    def test_apply_ignores_a_file_sent_on_the_web(self) -> None:
        self.up.job = {"state": "ready", "signed": False, "source": "file"}
        self.assertEqual(self._apply(True, False)[0], "download")

    def test_screen_routes(self) -> None:
        app = _App()
        update.setup_screen(app, self.up)
        self.assertEqual({(m, p) for (m, p, _) in app.routes}, {
            ("GET", "/api/extras/update/screen/state"), ("POST", "/api/extras/update/screen/check"),
            ("POST", "/api/extras/update/screen/apply"), ("POST", "/api/extras/update/screen/cancel"),
        })
        self.assertEqual(app.on_startup, [])  # The daily check runs once, from the web's setup


class NoticeTest(unittest.TestCase):
    def test_failed(self) -> None:
        fw = {"booted": "a", "failed": "b", "slots": [{"slot": "a", "version": "0.2.0", "build": "x"},
                                                      {"slot": "b", "version": "0.2.1", "build": "y"}]}
        n = notices.failed_notice(fw)
        self.assertEqual(n["id"], "failed-b-y")
        self.assertIn("0.2.1 did not finish starting, so the device went back to 0.2.0", n["text"])
        self.assertIsNone(notices.failed_notice({"booted": "a", "failed": ""}))

    def test_serial_lockout(self) -> None:
        self.assertIsNone(notices.serial_notice("/nonexistent/serial-lockout"))
        with tempfile.NamedTemporaryFile("w") as file:
            file.write("1a2b3c4d\n")
            file.flush()
            n = notices.serial_notice(file.name)
        self.assertEqual(n["id"], "serial-lockout-1a2b3c4d")
        self.assertEqual(n["level"], "warn")
        # The web cannot turn the console on since the switch moved to the front screen: the text says where.
        self.assertIn("front screen (Access) or over SSH", n["text"])
        self.assertNotIn("Turn it on again in Privacy", n["text"])

    def test_clock(self) -> None:
        self.assertIsNone(notices.clock_notice(True, 9999, "abc"))
        self.assertIsNone(notices.clock_notice(False, 60, "abc"))
        self.assertEqual(notices.clock_notice(False, 600, "abc")["id"], "clock-abc")


if __name__ == "__main__":
    unittest.main()
