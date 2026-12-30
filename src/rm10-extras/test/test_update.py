"""Updates and notifications: versions, the signature check with openssl, the notices, the routes."""

import asyncio
import json
import os
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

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


import hashlib  # noqa: E402

ID = "0123456789abcdef"
SHA = hashlib.sha256(b"hsqs").hexdigest()  # What _stage writes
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

    def test_size_must_be_an_exact_integer(self) -> None:
        info = json.loads(self.manifest)
        for size in (float(info["size"]), str(info["size"]), True if info["size"] == 1 else None):
            m = json.dumps({**info, "size": size}).encode()
            result = update.verify(m, self.sign(m, self.key), self.image, self.pub)
            self.assertEqual(result["why"], "The image does not match its signed manifest", repr(size))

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
        manifest = json.loads(self.manifest)
        self.assertEqual((job["sha256"], job["size"]), (manifest["sha256"], manifest["size"]))  # For a code, if root wants one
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
        # Root's status file (the real one is not here): the request waits, unless a test says otherwise
        from unittest import mock
        from rm10extras import approval
        patch = mock.patch.object(approval, "status", lambda: {"state": "waiting", "id": ID})
        patch.start()
        self.addCleanup(patch.stop)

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

    def test_no_releases_for_another_board(self) -> None:
        import asyncio
        import sys
        from unittest import mock
        self.up._write_json("check.json", {"checked_at": 1, "latest": {"version": "0.3.0", "signed": True, "notes": []}})
        self.up.release["BOARD"] = "rm10"
        self.assertIsNotNone(self.up.available())
        self.up.release["BOARD"] = "rm1pe"
        self.assertIsNone(self.up.available())
        with mock.patch.dict(sys.modules, {"aiohttp": mock.Mock(ClientSession=mock.Mock(side_effect=AssertionError))}):
            result = asyncio.run(self.up.check())  # Asks GitHub nothing
        self.assertIn("no releases for this device", result["error"])
        self.assertNotIn("latest", result)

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

    def _helpers(self, out: str = "", fail: (Exception | None) = None) -> list:
        """The root helpers, recorded: ("run", args) and ("out", args, stdin); the path of the helper is left out."""
        calls: list = []

        async def run(*args: str) -> None:
            calls.append(("run", args[1:]))
            if fail:
                raise fail

        async def run_out(*args: str, stdin: (str | None) = None) -> str:
            calls.append(("out", args[1:], stdin))
            if fail:
                raise fail
            return out

        saved = (update.run_helper, update.run_helper_out)
        (update.run_helper, update.run_helper_out) = (run, run_out)  # type: ignore[assignment]
        self.addCleanup(lambda: setattr(update, "run_helper", saved[0]))
        self.addCleanup(lambda: setattr(update, "run_helper_out", saved[1]))
        return calls

    def _stage(self, signed: bool, source: str = "release") -> None:
        with open(self.up.path("image.squashfs"), "wb") as file:
            file.write(b"hsqs")
        self.up.job = {"state": "ready", "signed": signed, "version": "0.3.0", "source": source, "size": 4,
                       "sha256": SHA, "why": "" if signed else "The release has no signature"}

    ASKED = json.dumps({"id": ID, "kind": "install", "what": "sha256 9f2c1b7a3d4e5f60, 57400000 bytes",
                        "expires_in": 300})

    def test_signed_path_is_unchanged(self) -> None:
        calls = self._helpers()
        self._stage(True)
        asyncio.run(self.up.install(False))
        self.assertEqual(calls, [("run", ("install-update",))])  # No arguments: root decides alone
        self.assertEqual(self.up.job, {"state": "installed", "version": "0.3.0", "signed": True})

    def test_signed_but_root_wants_the_code(self) -> None:
        # Root is stricter (a lower access policy): the image goes the way of one that is not signed
        self._helpers(fail=BadRequest("The image has a lower access policy: it needs the code from the screen (install-request)"))
        self._stage(True)
        asyncio.run(self.up.install(False))
        self.assertEqual((self.up.job["state"], self.up.job["signed"]), ("ready", False))
        self.assertEqual(self.up.job["why"], "The image has a lower access policy")
        self.assertEqual(self.up.job["source"], "release")
        # The page shows the hash it was verified with, and the yes that sends it back goes on to the code
        self.assertEqual((self.up.job["sha256"], self.up.job["size"]), (SHA, 4))
        self._helpers(out=self.ASKED)
        asyncio.run(self.up.install(True, sha256=SHA))
        self.assertEqual((self.up.job["state"], self.up.job["id"]), ("approving", ID))

    def test_unsigned_asks_root_for_a_code(self) -> None:
        calls = self._helpers(out=self.ASKED)
        self._stage(False)
        with self.assertRaises(BadRequest):  # Not confirmed: nothing asked
            asyncio.run(self.up.install(False))
        self.assertEqual(calls, [])
        asyncio.run(self.up.install(True, sha256=SHA))
        self.assertEqual(calls, [("out", ("install-request",), None)])
        job = self.up.job
        self.assertEqual((job["state"], job["id"], job["kind"], job["expires_in"], job["by"]),
                         ("approving", ID, "install", 300, "web"))
        import hashlib
        self.assertEqual((job["sha256"], job["size"]), (hashlib.sha256(b"hsqs").hexdigest(), 4))  # What the screen compares
        self.assertEqual(job["what"], "sha256 9f2c1b7a3d4e5f60, 57400000 bytes")
        self.assertEqual(self.up.state()["job"]["id"], ID)

    def test_the_install_is_bound_to_the_image_the_page_showed(self) -> None:
        from rm10extras.errors import Conflict
        calls = self._helpers(out=self.ASKED)
        self._stage(False)
        for sha in (None, "", "0" * 64, SHA.upper()):  # Another image went up since: not what the person looked at
            with self.assertRaises(Conflict, msg=repr(sha)):
                asyncio.run(self.up.install(True, sha256=sha))
        self.assertEqual(calls, [])
        self.assertEqual(self.up.job["state"], "ready")
        self._stage(True)
        with self.assertRaises(Conflict):  # A signed one too, when the page names one
            asyncio.run(self.up.install(False, sha256="0" * 64))
        asyncio.run(self.up.install(False))  # A signed image without a name is the old path
        self.assertEqual(calls, [("run", ("install-update",))])
        self._stage(False)
        asyncio.run(self.up.install(True, by="screen"))  # The screen's own hold names no hash: it has its own checks
        self.assertEqual(self.up.job["state"], "approving")

    def test_the_web_does_not_replace_or_drop_the_screens_install(self) -> None:
        self._helpers()
        app = _App()
        update.setup(app, self.up)
        app.on_startup = []
        routes = {p: f for (m, p, f) in app.routes if m == "POST"}
        saved = update.body_of

        async def body_of(_: object) -> dict:
            return {}
        update.body_of = body_of  # type: ignore[assignment]
        self.addCleanup(lambda: setattr(update, "body_of", saved))
        self._approving(by="screen")
        for name in ("download", "upload", "discard"):
            with self.assertRaises(BadRequest, msg=name):
                asyncio.run(routes[f"/api/extras/update/{name}"](types.SimpleNamespace(content_length=1)))
        self.assertEqual(self.up.job["state"], "approving")

    def test_request_refused_leaves_the_image_ready(self) -> None:
        self._helpers(fail=BadRequest("Too many tries or requests: wait 60 seconds"))
        self._stage(False)
        with self.assertRaises(BadRequest) as ctx:
            asyncio.run(self.up.install(True, sha256=SHA))
        self.assertIn("wait 60", str(ctx.exception))
        self.assertEqual((self.up.job["state"], self.up.job["signed"]), ("ready", False))

    def _approving(self, by: str = "web") -> None:
        self.up.job = {"state": "approving", "id": ID, "kind": "install", "what": "sha256 x", "expires_in": 300,
                       "version": "0.3.0", "signed": False, "by": by}

    def test_code_goes_in_stdin_never_in_the_arguments(self) -> None:
        calls = self._helpers()
        self._approving()
        asyncio.run(self.up.approve(ID, "482915"))
        self.assertEqual(calls, [("out", ("install-update", "--id", ID, "--code", "-"), "482915\n")])
        self.assertNotIn("482915", json.dumps(calls[0][1]))
        self.assertNotIn("482915", json.dumps(self.up.state()))
        self.assertEqual(self.up.job["state"], "installed")

    def test_pressed_sends_no_code_and_an_early_one_keeps_the_request(self) -> None:
        self._helpers(fail=BadRequest("The button was not pressed yet"))
        self._approving()
        with self.assertRaises(BadRequest):
            asyncio.run(self.up.approve(ID, "", pressed=True))
        self.assertEqual(self.up.job["state"], "approving")
        with self.assertRaises(BadRequest):
            asyncio.run(self.up.approve("0" * 16, "", pressed=True))
        calls = self._helpers()
        asyncio.run(self.up.approve(ID, "", pressed=True))
        self.assertEqual(calls, [("out", ("install-update", "--id", ID, "--pressed"), None)])
        self.assertEqual(self.up.job["state"], "installed")

    def test_approve_validates_before_asking_root(self) -> None:
        calls = self._helpers()
        self._approving()
        for (req_id, code) in ((ID, "12345"), (ID, "1234567"), (ID, "12345a"), (ID, 123456), (ID, None),
                               ("0123456789ABCDEF", "123456"), ("short", "123456"), ("f" * 16, "123456")):
            with self.assertRaises(BadRequest):
                asyncio.run(self.up.approve(req_id, code))  # type: ignore[arg-type]
        self.assertEqual(calls, [])
        self.assertEqual(self.up.job["state"], "approving")  # Nothing changed
        with self.assertRaises(BadRequest):  # The screen's request is not the web's to approve
            asyncio.run(self.up.approve(ID, "123456", by="screen"))
        self.up.job = {"state": "ready", "signed": False}
        with self.assertRaises(BadRequest):
            asyncio.run(self.up.approve(ID, "123456"))
        self.assertEqual(calls, [])

    def test_wrong_code_keeps_the_request(self) -> None:
        self._helpers(fail=BadRequest("Wrong code: 2 tries left"))
        self._approving()
        with self.assertRaises(BadRequest) as ctx:
            asyncio.run(self.up.approve(ID, "000000"))
        self.assertIn("2 tries left", str(ctx.exception))
        self.assertEqual((self.up.job["state"], self.up.job["id"]), ("approving", ID))

    def test_ended_requests_end_the_job(self) -> None:
        for message in ("Wrong code: no tries left, this request is spent", "The request expired: ask again",
                        "The request was refused on the screen", "A newer request replaced this one",
                        "There is no such request: ask again", "There is no image waiting for this approval: ask again",
                        "The request is spent after wrong codes: wait, then ask again"):
            self._helpers(fail=BadRequest(message))
            self._approving()
            with self.assertRaises(BadRequest):
                asyncio.run(self.up.approve(ID, "000000"))
            self.assertEqual(self.up.job["state"], "error", message)
            self.assertIn("Nothing was installed. Download or send the image again.", self.up.job["error"])

    def test_install_failing_after_the_code_is_an_install_error(self) -> None:
        self._helpers(fail=BadRequest("Could not install the image"))
        self._approving()
        with self.assertRaises(BadRequest):
            asyncio.run(self.up.approve(ID, "123456"))
        self.assertEqual(self.up.job["error"], "The install failed; the running version stays")

    def test_reasons_of_the_helpers_words(self) -> None:
        from rm10extras import approval
        for (text, reason) in (("Wrong code: 1 tries left", "wrong"), ("Wrong code: no tries left, this request is spent", "burnt"),
                               ("Wrong code, and the state could not be saved: this request is closed", "burnt"),
                               ("The count could not be saved, so the code was not checked: this request is closed", "burnt"),
                               ("The request expired: ask again", "expired"), ("The request was refused on the screen", "refused"),
                               ("A newer request replaced this one", "replaced"), ("Too many tries or requests: wait 9 seconds", "wait"),
                               ("The request is spent after wrong codes: wait, then ask again", "burnt"),
                               ("There is no such request: ask again", "none"), ("Disk full", "other")):
            self.assertEqual(approval.reason_of(text), reason, text)

    def test_the_status_file_ends_a_waiting_job(self) -> None:
        from unittest import mock
        from rm10extras import approval
        self._approving()
        with mock.patch.object(approval, "status", lambda: {"state": "waiting", "id": ID}):
            self.assertEqual(self.up.state()["job"]["state"], "approving")
        with mock.patch.object(approval, "status", lambda: {"state": "none"}):  # No status at all: it is over
            job = self.up.state()["job"]
            self.assertEqual(job["state"], "error")
            self.assertIn("The request is gone", job["error"])
        self._approving()
        for state in ("expired", "refused", "burnt", "cancelled"):
            self._approving()
            with mock.patch.object(approval, "status", lambda: {"state": state, "id": ID}):
                job = self.up.state()["job"]
            self.assertEqual(job["state"], "error", state)
            self.assertIn(update.ENDED[state], job["error"])
        self._approving()
        with mock.patch.object(approval, "status", lambda: {"state": "waiting", "id": "fedcba9876543210"}):
            self.assertIn("A newer request replaced it", self.up.state()["job"]["error"])

    def test_discard_drops_roots_copy(self) -> None:
        calls = self._helpers()
        self._approving()
        asyncio.run(self.up.discard())
        self.assertEqual((self.up.job, calls), ({"state": "idle"}, [("run", ("install-cancel",))]))
        self.up.job = {"state": "copying"}  # A step runs: wait
        with self.assertRaises(BadRequest):
            asyncio.run(self.up.discard())
        # Root unreachable: the discard still happens
        self._helpers(fail=RuntimeError("no sudo"))
        self._approving()
        asyncio.run(self.up.discard())
        self.assertEqual(self.up.job, {"state": "idle"})

    def test_install_route_asks_then_approves(self) -> None:
        calls = self._helpers(out=self.ASKED)
        app = _App()
        update.setup(app, self.up)
        post = [f for (m, p, f) in app.routes if p == "/api/extras/update/install"][0]
        bodies = iter([{"unsigned": True, "sha256": SHA}, {"id": ID, "code": "482915"}, {"id": ID, "code": "bad"}])

        async def body_of(_: object) -> dict:
            return next(bodies)
        saved = update.body_of
        update.body_of = body_of  # type: ignore[assignment]
        self.addCleanup(lambda: setattr(update, "body_of", saved))
        self._stage(False)
        self.assertEqual(asyncio.run(post(None))["data"]["job"]["id"], ID)
        self.assertEqual(asyncio.run(post(None))["data"]["job"]["state"], "installed")
        self.assertEqual([c[1][0] for c in calls], ["install-request", "install-update"])
        self._approving()
        with self.assertRaises(BadRequest):
            asyncio.run(post(None))
        self.assertEqual(len(calls), 2)  # The bad code never reached root

    def test_screen_approve_route_checks_the_request(self) -> None:
        calls = self._helpers()
        app = _App()
        update.setup_screen(app, self.up)
        post = [f for (m, p, f) in app.routes if p.endswith("/screen/approve")][0]
        bodies = iter([{"id": ID, "code": "12345"}, {"id": ID, "code": "123456"}, {"id": ID, "code": "123456"}])

        async def body_of(_: object) -> dict:
            return next(bodies)
        saved = update.body_of
        update.body_of = body_of  # type: ignore[assignment]
        self.addCleanup(lambda: setattr(update, "body_of", saved))

        async def run() -> None:
            with self.assertRaises(BadRequest):
                await post(None)  # Not six digits
            self._approving(by="web")
            with self.assertRaises(BadRequest):
                await post(None)  # The web's request is not the screen's to finish
            self._approving(by="screen")
            await post(None)
            await asyncio.sleep(0.05)
        asyncio.run(run())
        self.assertEqual([c[1][0] for c in calls], ["install-update", "restart"])

    def test_the_web_sees_the_screens_install_as_busy(self) -> None:
        self._approving(by="screen")
        job = self.up.state()["job"]
        self.assertEqual((job["state"], job["by"]), ("installing", "screen"))
        self.assertNotIn("id", job)
        self.assertNotIn("what", job)
        self.assertNotIn(ID, json.dumps(self.up.state()))
        with self.assertRaises(BadRequest):  # Not the web's to approve
            asyncio.run(self.up.approve(ID, "123456"))
        self._approving(by="web")
        self.assertEqual(self.up.state()["job"]["id"], ID)

    def test_screen_state_says_which_unit_kept_the_last_image_from_starting(self) -> None:
        path = os.path.join(self.tmp.name, "health-failed")
        state = os.path.join(self.tmp.name, "state")
        with mock.patch.object(update, "HEALTH_FAILED", path), mock.patch.object(update, "OS_STATE", state):
            self.assertEqual(self.up.screen_state()["trial_failed"], "")
            with open(path, "w") as file:
                file.write("sshd.service 41\n")
            # The file alone is not enough: os-slot must still count the image as failed
            with open(state, "w") as file:
                file.write("active=a\n")
            self.assertEqual(self.up.screen_state()["trial_failed"], "")
            with open(state, "w") as file:
                file.write("active=a\nfailed=b\n")
            self.assertEqual(self.up.screen_state()["trial_failed"], "sshd.service")
            with open(path, "w") as file:
                file.write("$(reboot) 1\n")
            self.assertEqual(self.up.screen_state()["trial_failed"], "")

    def test_screen_knows_what_it_installs(self) -> None:
        self._approving(by="screen")
        self.up.job.update({"sha256": "ab" * 32, "size": 57400000})
        job = self.up.screen_state()["job"]
        self.assertEqual((job["sha256"], job["size"]), ("ab" * 32, 57400000))

    def test_part_files_are_new_and_not_followed(self) -> None:
        part = self.up.path("image.part")
        os.symlink("/nonexistent/elsewhere", part)  # Something in the way: replaced, not written through
        with self.up._open_part() as file:
            file.write(b"x")
        self.assertFalse(os.path.islink(part))
        self.assertEqual(os.stat(part).st_mode & 0o777, 0o600)

    def test_screen_sees_only_its_own_request(self) -> None:
        self._approving(by="web")
        job = self.up.screen_state()["job"]
        self.assertEqual((job["state"], job["signed"]), ("ready", False))  # It can ask again, which replaces it
        self.assertNotIn("id", job)
        self._approving(by="screen")
        job = self.up.screen_state()["job"]
        self.assertEqual((job["state"], job["id"]), ("approving", ID))
        self.assertNotIn("what", job)
        self.up.job = {"state": "copying", "id": ID}
        self.assertEqual(self.up.screen_state()["job"], {"state": "verifying"})

    def test_screen_approve_installs_and_restarts(self) -> None:
        calls = self._helpers()
        self._approving(by="screen")
        asyncio.run(self.up.approve_screen(ID, "482915"))
        self.assertEqual(calls, [("out", ("install-update", "--id", ID, "--code", "-"), "482915\n"), ("run", ("restart",))])
        self.assertEqual(self.up.job["state"], "restarting")
        calls = self._helpers(fail=BadRequest("Wrong code: 2 tries left"))
        self._approving(by="screen")
        asyncio.run(self.up.approve_screen(ID, "000000"))  # No restart after a refusal, no exception either
        self.assertEqual(len(calls), 1)

    def test_install_needs_confirmation(self) -> None:
        with open(self.up.path("image.squashfs"), "wb") as file:
            file.write(b"hsqs")
        self.up.job = {"state": "ready", "signed": False}
        with self.assertRaises(BadRequest):
            asyncio.run(self.up.install(False))
        self.up.job = {"state": "idle"}
        with self.assertRaises(BadRequest):
            asyncio.run(self.up.install(True))
        self.up.job = {"state": "ready", "signed": False}
        calls = self._helpers()
        asyncio.run(self.up.discard())
        self.assertFalse(os.path.exists(self.up.path("image.squashfs")))
        self.assertEqual(calls, [("run", ("install-cancel",))])  # Root drops a copy it may hold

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
            ("POST", "/api/extras/update/settings"), ("GET", "/api/extras/update/approval"),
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

        async def install(unsigned_ok: bool, by: str = "web") -> None:
            calls.append(("install", unsigned_ok, by))
            if install_fails:
                self.up.job = {"state": "error", "error": "The install failed; the running version stays"}
                raise RuntimeError("helper")
            self.up.job = ({"state": "installed", "version": "0.3.0"} if signed
                           else {"state": "approving", "id": ID, "by": by, "version": "0.3.0"})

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
        self.assertEqual(self._apply(True, False), ["download", ("install", False, "screen"), ("restart",)])
        self.assertEqual(self.up.job["state"], "restarting")

    def test_apply_unsigned_waits_for_a_second_yes(self) -> None:
        self.assertEqual(self._apply(False, False), ["download"])
        self.assertEqual((self.up.job["state"], self.up.job["signed"]), ("ready", False))
        # The second hold: the image is ready, so no download again.
        # The second hold asks root for the code and stops: the screen reads the code and finishes (approve_screen)
        self.assertEqual(self._apply(False, True), [("install", True, "screen")])
        self.assertEqual((self.up.job["state"], self.up.job["by"]), ("approving", "screen"))

    def test_apply_install_failure_does_not_restart(self) -> None:
        self.assertEqual(self._apply(True, False, install_fails=True), ["download", ("install", False, "screen")])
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
            ("POST", "/api/extras/update/screen/approve"),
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
        fw["health_failed"] = "sshd.service"
        self.assertIn("0.2.1 did not finish starting (sshd.service did not come up), so the device went back",
                      notices.failed_notice(fw)["text"])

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
