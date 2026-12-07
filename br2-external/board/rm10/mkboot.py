"""Boot image pieces for the RM10, without vendor files.

resource <dtb> <out>   Rockchip resource image (RSCE) holding only rk-kernel.dtb, which the
                       vendor U-Boot reads. The vendor's logos are left out.
cpio <dir> <out>       initramfs in the newc format, with /dev/console and fixed dates.
"""
import os
import struct
import sys

BLOCK = 512


def resource(dtb_path, out_path):
    dtb = open(dtb_path, "rb").read()
    header = bytearray(BLOCK)
    # magic, partition version, table version, header size, table offset, entry size (blocks), count
    struct.pack_into("<4sHHBBBxI", header, 0, b"RSCE", 0, 0, 1, 1, 1, 1)
    entry = bytearray(BLOCK)
    struct.pack_into("<4s", entry, 0, b"ENTR")
    entry[4:4 + len(b"rk-kernel.dtb")] = b"rk-kernel.dtb"
    struct.pack_into("<II", entry, 260, 2, len(dtb))
    data = bytes(header) + bytes(entry) + dtb
    data += b"\0" * (-len(data) % BLOCK)
    open(out_path, "wb").write(data)


def cpio(src, out_path):
    entries = []  # (name, mode, rdev_major, rdev_minor, data)
    for d in ("dev", "proc", "sys", "userdata", "lower", "rw", "newroot"):
        entries.append((d, 0o040755, 0, 0, b""))
    entries.append(("dev/console", 0o020600, 5, 1, b""))
    for root, dirs, files in os.walk(src):
        dirs.sort()
        rel = os.path.relpath(root, src)
        for f in sorted(files):
            p = os.path.join(root, f)
            name = f if rel == "." else os.path.join(rel, f)
            mode = 0o100755 if os.access(p, os.X_OK) else 0o100644
            entries.append((name, mode, 0, 0, open(p, "rb").read()))
    out = bytearray()
    ino = 1
    for name, mode, rmaj, rmin, data in entries + [("TRAILER!!!", 0, 0, 0, b"")]:
        nb = name.encode() + b"\0"
        out += b"070701" + b"".join(b"%08X" % v for v in (
            ino, mode, 0, 0, 1, 0, len(data), 0, 0, rmaj, rmin, len(nb), 0))
        out += nb
        out += b"\0" * (-len(out) % 4)
        out += data
        out += b"\0" * (-len(out) % 4)
        ino += 1
    open(out_path, "wb").write(bytes(out))


if __name__ == "__main__":
    cmd, a, b = sys.argv[1:4]
    {"resource": resource, "cpio": cpio}[cmd](a, b)
