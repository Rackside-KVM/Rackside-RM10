"""Client for wpa_supplicant's control socket, the protocol wpa_cli speaks.

Each request uses its own datagram socket bound in our runtime directory, so concurrent requests never
read each other's replies. Events (scan done, connected, wrong key) come through a separate attached
socket (Monitor).
"""

import asyncio
import hashlib
import hmac
import itertools
import logging
import os
import socket

_SEQ = itertools.count()


class WpaError(Exception):
    pass


def unescape(text: str) -> bytes:
    """Undo wpa_supplicant's printf_encode(): SSIDs arrive as ASCII with \\xNN and C escapes."""
    out = bytearray()
    i = 0
    raw = text.encode("ascii", "replace")
    simple = {ord("n"): 10, ord("r"): 13, ord("t"): 9, ord("e"): 27, ord("\\"): 92, ord('"'): 34}
    while i < len(raw):
        c = raw[i]
        if c == 92 and i + 1 < len(raw):
            n = raw[i + 1]
            if n == ord("x") and i + 3 < len(raw):
                try:
                    out.append(int(raw[i + 2:i + 4], 16))
                    i += 4
                    continue
                except ValueError:
                    pass
            elif n in simple:
                out.append(simple[n])
                i += 2
                continue
        out.append(c)
        i += 1
    return bytes(out)


def ssid_text(ssid: bytes) -> str:
    return ssid.decode("utf-8", "replace")


def wpa_psk(password: str, ssid: bytes) -> str:
    """The 256-bit WPA key, so the passphrase itself is never written to disk."""
    if hasattr(hashlib, "pbkdf2_hmac"):
        return hashlib.pbkdf2_hmac("sha1", password.encode(), ssid, 4096, 32).hex()
    return _pbkdf2_sha1(password.encode(), ssid, 4096, 32).hex()


def _pbkdf2_sha1(password: bytes, salt: bytes, rounds: int, size: int) -> bytes:
    """RFC 8018 PBKDF2, for a Python built without OpenSSL (Buildroot's host Python)."""
    out = b""
    block = 1
    while len(out) < size:
        u = hmac.new(password, salt + block.to_bytes(4, "big"), "sha1").digest()
        acc = int.from_bytes(u, "big")
        for _ in range(rounds - 1):
            u = hmac.new(password, u, "sha1").digest()
            acc ^= int.from_bytes(u, "big")
        out += acc.to_bytes(len(u), "big")
        block += 1
    return out[:size]


def band_of(freq: int) -> str:
    if freq >= 5925:
        return "6 GHz"
    if freq >= 4900:
        return "5 GHz"
    return "2.4 GHz"


def channel_of(freq: int) -> int:
    if freq == 2484:
        return 14
    if 2412 <= freq < 2484:
        return (freq - 2407) // 5
    if freq >= 5955:
        return (freq - 5950) // 5
    if freq >= 5000:
        return (freq - 5000) // 5
    return 0


def percent(dbm: int) -> int:
    return max(0, min(100, 2 * (dbm + 100)))


def security_of(flags: str) -> str:
    """Scan flags like [WPA2-PSK+SAE-CCMP][ESS] to what we can join: psk, sae, open or unsupported."""
    auth = [f for f in flags.strip("[]").split("][") if f.startswith(("WPA", "RSN", "OSEN", "WEP", "OWE"))]
    if not auth:
        return "open"
    joined = " ".join(auth)
    if "EAP" in joined or "WEP" in joined or "OWE" in joined:
        return "unsupported"
    if "PSK" in joined:
        return "psk"
    if "SAE" in joined:
        return "sae"
    return "unsupported"


