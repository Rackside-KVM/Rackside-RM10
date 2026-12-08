"""Puts the system's name where PiKVM's web pages name the device or the product.

PiKVM is a trademark of its authors: the pages keep crediting the PiKVM project (its links, its donors, its
own products such as PiKVM Switch), but this device is not called PiKVM. Every string below must be found,
so a kvmd update that changes one stops the build instead of leaving the old name on a page.

Usage: web_brand.py <web folder>   (BRAND_NAME in the environment)
"""
import os
import sys

# (file, text in kvmd, text here); {b} is the system's name.
SWAPS = [
    ("index.html", "<title>PiKVM Index</title>", "<title>{b} Index</title>"),
    ("login/index.html", "<title>PiKVM Login</title>", "<title>{b} Login</title>"),
    ("kvm/index.html", "<title>PiKVM Session</title>", "<title>{b} Session</title>"),
    ("ipmi/index.html", "<title>PiKVM IPMI Info</title>", "<title>{b} IPMI Info</title>"),
    ("vnc/index.html", "<title>PiKVM VNC Info</title>", "<title>{b} VNC Info</title>"),
    ("ipmi/index.html", "[ PiKVM Index ]", "[ {b} Index ]"),
    ("vnc/index.html", "[ PiKVM Index ]", "[ {b} Index ]"),
    ("ipmi/index.html", "This PiKVM device", "This device"),
    ("vnc/index.html", "This PiKVM device", "This device"),
    ("kvm/index.html", "How well PiKVM can hear you", "How well {b} can hear you"),
    ("kvm/index.html", "The image is being downloaded from PiKVM", "The image is being downloaded from {b}"),
    ("kvm/index.html", "Do not turn off PiKVM", "Do not turn off {b}"),
    ("kvm/index.html", "will not be saved on the PiKVM", "will not be saved on the device"),
    ("kvm/index.html", "PiKVM cannot switch", "{b} cannot switch"),
    ("kvm/index.html", "works locally on PiKVM", "works locally on {b}"),
    ("kvm/index.html", 'title="PiKVM Hostname"', 'title="{b} Hostname"'),
    ("kvm/index.html", 'title="PiKVM Platform"', 'title="{b} Platform"'),
    ("share/js/index/main.js", "| PiKVM Index`", "| {b} Index`"),
    ("share/js/kvm/info.js", "| PiKVM Session`", "| {b} Session`"),
    ("share/js/kvm/keyboard.js", "Keyboard captured, PiKVM offline", "Keyboard captured, {b} offline"),
    ("share/js/kvm/mouse.js", "Mouse captured, PiKVM offline", "Mouse captured, {b} offline"),
    ("share/js/kvm/main.js", "close PiKVM session", "close the {b} session"),
    ("share/js/kvm/stream.js", "No stream from PiKVM", "No stream from {b}"),
    ("share/js/kvm/stream.js", "multimedia features of PiKVM", "multimedia features of {b}"),
    ("share/js/kvm/stream_media.js", "No H.264 stream available on PiKVM", "No H.264 stream available on {b}"),
]


def main() -> None:
    web = sys.argv[1]
    brand = os.environ["BRAND_NAME"]
    missing = []
    for name, old, new in SWAPS:
        path = os.path.join(web, name)
        with open(path, encoding="utf-8") as f:
            text = f.read()
        if old not in text:
            # An incremental build keeps the pages of the last one: already renamed is fine.
            if new.format(b=brand) not in text:
                missing.append(f"{name}: {old}")
            continue
        with open(path, "w", encoding="utf-8") as f:
            f.write(text.replace(old, new.format(b=brand)))
    if missing:
        sys.exit("web_brand: not found (kvmd changed?):\n  " + "\n  ".join(missing))


if __name__ == "__main__":
    main()
