"""Updates: check the project's releases on GitHub, download the latest image or take one uploaded from a
file, and install it in the other slot (sys-apply install-update) as a trial.

Root decides what installs, not this service: it copies the staged image, checks the manifest's ML-DSA-65
signature (post-quantum, FIPS 204) by the project key, the version and the access policy itself. A signed,
valid image installs with no code. An image that is not signed (or that root finds lower in policy) installs
only with the one-time code root shows on the front screen: the page asks (install-request, which makes root
copy the image and the screen show the code), and the person types the code on the page, which sends it with
the request's id (install-update --id --code, the code on stdin). This service never sees the code except as
what the person typed. A release carries the image, manifest.json (name, version, build, sha256, size, image)
and manifest.json.sig (scripts/release-image.sh); the public key is in the image. The check made here only
decides what the page offers.

Web socket only (behind the web login):
  GET  /api/extras/update/state
  GET  /api/extras/update/approval  the state of the request on the front screen (no code)
  POST /api/extras/update/check     {}
  POST /api/extras/update/download  {}                  the newest release image
  POST /api/extras/update/upload    the image's bytes (application/octet-stream)
  POST /api/extras/update/install   {"unsigned": bool}  signed: installs. Not signed: unsigned true asks for the
                                                        code (job approving, with the request's id and what)
  POST /api/extras/update/install   {"id": "...", "code": "123456"}  installs what that request holds
  POST /api/extras/update/discard   {}                  also drops root's copy and ends its request
  POST /api/extras/update/settings  {"auto": bool} and/or {"token": "..."} ("" removes the token)

Screen socket (the front screen, which keeps Install behind its PIN when it has one):
  GET  /api/extras/update/screen/state   what the screen shows (no token, no notes)
  POST /api/extras/update/screen/check   {}                 starts a check; state says checking
  POST /api/extras/update/screen/apply   {"unsigned": bool} download, verify, install and restart; an image
                                                            that is not signed stops at approving (see below)
  POST /api/extras/update/screen/approve {"id", "code"}     the screen read the code itself (it is in the group
                                                            that can read root's request file; this service is
                                                            not) after the person held Install on the warning:
                                                            installs and restarts
  POST /api/extras/update/screen/cancel  {}                 stops a download, or an install that waits for a code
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

from . import approval
from .errors import BadRequest, Conflict, run_helper, run_helper_out
from .network import body_of

BASE = "/api/extras/update"
DIR = "/userdata/system/update"
SYS = "/usr/libexec/rm10-extras/sys-apply"
KEY = "/usr/share/rm10/release-key.pub.pem"
OS_RELEASE = "/usr/lib/os-release"
OS_STATE = "/userdata/system/os/state"  # os-slot's state: failed= is set while the last new image counts as failed
HEALTH_FAILED = "/userdata/system/os/health-failed"  # os-health: the unit that kept an image from being confirmed
BUSY = ("downloading", "uploading", "verifying", "installing", "copying")  # A step runs: no other action starts
NEEDS_CODE = ": it needs the code from the screen"  # What root says about a signed image it will not take alone
ENDED = {  # How a request that is not waiting any more ended, for the job's error
    "expired": "The code expired", "refused": "It was refused on the device", "cancelled": "It was cancelled",
    "burnt": "Too many wrong codes", "replaced": "A newer request replaced it", "done": "The request was used",
    "none": "The request is gone", "miscounted": "The button was pressed another number of times",
}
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
    # An exact int: 4.0 equals 4 here, but the screen reads the size as a JSON integer.
    if digest != info.get("sha256") or type(info.get("size")) is not int or size != info["size"]:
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

    def has_releases(self) -> bool:
        """The project's releases are for the Comet Pro (rm10) only. os-slot refuses another board's image too."""
        return self.release.get("BOARD", "rm10") == "rm10"

    def available(self) -> (dict | None):
        """The latest release when it is newer than this system."""
        if not self.has_releases():
            return None  # Also for a result saved before the check knew the board
        latest = self.check_result().get("latest")
        if latest and is_newer(latest.get("version", ""), self.current()["version"]):
            return latest
        return None

    def state(self) -> dict:
        self._reconcile()
        check = self.check_result()
        return {
            "current": self.current(),
            "repo": repo_of(self.release.get("HOME_URL", "")),
            "checked_at": check.get("checked_at"),
            "check_error": check.get("error", ""),
            "latest": check.get("latest"),
            "available": self.available(),
            "job": self._web_job(),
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
        if not self.has_releases():
            result["error"] = "There are no releases for this device: install a new image with the recovery page"
        elif not repo:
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

    def _open_part(self):  # type: ignore[no-untyped-def]
        """The file a download or upload is written to: a new one of ours (never an old file or a link in its place),
        so two writers cannot share it."""
        path = self.path("image.part")
        try:
            os.unlink(path)
        except FileNotFoundError:
            pass
        return os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600), "wb")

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
                    with self._open_part() as file:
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
            with self._open_part() as file:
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
                        "build": info.get("build", ""), "source": self.job.get("source", ""),
                        "sha256": info.get("sha256", ""), "size": info.get("size", 0)}
        elif required and manifest and sig:
            self._clear()
            self.job = {"state": "error", "error": result["why"] + ". Nothing was installed.",
                        "version": latest.get("version", "")}
        else:
            (digest, size) = await asyncio.to_thread(sha256_of, image)
            # A file sent by hand is compared with the latest release only; why it differs says nothing.
            self.job = {"state": "ready", "signed": False, "why": result["why"] if required else "", "size": size,
                        "sha256": digest,
                        "version": latest.get("version", "") if required else "",
                        "source": self.job.get("source", "")}

    async def install(self, unsigned: bool, by: str = "web", sha256: (str | None) = None) -> None:
        """A signed image installs (root checks it again). One that is not asks for the code: the job turns to
        approving, with the request's id, and approve() finishes it. unsigned is the person's yes to that. A page
        names the image it showed (sha256): a second session may have sent another since, and that one is not what
        the person looked at."""
        state = self.job.get("state")
        if state not in ("ready", "approving") or (state == "ready" and not os.path.exists(self.path("image.squashfs"))):
            raise BadRequest("There is no image ready to install")
        if not self.job.get("signed") and not unsigned:
            raise BadRequest("This image is not verified: confirm to install it anyway")
        if by == "web" and state == "ready" and (sha256 or not self.job.get("signed")):
            if not (isinstance(sha256, str) and sha256 == self.job.get("sha256")):
                raise Conflict("The image on the device is not the one this page showed: another session sent a "
                               "different one. Reload the page and check it.")
        version = self.job.get("version", "")
        signed = self.job.get("signed", False)
        if not signed:
            await self._request(by)
            return
        before = self.job
        self.job = {"state": "installing", "version": version, "signed": signed}
        try:
            await run_helper(SYS, "install-update")
        except BadRequest as ex:
            if NEEDS_CODE in str(ex):
                # Root is stricter than the check here (the access policy, say): the image goes the way of one
                # that is not signed, with the reason, and the code.
                # verify() checked the file against the manifest's hash and size: the page shows them and sends the
                # hash back with its yes.
                self.job = {"state": "ready", "signed": False, "why": str(ex).split(NEEDS_CODE)[0], "version": version,
                            "size": before.get("size", 0), "sha256": before.get("sha256", ""),
                            "source": before.get("source", "")}
                return
            self.job = {"state": "error", "error": "The install failed; the running version stays", "version": version}
            raise
        except BaseException:
            self.job = {"state": "error", "error": "The install failed; the running version stays",
                        "version": version}
            raise
        self.job = {"state": "installed", "version": version, "signed": signed}

    async def _request(self, by: str) -> None:
        """Root copies the staged image and shows the code on the front screen; the staged files are gone after."""
        before = dict(self.job)
        self.job = {"state": "copying", "version": before.get("version", ""), "signed": False,
                    "source": before.get("source", "")}
        try:
            if not (before.get("sha256") and before.get("size")):
                # A signed image that root will not take alone has no hash yet. The screen compares it with the
                # request root makes, when the install is the screen's own.
                (before["sha256"], before["size"]) = await asyncio.to_thread(sha256_of, self.path("image.squashfs"))
            asked = approval.asked(await run_helper_out(SYS, "install-request"))
        except BaseException:
            self.job = before
            raise
        self.job = {"state": "approving", **asked, "version": before.get("version", ""), "signed": False,
                    "why": before.get("why", ""), "size": before.get("size", 0), "sha256": before.get("sha256", ""),
                    "source": before.get("source", ""), "by": by}

    async def approve(self, req_id: str, code: str, by: str = "web", pressed: bool = False) -> None:
        """The code the person typed (the front screen showed it): root checks it against its own request and
        installs the copy it holds. The code goes in stdin, never in the arguments. pressed: the
        reset button approved it (a device without a front screen), which root knows by itself; no code."""
        job = self.job
        if job.get("state") != "approving" or job.get("id") != req_id or job.get("by") != by:
            raise BadRequest("There is no install waiting for this code: ask again")
        if not pressed and not (approval.ID.fullmatch(req_id) and isinstance(code, str) and approval.CODE.fullmatch(code)):
            raise BadRequest("The code is six digits")
        version = job.get("version", "")
        self.job = {"state": "installing", "version": version, "signed": False}
        try:
            if pressed:
                await run_helper_out(SYS, "install-update", "--id", req_id, "--pressed")
            else:
                await run_helper_out(SYS, "install-update", "--id", req_id, "--code", "-", stdin=code + "\n")
        except BadRequest as ex:
            reason = approval.reason_of(str(ex))
            if reason in ("wrong", "unpressed"):
                self.job = job  # The request lives on
            elif reason == "other":
                self.job = {"state": "error", "error": "The install failed; the running version stays",
                            "version": version}
            else:
                self.job = self._ended_job(job, str(ex))
            raise
        except BaseException:
            self.job = {"state": "error", "error": "The install failed; the running version stays", "version": version}
            raise
        self.job = {"state": "installed", "version": version, "signed": False}

    def _ended_job(self, job: dict, why: str) -> dict:
        """The request ended without installing: the staged image went to root's copy, so it has to be sent
        again. The text is the helper's, or the state's when it comes from root's status file."""
        return {"state": "error", "version": job.get("version", ""),
                "error": f"{why}. Nothing was installed. Download or send the image again."}

    def _web_job(self) -> dict:
        """What the web page sees of the job. An install the front screen started is the screen's to finish (it
        alone reads the code): the page shows it as busy, with no id and no dialog."""
        job = self.job
        if job.get("state") == "approving" and job.get("by") == "screen":
            return {"state": "installing", "by": "screen", "version": job.get("version", ""), "signed": False}
        return job

    def _reconcile(self) -> None:
        """A job that waits for a code whose request ended (expired, refused on the screen, replaced) is over:
        root's status file says so, and so does no status at all: root writes it before it answers the request."""
        job = self.job
        if job.get("state") != "approving":
            return
        doc = approval.status()
        if doc.get("state") in ENDED and doc.get("id") == job.get("id"):
            self.job = self._ended_job(job, ENDED[doc["state"]])
        elif doc.get("state") == "none":
            self.job = self._ended_job(job, ENDED["none"])
        elif doc.get("id") and doc.get("id") != job.get("id"):
            self.job = self._ended_job(job, ENDED["replaced"])

    async def _restart(self) -> None:
        version = self.job.get("version", "")
        self.job = {"state": "restarting", "version": version}
        try:
            await run_helper(SYS, "restart")
        except Exception:  # noqa: BLE001
            self.job = {"state": "error", "version": version,
                        "error": "Installed, but the restart failed; restart it from the web"}

    async def apply(self, unsigned: bool) -> None:
        """The front screen's single step: the latest release is downloaded and verified (unless its image
        is already ready), installed when it is signed or unsigned is confirmed, and the device restarts.
        An image that is not signed stops at ready, for a second confirmation (the held Install on the
        warning); that one asks root for the code and stops at approving, where the screen, which alone can
        read the code, finishes with approve_screen(). An image sent by hand on the web is not the screen's
        to install."""
        if not (self.job.get("state") == "ready" and self.job.get("source") == "release"):
            await self.download()
            if self.job.get("state") != "ready":
                return
        if not self.job.get("signed") and not unsigned:
            return
        try:
            await self.install(unsigned, by="screen")
        except Exception:  # noqa: BLE001: install() leaves the error in the job
            return
        if self.job.get("state") == "installed":
            await self._restart()

    async def approve_screen(self, req_id: str, code: str) -> None:
        try:
            await self.approve(req_id, code, by="screen")
        except Exception:  # noqa: BLE001: approve() leaves the error in the job
            return
        await self._restart()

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
            "job": self._screen_job(),
            "trial_failed": self._trial_failed(),
        }

    def _trial_failed(self) -> str:
        """The unit os-health recorded when the last new image did not come up and the device went back; only
        while os-slot still counts that image as failed (a confirmation by hand clears both)."""
        try:
            with open(OS_STATE) as file:
                if not re.search(r"^failed=[ab]$", file.read(2000), re.M):
                    return ""
            with open(HEALTH_FAILED) as file:
                word = file.read(200).split()[:1]
        except OSError:
            return ""
        return word[0] if word and re.fullmatch(r"[A-Za-z0-9_.@-]{1,60}", word[0]) else ""

    def _screen_job(self) -> dict:
        """What the screen needs of the job. The id of a request is for the screen that made it: a request the
        web made is shown as an image that is ready, not verified, which the screen can ask for again."""
        self._reconcile()
        job = dict(self.job)
        if job.get("state") == "approving" and job.get("by") != "screen":
            job = {"state": "ready", "signed": False, "version": job.get("version", ""), "source": job.get("source", "")}
        elif job.get("state") == "copying":
            job["state"] = "verifying"
        keys = ("state", "pct", "version", "signed", "error", "source") + (
            ("id", "sha256", "size") if job.get("by") == "screen" else ())
        return {k: job[k] for k in keys if k in job}

    async def _drop_root_copy(self) -> None:
        """Root keeps its own copy of an image that waits for a code: it drops it and ends the request. Best
        effort: its sweep drops the copy of a request that ended, and a request ends by itself in minutes."""
        try:
            await run_helper(SYS, "install-cancel")
        except Exception:  # noqa: BLE001
            logging.warning("Could not ask root to drop the waiting image")

    async def discard(self) -> None:
        if self.job.get("state") in BUSY:
            raise BadRequest("Wait for the current step to end")
        self._clear()
        self.job = {"state": "idle"}
        await self._drop_root_copy()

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
        return up.job.get("state") in BUSY

    def _not_screens() -> None:
        """An install the front screen started is the screen's to finish: the web does not replace or drop it."""
        if up.job.get("state") == "approving" and up.job.get("by") == "screen":
            raise BadRequest("The device is installing an update it started itself: wait for it")

    async def _replacing(was: str) -> None:
        """A new image replaces one that waits for a code: root's copy and its request go. The busy state is set
        first, so a second request does not start while root is asked."""
        if was == "approving":
            await up._drop_root_copy()

    @routes.get(f"{BASE}/state")
    async def get_state(_: web.Request) -> web.Response:
        return web.json_response(up.state())

    # What the page shows while it waits for the person: no code in it, and no sudo to read it
    @routes.get(f"{BASE}/approval")
    async def get_approval(_: web.Request) -> web.Response:
        return web.json_response(approval.status())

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
        _not_screens()
        was = up.job.get("state", "")
        # Busy from now, before anything is awaited: a second request in between must not start another.
        up.job = {"state": "downloading", "pct": 0, "version": latest["version"], "source": "release"}
        await _replacing(was)
        _background(up.download())
        return web.json_response(up.state())

    @routes.post(f"{BASE}/upload")
    async def post_upload(request: web.Request) -> web.Response:
        if _busy():
            raise BadRequest("Wait for the current step to end")
        _not_screens()
        was = up.job.get("state", "")
        up.job = {"state": "uploading", "pct": 0, "source": "file"}
        try:
            await _replacing(was)
            await up.upload(request)
        except BaseException:
            if up.job.get("state") == "uploading":
                up.job = {"state": "idle"}
            raise
        return web.json_response(up.state())

    @routes.post(f"{BASE}/install")
    async def post_install(request: web.Request) -> web.Response:
        body = await body_of(request)
        if body.get("pressed") is True:
            await up.approve(body.get("id"), "", pressed=True)  # type: ignore[arg-type]
        elif "code" in body or "id" in body:
            # The code goes in stdin: arguments land in sudo's log and the process list
            await up.approve(body.get("id"), body.get("code"))  # type: ignore[arg-type]
        else:
            sha = body.get("sha256")
            await up.install(body.get("unsigned") is True, sha256=sha if isinstance(sha, str) else None)
        return web.json_response(up.state())

    @routes.post(f"{BASE}/discard")
    async def post_discard(request: web.Request) -> web.Response:
        await body_of(request)
        _not_screens()
        await up.discard()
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
        if _running("apply") or up.job.get("state") in BUSY:
            raise BadRequest("Wait for the current step to end")
        running["apply"] = asyncio.ensure_future(up.apply(body.get("unsigned") is True))
        await asyncio.sleep(0)
        return web.json_response(up.screen_state())

    @routes.post(f"{BASE}/screen/approve")
    async def post_approve(request: web.Request) -> web.Response:
        """The screen read the code from root's request file, which only its group can read, and sends it back
        for root to check. The person held Install on the warning: that is the yes."""
        body = await body_of(request)
        (req_id, code) = (body.get("id"), body.get("code"))
        if not (isinstance(req_id, str) and approval.ID.fullmatch(req_id)
                and isinstance(code, str) and approval.CODE.fullmatch(code)):
            raise BadRequest("The id is 16 hex digits and the code six digits")
        if (_running("apply") or up.job.get("state") != "approving" or up.job.get("id") != req_id
                or up.job.get("by") != "screen"):
            raise BadRequest("There is no install waiting for this code")
        running["apply"] = asyncio.ensure_future(up.approve_screen(req_id, code))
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
        elif up.job.get("state") == "approving" and up.job.get("by") == "screen":
            await up.discard()  # The screen could not take the code: nothing waits for it any more
        return web.json_response(up.screen_state())

    app.add_routes(routes)
