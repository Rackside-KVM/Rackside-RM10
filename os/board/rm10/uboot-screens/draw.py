"""Draws the screens the vendor's U-Boot shows on the front screen while the reset button is held, in place
of GL.iNet's own pictures: the same names and moments, our design (the front screen's colours and fonts),
English and Portuguese on each, no product name. A development tool: the PNGs it writes are committed,
and the build turns them into the BMPs U-Boot reads (mkboot.py resource).

Usage: python3 draw.py <fonts folder> [<out folder>]   (needs Pillow; the fonts are the image's own:
Inter, Space Grotesk and JetBrains Mono, as installed by os/package/font-*)

The hold, as U-Boot counts it: 3 s to web recovery, 5 s more to loader mode, 12 s more and it cancels.
"""
import os
import sys

from PIL import Image, ImageDraw, ImageFont

W, H = 456, 180
GROUND, CARD, EDGE, INK, SOFT, MUTED, DIM = 0x121110, 0x1B1A18, 0x2A2824, 0xEDE9E3, 0xCFCAC2, 0xA8A39A, 0x8F8A82
AMBER, ON_AMBER, GREEN, RED, OFF = 0xF5A524, 0x1A1305, 0x5BD68A, 0xFF8A7D, 0x3A3631
STEPS = [(0, 3), (3, 8), (8, 20)]  # hold, web recovery, loader: seconds from the press


def rgb(c):
    return (c >> 16 & 255, c >> 8 & 255, c & 255)


class Fonts:
    def __init__(self, folder):
        def f(name, size):
            for root, _, files in os.walk(folder):
                if name in files:
                    return ImageFont.truetype(os.path.join(root, name), size)
            sys.exit(f"{name} not found in {folder}")
        self.title = f("SpaceGrotesk-Bold.ttf", 22)
        self.big = f("SpaceGrotesk-Bold.ttf", 80)
        self.body = f("Inter-Regular.ttf", 15)
        self.body_m = f("Inter-Medium.ttf", 15)
        self.tag = f("JetBrainsMono-SemiBold.ttf", 13)
        self.side = f("JetBrainsMono-Medium.ttf", 14)
        self.small = f("JetBrainsMono-Medium.ttf", 11)
        self.mono = f("JetBrainsMono-Medium.ttf", 15)


def canvas():
    im = Image.new("RGB", (W, H), rgb(GROUND))
    return im, ImageDraw.Draw(im)


def tracked(d, xy, text, font, fill, track):
    """Text with letter spacing (the board's 0.12em on mono capitals); returns the width drawn."""
    x, y = xy
    for ch in text:
        d.text((x, y), ch, font=font, fill=fill)
        x += d.textlength(ch, font=font) + track
    return x - xy[0] - track


def head(d, fonts, text, color, side="RESET BUTTON"):
    """The top row of the reset board: an inverted tape tag on the left, the button on the right."""
    track = 13 * 0.12
    width = sum(d.textlength(c, font=fonts.tag) + track for c in text) - track
    d.rounded_rectangle((16, 12, 16 + width + 16, 12 + 20), radius=3, fill=rgb(color))
    tracked(d, (24, 14), text, fonts.tag, rgb(ON_AMBER), track)
    if side:
        sw = d.textlength(side, font=fonts.side)
        d.text((W - 16 - sw, 14), side, font=fonts.side, fill=rgb(MUTED))


def timeline(d, fonts, at, zone):
    """The hold from the press: three segments (hold, web recovery, loader) on the board's 6 px bar, the
    stage now in amber and filled up to where the hold is."""
    x0, x1, y = 16, W - 16, 150
    scale = (x1 - x0) / STEPS[-1][1]
    for k, (a, b) in enumerate(STEPS):
        left, right = x0 + a * scale + (2 if k else 0), x0 + b * scale - (2 if k < 2 else 0)
        d.rounded_rectangle((left, y, right, y + 6), radius=3, fill=rgb(OFF))
        upto = min(right, x0 + at * scale)
        if upto > left:
            d.rounded_rectangle((left, y, upto, y + 6), radius=3, fill=rgb(AMBER if k == zone else DIM))
    for name, k in (("HOLD", 0), ("WEB", 1), ("LOADER", 2)):
        a, b = STEPS[k]
        x = x0 + a * scale + (4 if k else 0)
        d.text((x, y + 11), name, font=fonts.small, fill=rgb(AMBER if k == zone else DIM))


