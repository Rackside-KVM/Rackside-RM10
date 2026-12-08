"""Boot image pieces for the RM10, without vendor files.

resource <dtb> <out> [<vendor boot.img>]
                       Rockchip resource image (RSCE) holding rk-kernel.dtb, which the vendor U-Boot
                       reads. With the vendor's boot image (OEM layer), it also carries the U-Boot's own
                       screens from it (uboot_*.bmp, resetting.bmp, upgrading.bmp: the recovery
                       button's guide); the vendor's logos are left out.
cpio <dir> <out>       initramfs in the newc format, with /dev/console and fixed dates.
"""
import os
import struct
import sys

BLOCK = 512


def vendor_screens(boot_img):
    """The U-Boot's screens from the resource inside the vendor's boot image, in their order."""
    data = open(boot_img, "rb").read()
    at = data.find(b"RSCE")
    while at >= 0:
        _, _, _, size, table, entry_blocks, count = struct.unpack_from("<4sHHBBBxI", data, at)
        if (size, table, entry_blocks) == (1, 1, 1) and data[at + BLOCK:at + BLOCK + 4] == b"ENTR":
            break
        at = data.find(b"RSCE", at + 1)
    if at < 0:
        sys.exit(f"{boot_img}: no resource image")
    out = []
    for k in range(count):
        e = at + (1 + k) * BLOCK
        name = data[e + 4:e + 260].split(b"\0")[0].decode()
        block, size = struct.unpack_from("<II", data, e + 260)
        if (name.startswith("uboot_") and name.endswith(".bmp")) or name in ("resetting.bmp", "upgrading.bmp"):
            out.append((name, data[at + block * BLOCK:at + block * BLOCK + size]))
    if not out:
        sys.exit(f"{boot_img}: no U-Boot screens in its resource")
    return out


def resource(dtb_path, out_path, vendor_boot=None):
    files = [("rk-kernel.dtb", open(dtb_path, "rb").read())]
    if vendor_boot:
        files += vendor_screens(vendor_boot)
    header = bytearray(BLOCK)
    # magic, partition version, table version, header size, table offset, entry size (blocks), count
    struct.pack_into("<4sHHBBBxI", header, 0, b"RSCE", 0, 0, 1, 1, 1, len(files))
    table = bytearray()
    body = bytearray()
    first = 1 + len(files)
    for name, blob in files:
        entry = bytearray(BLOCK)
        struct.pack_into("<4s", entry, 0, b"ENTR")
        entry[4:4 + len(name)] = name.encode()
        struct.pack_into("<II", entry, 260, first + len(body) // BLOCK, len(blob))
        table += entry
        body += blob + b"\0" * (-len(blob) % BLOCK)
    open(out_path, "wb").write(bytes(header) + bytes(table) + bytes(body))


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
    cmd, *args = sys.argv[1:]
    {"resource": resource, "cpio": cpio}[cmd](*args)
