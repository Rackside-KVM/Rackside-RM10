"""Checks of the privacy and ports helper's validation; runs on the build machine."""

import importlib.machinery
import importlib.util
import os
import unittest

_PATH = os.path.join(os.path.dirname(__file__), "..", "helpers", "port-apply")
_LOADER = importlib.machinery.SourceFileLoader("port_apply", _PATH)
_SPEC = importlib.util.spec_from_loader("port_apply", _LOADER)
assert _SPEC is not None
port_apply = importlib.util.module_from_spec(_SPEC)
_LOADER.exec_module(port_apply)

GOOD = {
    "manufacturer": "Acme Labs",
    "product": 'Keyboard "Pro"',
    "vendor_id": "1d6b",
    "product_id": "0104",
    "serial": "AB12-3",
    "cdrom_vendor": "",
    "cdrom_product": "Optical Drive",
    "flash_vendor": "ACME",
    "flash_product": "Flash Drive",
}


def args(**change: str) -> list[str]:
    return [f"{k}={v}" for (k, v) in {**GOOD, **change}.items()]


class PortApplyTest(unittest.TestCase):
    def test_usb_yaml(self) -> None:
        text = port_apply.usb_yaml(port_apply.usb_values(args()))
        self.assertIn('    manufacturer: "Acme Labs"\n', text)
        self.assertIn('    product: "Keyboard \\"Pro\\""\n', text)
        self.assertIn("    vendor_id: 0x1D6B\n", text)
        self.assertIn("    product_id: 0x0104\n", text)
        self.assertIn("                    cdrom:\n                        vendor: null\n", text)
        self.assertIn('                        vendor: "ACME"\n', text)
        self.assertTrue(text.endswith('product: "Flash Drive"\n'))

    def test_usb_refused(self) -> None:
        bad = [
            args(manufacturer=""),
            args(manufacturer=" Acme"),
            args(manufacturer="Acme\nfoo: bar"),
            args(product="Café"),
            args(vendor_id="1D6"),
            args(vendor_id="XYZW"),
            args(serial="a b"),
            args(serial="A" * 33),
            args(cdrom_vendor="TOOLONGVE"),
            args(flash_product="P" * 17),
            args()[:-1],
            args() + ["manufacturer=Again"],
            args() + ["unknown=1"],
        ]
        for case in bad:
            with self.assertRaises(port_apply.Refused, msg=repr(case)):
                port_apply.usb_values(case)

    def test_usb_profiles_and_hid_descriptors(self) -> None:
        # Relative-only mouse, MSD disabled, non-HID disabled, natural jiggler, optional gadget attributes, custom descriptors.
        parsed = port_apply.usb_values(args(
            serial="",
            usb_version="0110",
            device_version="1201",
            max_power="98",
            max_speed="full-speed",
            config_str="USB Receiver",
            mouse_mode="relative",
            msd_enabled="false",
            non_hid_disabled="true",
            jiggler_mode="natural",
            kbd_protocol="1",
            kbd_subclass="1",
            kbd_report_length="8",
            kbd_report_desc="0x05, 0x01, 0x09 0x06 A1 01 C0",
            mouse_protocol="2",
            mouse_subclass="1",
            mouse_report_length="4",
            mouse_report_desc="05 01 09 02 A1 01 C0",
        ))
        self.assertEqual(parsed["kbd_report_desc"], "05 01 09 06 A1 01 C0")
        text = port_apply.usb_yaml(parsed, desc_dir="/userdata/system/kvmd/hid-descriptors")
        self.assertIn("    serial: null\n", text)
        self.assertIn("    usb_version: 0x0110\n", text)
        self.assertIn("    device_version: 0x1201\n", text)
        self.assertIn("    max_power: 98\n", text)
        self.assertIn('    max_speed: "full-speed"\n', text)
        self.assertIn('    config: "USB Receiver"\n', text)
        self.assertIn("        hid:\n            keyboard:\n                protocol: 1\n", text)
        self.assertIn('                report_desc: "/userdata/system/kvmd/hid-descriptors/keyboard.bin"\n', text)
        self.assertIn('                report_desc: "/userdata/system/kvmd/hid-descriptors/mouse.bin"\n', text)
        self.assertNotIn("inquiry_string:", text)
        self.assertIn("        serial:\n            enabled: false\n", text)
        self.assertIn("        ethernet:\n            enabled: false\n", text)
        self.assertIn("        audio:\n            enabled: false\n", text)
        self.assertIn("        camera:\n            enabled: false\n", text)
        self.assertIn('kvmd:\n    hid:\n        mouse:\n            absolute: false\n        mouse_alt:\n            device: ""\n        jiggler:\n            mode: "natural"\n    msd:\n        type: "disabled"\n', text)

    def test_usb_extended_refused(self) -> None:
        bad = [
            args(mouse_mode="touch"),
            args(msd_enabled="yes"),
            args(non_hid_disabled="1"),
            args(jiggler_mode="random"),
            args(usb_version="020"),
            args(device_version="ZZZZ"),
            args(max_power="1"),
            args(max_power="501"),
            args(max_speed="ultra-speed"),
            args(config_str=" bad"),
            args(kbd_protocol="256"),
            args(kbd_subclass="-1"),
            args(kbd_report_length="0"),
            args(mouse_report_length="65"),
            args(kbd_report_desc="05 0"),          # odd hex digit count
            args(mouse_report_desc="05 GG"),       # non-hex
            args(kbd_report_desc="00" * 4097),     # > 4096 bytes
        ]
        for case in bad:
            with self.assertRaises(port_apply.Refused, msg=repr(case)):
                port_apply.usb_values(case)

    def test_usb_save_and_rollback(self) -> None:
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            saved = (
                port_apply.USB_SAVED, port_apply.USB_VALUES, port_apply.USB_YAML,
                port_apply.HID_DESC_DIR, port_apply.SERIAL_YAML, port_apply.SERIAL_FLAG,
                port_apply.DEV_YAML, port_apply._restart_usb,
            )
            port_apply.USB_SAVED = os.path.join(tmp, "usb-identity.yaml")
            port_apply.USB_VALUES = os.path.join(tmp, "usb-identity.json")
            port_apply.USB_YAML = os.path.join(tmp, "40-usb-identity.yaml")
            port_apply.HID_DESC_DIR = os.path.join(tmp, "hid-descriptors")
            port_apply.SERIAL_YAML = os.path.join(tmp, "50-serial.yaml")
            port_apply.SERIAL_FLAG = os.path.join(tmp, "serial-flag")
            port_apply.DEV_YAML = os.path.join(tmp, "90-dev.yaml")
            try:
                # 1. Save a valid profile with custom keyboard descriptor.
                port_apply._restart_usb = lambda: True  # type: ignore[assignment]
                port_apply.usb(args(mouse_mode="relative", kbd_report_desc="05 01 09 06"))
                kbd_bin = os.path.join(port_apply.HID_DESC_DIR, "keyboard.bin")
                self.assertTrue(os.path.isfile(kbd_bin))
                with open(kbd_bin, "rb") as file:
                    self.assertEqual(file.read(), b"\x05\x01\x09\x06")

                # 2. Failed apply must roll back both YAML and descriptor binary.
                calls = iter([False, True])
                port_apply._restart_usb = lambda: next(calls)  # type: ignore[assignment]
                with self.assertRaises(port_apply.Refused):
                    port_apply.usb(args(mouse_mode="dual", kbd_report_desc="05 07", mouse_report_desc="05 01"))
                with open(kbd_bin, "rb") as file:
                    self.assertEqual(file.read(), b"\x05\x01\x09\x06")
                self.assertFalse(os.path.exists(os.path.join(port_apply.HID_DESC_DIR, "mouse.bin")))

                # 3. Reset removes all saved files and descriptors.
                port_apply._restart_usb = lambda: True  # type: ignore[assignment]
                port_apply.usb(["reset"])
                self.assertFalse(os.path.exists(port_apply.USB_SAVED))
                self.assertFalse(os.path.exists(port_apply.USB_VALUES))
                self.assertFalse(os.path.exists(port_apply.USB_YAML))
                self.assertFalse(os.path.exists(kbd_bin))
            finally:
                (
                    port_apply.USB_SAVED, port_apply.USB_VALUES, port_apply.USB_YAML,
                    port_apply.HID_DESC_DIR, port_apply.SERIAL_YAML, port_apply.SERIAL_FLAG,
                    port_apply.DEV_YAML, port_apply._restart_usb,
                ) = saved

    def test_edid(self) -> None:
        text = port_apply.edid_text(["vendor=ACM", "product=1a2b", "serial=0042", "name=Acme Display"])
        self.assertEqual(text, "vendor=ACM\nproduct=1A2B\nserial=42\nname=Acme Display\n")
        self.assertIn("name=Thirteen char\n", port_apply.edid_text(
            ["vendor=ABC", "product=0", "serial=4294967295", "name=Thirteen char"]))
        good = {"vendor": "ACM", "product": "1", "serial": "1", "name": "x"}
        for (key, value) in [
            ("vendor", "acm"), ("vendor", "AC"), ("product", "12345"), ("product", "zz"), ("product", "-1"),
            ("serial", "4294967296"), ("serial", "-1"), ("serial", "1 "), ("name", "Fourteen chars"),
            ("name", " x"), ("name", "x "), ("name", "a\tb"), ("name", "a\nvendor=XYZ"), ("name", ""),
        ]:
            with self.assertRaises(port_apply.Refused, msg=f"{key}={value!r}"):
                port_apply.edid_text([f"{k}={value if k == key else v}" for (k, v) in good.items()])
        with self.assertRaises(port_apply.Refused):
            port_apply.edid_text(["vendor=ACM", "product=1", "serial=1"])

    def test_screen_pin(self) -> None:
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "settings")
            self.assertFalse(port_apply.has_pin(path))
            port_apply.drop_pin(path)  # No file: nothing to do
            with open(path, "w") as file:
                file.write("lang=pt\nbrightness=80\npin=00ff:abc\nsleep=60\n")
            os.chmod(path, 0o600)
            self.assertTrue(port_apply.has_pin(path))
            port_apply.drop_pin(path)
            self.assertFalse(port_apply.has_pin(path))
            with open(path) as file:
                self.assertEqual(file.read(), "lang=pt\nbrightness=80\nsleep=60\n")
            self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
            with self.assertRaises(port_apply.Refused):
                port_apply.screen_pin(["on"])

    def test_drop_pin_does_not_follow_planted_links(self) -> None:
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "settings")
            victim = os.path.join(tmp, "victim")
            with open(victim, "w") as file:
                file.write("root:secret\n")
            with open(path, "w") as file:
                file.write("lang=pt\npin=00ff:abc\n")
            # A link where the temp file goes: replaced, never written through.
            os.symlink(victim, path + ".new")
            port_apply.drop_pin(path)
            with open(victim) as file:
                self.assertEqual(file.read(), "root:secret\n")
            self.assertFalse(os.path.lexists(path + ".new"))
            self.assertFalse(port_apply.has_pin(path))
            # A link where the settings should be: refused, and the target is not touched.
            os.unlink(path)
            os.symlink(victim, path)
            with self.assertRaises(port_apply.Refused):
                port_apply.drop_pin(path)
            with self.assertRaises(port_apply.Refused):
                port_apply.has_pin(path)
            with open(victim) as file:
                self.assertEqual(file.read(), "root:secret\n")
            # Not a plain file either (a directory).
            os.unlink(path)
            os.mkdir(path)
            with self.assertRaises(port_apply.Refused):
                port_apply.drop_pin(path)


