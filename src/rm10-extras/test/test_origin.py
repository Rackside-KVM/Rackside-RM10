"""The guard's same-origin check (issue #2: a page on a port other than the default one was refused)."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from rm10extras.errors import same_origin  # noqa: E402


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


if __name__ == "__main__":
    unittest.main()
