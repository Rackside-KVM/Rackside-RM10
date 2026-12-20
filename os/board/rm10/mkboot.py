"""Boot image pieces for the RM10, without vendor files.

resource <dtb> <out> [<screens folder>]
                       Rockchip resource image (RSCE) holding rk-kernel.dtb, which the vendor U-Boot
                       reads. With the screens folder (board/rm10/uboot-screens), it also carries the
                       pictures that U-Boot shows, drawn by us (the PNGs there, turned into the 24-bit
                       BMPs U-Boot reads, in the panel's orientation): the start picture (logo.bmp, and
                       logo_kernel.bmp for Linux to take the screen over) and the ones for the hold of
                       the reset button.
cpio <dir> <out>       initramfs in the newc format, with /dev/console and fixed dates.
"""
import os
import struct
import sys
import zlib

BLOCK = 512


def png_rgb(path):
    """(width, height, rows of RGB bytes) of an 8-bit, non-interlaced RGB or RGBA PNG: what draw.py writes.
    Plain Python, so the build needs no imaging library."""
    data = open(path, "rb").read()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        sys.exit(f"{path}: not a PNG")
    at, idat, head = 8, bytearray(), None
    while at < len(data):
        (size,) = struct.unpack_from(">I", data, at)
        kind = data[at + 4:at + 8]
        body = data[at + 8:at + 8 + size]
        if kind == b"IHDR":
            head = struct.unpack(">IIBBBBB", body)
        elif kind == b"IDAT":
            idat += body
        at += 12 + size
    w, h, depth, color, _, _, interlace = head
    if depth != 8 or color not in (2, 6) or interlace:
        sys.exit(f"{path}: needs an 8-bit RGB or RGBA PNG without interlace")
    bpp = 3 if color == 2 else 4
    raw = zlib.decompress(bytes(idat))
    stride = w * bpp
    rows, prev, at = [], bytearray(stride), 0
    for _ in range(h):
        kind, line = raw[at], bytearray(raw[at + 1:at + 1 + stride])
        at += 1 + stride
        for i in range(stride):
            a = line[i - bpp] if i >= bpp else 0
            b = prev[i]
            c = prev[i - bpp] if i >= bpp else 0
            if kind == 1:
                line[i] = (line[i] + a) & 255
            elif kind == 2:
                line[i] = (line[i] + b) & 255
            elif kind == 3:
                line[i] = (line[i] + (a + b) // 2) & 255
            elif kind == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[i] = (line[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        prev = line
        rows.append(bytes(line) if bpp == 3 else bytes(v for k, v in enumerate(line) if k % 4 != 3))
    return w, h, rows


def bmp_for_panel(path, top_down=False):
    """The PNG (456x180, as read) as U-Boot draws it on this panel: turned a quarter (180x456), 24-bit,
    BGR, bottom-up rows (or top-down, a negative height in the header)."""
    w, h, rows = png_rgb(path)
    # Turned 90 degrees counter-clockwise: new row y holds old column (w - 1 - y), top to bottom.
    tw, th = h, w
    turned = []
    for y in range(th):
        col = w - 1 - y
        line = bytearray()
        for x in range(tw):
            r, g, b = rows[x][col * 3:col * 3 + 3]
            line += bytes((b, g, r))
        line += b"\0" * (-len(line) % 4)
        turned.append(bytes(line))
    pixels = b"".join(turned if top_down else reversed(turned))
    header = struct.pack("<2sIHHI", b"BM", 54 + len(pixels), 0, 0, 54)
    info = struct.pack("<IiiHHIIiiII", 40, tw, -th if top_down else th, 1, 24, 0, len(pixels), 2835, 2835, 0, 0)
    return header + info + pixels


def screens(folder):
    """The U-Boot screens: every PNG of the folder, under the name U-Boot looks for (.bmp)."""
    names = sorted(n for n in os.listdir(folder) if n.endswith(".png"))
    if not names:
        sys.exit(f"{folder}: no screens")
    out = []
    for n in names:
        if n == "logo.png":
            # The start picture goes in twice, as in the stock image: logo.bmp, which U-Boot shows, and
            # logo_kernel.bmp, which it hands to Linux. With that one Linux keeps the screen as U-Boot set
            # it up; without it Linux resets the panel and sets it up again with the display already
            # running from U-Boot, and the panel showed wrong colours. Both top-down, as the stock ones.
            logo = bmp_for_panel(os.path.join(folder, n), top_down=True)
            out += [("logo.bmp", logo), ("logo_kernel.bmp", logo)]
        else:
            out.append((n[:-4] + ".bmp", bmp_for_panel(os.path.join(folder, n))))
    return out


def resource(dtb_path, out_path, screens_folder=None):
    files = [("rk-kernel.dtb", open(dtb_path, "rb").read())]
    if screens_folder:
        files += screens(screens_folder)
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
