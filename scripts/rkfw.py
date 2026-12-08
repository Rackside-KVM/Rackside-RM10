#!/usr/bin/env python3
"""Reads and builds Rockchip update.img images (an RKFW that contains an RKAF).

Format, checked byte by byte against the official RM10 image:

  RKFW   0x66-byte header, then the loader, then the RKAF package.
         0x19: offset and size of the loader; 0x21: offset and size of the RKAF.
         0x29: b"ED25\\x01" when the vendor attached an Ed25519 signature.
  RKAF   header with the parts table (112 bytes each, starting at 0x8c).
         The parts follow in sequence, each starting at a multiple of 2048;
         the "padded" field is the size in 2048-byte sectors. The field at
         0x04 is the end of the last part, and the RKAF ends with a Rockchip
         CRC32 (polynomial 0x04C10DB7, no reflection, initial value 0) in
         little-endian.
  End    optionally a 64-byte Ed25519 signature, and last the MD5, as 32
         hexadecimal characters, of everything that comes before it.

Images built here carry no signature: the ED25 field is zeroed and the file
ends with the MD5, which is the standard Rockchip format.
"""
import argparse
import hashlib
import struct
import sys

RKFW_HDR = 0x66
RKAF_TABLE = 0x8C
ENTRY = 112
SECTOR = 2048
SIG_FLAG_AT, SIG_FLAG = 0x29, b"ED25\x01"
SIG_LEN, MD5_LEN = 64, 32


def _rkcrc_table():
    table = []
    for i in range(256):
        c = i << 24
        for _ in range(8):
            c = ((c << 1) ^ 0x04C10DB7) & 0xFFFFFFFF if c & 0x80000000 else (c << 1) & 0xFFFFFFFF
        table.append(c)
    return table


_TABLE = _rkcrc_table()


def rkcrc(data):
    crc, table = 0, _TABLE
    for b in data:
        crc = ((crc << 8) & 0xFFFFFFFF) ^ table[((crc >> 24) ^ b) & 0xFF]
    return crc


def _cstr(b):
    return b.split(b"\0")[0].decode("latin1")


class Image:
    def __init__(self, path):
        self.raw = open(path, "rb").read()
        d = self.raw
        if d[:4] != b"RKFW":
            raise SystemExit(f"{path}: does not start with RKFW")
        self.header = bytearray(d[:RKFW_HDR])
        self.loader_off, self.loader_len, self.rkaf_off, self.rkaf_len = struct.unpack_from("<IIII", d, 0x19)
        self.loader = d[self.loader_off:self.loader_off + self.loader_len]
        self.rkaf = d[self.rkaf_off:self.rkaf_off + self.rkaf_len]
        if self.rkaf[:4] != b"RKAF":
            raise SystemExit(f"{path}: RKAF not found at offset {self.rkaf_off:#x}")
        self.signed = bytes(self.header[SIG_FLAG_AT:SIG_FLAG_AT + 5]) == SIG_FLAG
        n = struct.unpack_from("<I", self.rkaf, 0x88)[0]
        self.parts = []
        for i in range(n):
            e = self.rkaf[RKAF_TABLE + i * ENTRY:RKAF_TABLE + (i + 1) * ENTRY]
            nand_size, pos, nand_addr, padded, size = struct.unpack_from("<IIIII", e, 92)
            self.parts.append({"name": _cstr(e[:32]), "file": _cstr(e[32:92]), "pos": pos, "size": size,
                               "padded": padded, "nand_size": nand_size, "nand_addr": nand_addr})

    def part(self, name):
        for p in self.parts:
            if p["name"] == name:
                return self.rkaf[p["pos"]:p["pos"] + p["size"]]
        raise SystemExit(f"part {name!r} does not exist; parts: {[p['name'] for p in self.parts]}")

    def check(self):
        """Checks the RKAF CRC and the final MD5; returns the list of problems."""
        problems = []
        body, crc = self.rkaf[:-4], struct.unpack("<I", self.rkaf[-4:])[0]
        if struct.unpack_from("<I", self.rkaf, 4)[0] != len(body):
            problems.append("declared RKAF size does not match the content")
        if rkcrc(body) != crc:
            problems.append("RKAF CRC does not match")
        end = self.rkaf_off + self.rkaf_len
        tail = len(self.raw) - end
        expected_tail = MD5_LEN + (SIG_LEN if self.signed else 0)
        if tail != expected_tail:
            problems.append(f"trailer after the RKAF has {tail} bytes, expected {expected_tail}")
        md5 = self.raw[-MD5_LEN:].decode("ascii", "replace")
        if hashlib.md5(self.raw[:-MD5_LEN]).hexdigest() != md5:
            problems.append("final MD5 does not match")
        return problems


def cmd_info(a):
    img = Image(a.image)
    print(f"loader {img.loader_off:#x}+{img.loader_len:#x}  RKAF {img.rkaf_off:#x}+{img.rkaf_len:#x}  "
          f"vendor signature: {'yes' if img.signed else 'no'}")
    for p in img.parts:
        print(f"  {p['name']:12} pos={p['pos']:#010x} size={p['size']:>10}  flash@{p['nand_addr']:#x}")
    problems = img.check()
    print("integrity:", "ok" if not problems else "; ".join(problems))
    return 1 if problems else 0