def hold(fonts, tag_text, title, title_pt, line, line_pt, n, at, zone):
    im, d = canvas()
    head(d, fonts, tag_text, AMBER)
    d.text((16, 42), title, font=fonts.title, fill=rgb(INK))
    d.text((16, 70), title_pt, font=fonts.body_m, fill=rgb(SOFT))
    d.text((16, 96), line, font=fonts.body, fill=rgb(MUTED))
    d.text((16, 116), line_pt, font=fonts.body, fill=rgb(DIM))
    text = str(n)
    box = d.textbbox((0, 0), text, font=fonts.big)
    cx = W - 16 - 48
    d.text((cx - (box[2] - box[0]) / 2 - box[0], 36), text, font=fonts.big, fill=rgb(AMBER))
    timeline(d, fonts, at, zone)
    return im


def plain(fonts, color, tag_text, title, title_pt, line, line_pt, side="RESET BUTTON"):
    im, d = canvas()
    head(d, fonts, tag_text, color, side)
    d.text((16, 52), title, font=fonts.title, fill=rgb(INK))
    d.text((16, 82), title_pt, font=fonts.body_m, fill=rgb(SOFT))
    d.text((16, 122), line, font=fonts.body, fill=rgb(MUTED))
    d.text((16, 142), line_pt, font=fonts.body, fill=rgb(DIM))
    return im


def web_guide(fonts):
    im, d = canvas()
    head(d, fonts, "WEB RECOVERY", AMBER, "RECUPERAÇÃO PELA WEB")
    rows = (("1", "Cable to the KVM's LAN port", "Cabo na porta LAN do KVM", None),
            ("2", "Computer address", "Endereço do computador", "192.168.1.2"),
            ("3", "Open in the browser", "Abra no navegador", "http://192.168.1.1"))
    y = 42
    for num, en, pt, value in rows:
        d.rounded_rectangle((16, y + 1, 36, y + 21), radius=4, fill=rgb(CARD), outline=rgb(EDGE))
        box = d.textbbox((0, 0), num, font=fonts.tag)
        d.text((26 - (box[2] - box[0]) / 2, y + 4), num, font=fonts.tag, fill=rgb(AMBER))
        d.text((48, y), en, font=fonts.body_m, fill=rgb(INK))
        d.text((48, y + 18), pt, font=fonts.body, fill=rgb(DIM))
        if value:
            vw = d.textlength(value, font=fonts.mono)
            d.text((W - 16 - vw, y + 8), value, font=fonts.mono, fill=rgb(AMBER))
        y += 45
    return im


def loader_guide(fonts):
    return plain(fonts, AMBER, "LOADER MODE", "Ready for USB flashing", "Pronto para gravar pela USB",
                 "With rkdeveloptool on a computer. Power off to leave.",
                 "Com o rkdeveloptool num computador. Desligue para sair.", "MODO LOADER")


def screens(fonts):
    out = {}
    for n in (3, 2, 1):
        name = "uboot_keep_pressing" + ("" if n == 3 else f"_{n}s")
        out[name] = hold(fonts, "RECOVERY", "Keep holding", "Continue segurando",
                         f"Web recovery in {n} s", f"Recuperação pela web em {n} s", n, 3 - n, 0)
    for n in (5, 4, 3, 2, 1):
        name = "uboot_release_to_uboot" + ("_mode" if n == 5 else f"_{n}s")
        out[name] = hold(fonts, "RECOVERY", "Release for web recovery", "Solte para a recuperação pela web",
                         f"Loader mode in {n} s", f"Modo loader em {n} s", n, 3 + 5 - n, 1)
    for n in range(12, 0, -1):
        name = "uboot_release_to_loader" + ("_mode" if n == 12 else f"_{n}s")
        out[name] = hold(fonts, "RECOVERY", "Release for loader mode", "Solte para o modo loader",
                         f"Cancels in {n} s", f"Cancela em {n} s", n, 8 + 12 - n, 2)
    out["uboot_operation_canceled"] = plain(fonts, MUTED, "CANCELED", "Nothing changed", "Nada mudou",
                                            "Release to start the KVM.", "Solte para ligar o KVM.")
    out["uboot_guide"] = web_guide(fonts)
    out["uboot_loader_guide"] = loader_guide(fonts)
    out["resetting"] = plain(fonts, AMBER, "RESET", "Resetting…", "Redefinindo…",
                             "It restarts by itself.", "Ele reinicia sozinho.", "")
    out["upgrading"] = plain(fonts, AMBER, "INSTALLING", "Writing the system…", "Gravando o sistema…",
                             "Do not turn it off. It restarts by itself.", "Não desligue. Ele reinicia sozinho.",
                             "INSTALANDO")
    return out


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    fonts = Fonts(sys.argv[1])
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.dirname(os.path.abspath(__file__))
    for name, im in screens(fonts).items():
        im.save(os.path.join(out, name + ".png"), optimize=True)
    print(f"{len(screens(fonts))} screens in {out}")


if __name__ == "__main__":
    main()
