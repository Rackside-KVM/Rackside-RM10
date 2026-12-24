"""Runs on the build machine before the package is installed (rm10-extras.mk)."""

import asyncio
import os
import socket
import stat
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from rm10extras.wpa import Wpa, _pbkdf2_sha1, band_of, channel_of, percent, security_of, unescape, wpa_psk  # noqa: E402


class WpaTest(unittest.TestCase):
    def test_unescape(self) -> None:
        self.assertEqual(unescape("Couto"), b"Couto")
        self.assertEqual(unescape("Caf\\xc3\\xa9"), "Café".encode())
        self.assertEqual(unescape('a\\"b\\\\c\\n'), b'a"b\\c\n')
        self.assertEqual(unescape("bad\\xZZ"), b"bad\\xZZ")
        self.assertEqual(unescape("end\\"), b"end\\")

    def test_security(self) -> None:
        self.assertEqual(security_of("[WPA2-PSK-CCMP][ESS]"), "psk")
        self.assertEqual(security_of("[WPA2-PSK+SAE-CCMP][ESS]"), "psk")
        self.assertEqual(security_of("[WPA2-SAE-CCMP][ESS]"), "sae")
        self.assertEqual(security_of("[ESS]"), "open")
        self.assertEqual(security_of(""), "open")
        self.assertEqual(security_of("[WPA2-EAP-CCMP][ESS]"), "unsupported")
        self.assertEqual(security_of("[WEP][ESS]"), "unsupported")
        self.assertEqual(security_of("[OWE-TRANS][ESS]"), "unsupported")

    def test_radio(self) -> None:
        self.assertEqual((band_of(2412), channel_of(2412)), ("2.4 GHz", 1))
        self.assertEqual((band_of(2484), channel_of(2484)), ("2.4 GHz", 14))
        self.assertEqual((band_of(5320), channel_of(5320)), ("5 GHz", 64))
        self.assertEqual((band_of(5955), channel_of(5955)), ("6 GHz", 1))
        self.assertEqual((percent(-40), percent(-70), percent(-120)), (100, 60, 0))

    def test_psk(self) -> None:
        # IEEE 802.11i-2004, annex H.4.1, test vector 1
        self.assertEqual(
            wpa_psk("password", b"IEEE"),
            "f42c6fc52df0ebef9ebb4b90b38a5f902e83fe1b135a70e23aed762e9710a12e",
        )
        # The fallback alone, also where hashlib has its own
        self.assertEqual(
            _pbkdf2_sha1(b"ThisIsAPassword", b"ThisIsASSID", 4096, 32).hex(),
            "0dc0d6eb90555ed6419756b9a15ec3e3209b63df707dd508d14581f8982721af",
        )


class WpaSocketTest(unittest.TestCase):
    """wpa_supplicant answers as root without CAP_DAC_OVERRIDE: the reply socket must let "other" write."""

    def test_reply_socket(self) -> None:
        with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
            server = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
            server.bind(os.path.join(tmp, "wlan0"))
            server.settimeout(2)
            other = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
            local = os.path.join(tmp, "c")
            os.mkdir(local)
            wpa = Wpa(ctrl_dir=tmp, local_dir=local)
            modes = []

            async def run() -> str:
                task = asyncio.ensure_future(wpa.request("PING", timeout=2))
                await asyncio.sleep(0.1)
                (name,) = os.listdir(local)
                modes.append(stat.S_IMODE(os.stat(os.path.join(local, name)).st_mode))
                (data, addr) = server.recvfrom(100)
                self.assertEqual(data, b"PING")
                if sys.platform.startswith("linux"):  # a connected socket takes datagrams from its peer alone
                    with self.assertRaises(PermissionError):
                        other.sendto(b"OK\n", addr)
                server.sendto(b"PONG\n", addr)
                return await task

            try:
                self.assertEqual(asyncio.run(run()), "PONG\n")
            finally:
                server.close()
                other.close()
            self.assertEqual(modes, [0o602])
            self.assertEqual(os.listdir(local), [])


    def test_replies_from_another_sender_are_dropped(self) -> None:
        with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
            server = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
            server.bind(os.path.join(tmp, "wlan0"))
            other = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
            client = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
            client.bind(os.path.join(tmp, "c"))  # not connected: anyone may write to it
            client.setblocking(False)
            wpa = Wpa(ctrl_dir=tmp)
            try:
                other.sendto(b"OK\n", os.path.join(tmp, "c"))
                server.sendto(b"PONG\n", os.path.join(tmp, "c"))
                with self.assertLogs(level="WARNING"):
                    self.assertEqual(asyncio.run(wpa._recv(client, 2)), b"PONG\n")  # pylint: disable=protected-access
            finally:
                for sock in (server, other, client):
                    sock.close()


if __name__ == "__main__":
    unittest.main()
