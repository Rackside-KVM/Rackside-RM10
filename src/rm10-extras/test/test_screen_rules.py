"""The panel (framebuffer, DRM card, backlight) is the front screen app's alone: kvmd is in group video and must
not read the one-time code off the panel, draw over it or switch the backlight off. These tests read the files
that go into the image."""

import os
import re
import unittest

PKG = os.path.join(os.path.dirname(__file__), "..", "..", "..", "os", "package", "rm10-screen")


def read(name: str) -> str:
    with open(os.path.join(PKG, name), encoding="utf-8") as f:
        return f.read()


def rules() -> list:
    return [re.sub(r"\s+", " ", line.strip()) for line in read("61-rm10-screen.rules").splitlines()
            if line.strip() and not line.strip().startswith("#")]


class ScreenRulesTest(unittest.TestCase):
    def test_framebuffer_and_drm_card_go_to_the_screen_group(self) -> None:
        self.assertIn('SUBSYSTEM=="graphics", KERNEL=="fb[0-9]*", GROUP="rm10-screen", MODE="0660"', rules())
        self.assertIn('SUBSYSTEM=="drm", KERNEL=="card[0-9]*", GROUP="rm10-screen", MODE="0660"', rules())

    def test_backlight_goes_to_the_screen_group_not_video(self) -> None:
        line = next(r for r in rules() if 'SUBSYSTEM=="backlight"' in r)
        self.assertIn("/bin/chgrp rm10-screen /sys%p/brightness /sys%p/bl_power", line)
        self.assertIn("/bin/chmod g+w /sys%p/brightness /sys%p/bl_power", line)

    def test_no_rule_hands_the_panel_to_video(self) -> None:
        for line in rules():
            self.assertNotRegex(line, r"\bvideo\b", line)

    def test_screen_user_is_not_in_video(self) -> None:
        mk = read("rm10-screen.mk")
        users = re.search(r"^\trm10-screen -1 rm10-screen -1 \* - - (\S+) ", mk, re.M)
        assert users is not None
        self.assertNotIn("video", users.group(1).split(","))
        self.assertIn("kvmd", users.group(1).split(","))  # the capture chip's subdev is group kvmd


if __name__ == "__main__":
    unittest.main()
