#!/usr/bin/env python3
"""Checks the folder of a release before it is signed: python3 -I scripts/verify-release.py <folder> <tag> <commit>

The folder comes from a job that handled the build's output, so it is not trusted. This reads no image and
runs no tool on it: it only lists the folder, hashes the files and parses manifest.json. It refuses unless:
- the folder holds exactly the four files of the release, all plain (no link, folder, or special file);
- the manifest has exactly the keys release-image.sh writes, its name is BRAND_NAME, its version is the tag's, its build is the
  start of <commit> (the one the tag was verified at), and its two file names are the expected ones;
- the size and SHA-256 the manifest gives for the image and the boot image are those of the files here.
The sources archive is not in the manifest, so it is only checked to be there and not empty.
"""
import hashlib
import json
import os
import re
import stat
import sys


def refuse(msg):
    sys.exit(f"refused: {msg}")


def brand(repo, key):
    with open(os.path.join(repo, "config", "brand.env"), encoding="utf-8") as f:
        m = re.search(rf'^{key}="([A-Za-z0-9 ._-]+)"$', f.read(), re.M)
    return m.group(1) if m else refuse(f"no {key} in config/brand.env")


def digest(path):
    h = hashlib.sha256()
    n = 0
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
            n += len(chunk)
    return n, h.hexdigest()


def main(folder, tag, commit):
    repo = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
    m = re.fullmatch(r"v([0-9]+\.[0-9]+\.[0-9]+)", tag)
    version = m.group(1) if m else refuse("the tag is not vX.Y.Z")
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        refuse("the commit is not a full SHA-1")
    base = f"{brand(repo, 'BRAND_FILE')}-{version}"
    image, boot, sources = f"{base}.squashfs", f"{base}-boot.img", f"{base}-sources.tar"

    if os.path.islink(folder) or not os.path.isdir(folder):
        refuse("the release folder is not a plain folder")
    found = {}
    for entry in os.scandir(folder):
        st = entry.stat(follow_symlinks=False)
        if not stat.S_ISREG(st.st_mode):
            refuse(f"a link, folder or special file in the release: {entry.name!r}")
        if st.st_nlink != 1:
            refuse(f"a hard link in the release: {entry.name!r}")
        found[entry.name] = st.st_size
    expected = {"manifest.json", image, boot, sources}
    if set(found) != expected:
        refuse(f"the release holds {sorted(map(repr, found))}, not exactly {sorted(expected)}")
    if found[sources] == 0:
        refuse("the sources archive is empty")

    with open(os.path.join(folder, "manifest.json"), encoding="utf-8") as f:
        man = json.load(f)
    keys = {"name", "version", "build", "image", "size", "sha256", "boot"}
    if not isinstance(man, dict) or set(man) != keys:
        refuse("manifest.json does not have exactly the keys the release has")
    if not isinstance(man["boot"], dict) or set(man["boot"]) != {"file", "size", "sha256"}:
        refuse("manifest.json boot does not have exactly file, size and sha256")
    if man["version"] != version:
        refuse(f"the manifest is for {man['version']!r}, the tag is {tag}")
    if not (isinstance(man["build"], str) and re.fullmatch(r"[0-9a-f]{7,40}", man["build"])
            and commit.startswith(man["build"])):
        refuse("the manifest build is not the start of the tag's commit")
    if man["name"] != brand(repo, "BRAND_NAME"):
        refuse("the manifest name is not BRAND_NAME")
    for what, entry, file in (("image", man, image), ("boot image", man["boot"], boot)):
        got = entry["image"] if entry is man else entry["file"]
        if got != file:
            refuse(f"the manifest names {got!r} for the {what}, not {file!r}")
        size, sha = entry["size"], entry["sha256"]
        if type(size) is not int or not (isinstance(sha, str) and re.fullmatch(r"[0-9a-f]{64}", sha)):
            refuse(f"the manifest size or SHA-256 of the {what} is malformed")
        real = digest(os.path.join(folder, file))
        if real != (size, sha):
            refuse(f"{file} is not what the manifest says (size {real[0]}, SHA-256 {real[1]})")
    print(f"verified: {tag} at {commit[:12]}, {len(expected)} files, manifest matches")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*sys.argv[1:])
