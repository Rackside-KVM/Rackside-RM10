#!/usr/bin/env python3
"""Lê e monta imagens update.img da Rockchip (um RKFW que contém um RKAF).

Formato, conferido byte a byte na imagem oficial do RM10:

  RKFW   cabeçalho de 0x66 bytes, depois o loader, depois o pacote RKAF.
         0x19: offset e tamanho do loader; 0x21: offset e tamanho do RKAF.
         0x29: b"ED25\\x01" quando o fabricante anexou uma assinatura Ed25519.
  RKAF   cabeçalho com a tabela de partes (112 bytes cada, a partir de 0x8c).
         As partes vêm em sequência, cada uma começando num múltiplo de 2048;
         o campo "padded" é o tamanho em setores de 2048. O campo em 0x04 é o
         fim da última parte, e o RKAF termina com um CRC32 da Rockchip
         (polinômio 0x04C10DB7, sem reflexão, início 0) em little-endian.
  Fim    opcionalmente 64 bytes de assinatura Ed25519, e por último o MD5, em
         32 caracteres hexadecimais, de tudo o que vem antes dele.

As imagens montadas aqui não levam assinatura: o campo ED25 sai zerado e o
arquivo termina no MD5, que é o formato padrão da Rockchip.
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
            raise SystemExit(f"{path}: não começa com RKFW")
        self.header = bytearray(d[:RKFW_HDR])
        self.loader_off, self.loader_len, self.rkaf_off, self.rkaf_len = struct.unpack_from("<IIII", d, 0x19)
        self.loader = d[self.loader_off:self.loader_off + self.loader_len]
        self.rkaf = d[self.rkaf_off:self.rkaf_off + self.rkaf_len]
        if self.rkaf[:4] != b"RKAF":
            raise SystemExit(f"{path}: RKAF não encontrado no offset {self.rkaf_off:#x}")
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
        raise SystemExit(f"parte {name!r} não existe; partes: {[p['name'] for p in self.parts]}")

    def check(self):
        """Confere CRC do RKAF e MD5 final; devolve a lista de problemas."""
        problems = []
        body, crc = self.rkaf[:-4], struct.unpack("<I", self.rkaf[-4:])[0]
        if struct.unpack_from("<I", self.rkaf, 4)[0] != len(body):
            problems.append("tamanho declarado do RKAF não bate com o conteúdo")
        if rkcrc(body) != crc:
            problems.append("CRC do RKAF não confere")
        end = self.rkaf_off + self.rkaf_len
        tail = len(self.raw) - end
        expected_tail = MD5_LEN + (SIG_LEN if self.signed else 0)
        if tail != expected_tail:
            problems.append(f"sobra depois do RKAF tem {tail} bytes, esperado {expected_tail}")
        md5 = self.raw[-MD5_LEN:].decode("ascii", "replace")
        if hashlib.md5(self.raw[:-MD5_LEN]).hexdigest() != md5:
            problems.append("MD5 final não confere")
        return problems


def cmd_info(a):
    img = Image(a.image)
    print(f"loader {img.loader_off:#x}+{img.loader_len:#x}  RKAF {img.rkaf_off:#x}+{img.rkaf_len:#x}  "
          f"assinatura do fabricante: {'sim' if img.signed else 'não'}")
    for p in img.parts:
        print(f"  {p['name']:12} pos={p['pos']:#010x} tam={p['size']:>10}  flash@{p['nand_addr']:#x}")
    problems = img.check()
    print("integridade:", "ok" if not problems else "; ".join(problems))
    return 1 if problems else 0


def cmd_extract(a):
    data = Image(a.image).part(a.part)
    with open(a.out, "wb") as f:
        f.write(data)
    return 0


def cmd_pack(a):
    base = Image(a.base)
    if base.check():
        raise SystemExit("imagem base não passa na conferência de integridade; nada foi montado")
    replace = {}
    for item in a.replace:
        name, _, path = item.partition("=")
        replace[name] = open(path, "rb").read()
    unknown = set(replace) - {p["name"] for p in base.parts}
    if unknown:
        raise SystemExit(f"partes desconhecidas: {sorted(unknown)}")

    first = min(p["pos"] for p in base.parts)
    rkaf = bytearray(base.rkaf[:first])
    for i, p in enumerate(base.parts):
        data = replace.get(p["name"], base.rkaf[p["pos"]:p["pos"] + p["size"]])
        if p["nand_size"] and len(data) > p["nand_size"] * 512:
            raise SystemExit(f"{p['name']}: {len(data)} bytes não cabem na partição de {p['nand_size'] * 512}")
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
    for p in base.parts:
        if p["name"] not in replace and built.part(p["name"]) != base.part(p["name"]):
            problems.append(f"{p['name']} mudou sem ter sido pedido")
    for name, data in replace.items():
        if built.part(name) != data:
            problems.append(f"{name} não ficou igual ao arquivo pedido")
    if problems:
        raise SystemExit("imagem montada com problema: " + "; ".join(problems))
    print(f"{a.out}: {len(out)} bytes, md5 {out[-MD5_LEN:].decode()}, trocadas: {', '.join(sorted(replace))}")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("info", help="mostra as partes e confere CRC e MD5")
    s.add_argument("image")
    s.set_defaults(fn=cmd_info)
    s = sub.add_parser("extract", help="grava uma parte num arquivo")
    s.add_argument("image")
    s.add_argument("part")
    s.add_argument("out")
    s.set_defaults(fn=cmd_extract)
    s = sub.add_parser("pack", help="monta uma imagem nova a partir de uma base, trocando partes")
    s.add_argument("--base", required=True)
    s.add_argument("--replace", action="append", default=[], metavar="PARTE=ARQUIVO")
    s.add_argument("--out", required=True)
    s.set_defaults(fn=cmd_pack)
    a = ap.parse_args()
    sys.exit(a.fn(a))


if __name__ == "__main__":
    main()
