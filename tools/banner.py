"""README banner: python tools/banner.py -> assets/banner-{dark,light}.svg

A type specimen drawn from the fonts themselves. Every letter, figure and label
is an outline taken from out/ (GitHub shows README images without web fonts),
set on the font's real vertical metrics.
"""
from pathlib import Path

from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "out"
W, H = 1600, 880
M = 64                                   # outer margin

THEMES = {
    "dark": dict(bg="#0f1114", ink="#e4e7eb", muted="#7d8691", line="#262b31", accent="#4cc5a4"),
    "light": dict(bg="#f6f7f9", ink="#15181d", muted="#59626e", line="#d9dee4", accent="#0d7a63"),
}


class Face:
    def __init__(self, path):
        self.font = TTFont(path)
        self.gs = self.font.getGlyphSet()
        self.cmap = self.font.getBestCmap()
        self.upm = self.font["head"].unitsPerEm
        self.adv = self.font["hmtx"][self.cmap[ord("n")]][0]

    def glyph(self, ch):
        return self.cmap.get(ord(ch), ".notdef")

    def path(self, text, x, y, size, track=0.0):
        """SVG path data for a line of text; (x, y) is the left end of the baseline."""
        s = size / self.upm
        pen = SVGPathPen(self.gs)
        dx = x
        for ch in text:
            g = self.glyph(ch)
            if ch != " ":
                self.gs[g].draw(TransformPen(pen, (s, 0, 0, -s, dx, y)))
            dx += self.font["hmtx"][g][0] * s + track * size
        return pen.getCommands()

    def points(self, text, x, y, size):
        """On-curve points of the outlines: the locus the name refers to."""
        s = size / self.upm
        out = []
        for i, ch in enumerate(text):
            if ch == " ":
                continue
            rec = DecomposingRecordingPen(self.gs)
            self.gs[self.glyph(ch)].draw(rec)
            for op, pts in rec.value:
                if op in ("moveTo", "lineTo"):
                    p = pts[0]
                elif op in ("curveTo", "qCurveTo"):
                    p = pts[-1]
                else:
                    continue
                if p is None:
                    continue
                out.append((x + i * self.adv * s + p[0] * s, y - p[1] * s))
        return out

    def ink_bottom(self, ch):
        bp = BoundsPen(self.gs)
        self.gs[self.glyph(ch)].draw(bp)
        return bp.bounds[1]


def build(theme):
    c = THEMES[theme]
    reg = Face(OUT / "sans" / "LocusMono-Regular.ttf")
    bold = Face(OUT / "sans" / "LocusMono-Bold.ttf")
    ital = Face(OUT / "sans" / "LocusMono-Italic.ttf")
    book = Face(OUT / "sans" / "LocusMono-Book.ttf")
    sq = Face(OUT / "square" / "LocusMonoSquare-Regular.ttf")
    cn = Face(OUT / "cn" / "LocusMonoCN-Regular.ttf")
    os2 = reg.font["OS/2"]
    cap, xh = os2.sCapHeight, os2.sxHeight
    asc = round(_top(reg, "l"))
    desc = round(reg.ink_bottom("p"))

    el = []
    def path(d, fill, **kw):
        extra = " ".join(f'{k.replace("_", "-")}="{v}"' for k, v in kw.items())
        el.append(f'<path d="{d}" fill="{fill}" {extra}/>')
    def rect(x, y, w, h, fill):
        el.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" fill="{fill}"/>')

    label = 19                                   # label size, px
    track = 0.16
    # ---- header row ----
    hy = M + 40
    path(reg.path("LOCUS MONO", M, hy, label, track), c["accent"])
    path(reg.path("TYPE SPECIMEN", 560, hy, label, track), c["muted"])
    t = "SIL OFL 1.1"
    path(reg.path(t, W - M - len(t) * (reg.adv / 1000 + track) * label + track * label, hy, label, track), c["muted"])
    rect(M, hy + 22, W - 2 * M, 3, c["accent"])

    # ---- the name on its metric grid ----
    name = "Locus Mono"
    size = (W - 2 * M - 300) / (len(name) * reg.adv / 1000)     # leave a column for labels
    s = size / 1000
    base = hy + 70 + asc * s + 30
    gx0 = M
    cell = reg.adv * s
    top, bot = base - asc * s - 30, base - desc * s + 34
    # cells: one column per character, the columns the monospace grid really has
    for i in range(len(name) + 1):
        rect(gx0 + i * cell, top, 1.2, bot - top, c["line"])
    lines = [("ASCENDER", asc), ("CAP HEIGHT", cap), ("X-HEIGHT", xh), ("BASELINE", 0), ("DESCENDER", desc)]
    for lab, v in lines:
        y = base - v * s
        rect(M, y, W - 2 * M, 1.2, c["line"] if v else c["muted"])
        t = f"{lab} {v}"
        tw = len(t) * (reg.adv / 1000 + track) * label - track * label
        dy = {"CAP HEIGHT": 22, "X-HEIGHT": 28}.get(lab, -9)   # cap is 40 units under the ascender
        path(reg.path(t, W - M - tw, y + dy, label, track), c["accent"])
    path(reg.path(name, gx0, base, size), c["ink"])

    # ---- the row of facts ----
    ry = bot + 52
    rect(M, ry - 26, W - 2 * M, 1.2, c["line"])
    colw = (W - 2 * M) / 4
    big = 104
    facts = [
        ("2", "FAMILIES", [(reg, "Oo0 "), (sq, "Oo0")], None),
        ("3", "WEIGHTS", [(reg, "Aa "), (book, "Aa "), (bold, "Aa")], None),
        ("6", "STYLES EACH", [(reg, "Aa "), (ital, "Aa "), (bold, "Aa")], None),
        ("2", "CELLS PER HANZI", [(cn, "汉字ab")], None),
    ]
    for k, (num, lab, samples, _) in enumerate(facts):
        x = M + k * colw + (24 if k else 0)
        if k:
            rect(M + k * colw, ry - 26, 1.2, 300, c["line"])
        path(reg.path(num, x, ry + big, big * 1.25), c["accent"])
        path(reg.path(lab, x, ry + big + 62, label, track), c["muted"])
        sx = x
        for face, t in samples:
            path(face.path(t, sx, ry + big + 132, 42), c["ink"])
            sx += sum(face.font["hmtx"][face.glyph(ch)][0] for ch in t) / 1000 * 42

    global H
    H = round(ry + big + 132 + 64)
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">'
           f'<rect width="{W}" height="{H}" fill="{c["bg"]}"/>' + "".join(el) + "</svg>")
    dst = ROOT / "assets" / f"banner-{theme}.svg"
    dst.parent.mkdir(exist_ok=True)
    dst.write_text(svg)
    print(dst, f"{len(svg) / 1024:.0f} KB")


def _top(face, ch):
    bp = BoundsPen(face.gs)
    face.gs[face.glyph(ch)].draw(bp)
    return bp.bounds[3]


if __name__ == "__main__":
    for th in THEMES:
        build(th)