class Wpa:
    def __init__(self, iface: str = "wlan0", ctrl_dir: str = "/run/wpa_supplicant",
                 local_dir: str = "/run/rm10-extras/wpa") -> None:
        self.iface = iface
        self.ctrl_path = os.path.join(ctrl_dir, iface)
        self.local_dir = local_dir

    def _open(self) -> tuple[socket.socket, str]:
        path = os.path.join(self.local_dir, f"wpa-{os.getpid()}-{next(_SEQ)}")
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        try:
            sock.bind(path)
            sock.connect(self.ctrl_path)
            # wpa_supplicant runs as root without CAP_DAC_OVERRIDE, so it can answer only through the file's
            # "other" bits. Opened only once connected: from then on the socket takes datagrams from
            # wpa_supplicant alone, so nobody else can slip in a reply.
            os.chmod(path, 0o602)
        except OSError as ex:
            sock.close()
            _unlink(path)
            raise WpaError(f"Wi-Fi service not reachable: {ex.strerror}") from ex
        sock.setblocking(False)
        return (sock, path)

    async def _recv(self, sock: socket.socket, timeout: float) -> bytes:
        """The next datagram from wpa_supplicant; anything from another sender is dropped."""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        while True:
            (data, addr) = await asyncio.wait_for(loop.sock_recvfrom(sock, 65536), max(0.0, deadline - loop.time()))
            if addr == self.ctrl_path:
                return data
            logging.warning("Dropped a datagram on a Wi-Fi control socket from %r, not %s", addr, self.ctrl_path)

    async def request(self, cmd: str, timeout: float = 5.0) -> str:
        loop = asyncio.get_running_loop()
        (sock, path) = self._open()
        try:
            await loop.sock_sendall(sock, cmd.encode())
            while True:
                data = await self._recv(sock, timeout)
                if not data.startswith(b"<"):  # Skip unsolicited events
                    return data.decode("utf-8", "replace")
        except TimeoutError as ex:
            raise WpaError(f"Wi-Fi service did not answer {cmd.split()[0]}") from ex
        finally:
            sock.close()
            _unlink(path)

    async def ok(self, cmd: str) -> None:
        reply = (await self.request(cmd)).strip()
        if reply != "OK":
            raise WpaError(f"{cmd.split()[0]} failed: {reply}")

    def monitor(self) -> "Monitor":
        return Monitor(self)

    # ===== Queries

    async def status(self) -> dict:
        info = _keyvals(await self.request("STATUS"))
        out = {"state": info.get("wpa_state", "UNKNOWN"), "ssid": None}
        if info.get("wpa_state") == "COMPLETED":
            freq = int(info.get("freq", "0"))
            out.update({
                "ssid": ssid_text(unescape(info.get("ssid", ""))),
                "freq": freq,
                "band": band_of(freq),
                "channel": channel_of(freq),
                "id": int(info.get("id", "-1")),
            })
            poll = _keyvals(await self.request("SIGNAL_POLL"))
            if "RSSI" in poll:
                out["signal"] = percent(int(poll["RSSI"]))
        return out

    async def saved(self) -> list[dict]:
        nets = []
        for line in (await self.request("LIST_NETWORKS")).splitlines()[1:]:
            parts = line.split("\t")
            if len(parts) < 4:
                continue
            nid = int(parts[0])
            prio = (await self.request(f"GET_NETWORK {nid} priority")).strip()
            nets.append({
                "id": nid,
                "ssid_raw": unescape(parts[1]),
                "ssid": ssid_text(unescape(parts[1])),
                "priority": int(prio) if prio.lstrip("-").isdigit() else 0,
                "current": "[CURRENT]" in parts[3],
            })
        nets.sort(key=(lambda n: (-n["priority"], n["id"])))
        return nets

    async def scan(self, timeout: float = 10.0) -> list[dict]:
        loop = asyncio.get_running_loop()
        async with self.monitor() as mon:
            reply = (await self.request("SCAN")).strip()
            if reply not in ("OK", "FAIL-BUSY"):
                raise WpaError(f"SCAN failed: {reply}")
            deadline = loop.time() + timeout
            while (left := deadline - loop.time()) > 0:
                event = await mon.next(left)
                if event is None or event.startswith("CTRL-EVENT-SCAN-RESULTS"):
                    break
        best: dict[bytes, dict] = {}
        for line in (await self.request("SCAN_RESULTS", timeout=10)).splitlines()[1:]:
            parts = line.split("\t")
            if len(parts) < 5 or not parts[4]:
                continue  # Hidden networks have no name to show
            raw = unescape(parts[4])
            if raw.strip(b"\x00") == b"":
                continue
            freq = int(parts[1])
            net = {
                "ssid_raw": raw,
                "ssid": ssid_text(raw),
                "signal": percent(int(parts[2])),
                "security": security_of(parts[3]),
                "bands": {band_of(freq)},
            }
            old = best.get(raw)
            if old is None:
                best[raw] = net
            else:
                old["bands"] |= net["bands"]
                if net["signal"] > old["signal"]:
                    old["signal"] = net["signal"]
                    old["security"] = net["security"]
        return sorted(best.values(), key=(lambda n: -n["signal"]))


class Monitor:
    """An attached control socket: wpa_supplicant sends it every event until it detaches."""

    def __init__(self, wpa: Wpa) -> None:
        self.__wpa = wpa
        self.__sock: (socket.socket | None) = None
        self.__path = ""

    async def __aenter__(self) -> "Monitor":
        (self.__sock, self.__path) = self.__wpa._open()  # pylint: disable=protected-access
        loop = asyncio.get_running_loop()
        await loop.sock_sendall(self.__sock, b"ATTACH")
        while True:
            reply = await self.__wpa._recv(self.__sock, 5)  # pylint: disable=protected-access
            if not reply.startswith(b"<"):
                break
        if reply.strip() != b"OK":
            await self.__aexit__()
            raise WpaError("Wi-Fi events not available")
        return self

    async def next(self, timeout: float) -> (str | None):
        assert self.__sock is not None
        try:
            data = await self.__wpa._recv(self.__sock, timeout)  # pylint: disable=protected-access
        except TimeoutError:
            return None
        text = data.decode("utf-8", "replace")
        if text.startswith("<") and ">" in text:
            text = text[text.index(">") + 1:]
        return text

    async def __aexit__(self, *_: object) -> None:
        if self.__sock is not None:
            try:
                self.__sock.send(b"DETACH")
            except OSError:
                pass
            self.__sock.close()
            _unlink(self.__path)
            self.__sock = None


def _keyvals(text: str) -> dict[str, str]:
    out = {}
    for line in text.splitlines():
        (key, sep, value) = line.partition("=")
        if sep:
            out[key] = value
    return out


def _unlink(path: str) -> None:
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass
