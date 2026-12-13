"""Updates: check the project's releases on GitHub, download the latest image or take one uploaded from a
file, check its signature, and install it in the other slot (sys-apply install-update) as a trial.

The signature is for trust, not lock-in: the firmware is unofficial, so an image without a valid signature
still installs, after the page warns and the person confirms. A release carries the image, manifest.json
(name, version, build, sha256, size, image) and manifest.json.sig, an ML-DSA-65 signature (post-quantum,
FIPS 204) of the manifest by the project key (scripts/release-image.sh); the public key is in the image.

Web socket only (behind the web login):
  GET  /api/extras/update/state
  POST /api/extras/update/check     {}
  POST /api/extras/update/download  {}                  the newest release image
  POST /api/extras/update/upload    the image's bytes (application/octet-stream)
  POST /api/extras/update/install   {"unsigned": bool}  true is needed for an image that is not verified
  POST /api/extras/update/discard   {}
  POST /api/extras/update/settings  {"auto": bool} and/or {"token": "..."} ("" removes the token)

Screen socket (the front screen, which keeps Install behind its PIN when it has one):
  GET  /api/extras/update/screen/state   what the screen shows (no token, no notes)
  POST /api/extras/update/screen/check   {}                 starts a check; state says checking
  POST /api/extras/update/screen/apply   {"unsigned": bool} download, verify, install and restart
  POST /api/extras/update/screen/cancel  {}                 stops a download
"""

import asyncio
import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import time

from aiohttp import web

from .errors import BadRequest, run_helper
from .network import body_of

BASE = "/api/extras/update"
DIR = "/userdata/system/update"
SYS = "/usr/libexec/rm10-extras/sys-apply"
KEY = "/usr/share/rm10/release-key.pub.pem"
OS_RELEASE = "/usr/lib/os-release"
IMAGE_MAX = 512 * 1024 * 1024
ROOM_SPARE = 64 * 1024 * 1024  # Left free on /userdata after a download, for the state and the logs
CHECK_EVERY = 24 * 3600
RETRY_EVERY = 3600  # After a failed check: the network or the clock was not ready
API = "https://api.github.com"


def parse_version(text: str) -> tuple:
    """"1.2.3" -> (1, 2, 3, 1); "1.2.3-dev.4" -> (1, 2, 3, 0, ...): a pre-release sorts before its release."""
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)(?:-(.+))?", text.strip())
    if not m:
        return (0, 0, 0, 0)
    pre = m.group(4)
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)), 0 if pre else 1)


def is_newer(latest: str, current: str) -> bool:
    return parse_version(latest) > parse_version(current)


def repo_of(home_url: str) -> str:
    """"https://github.com/Owner/Repo" -> "Owner/Repo"; "" when it is not a GitHub repository."""
    m = re.fullmatch(r"https://github\.com/([\w.-]+)/([\w.-]+?)(?:\.git)?/?", home_url.strip())
    return f"{m.group(1)}/{m.group(2)}" if m else ""


def pick_release(releases: list) -> (dict | None):
    """The newest published release that carries a system image. A release with notes only (made for each
    change, before an image is attached by hand) is skipped, so the device never offers what it cannot get."""
    if not isinstance(releases, list):
        raise ValueError("GitHub's release list is not a list")
    ready = [r for r in releases
             if isinstance(r, dict) and not r.get("draft") and not r.get("prerelease")
             and parse_version(str(r.get("tag_name", ""))) != (0, 0, 0, 0)
             and any(str(a.get("name", "")).endswith(".squashfs") for a in r.get("assets") or [])]
    return max(ready, key=lambda r: parse_version(str(r["tag_name"]).lstrip("v")), default=None)


def os_release(path: str = OS_RELEASE) -> dict:
    out = {}
    try:
        with open(path) as file:
            for line in file:
                (key, sep, value) = line.partition("=")
                if sep:
                    out[key.strip()] = value.strip().strip('"')
    except OSError:
        pass
    return out


