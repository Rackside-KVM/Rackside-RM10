#!/usr/bin/env python3
"""Credits and third-party notices, from Buildroot's own package data (make show-info).

Usage: credits.py SHOW_INFO_JSON BUILDROOT_VERSION KERNEL_RELEASE BUILD_DIR OUT_TSV OUT_WEB_DIR
OUT_TSV, for the front screen: one line per third-party package in the image (main 1 or 0, name, version,
license); the main ones first, in the order below, the rest by name.
OUT_WEB_DIR, for the web page /legal: index.html with every package, its full license, where its source
comes from, and each license file as text.
"""
import glob
import hashlib
import html
import json
import os
import re
import sys

# Shown on the screen, in this order: package -> name people know it by.
MAIN = [
    ("kvmd", "PiKVM kvmd"), ("pikvm-ustreamer", "uStreamer"), ("pikvm-janus", "Janus"),
    ("linux", "Linux"), ("buildroot", "Buildroot"), ("busybox", "BusyBox"), ("systemd", "systemd"),
    ("glibc", "glibc"), ("nginx", "nginx"), ("python3", "Python"), ("python-aiohttp", "aiohttp"),
    ("libopenssl", "OpenSSL"), ("openssh", "OpenSSH"), ("wpa_supplicant", "wpa_supplicant"),
    ("lvgl", "LVGL"), ("jansson", "Jansson"), ("jpeg-turbo", "libjpeg-turbo"),
    ("font-inter", "Inter"), ("font-jetbrains-mono", "JetBrains Mono"), ("font-space-grotesk", "Space Grotesk"),
]
# Where the first license Buildroot lists is not the one of what runs here.
LICENSE = {"glibc": "LGPL-2.1+"}


def ours(name: str, pkg: dict) -> bool:
    """This project's own packages (built from the repository: version "local") and Buildroot plumbing."""
    return pkg.get("version") == "local" or name.startswith(("skeleton", "toolchain"))


def short_license(text: str) -> str:
    first = re.split(r",\s*", text or "unknown")[0]
    return re.split(r"\s+\(|\s+with\s+", first)[0].strip()


def short_version(version: str) -> str:
    if re.fullmatch(r"[0-9a-f]{40}", version):
        return version[:7]
    match = re.match(r"(\d+(?:\.\d+)+)-\d+-g[0-9a-f]+$", version)
    return match.group(1) if match else version


def source_of(pkg: dict) -> str:
    """The upstream address the source tarball came from (Buildroot's mirror left out)."""
    for download in pkg.get("downloads") or []:
        for uri in download.get("uris") or []:
            url = uri.split("+", 1)[-1]
            if "sources.buildroot.net" not in url:
                return url.rstrip("/") + "/" + download.get("source", "") if not url.endswith(".git") else url
    return ""


def build_dir_of(build_dir: str, name: str, version: str) -> str:
    exact = os.path.join(build_dir, f"{name}-{version}")
    if os.path.isdir(exact):
        return exact
    found = sorted(glob.glob(os.path.join(build_dir, f"{name}-*")))
    return found[0] if found else ""


PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Open source</title>
<style>
body{{margin:0;background:#121110;color:#EDE9E3;font:15px/1.5 system-ui,sans-serif}}
main{{max-width:880px;margin:0 auto;padding:32px 20px 64px}}
h1{{font-size:28px;margin:0 0 6px}}
p{{color:#A8A39A;margin:0 0 20px}}
table{{width:100%;border-collapse:collapse;table-layout:fixed}}
th:nth-child(1){{width:20%}}th:nth-child(2){{width:15%}}th:nth-child(3){{width:33%}}
th,td{{text-align:left;padding:8px 10px;border-top:1px solid #2A2824;vertical-align:top}}
th{{font:600 12px ui-monospace,monospace;letter-spacing:.1em;color:#8F8A82;text-transform:uppercase}}
td.v,td.l{{font-family:ui-monospace,monospace;font-size:13px;color:#CFCAC2}}
td{{overflow-wrap:anywhere}}
a{{color:#F5A524}}
</style>
</head>
<body>
<main>
<h1>Open source</h1>
<p>This system is built from free software: {count} packages, listed with their versions and licenses. Each
license links to its full text, as shipped with the package's source; the source of each package is at the
address given, and the changes made to it for this device are listed as patches.</p>
{own}
{pikvm}
<table>
<thead><tr><th>Package</th><th>Version</th><th>License</th><th>Source</th></tr></thead>
<tbody>
{rows}
</tbody>
</table>
</main>
</body>
</html>
"""


def own_notice(out_dir: str) -> str:
    """The system's own programs: their licence text ships with the page, with the Required Notice the
    licence asks for. Name and address come from config/brand.env (BRAND_NAME, BRAND_URL) and the text
    from LICENSES/ in the repository (OWN_LICENSE); without them the paragraph is left out."""
    name, url, text = os.environ.get("BRAND_NAME"), os.environ.get("BRAND_URL"), os.environ.get("OWN_LICENSE")
    if not (name and url and text and os.path.isfile(text)):
        return ""
    with open(text, "rb") as file:
        data = file.read()
    with open(os.path.join(out_dir, "licenses", "own.txt"), "wb") as file:
        file.write(data)
    return (f'<p>{html.escape(name)}\u2019s own programs (the front screen app, the extras service and pages, the '
            f'HDMI splitter controller and the boot scripts) are source-available under the '
            f'<a href="licenses/own.txt">PolyForm Shield License 1.0.0</a>; their source is at '
            f'<a href="{html.escape(url)}">{html.escape(url)}</a>.<br>'
            f'Required Notice: Copyright 2026 the {html.escape(name)} authors ({html.escape(url)})</p>')


def pikvm_notice(build_dir: str) -> str:
    """kvmd's copyright, as its start page shows it, with the warranty and licence notice GPLv3 section 5(d)
    asks the interface to show. The start page leaves the line out (web_brand.py) and links here instead.
    Read from kvmd's own web page in the build tree, so the years follow kvmd; not found stops the build."""
    pages = sorted(glob.glob(os.path.join(build_dir, "kvmd-*", "web", "index.html")))
    if not pages:
        return ""
    with open(pages[-1], encoding="utf-8") as file:
        m = re.search(r'<td class="copyright"[^>]*>Copyright &copy; ([0-9-]+) <a[^>]*>([^<]+)</a></td>', file.read())
    if not m:
        sys.exit(f"credits: kvmd's copyright line not found in {pages[-1]} (kvmd changed?)")
    years, author = m.groups()
    return (f'<p>The web interface and the KVM service are PiKVM\u2019s kvmd: Copyright &copy; {years} '
            f'{html.escape(author)}. It is free software under the GNU General Public License, version 3 or '
            f'later (its text is linked in the kvmd row below), and comes with ABSOLUTELY NO WARRANTY, to the '
            f'extent permitted by law. The source of kvmd and the changes made to it for this device are '
            f'listed in the same row.</p>')


def write_web(out_dir: str, rows: list[dict], pikvm: str = "") -> None:
    os.makedirs(os.path.join(out_dir, "licenses"), exist_ok=True)
    seen: dict[str, str] = {}
    lines = []
    for row in rows:
        links = []
        for path in row["files"]:
            with open(path, "rb") as file:
                data = file.read()
            digest = hashlib.sha256(data).hexdigest()[:16]
            if digest not in seen:  # the same text ships once (many packages carry the same GPL)
                seen[digest] = f"licenses/{digest}.txt"
                with open(os.path.join(out_dir, seen[digest]), "wb") as file:
                    file.write(data)
            links.append(f'<a href="{seen[digest]}">{html.escape(row["names"][path])}</a>')
        label = row["source"].rsplit("/", 1)[-1] if row["source"].endswith((".gz", ".xz", ".bz2", ".zip", ".tgz")) else row["source"]
        source = (f'<a href="{html.escape(row["source"])}">{html.escape(label)}</a>'
                  if row["source"] else "")
        if row["patches"]:
            source += f"<br>{row['patches']} patch{'es' if row['patches'] > 1 else ''} for this device"
        lines.append(
            f'<tr><td>{html.escape(row["name"])}</td><td class="v">{html.escape(row["version"])}</td>'
            f'<td class="l">{html.escape(row["licenses"])}<br>{" ".join(links)}</td><td class="s">{source}</td></tr>'
        )
    with open(os.path.join(out_dir, "index.html"), "w") as file:
        file.write(PAGE.format(count=len(rows), rows="\n".join(lines), own=own_notice(out_dir), pikvm=pikvm))


def main() -> None:
    (info_path, buildroot_version, kernel, build_dir, out_path, web_dir) = sys.argv[1:7]
    with open(info_path) as file:
        info = json.load(file)
    pkgs = {
        name: {"version": short_version(p.get("version") or ""), "license": short_license(p.get("licenses"))}
        for (name, p) in info.items()
        if p.get("type") == "target" and not p.get("virtual") and not ours(name, p)
    }
    pkgs["buildroot"] = {"version": buildroot_version, "license": "GPL-2.0+"}
    if "linux" in pkgs:
        pkgs["linux"]["version"] = kernel
    for (name, lic) in LICENSE.items():
        if name in pkgs:
            pkgs[name]["license"] = lic
    lines = []
    shown = {name for (name, _) in MAIN}
    for (name, title) in MAIN:
        if name in pkgs:
            lines.append(("1", title, pkgs[name]["version"], pkgs[name]["license"]))
    for name in sorted(set(pkgs) - shown):
        lines.append(("0", name, pkgs[name]["version"], pkgs[name]["license"]))
    with open(out_path, "w") as file:
        for line in lines:
            file.write("\t".join(field.replace("\t", " ") for field in line) + "\n")

    rows = []
    for name in sorted(pkgs, key=str.lower):
        p = info.get(name, {})
        directory = build_dir_of(build_dir, name, p.get("version") or "") if p else ""
        files = [os.path.join(directory, f) for f in p.get("license_files") or []] if directory else []
        if name == "buildroot" and os.environ.get("BUILDROOT_DIR"):
            (directory, files) = (os.environ["BUILDROOT_DIR"], [os.path.join(os.environ["BUILDROOT_DIR"], "COPYING")])
        rows.append({
            "name": name, "version": pkgs[name]["version"],
            "licenses": p.get("licenses") or pkgs[name]["license"],
            "files": [f for f in files if os.path.isfile(f)],
            "names": {f: os.path.relpath(f, directory or os.path.dirname(f)) for f in files},
            "source": source_of(p) if p else "https://buildroot.org",
            "patches": len(p.get("patches") or []),
        })
    write_web(web_dir, rows, pikvm_notice(build_dir) if "kvmd" in pkgs else "")


if __name__ == "__main__":
    main()