if __name__ == "__main__":
    unittest.main()


class SshKeysTest(unittest.TestCase):
    """SSH keys pasted on the page: what is taken, what is refused, and add and remove on a scratch folder."""

    # A real ed25519 public key (made for this test, its private half thrown away) and its fingerprint as
    # ssh-keygen -l prints it.
    KEY = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIKpCCLJwpx/7silpSArlMeQE5JjXyfjT0eDpyox/wBVa"

    def setUp(self) -> None:
        import tempfile
        self.dir = tempfile.mkdtemp()
        self.saved = (port_apply.SSH_DIR, port_apply.SSH_KEYS, port_apply.SSH_FLAG, port_apply.SSH_DEV,
                      port_apply.subprocess.run)
        port_apply.SSH_DIR = self.dir
        port_apply.SSH_KEYS = os.path.join(self.dir, "authorized_keys")
        port_apply.SSH_FLAG = os.path.join(self.dir, "enabled")
        port_apply.SSH_DEV = os.path.join(self.dir, "not-dev")
        self.runs: list = []
        port_apply.subprocess.run = lambda cmd, **_: self.runs.append(cmd)  # type: ignore[assignment]

    def tearDown(self) -> None:
        (port_apply.SSH_DIR, port_apply.SSH_KEYS, port_apply.SSH_FLAG, port_apply.SSH_DEV,
         port_apply.subprocess.run) = self.saved

    def test_parse(self) -> None:
        key = port_apply.parse_key(self.KEY + " me@laptop\n")
        self.assertEqual((key["type"], key["comment"]), ("ssh-ed25519", "me@laptop"))
        self.assertTrue(key["fp"].startswith("SHA256:") and "=" not in key["fp"])
        self.assertEqual(port_apply.parse_key(self.KEY)["comment"], "")

    def test_refused(self) -> None:
        (kind, blob) = self.KEY.split()
        bad = [
            "", "hello", blob, f"ssh-dss {blob}", f"ssh-rsa {blob}",  # the blob says ed25519, not rsa
            f"{kind} {blob[:-8]}", f"{kind} {blob}!", f'command="sh" {self.KEY}',
            f"{self.KEY} me\nssh-ed25519 {blob}", f"{self.KEY} café", f"{self.KEY} {'x' * 101}",
            "-----BEGIN OPENSSH PRIVATE KEY-----",
        ]
        for line in bad:
            with self.assertRaises(port_apply.Refused, msg=repr(line)):
                port_apply.parse_key(line)

    def test_add_on_remove(self) -> None:
        with self.assertRaises(port_apply.Refused):
            port_apply.ssh(["on"])  # No key yet
        port_apply.ssh(["add", self.KEY + " me@laptop"])
        with self.assertRaises(port_apply.Refused):
            port_apply.ssh(["add", self.KEY])  # The same key twice
        self.assertEqual(os.stat(port_apply.SSH_KEYS).st_mode & 0o777, 0o600)
        port_apply.ssh(["on"])
        state = port_apply.ssh_status()
        self.assertTrue(state["on"])
        self.assertEqual([k["comment"] for k in state["keys"]], ["me@laptop"])
        self.assertIn(["systemctl", "start", "sshd.service"], self.runs)
        port_apply.ssh(["remove", state["keys"][0]["fp"]])  # The last key: SSH goes off with it
        self.assertFalse(os.path.exists(port_apply.SSH_FLAG))
        self.assertEqual(port_apply.ssh_status(), {"on": False, "forced": False, "keys": []})
        self.assertIn(["systemctl", "stop", "sshd.service"], self.runs)

    def test_lines_written_by_hand_stay(self) -> None:
        with open(port_apply.SSH_KEYS, "w") as file:
            file.write("# mine\n" + 'from="10.0.0.0/8" ' + self.KEY + " admin\n")
        self.assertEqual([k["comment"] for k in port_apply.read_keys()], ["admin"])
        port_apply.ssh(["remove", port_apply.read_keys()[0]["fp"]])
        with open(port_apply.SSH_KEYS) as file:
            self.assertEqual(file.read(), "# mine\n")