def notes_of(body: str, limit: int = 8) -> list[str]:
    """The release notes' bullet lines, without markdown links and commit hashes."""
    out = []
    for line in (body or "").splitlines():
        line = line.strip()
        if not line.startswith(("* ", "- ")):
            continue
        line = re.sub(r"\s*\(\[[0-9a-f]{7,}\]\([^)]*\)\)", "", line[2:])
        line = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", line).replace("**", "").strip()
        if line:
            out.append(line)
        if len(out) == limit:
            break
    return out


def verify(manifest: bytes, sig: bytes, image_path: str, key: str = KEY) -> dict:
    """Checks the manifest's signature with the project key, then the image against the manifest.
    {"signed": True, "manifest": {...}} or {"signed": False, "why": "..."}."""
    try:
        info = json.loads(manifest)
    except ValueError:
        return {"signed": False, "why": "The manifest is not JSON"}
    if not isinstance(info, dict):
        return {"signed": False, "why": "The manifest is not a JSON object"}
    if not os.path.exists(key):
        return {"signed": False, "why": "This system has no project key"}
    mpath = image_path + ".manifest"
    spath = image_path + ".sig"
    try:
        with open(mpath, "wb") as file:
            file.write(manifest)
        with open(spath, "wb") as file:
            file.write(sig)
        proc = subprocess.run(["openssl", "pkeyutl", "-verify", "-pubin", "-inkey", key, "-rawin",
                               "-in", mpath, "-sigfile", spath], capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as ex:
        return {"signed": False, "why": f"The signature could not be checked ({type(ex).__name__})"}
    finally:
        for path in (mpath, spath):
            try:
                os.unlink(path)
            except OSError:
                pass
    if proc.returncode != 0:
        return {"signed": False, "why": "The signature does not match the project key"}
    (digest, size) = sha256_of(image_path)
    if digest != info.get("sha256") or size != info.get("size"):
        return {"signed": False, "why": "The image does not match its signed manifest"}
    return {"signed": True, "manifest": info}


def sha256_of(path: str) -> tuple[str, int]:
    h = hashlib.sha256()
    size = 0
    with open(path, "rb") as file:
        while chunk := file.read(1 << 20):
            h.update(chunk)
            size += len(chunk)
    return (h.hexdigest(), size)


class Updates:
    def __init__(self, directory: str = DIR) -> None:
        self.dir = directory
        self.release = os_release()
        self.job: dict = {"state": "idle"}
        self.lock = asyncio.Lock()

    # ---- files ----

    def path(self, name: str) -> str:
        return os.path.join(self.dir, name)

    def _read_json(self, name: str, default: dict) -> dict:
        try:
            with open(self.path(name)) as file:
                data = json.load(file)
            return data if isinstance(data, dict) else default
        except (OSError, ValueError):
            return default

    def _write_json(self, name: str, data: dict) -> None:
        tmp = self.path(name + ".new")
        with open(tmp, "w") as file:
            json.dump(data, file)
        os.replace(tmp, self.path(name))

    def settings(self) -> dict:
        return {"auto": self._read_json("settings.json", {}).get("auto", True) is not False}

    def token(self) -> str:
        try:
            with open(self.path("token")) as file:
                return file.read().strip()
        except OSError:
            return ""

    def check_result(self) -> dict:
        return self._read_json("check.json", {})

    def current(self) -> dict:
        return {"name": self.release.get("NAME", ""), "version": self.release.get("VERSION_ID", ""),
                "build": self.release.get("BUILD_ID", "")}

    def available(self) -> (dict | None):
        """The latest release when it is newer than this system."""
        latest = self.check_result().get("latest")
        if latest and is_newer(latest.get("version", ""), self.current()["version"]):
            return latest
        return None

    def state(self) -> dict:
        check = self.check_result()
        return {
            "current": self.current(),
            "repo": repo_of(self.release.get("HOME_URL", "")),
            "checked_at": check.get("checked_at"),
            "check_error": check.get("error", ""),
            "latest": check.get("latest"),
            "available": self.available(),
            "job": self.job,
            "auto": self.settings()["auto"],
            "token": bool(self.token()),
        }

    # ---- GitHub ----

    def _headers(self, accept: str = "application/vnd.github+json") -> dict:
        headers = {"Accept": accept, "User-Agent": "rm10-extras", "X-GitHub-Api-Version": "2022-11-28"}
        if self.token():
            headers["Authorization"] = f"Bearer {self.token()}"
        return headers

    async def check(self) -> dict:
        import aiohttp  # The real one, on the device

        repo = repo_of(self.release.get("HOME_URL", ""))
        result: dict = {"checked_at": time.time()}
        if not repo:
            result["error"] = "This system names no GitHub repository"
        else:
            try:
                async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30)) as http:
                    async with http.get(f"{API}/repos/{repo}/releases?per_page=30",
                                        headers=self._headers()) as resp:
                        if resp.status == 404:
                            raise RuntimeError("No release found (a private repository needs a token)")
                        if resp.status != 200:
                            raise RuntimeError(f"GitHub answered {resp.status}")
                        rel = pick_release(await resp.json())
                    if rel is None:
                        # Releases with notes only (no image yet) are not offered: nothing to install.
                        self._write_json("check.json", result)
                        return result
                    assets = {a["name"]: a for a in rel.get("assets", [])}
                    image = next((a for n, a in assets.items() if n.endswith(".squashfs")), None)
                    manifest = sig = b""
                    if "manifest.json" in assets and "manifest.json.sig" in assets:
                        manifest = await self._asset(http, assets["manifest.json"], 64 * 1024)
                        sig = await self._asset(http, assets["manifest.json.sig"], 16 * 1024)  # ML-DSA-65: 3309 bytes
                    result["latest"] = {
                        "version": rel.get("tag_name", "").lstrip("v"),
                        "tag": rel.get("tag_name", ""),
                        "published_at": rel.get("published_at", ""),
                        "url": rel.get("html_url", ""),
                        "notes": notes_of(rel.get("body", "")),
                        "image": ({"name": image["name"], "size": image["size"], "url": image["url"]}
                                  if image else None),
                        "manifest": manifest.decode() if manifest else "",
                        "sig": sig.hex(),
                        "signed": bool(manifest and sig),
                    }
            except (aiohttp.ClientError, asyncio.TimeoutError, RuntimeError, KeyError, ValueError) as ex:
                result["error"] = str(ex) or type(ex).__name__
        self._write_json("check.json", result)
        return result

    async def _asset(self, http, asset: dict, limit: int) -> bytes:  # type: ignore[no-untyped-def]
        async with http.get(asset["url"], headers=self._headers("application/octet-stream")) as resp:
            if resp.status != 200:
                raise RuntimeError(f"GitHub answered {resp.status} for {asset['name']}")
            data = await resp.content.read(limit + 1)
            if len(data) > limit:
                raise RuntimeError(f"{asset['name']} is too large")
            return data

    # ---- the image ----

    def _clear(self) -> None:
        for name in ("image.squashfs", "image.part", "manifest.json", "manifest.json.sig"):
            try:
                os.unlink(self.path(name))
            except OSError:
                pass

    def _room_for(self, size: int) -> None:
        """Refuses an image that would leave /userdata, which also holds both system copies, almost full. Root
        copies the image before it installs it (sys-apply), so the file and its copy exist at the same time."""
        os.makedirs(self.dir, exist_ok=True)
        free = shutil.disk_usage(self.dir).free
        want = 2 * size + ROOM_SPARE
        if want > free:
            need = (want - free + (1 << 20) - 1) >> 20
            raise BadRequest(f"Not enough free space for the image: free {need} MB more and try again")

    async def download(self) -> None:
        import aiohttp

        latest = self.available()
        if not latest or not latest.get("image"):
            raise BadRequest("There is no newer release with an image")
        self._clear()
        try:
            self._room_for(int(latest["image"].get("size") or 0))
        except BadRequest as ex:  # download() runs in the background: the error goes in the job
            self.job = {"state": "error", "error": str(ex), "version": latest["version"]}
            return
        self.job = {"state": "downloading", "pct": 0, "version": latest["version"], "source": "release"}
        part = self.path("image.part")
        try:
            size = latest["image"]["size"]
            got = 0
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=1800)) as http:
                async with http.get(latest["image"]["url"],
                                    headers=self._headers("application/octet-stream")) as resp:
                    if resp.status != 200:
                        raise RuntimeError(f"GitHub answered {resp.status}")
                    with open(part, "wb") as file:
                        async for chunk in resp.content.iter_chunked(1 << 20):
                            got += len(chunk)
                            if got > IMAGE_MAX:
                                raise RuntimeError("The image is too large")
                            file.write(chunk)
                            self.job["pct"] = int(got * 100 / size) if size else 0
            os.replace(part, self.path("image.squashfs"))
            await self._verify_staged(latest, required=True)
        except asyncio.CancelledError:
            self._clear()
            self.job = {"state": "idle"}
            raise
        except (aiohttp.ClientError, asyncio.TimeoutError, RuntimeError, OSError) as ex:
            self._clear()
            self.job = {"state": "error", "error": f"The download failed: {ex}", "version": latest["version"]}

    async def upload(self, request: web.Request) -> None:
        self._clear()
        self._room_for(request.content_length or 0)
        self.job = {"state": "uploading", "pct": 0, "source": "file"}
        part = self.path("image.part")
        size = request.content_length or 0
        got = 0
        try:
            with open(part, "wb") as file:
                async for chunk in request.content.iter_chunked(1 << 20):
                    got += len(chunk)
                    if got > IMAGE_MAX:
                        raise BadRequest("The file is too large for a system image")
                    file.write(chunk)
                    self.job["pct"] = int(got * 100 / size) if size else 0
            with open(part, "rb") as file:
                if file.read(4) != b"hsqs":
                    raise BadRequest("This file is not a system image (squashfs)")
            os.replace(part, self.path("image.squashfs"))
        except BaseException:
            self._clear()
            self.job = {"state": "idle"}
            raise
        # A file that is exactly the latest release's image is as signed as the release.
        await self._verify_staged(self.check_result().get("latest") or {}, required=False)

    async def _verify_staged(self, latest: dict, required: bool) -> None:
        self.job.update({"state": "verifying", "pct": 100})
        try:
            await self._verify(latest, required)
        except Exception as ex:  # noqa: BLE001: a job left at "verifying" would block every update action
            logging.exception("Checking the staged image failed")
            self._clear()
            self.job = {"state": "error", "error": f"The image could not be checked: {ex}. Nothing was installed.",
                        "version": latest.get("version", "")}

    def _stage_signature(self, manifest: bytes, sig: bytes) -> None:
        """manifest.json and manifest.json.sig beside the image: root takes them with the image and checks the
        signature itself, so that the answer it acts on is not this service's. Both or neither."""
        for (name, data) in (("manifest.json", manifest), ("manifest.json.sig", sig)):
            path = self.path(name)
            if manifest and sig:
                with open(path + ".new", "wb") as file:
                    file.write(data)
                os.replace(path + ".new", path)
            else:
                try:
                    os.unlink(path)
                except OSError:
                    pass

    async def _verify(self, latest: dict, required: bool) -> None:
        manifest = (latest.get("manifest") or "").encode()
        sig = bytes.fromhex(latest.get("sig") or "")
        image = self.path("image.squashfs")
        self._stage_signature(manifest, sig)
        if manifest and sig:
            result = await asyncio.to_thread(verify, manifest, sig, image)
        else:
            result = {"signed": False, "why": "The release has no signature"}
        if result["signed"]:
            # The signature says the project built it, not that it is this release: an older signed image
            # attached to a new tag would otherwise install as signed (a downgrade).
            version = str(result["manifest"].get("version", ""))
            if version != latest.get("version"):
                result = {"signed": False, "why": f"The signed manifest is for version {version or '?'}, "
                                                  f"not {latest.get('version') or '?'}"}
            elif not is_newer(version, self.current()["version"]):
                result = {"signed": False, "why": "The signed image is not newer than this system"}
        if result["signed"]:
            info = result["manifest"]
            self.job = {"state": "ready", "signed": True, "version": info.get("version", ""),
                        "build": info.get("build", ""), "source": self.job.get("source", "")}
        elif required and manifest and sig:
            self._clear()
            self.job = {"state": "error", "error": result["why"] + ". Nothing was installed.",
                        "version": latest.get("version", "")}
        else:
            (_, size) = await asyncio.to_thread(sha256_of, image)
            # A file sent by hand is compared with the latest release only; why it differs says nothing.
            self.job = {"state": "ready", "signed": False, "why": result["why"] if required else "", "size": size,
                        "version": latest.get("version", "") if required else "",
                        "source": self.job.get("source", "")}

    async def install(self, unsigned: bool) -> None:
        if self.job.get("state") != "ready" or not os.path.exists(self.path("image.squashfs")):
            raise BadRequest("There is no image ready to install")
        if not self.job.get("signed") and not unsigned:
            raise BadRequest("This image is not verified: confirm to install it anyway")
        version = self.job.get("version", "")
        signed = self.job.get("signed", False)
        self.job = {"state": "installing", "version": version, "signed": signed}
        try:
            await run_helper(SYS, "install-update")
        except BaseException:
            self.job = {"state": "error", "error": "The install failed; the running version stays",
                        "version": version}
            raise
        self.job = {"state": "installed", "version": version, "signed": signed}

    async def apply(self, unsigned: bool) -> None:
        """The front screen's single step: the latest release is downloaded and verified (unless its image
        is already ready), installed when it is signed or unsigned is confirmed, and the device restarts.
        An image that is not signed stops at ready, for a second confirmation; an image sent by hand on the
        web is not the screen's to install."""
        if not (self.job.get("state") == "ready" and self.job.get("source") == "release"):
            await self.download()
            if self.job.get("state") != "ready":
                return
        if not self.job.get("signed") and not unsigned:
            return
        try:
            await self.install(unsigned)
        except Exception:  # noqa: BLE001: install() leaves the error in the job
            return
        version = self.job.get("version", "")
        self.job = {"state": "restarting", "version": version}
        try:
            await run_helper(SYS, "restart")
        except Exception:  # noqa: BLE001
            self.job = {"state": "error", "version": version,
                        "error": "Installed, but the restart failed; restart it from the web"}

    def screen_state(self) -> dict:
        check = self.check_result()
        error = check.get("error", "")
        latest = self.available()
        image = (latest or {}).get("image") or {}
        return {
            "current": self.current()["version"],
            "checked_at": check.get("checked_at"),
            "checking": self.lock.locked(),
            "error": error,
            "needs_token": error.startswith("No release found") and not self.token(),
            "available": ({"version": latest.get("version", ""), "signed": bool(latest.get("signed")),
                           "image": bool(image), "size": image.get("size", 0)} if latest else None),
            "job": {k: self.job[k] for k in ("state", "pct", "version", "signed", "error", "source") if k in self.job},
        }

    def discard(self) -> None:
        if self.job.get("state") in ("downloading", "uploading", "verifying", "installing"):
            raise BadRequest("Wait for the current step to end")
        self._clear()
        self.job = {"state": "idle"}

    def save_settings(self, body: dict) -> None:
        if "auto" in body:
            if not isinstance(body["auto"], bool):
                raise BadRequest("auto must be true or false")
            self._write_json("settings.json", {**self._read_json("settings.json", {}), "auto": body["auto"]})
        if "token" in body:
            token = body["token"]
            if not isinstance(token, str) or not re.fullmatch(r"[\w-]{0,255}", token.strip()):
                raise BadRequest("The token has characters a GitHub token does not have")
            path = self.path("token")
            if token.strip():
                fd = os.open(path + ".new", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                with os.fdopen(fd, "w") as file:
                    file.write(token.strip())
                os.replace(path + ".new", path)
            elif os.path.exists(path):
                os.unlink(path)

    async def daily(self) -> None:
        """Checks once a day while auto is on, again after an hour when a check failed; the first check
        waits for the network to settle."""
        await asyncio.sleep(120)
        while True:
            result = self.check_result()
            wait = RETRY_EVERY if result.get("error") else CHECK_EVERY
            # A clock that moved back (set by NTP after a start without one) also counts as due.
            age = time.time() - (result.get("checked_at") or 0)
            if self.settings()["auto"] and (age >= wait or age < 0):
                try:
                    async with self.lock:
                        await self.check()
                except Exception:  # noqa: BLE001: the loop must keep running
                    logging.exception("Update check failed")
            await asyncio.sleep(600)


def setup(app: web.Application, updates: (Updates | None) = None) -> Updates:
    up = updates or Updates()
    routes = web.RouteTableDef()
    tasks: set = set()

    def _background(coro) -> None:  # type: ignore[no-untyped-def]
        task = asyncio.ensure_future(coro)
        tasks.add(task)
        task.add_done_callback(tasks.discard)

    def _busy() -> bool:
        return up.job.get("state") in ("downloading", "uploading", "verifying", "installing")

    @routes.get(f"{BASE}/state")
    async def get_state(_: web.Request) -> web.Response:
        return web.json_response(up.state())

    @routes.post(f"{BASE}/check")
    async def post_check(request: web.Request) -> web.Response:
        await body_of(request)
        async with up.lock:
            await up.check()
        return web.json_response(up.state())

    @routes.post(f"{BASE}/download")
    async def post_download(request: web.Request) -> web.Response:
        await body_of(request)
        if _busy():
            raise BadRequest("Wait for the current step to end")
        latest = up.available()
        if not latest or not latest.get("image"):
            raise BadRequest("There is no newer release with an image")
        # Busy from now, before the task starts: a second request in between must not start another.
        up.job = {"state": "downloading", "pct": 0, "version": latest["version"], "source": "release"}
        _background(up.download())
        return web.json_response(up.state())

    @routes.post(f"{BASE}/upload")
    async def post_upload(request: web.Request) -> web.Response:
        if _busy():
            raise BadRequest("Wait for the current step to end")
        await up.upload(request)
        return web.json_response(up.state())

    @routes.post(f"{BASE}/install")
    async def post_install(request: web.Request) -> web.Response:
        body = await body_of(request)
        await up.install(body.get("unsigned") is True)
        return web.json_response(up.state())

    @routes.post(f"{BASE}/discard")
    async def post_discard(request: web.Request) -> web.Response:
        await body_of(request)
        up.discard()
        return web.json_response(up.state())

    @routes.post(f"{BASE}/settings")
    async def post_settings(request: web.Request) -> web.Response:
        up.save_settings(await body_of(request))
        return web.json_response(up.state())

    async def start_daily(_: web.Application) -> None:
        _background(up.daily())

    app.add_routes(routes)
    app.on_startup.append(start_daily)
    return up


def setup_screen(app: web.Application, up: Updates) -> None:
    """The front screen's routes, on its own socket, sharing the web's Updates."""
    routes = web.RouteTableDef()
    running: dict = {"check": None, "apply": None}

    def _running(name: str) -> bool:
        task = running[name]
        return task is not None and not task.done()

    async def _check() -> None:
        async with up.lock:
            await up.check()

    @routes.get(f"{BASE}/screen/state")
    async def get_state(_: web.Request) -> web.Response:
        return web.json_response(up.screen_state())

    @routes.post(f"{BASE}/screen/check")
    async def post_check(request: web.Request) -> web.Response:
        await body_of(request)
        if not _running("check") and not up.lock.locked():
            running["check"] = asyncio.ensure_future(_check())
            await asyncio.sleep(0)  # The lock is taken before the answer, so it says checking
        return web.json_response(up.screen_state())

    @routes.post(f"{BASE}/screen/apply")
    async def post_apply(request: web.Request) -> web.Response:
        body = await body_of(request)
        if _running("apply") or up.job.get("state") in ("downloading", "uploading", "verifying", "installing"):
            raise BadRequest("Wait for the current step to end")
        running["apply"] = asyncio.ensure_future(up.apply(body.get("unsigned") is True))
        await asyncio.sleep(0)
        return web.json_response(up.screen_state())

    @routes.post(f"{BASE}/screen/cancel")
    async def post_cancel(request: web.Request) -> web.Response:
        await body_of(request)
        if _running("apply") and up.job.get("state") == "downloading":
            running["apply"].cancel()
            try:
                await running["apply"]
            except asyncio.CancelledError:
                pass
        return web.json_response(up.screen_state())

    app.add_routes(routes)
