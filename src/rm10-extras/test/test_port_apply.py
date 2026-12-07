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


if __name__ == "__main__":
    unittest.main()