def cmd_extract(a):
    data = Image(a.image).part(a.part)
    with open(a.out, "wb") as f:
        f.write(data)
    return 0


def cmd_pack(a):
    base = Image(a.base)
    if base.check():
        raise SystemExit("base image fails the integrity check; nothing was built")
    replace = {}
    for item in a.replace:
        name, _, path = item.partition("=")
        replace[name] = open(path, "rb").read()
    drop = set(a.drop)
    unknown = (set(replace) | drop) - {p["name"] for p in base.parts}
    if unknown:
        raise SystemExit(f"unknown parts: {sorted(unknown)}")
    if drop & set(replace):
        raise SystemExit(f"parts both replaced and dropped: {sorted(drop & set(replace))}")
    parts = [p for p in base.parts if p["name"] not in drop]
    # package-file lists the parts by name: a dropped part leaves the list too.
    if drop and "package-file" not in replace and any(p["name"] == "package-file" for p in parts):
        lines = base.part("package-file").decode("ascii").split("\n")
        replace["package-file"] = "\n".join(
            l for l in lines if not l.split() or l.split()[0] not in drop).encode("ascii")

    # The parts table is rebuilt: the kept entries in order, the freed ones zeroed.
    first = min(p["pos"] for p in base.parts)
    rkaf = bytearray(base.rkaf[:first])
    rkaf[RKAF_TABLE:RKAF_TABLE + len(base.parts) * ENTRY] = bytes(len(base.parts) * ENTRY)
    for i, p in enumerate(parts):
        j = base.parts.index(p)
        rkaf[RKAF_TABLE + i * ENTRY:RKAF_TABLE + (i + 1) * ENTRY] = \
            base.rkaf[RKAF_TABLE + j * ENTRY:RKAF_TABLE + (j + 1) * ENTRY]
    struct.pack_into("<I", rkaf, 0x88, len(parts))
    for i, p in enumerate(parts):
        data = replace.get(p["name"], base.rkaf[p["pos"]:p["pos"] + p["size"]])
        if p["nand_size"] and len(data) > p["nand_size"] * 512:
            raise SystemExit(f"{p['name']}: {len(data)} bytes do not fit in the partition of {p['nand_size'] * 512}")
        pos = len(rkaf)
        assert pos % SECTOR == 0
        padded = -(-len(data) // SECTOR)
        rkaf += data + bytes(padded * SECTOR - len(data))
        struct.pack_into("<IIIII", rkaf, RKAF_TABLE + i * ENTRY + 92,
                         p["nand_size"], pos, p["nand_addr"], padded, len(data))
    struct.pack_into("<I", rkaf, 4, len(rkaf))
    rkaf += struct.pack("<I", rkcrc(rkaf))

    header = bytearray(base.header)
    struct.pack_into("<I", header, 0x25, len(rkaf))
    header[SIG_FLAG_AT:SIG_FLAG_AT + 5] = bytes(5)
    body = bytes(header) + base.loader + bytes(rkaf)
    assert len(header) + len(base.loader) == base.rkaf_off
    out = body + hashlib.md5(body).hexdigest().encode("ascii")
    with open(a.out, "wb") as f:
        f.write(out)

    built = Image(a.out)
    problems = built.check()
    if [p["name"] for p in built.parts] != [p["name"] for p in parts]:
        problems.append("the parts table is not the expected one")
    for p in parts:
        if p["name"] not in replace and built.part(p["name"]) != base.part(p["name"]):
            problems.append(f"{p['name']} changed without being requested")
    for name, data in replace.items():
        if built.part(name) != data:
            problems.append(f"{name} does not match the requested file")
    if problems:
        raise SystemExit("built image has problems: " + "; ".join(problems))
    print(f"{a.out}: {len(out)} bytes, md5 {out[-MD5_LEN:].decode()}, replaced: {', '.join(sorted(replace))}"
          + (f", dropped: {', '.join(sorted(drop))}" if drop else ""))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("info", help="show the parts and check CRC and MD5")
    s.add_argument("image")
    s.set_defaults(fn=cmd_info)
    s = sub.add_parser("extract", help="write a part to a file")
    s.add_argument("image")
    s.add_argument("part")
    s.add_argument("out")
    s.set_defaults(fn=cmd_extract)
    s = sub.add_parser("pack", help="build a new image from a base, replacing parts")
    s.add_argument("--base", required=True)
    s.add_argument("--replace", action="append", default=[], metavar="PART=FILE")
    s.add_argument("--drop", action="append", default=[], metavar="PART", help="leave a part out of the package")
    s.add_argument("--out", required=True)
    s.set_defaults(fn=cmd_pack)
    a = ap.parse_args()
    sys.exit(a.fn(a))


if __name__ == "__main__":
    main()
