"""Checks of the System page helper's parsing; runs on the build machine."""

import importlib.machinery
import importlib.util
import os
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


if __name__ == "__main__":
    unittest.main()
