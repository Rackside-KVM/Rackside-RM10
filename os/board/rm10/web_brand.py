"""Puts the system's name where PiKVM's web pages name the device or the product.

PiKVM is a trademark of its authors: the pages keep crediting the PiKVM project (its links, its donors, its
own products such as PiKVM Switch), but this device is not called PiKVM. Every string below must be found,
so a kvmd update that changes one stops the build instead of leaving the old name on a page.

The design is the "Web: Rackside on PiKVM's pages" board of the design canvas. The start page's title is
text only: the system's name, crediting PiKVM in the same line. At its bottom each project's links sit
next to its own logo: PiKVM's first (kvmd's logo.svg, gray as kvmd shows it, its links and its GitHub,
which its developer asked to be credited with), then the system's mark (brand-mark.svg, next to this
file) with its site, guides, source, releases and legal notices. PiKVM's copyright line moves to the Open
source page (/legal/, credits.py), with the licence and warranty notice. The login shows both logos at
the top, the system's mark first, and the same links under the form. The KVM page's top bar shows the
mark where PiKVM's logo was; PiKVM's own About window keeps PiKVM's logo and credits.

Usage: web_brand.py <web folder> [<kvmd's own web folder>]   (BRAND_NAME, BRAND_URL and BRAND_SITE in the environment)
  With kvmd's own folder (its build tree), each file is first copied back from it: an incremental build
  keeps the pages of the last one, already changed, so the swaps always start from kvmd's text.
"""
import os
import shutil
import sys

MARK = "share/svg/brand-mark.svg"

SEP = "&nbsp; | &nbsp;"
# PiKVM's credits line on kvmd's start page, and the same links with PiKVM's GitHub added.
KVMD_LINKS = SEP.join(['<a target="_blank" href="https://pikvm.org">PiKVM Project</a>',
                       '<a target="_blank" href="https://docs.pikvm.org">Documentation</a>',
                       '<a target="_blank" href="https://pikvm.org/support">Support</a>'])
PIKVM_LINKS = KVMD_LINKS + SEP + '<a target="_blank" href="https://github.com/pikvm/pikvm">GitHub</a>'
# The system's own links; {legal} is the Open source page, relative to each page.
OWN_LINKS = SEP.join(['<a target="_blank" href="{s}">{b}</a>', '<a target="_blank" href="{s}docs/">Guides</a>',
                      '<a target="_blank" href="{u}">Source</a>', '<a target="_blank" href="{u}/releases">Releases</a>',
                      '<a href="{legal}">Legal notices</a>'])

# (file, text in kvmd, text here); {b} is the system's name, {u} its source repository, {s} its website.
SWAPS = [
    ("index.html", "<title>PiKVM Index</title>", "<title>{b} Index</title>"),
    ("index.html",
     '<td class="logo"><a href="https://pikvm.org" target="_blank"><img class="svg-gray" src="./share/svg/logo.svg" alt="PiKVM" height="40"></a></td>',
     "<!-- PiKVM's logo: with its links, at the bottom -->"),
    ("index.html",
     '<td class="title" colspan="2">The Open Source KVM over IP</td>',
     '<td class="title" colspan="2"><b>{b}</b> &middot; based on PiKVM, the Open Source KVM over IP</td>'),
    ("login/index.html",
     '<td><img class="svg-gray" id="login-logo" src="../share/svg/logo.svg" alt="&amp;pi;-kvm"></td>\n              <td></td>',
     '<td colspan="2" style="text-align: center;"><img id="login-logo" src="../' + MARK + '" alt="{b}" style="vertical-align: middle;">'
     '<span style="display: inline-block; height: 30px; margin: 0 14px; border-left: var(--border-default-thin); vertical-align: middle;"></span>'
     '<img class="svg-gray" src="../share/svg/logo.svg" alt="PiKVM" style="height: 30px;"></td>'),
    ("login/index.html",
     '<button class="key" id="login-button" type="submit">Login</button>\n              </td>\n            </tr>\n',
     '<button class="key" id="login-button" type="submit">Login</button>\n              </td>\n            </tr>\n'
     '            <tr>\n              <td colspan="2">\n                <hr>\n              </td>\n            </tr>\n'
     '            <tr>\n              <td colspan="2" class="credits" style="text-align: center; line-height: 1.7;">'
     + PIKVM_LINKS + '<br>' + OWN_LINKS.replace("{legal}", "../legal/").replace(">Legal notices<", ">Legal<") + '</td>\n            </tr>\n'),
    ("kvm/index.html",
     '<img class="svg-gray" src="../share/svg/logo.svg" alt="&amp;pi;-kvm" style="height: 25px;">',
     '<img src="../' + MARK + '" alt="{b}" style="height: 25px;">'),
    ("index.html",
     '<p class="text credits">' + KVMD_LINKS + '</p>',
     '<table class="credits" style="margin: 0 auto; border-collapse: collapse;">\n'
     '          <tr><td style="padding: 3px 12px 3px 0;"><a href="https://pikvm.org" target="_blank">'
     '<img class="svg-gray" src="./share/svg/logo.svg" alt="PiKVM" height="18"></a></td><td>' + PIKVM_LINKS + '</td></tr>\n'
     '          <tr><td style="padding: 3px 12px 3px 0;"><a href="{s}" target="_blank">'
     '<img src="./' + MARK + '" alt="{b}" height="18" style="vertical-align: middle;"></a></td><td>'
     + OWN_LINKS.replace("{legal}", "./legal/") + '</td></tr>\n'
     '        </table>'),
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
