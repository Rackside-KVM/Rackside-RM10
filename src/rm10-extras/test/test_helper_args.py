"""Every root helper refuses an argument with a line break or a NUL before it does anything: the values go
into line-based files, and sudo lets the caller pass any argument."""

import os
import subprocess
import sys
import unittest

HELPERS = os.path.join(os.path.dirname(__file__), "..", "helpers")


class HelperArgsTest(unittest.TestCase):
    def test_line_breaks_refused(self) -> None:
        for (name, args) in (
            ("net-apply", ["cable", "static", "10.0.0.2/24", "-", "1.1.1.1\n[Network]"]),
            ("net-apply", ["hostname", "kvm\r"]),
            ("port-apply", ["serial", "on\n"]),
            ("auth-apply", ["first", "admin\n"]),
            ("auth-apply", ["totp-off", "\r"]),
            ("sys-apply", ["firmware\n"]),
        ):
            proc = subprocess.run([sys.executable, "-I", os.path.join(HELPERS, name), *args],
                                  capture_output=True, text=True, stdin=subprocess.DEVNULL, check=False)
            self.assertEqual(proc.returncode, 2, (name, args, proc.stderr))
            self.assertIn("line break", proc.stderr, (name, args))


if __name__ == "__main__":
    unittest.main()
