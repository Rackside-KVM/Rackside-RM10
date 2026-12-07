import sys, struct
src, dtb, out = sys.argv[1:4]
d = bytearray(open(src, "rb").read()); new = open(dtb, "rb").read()
hs, es = d[8], d[10]; n = struct.unpack_from("<I", d, 12)[0]
for i in range(n):
    o = (hs + i * es) * 512
    if d[o+4:o+260].split(b"\0")[0] == b"rk-kernel.dtb":
        d += b"\0" * (-len(d) % 512); blk = len(d) // 512; d += new; d += b"\0" * (-len(d) % 512)
        struct.pack_into("<II", d, o + 260, blk, len(new)); open(out, "wb").write(d); print("rk-kernel.dtb ->", blk * 512, len(new)); break
else: sys.exit("rk-kernel.dtb not found")
