"""Assets for the hisea.me/locus-mono page: python tools/web_assets.py <site root>

Writes into the site:
  public/fonts/locus-mono/*.woff2      subsets: Latin + symbols for both families
                                        (the type tester), CN with only the
                                        hanzi the page itself uses
  src/data/locus-mono.json             metrics, the hero's outlines and points
                                        for both families, and the glyph table
"""
import json
import re
import sys
from pathlib import Path

from fontTools import subset
from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "out"
LATIN = (
    [(0x20, 0x7E), (0xA0, 0x17F), (0x370, 0x3FF), (0x400, 0x45F), (0x2000, 0x206F),
     (0x2190, 0x21FF), (0x2200, 0x22FF), (0x2300, 0x23FF), (0x2500, 0x259F),
     (0x25A0, 0x25FF), (0x2600, 0x26FF), (0x2700, 0x27BF), (0x2800, 0x28FF)]
)
FACES = {
    "LocusMono": ("sans", ["Regular", "Book", "Bold", "Italic", "BoldItalic"]),
    "LocusMonoSquare": ("square", ["Regular", "Book", "Bold", "Italic", "BoldItalic"]),
}
HERO = "Locus Mono"


def latin_unicodes():
    return [u for a, b in LATIN for u in range(a, b + 1)]


def woff2(src, dst, unicodes):
    o = subset.Options()
    o.flavor = "woff2"
    o.layout_features = ["calt", "liga", "kern", "ccmp", "locl", "mark", "mkmk"]   # no cv/ss alternates
    o.name_IDs = ["*"]
    o.notdef_outline = True
    s = subset.Subsetter(o)
    f = TTFont(src)
    s.populate(unicodes=unicodes)
    s.subset(f)
    f.flavor = "woff2"
    f.save(dst)
    return dst.stat().st_size


def outline(font, text):
    gs, cm = font.getGlyphSet(), font.getBestCmap()
    adv = font["hmtx"][cm[ord("n")]][0]
    glyphs = []
    for i, ch in enumerate(text):
        if ch == " ":
            continue
        name = cm[ord(ch)]
        pen = SVGPathPen(gs)
        gs[name].draw(pen)
        rec = DecomposingRecordingPen(gs)
        gs[name].draw(rec)
        on, off = [], []
        for op, pts in rec.value:
            if op in ("moveTo", "lineTo"):
                on.append(pts[0])
            elif op in ("curveTo", "qCurveTo"):
                off.extend(p for p in pts[:-1] if p)
                if pts[-1]:
                    on.append(pts[-1])
        glyphs.append(dict(x=i * adv, d=pen.getCommands(),
                           on=[[round(x), round(y)] for x, y in on],
                           off=[[round(x), round(y)] for x, y in off]))
    return dict(advance=adv, glyphs=glyphs)


def metrics(font):
    gs, cm = font.getGlyphSet(), font.getBestCmap()
    def ink(ch, i):
        bp = BoundsPen(gs)
        gs[cm[ord(ch)]].draw(bp)
        return round(bp.bounds[i])
    o = font["OS/2"]
    return dict(upm=font["head"].unitsPerEm, advance=font["hmtx"][cm[ord("n")]][0],
                ascender=ink("l", 3), cap=o.sCapHeight, xheight=o.sxHeight,
                descender=ink("p", 1), glyphs=len(font.getGlyphOrder()),
                version=font["name"].getDebugName(5).split()[1].split(";")[0])


def glyph_table(font):
    gs, cm = font.getGlyphSet(), font.getBestCmap()
    out = []
    for u in range(0x21, 0x7F):
        pen = SVGPathPen(gs)
        gs[cm[u]].draw(pen)
        out.append(dict(u=u, d=pen.getCommands()))
    return out


def main():
    site = Path(sys.argv[1]).resolve()
    fonts = site / "public" / "fonts" / "locus-mono"
    fonts.mkdir(parents=True, exist_ok=True)
    for old in fonts.glob("*.woff2"):
        old.unlink()
    total = 0
    for fam, (d, styles) in FACES.items():
        for st in styles:
            total += woff2(OUT / d / f"{fam}-{st}.ttf", fonts / f"{fam}-{st}.woff2", latin_unicodes())
    # CN: only the hanzi and CJK punctuation the page's own text uses
    page = (site / "src" / "components" / "LocusMonoPage.astro").read_text()
    cjk = sorted({ord(c) for c in page if ord(c) >= 0x2E80})
    for st in ("Regular", "Bold"):
        total += woff2(OUT / "cn" / f"LocusMonoCN-{st}.ttf", fonts / f"LocusMonoCN-{st}.woff2", cjk)
    reg = TTFont(OUT / "sans" / "LocusMono-Regular.ttf")
    sq = TTFont(OUT / "square" / "LocusMonoSquare-Regular.ttf")
    data = dict(
        metrics=metrics(reg),
        hero={"locus": outline(reg, HERO), "square": outline(sq, HERO)},
        glyphs={"locus": glyph_table(reg), "square": glyph_table(sq)},
    )
    dst = site / "src" / "data" / "locus-mono.json"
    dst.parent.mkdir(exist_ok=True)
    dst.write_text(json.dumps(data, separators=(",", ":")))
    print(f"fonts {total / 1024:.0f} KB, {len(cjk)} CJK chars; data {dst.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
