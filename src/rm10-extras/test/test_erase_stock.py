"""erase-stock-settings (os/board/rm10/rootfs-overlay/usr/libexec/rm10): the vendor firmware's settings go when the
installer was told to erase them. Runs the image's shell script against a scratch tree, and checks its unit."""

import os
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(__file__)
OVERLAY = os.path.join(HERE, "..", "..", "..", "os", "board", "rm10", "rootfs-overlay")
SCRIPT = os.path.join(OVERLAY, "usr", "libexec", "rm10", "erase-stock-settings")
SYSTEMD = os.path.join(OVERLAY, "usr", "lib", "systemd")

STOCK = ("overlay/upper/etc/shadow", "overlay/work/work/x", "backup_config/etc/shadow", "log/messages")
OTHERS = ("system/root-passwd", "system/os/state", "media/disk.iso", "update.img", "other")
MARKER = "system/erase-stock-settings"


class EraseStockSettingsTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        self.data = os.path.join(self.tmp, "userdata")

    def put(self, *names: str) -> None:
        for name in names:
            path = os.path.join(self.data, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as file:
                file.write("x\n")

    def there(self, name: str) -> bool:
        return os.path.lexists(os.path.join(self.data, name))

    def run_script(self, path: str = "", mounts: str = "") -> subprocess.CompletedProcess:
        env = {"RESET_ROOT": self.tmp, "RESET_MOUNTS": mounts, "PATH": path + os.environ["PATH"]}
        return subprocess.run(["sh", SCRIPT], env=env, capture_output=True, text=True, check=False)

    def test_the_stock_settings_go_and_nothing_else(self) -> None:
        self.put(*STOCK, *OTHERS, MARKER)
        run = self.run_script()
        self.assertEqual(run.returncode, 0, run.stderr)
        for name in ("overlay", "backup_config", "log", MARKER):
            self.assertFalse(self.there(name), name)
        for name in OTHERS:
            self.assertTrue(self.there(name), name)

    def test_by_hand_without_the_marker(self) -> None:
        self.put(*STOCK)
        run = self.run_script()
        self.assertEqual(run.returncode, 0, run.stderr)
        for name in ("overlay", "backup_config", "log"):
            self.assertFalse(self.there(name), name)

    def test_a_factory_reset_leaves_a_pending_erase(self) -> None:
        self.put(*STOCK, MARKER)
        reset = os.path.join(os.path.dirname(SCRIPT), "factory-reset")
        env = {"RESET_ROOT": self.tmp, "RESET_REBOOT": "true", "PATH": os.environ["PATH"]}
        subprocess.run(["sh", reset], env=env, capture_output=True, check=True)
        self.assertTrue(self.there(MARKER))
        for name in STOCK:
            self.assertTrue(self.there(name), name)

    def test_without_the_partition_it_fails_and_says_so(self) -> None:
        self.put(*STOCK, MARKER)
        mounts = os.path.join(self.tmp, "mounts")
        with open(mounts, "w") as file:
            file.write("/dev/root / squashfs ro 0 0\n")
        run = self.run_script(mounts=mounts)
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("is not mounted", run.stderr)
        self.assertTrue(self.there(MARKER))
        with open(mounts, "a") as file:
            file.write(f"/dev/mmcblk0p8 {self.data} ext4 rw 0 0\n")
        self.assertEqual(self.run_script(mounts=mounts).returncode, 0)
        self.assertFalse(self.there(MARKER))

    def test_with_nothing_there_it_says_so(self) -> None:
        run = self.run_script()
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("nothing to erase", run.stdout)

    def test_a_link_is_removed_and_not_followed(self) -> None:
        # One of the folders is a link, and another holds a link: what they point to stays.
        self.put("media/disk.iso", "overlay/upper/x", MARKER)
        os.symlink(os.path.join(self.data, "media"), os.path.join(self.data, "log"))
        os.symlink(os.path.join(self.data, "media"), os.path.join(self.data, "overlay", "upper", "media"))
        os.symlink(os.path.join(self.tmp, "nowhere"), os.path.join(self.data, "backup_config"))
        run = self.run_script()
        self.assertEqual(run.returncode, 0, run.stderr)
        for name in ("overlay", "backup_config", "log", MARKER):
            self.assertFalse(self.there(name), name)
        self.assertTrue(self.there("media/disk.iso"))

    def test_what_does_not_erase_keeps_the_marker_for_the_next_start(self) -> None:
        self.put(*STOCK, MARKER)
        bin_dir = os.path.join(self.tmp, "bin")
        os.mkdir(bin_dir)
        with open(os.path.join(bin_dir, "rm"), "w") as file:
            file.write('#!/bin/sh\ncase "$*" in *backup_config*) exit 1;; esac\nexec /bin/rm "$@"\n')
        os.chmod(os.path.join(bin_dir, "rm"), 0o755)
        run = self.run_script(bin_dir + ":")
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("could not erase backup_config", run.stderr)
        # The rest went on past the failure
        self.assertFalse(self.there("overlay"))
        self.assertFalse(self.there("log"))
        self.assertTrue(self.there(MARKER))
        # The next start finishes
        self.assertEqual(self.run_script().returncode, 0)
        self.assertFalse(self.there("backup_config"))
        self.assertFalse(self.there(MARKER))

    def test_the_unit_runs_it_at_boot_when_the_installer_asked(self) -> None:
        with open(os.path.join(SYSTEMD, "system", "rm10-erase-stock-settings.service")) as file:
            unit = file.read().splitlines()
        for line in ("RequiresMountsFor=/userdata", "ConditionPathIsMountPoint=/userdata",
                     "ConditionPathExists=/userdata/" + MARKER, "Type=oneshot",
                     "ExecStart=/usr/libexec/rm10/erase-stock-settings", "WantedBy=multi-user.target"):
            self.assertIn(line, unit)
        with open(os.path.join(SYSTEMD, "system-preset", "20-rm10.preset")) as file:
            self.assertIn("enable rm10-erase-stock-settings.service", file.read().splitlines())
        self.assertTrue(os.access(SCRIPT, os.X_OK))


if __name__ == "__main__":
    unittest.main()
