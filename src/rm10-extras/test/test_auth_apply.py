"""Checks of the first-password helper's validation; runs on the build machine."""

import importlib.machinery
import importlib.util
import os
import tempfile
import unittest

_PATH = os.path.join(os.path.dirname(__file__), "..", "helpers", "auth-apply")
_LOADER = importlib.machinery.SourceFileLoader("auth_apply", _PATH)
_SPEC = importlib.util.spec_from_loader("auth_apply", _LOADER)
assert _SPEC is not None
auth_apply = importlib.util.module_from_spec(_SPEC)
_LOADER.exec_module(auth_apply)


class AuthApplyTest(unittest.TestCase):
    def test_has_password(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "htpasswd")
            self.assertFalse(auth_apply.has_password(path))
            for text, has in [("", False), ("\n# comment: x\n", False), ("admin:$apr1$x$y\n", True)]:
                with open(path, "w") as file:
                    file.write(text)
                self.assertEqual(auth_apply.has_password(path), has, repr(text))

    def test_password(self) -> None:
        auth_apply.check_password("correct horse")
        auth_apply.check_password("x" * 128)
        for bad in ("short", "x" * 129, "senhação!", "tab\there1", "line\nbreak1"):
            with self.assertRaises(auth_apply.Refused, msg=repr(bad)):
                auth_apply.check_password(bad)

    def test_first_refuses_other_users(self) -> None:
        for args in ([], ["root"], ["admin", "x"]):
            with self.assertRaises(auth_apply.Refused, msg=repr(args)):
                auth_apply.first(args)


if __name__ == "__main__":
    unittest.main()
