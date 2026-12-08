"""Puts the system's name where PiKVM's web pages name the device or the product.

PiKVM is a trademark of its authors: the pages keep crediting the PiKVM project (its links, its donors, its
own products such as PiKVM Switch), but this device is not called PiKVM. Every string below must be found,
so a kvmd update that changes one stops the build instead of leaving the old name on a page.

The start page, the login and the KVM page's top bar show the system's mark (brand-mark.svg, next to
this file) where PiKVM's logo was; the start page and the login credit PiKVM next to the name, and the
start page's copyright line moves to the Open source page (/legal/, credits.py), with the licence and
warranty notice, and the start page links to it. At the bottom of the start page, the system's own links
(its site, the guides, the source, the releases, the legal notices) go above PiKVM's credits line, which
stays as it is. PiKVM's About window in the KVM page keeps its own credits. PiKVM's
own About window keeps PiKVM's logo.

Usage: web_brand.py <web folder> [<kvmd's own web folder>]   (BRAND_NAME, BRAND_URL and BRAND_SITE in the environment)
  With kvmd's own folder (its build tree), each file is first copied back from it: an incremental build
  keeps the pages of the last one, already changed, so the swaps always start from kvmd's text.
"""
import os
import shutil
import sys

MARK = "share/svg/brand-mark.svg"

# (file, text in kvmd, text here); {b} is the system's name, {u} its source repository, {s} its website.
SWAPS = [
    ("index.html", "<title>PiKVM Index</title>", "<title>{b} Index</title>"),
    ("index.html",
     '<a href="https://pikvm.org" target="_blank"><img class="svg-gray" src="./share/svg/logo.svg" alt="PiKVM" height="40"></a>',
     '<a href="{u}" target="_blank"><img src="./' + MARK + '" alt="{b}" height="40"></a>'),
    ("index.html",
     '<td class="title" colspan="2">The Open Source KVM over IP</td>',
     '<td class="title" colspan="2"><b>{b}</b> &middot; based on PiKVM, the Open Source KVM over IP</td>'),
    ("login/index.html",
     '<td><img class="svg-gray" id="login-logo" src="../share/svg/logo.svg" alt="&amp;pi;-kvm"></td>\n              <td></td>',
     '<td colspan="2"><img id="login-logo" src="../' + MARK + '" alt="" style="vertical-align: middle;">'
     '<span style="display: inline-block; vertical-align: middle; margin-left: 10px; line-height: 1.2;">'
     '<b>{b}</b><br><span style="font-size: 0.75em;">based on PiKVM</span></span></td>'),
    ("kvm/index.html",
     '<img class="svg-gray" src="../share/svg/logo.svg" alt="&amp;pi;-kvm" style="height: 25px;">',
     '<img src="../' + MARK + '" alt="{b}" style="height: 25px;">'),
    ("index.html",
     '<p class="text credits"><a target="_blank" href="https://pikvm.org">PiKVM Project</a>',
     '<p class="text credits"><a target="_blank" href="{s}">{b}</a>&nbsp; | &nbsp;<a target="_blank" href="{s}docs/">Guides</a>'
     '&nbsp; | &nbsp;<a target="_blank" href="{u}">Source</a>&nbsp; | &nbsp;<a target="_blank" href="{u}/releases">Releases</a>'
     '&nbsp; | &nbsp;<a href="./legal/">Legal notices</a></p>\n'
     '        <p class="text credits"><a target="_blank" href="https://pikvm.org">PiKVM Project</a>'),
    ("index.html",
     '                <tr>\n                  <td class="copyright" colspan="2">Copyright &copy; 2018-2026 '
     '<a target="_blank" href="mailto:mdevaev@gmail.com">Maxim Devaev</a></td>\n                </tr>\n',
     "                <!-- PiKVM's copyright: on the Open source page, ./legal/ -->\n"),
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
    pristine = sys.argv[2] if len(sys.argv) > 2 else None
    brand = os.environ["BRAND_NAME"]
    url = os.environ["BRAND_URL"]
    site = os.environ["BRAND_SITE"]
    shutil.copyfile(os.path.join(os.path.dirname(os.path.abspath(__file__)), "brand-mark.svg"),
                    os.path.join(web, MARK))
    missing = []
    if pristine:
        for name in sorted({name for name, _, _ in SWAPS}):
            shutil.copyfile(os.path.join(pristine, name), os.path.join(web, name))
    for name, old, new in SWAPS:
        path = os.path.join(web, name)
        with open(path, encoding="utf-8") as f:
            text = f.read()
        done = new.format(b=brand, u=url, s=site)
        # An incremental build keeps the pages of the last one: already changed is fine (and a swap that
        # keeps kvmd's text, like the credits line, must not be made twice).
        if done in text:
            continue
        if old not in text:
            missing.append(f"{name}: {old}")
            continue
        with open(path, "w", encoding="utf-8") as f:
            f.write(text.replace(old, done))
    if missing:
        sys.exit("web_brand: not found (kvmd changed?):\n  " + "\n  ".join(missing))


if __name__ == "__main__":
    main()
