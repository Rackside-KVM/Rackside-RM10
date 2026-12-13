"""Checks of the System page helper's parsing; runs on the build machine."""

import importlib.machinery
import importlib.util
import os
import tempfile
import unittest

_PATH = os.path.join(os.path.dirname(__file__), "..", "helpers", "sys-apply")
_LOADER = importlib.machinery.SourceFileLoader("sys_apply", _PATH)
_SPEC = importlib.util.spec_from_loader("sys_apply", _LOADER)
assert _SPEC is not None
sys_apply = importlib.util.module_from_spec(_SPEC)
_LOADER.exec_module(sys_apply)


class SysApplyTest(unittest.TestCase):
    def test_os_release(self) -> None:
        text = 'NAME="Some OS"\nID=some\nBUILD_ID=abc123+\n# comment\n'
        self.assertEqual(sys_apply.os_release(text), {"NAME": "Some OS", "ID": "some", "BUILD_ID": "abc123+"})

    def test_slot_state(self) -> None:
        self.assertEqual(sys_apply.slot_state("booted=a active=a trial= tried=0 failed=b\n"),
                         {"booted": "a", "active": "a", "trial": "", "tried": "0", "failed": "b"})

    def test_policy_level(self) -> None:
        self.assertEqual(sys_apply.policy_level({"ACCESS_POLICY": "1"}), 1)
        for bad in ({}, {"ACCESS_POLICY": ""}, {"ACCESS_POLICY": "x"}, {"ACCESS_POLICY": "-3"}):
            self.assertEqual(sys_apply.policy_level(bad), 0)

    def test_rollback_policy(self) -> None:
        saved = sys_apply._running_level
        sys_apply._running_level = lambda: 1  # type: ignore[assignment]
        try:
            self.assertEqual(sys_apply.rollback_refusal("a", {"ACCESS_POLICY": "1"}), "")
            self.assertEqual(sys_apply.rollback_refusal("a", {"ACCESS_POLICY": "2"}), "")
            self.assertNotEqual(sys_apply.rollback_refusal("a", {"ACCESS_POLICY": "0"}), "")
            self.assertNotEqual(sys_apply.rollback_refusal("b", {}), "")  # Missing: an older image
            self.assertEqual(sys_apply.rollback_refusal("", {}), "")  # Development path: os-slot decides
            sys_apply._running_level = lambda: 0  # type: ignore[assignment]
            self.assertEqual(sys_apply.rollback_refusal("a", {}), "")  # Running one is old too
        finally:
            sys_apply._running_level = saved  # type: ignore[assignment]

    def test_rollback_unreadable_image_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            saved = sys_apply.OS_DIR
            sys_apply.OS_DIR = d  # No image in it: cannot be read
            try:
                with self.assertRaises(sys_apply.Refused):
                    sys_apply._other_release("a")
            finally:
                sys_apply.OS_DIR = saved

    def test_take_update(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            (image, slots) = (os.path.join(d, "image.squashfs"), os.path.join(d, "os"))
            saved = (sys_apply.UPDATE_IMAGE, sys_apply.OS_DIR, sys_apply.os.fchown)
            (sys_apply.UPDATE_IMAGE, sys_apply.OS_DIR) = (image, slots)
            sys_apply.os.fchown = lambda *_: None  # Root's step; the test is not root
            try:
                # A link the service planted is refused, not followed.
                target = os.path.join(d, "secret")
                with open(target, "wb") as file:
                    file.write(b"root's")
                os.symlink(target, image)
                with self.assertRaises(sys_apply.Refused):
                    sys_apply.take_update()
                os.unlink(image)
                with open(image, "wb") as file:
                    file.write(b"hsqs" + b"x" * 100)
                staged = sys_apply.take_update()
                with open(staged, "rb") as file:
                    self.assertEqual(file.read(4), b"hsqs")
                self.assertFalse(os.path.exists(image))
                self.assertEqual(os.stat(staged).st_mode & 0o777, 0o644)
            finally:
                (sys_apply.UPDATE_IMAGE, sys_apply.OS_DIR, sys_apply.os.fchown) = saved


if __name__ == "__main__":
    unittest.main()
