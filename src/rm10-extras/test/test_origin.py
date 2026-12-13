"""The guard's same-origin check (issue #2: a page on a port other than the default one was refused)."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from rm10extras.errors import host_refused, own_host, same_origin  # noqa: E402


class OriginTest(unittest.TestCase):
    def test_same_site(self) -> None:
        self.assertTrue(same_origin({}))  # The browser did not say: the JSON body is the check
        self.assertTrue(same_origin({"Origin": "https://kvm", "Host": "kvm", "X-Extras-Host": "kvm"}))
        # nginx's Host has no port; the browser's own host (X-Extras-Host) has it.
        self.assertTrue(same_origin({"Origin": "https://kvm:8443", "Host": "kvm", "X-Extras-Host": "kvm:8443"}))
        self.assertTrue(same_origin({"Origin": "http://10.42.0.1", "Host": "10.42.0.1"}))

    def test_other_site(self) -> None:
        for headers in (
            {"Origin": "https://evil.example", "Host": "kvm", "X-Extras-Host": "kvm"},
            {"Origin": "https://kvm:8443", "Host": "kvm", "X-Extras-Host": "kvm"},  # Same host, other port
            {"Origin": "https://kvm", "Host": "kvm", "X-Extras-Host": "kvm:8443"},
            {"Origin": "null", "Host": "kvm", "X-Extras-Host": "kvm"},
            {"Origin": "https://kvm"},
        ):
            self.assertFalse(same_origin(headers), headers)


class OwnHostTest(unittest.TestCase):
    def test_own_names(self) -> None:
        for host in ("192.168.1.50", "192.168.1.50:8443", "10.42.0.1", "[fe80::1]", "[2001:db8::1]:443",
                     "rackside", "RACKSIDE:8080", "rackside.local", "rackside.local.", "Rackside.Local:443"):
            self.assertTrue(own_host(host, "rackside"), host)

    def test_other_names(self) -> None:
        for host in (None, "", "evil.example", "evil.example:80", "rackside.evil.example", "rackside.local.evil.example",
                     "rackside.lan", "192.168.1.50.evil.example", "1.2.3", "300.1.1.1", "[::1", "[::1]x",
                     "[evil]", "[fe80::1%x]", "rackside:abc", "rackside:", "a" * 400):
            self.assertFalse(own_host(host, "rackside"), host)
        self.assertFalse(own_host("kvm", ""))  # No name of its own known: only addresses

    def test_only_the_open_routes_are_checked(self) -> None:
        evil = {"X-Extras-Host": "evil.example"}
        for path in ("/api/extras/setup/state", "/api/extras/setup/code", "/api/extras/setup/password",
                     "/api/extras/phone/join", "/api/extras/phone/info", "/api/extras/phone/job"):
            self.assertTrue(host_refused(path, evil, "rackside"), path)
            self.assertTrue(host_refused(path, {}, "rackside"), path)  # nginx always sets it
            self.assertFalse(host_refused(path, {"X-Extras-Host": "192.168.1.5"}, "rackside"), path)
            self.assertFalse(host_refused(path, {"X-Extras-Host": "rackside.local"}, "rackside"), path)
        # Behind the login the check is the login's, whatever the name
        self.assertFalse(host_refused("/api/extras/network/state", evil, "rackside"))
        self.assertFalse(host_refused("/api/extras/privacy/twofa", {}, "rackside"))


if __name__ == "__main__":
    unittest.main()
