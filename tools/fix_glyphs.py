"""Glyph fixes applied to the Iosevka output: python tools/fix_glyphs.py out/sans/*.ttf

U+23BF ⎿  Claude Code draws its tool-result tree with it ("  ⎿  Read 218 lines").
          Iosevka draws it as a bracket piece spanning the whole line (-320..1000),
          so it towers over the text and its foot sits far below the baseline.
          Most monospaced fonts lack it and macOS falls back to Apple Symbols,
          a small corner standing on the baseline: that is the shape people know.
          Redrawn here: a stem from cap height to the baseline and a foot on the
          baseline running towards the text, in the light box-drawing stroke.
"""
import sys

from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont


def rect(pen, x0, y0, x1, y1):
    pen.moveTo((x0, y0))
    pen.lineTo((x0, y1))
    pen.lineTo((x1, y1))
    pen.lineTo((x1, y0))
    pen.closePath()


def fix_corner(font):
    cmap, gs = font.getBestCmap(), font.getGlyphSet()
    name = cmap.get(0x23BF)
    if not name:
        return False
    w = font["hmtx"][name][0]
    bp = BoundsPen(gs)
    gs[cmap[0x2502]].draw(bp)                  # │: the light stroke weight
    t = round((bp.bounds[2] - bp.bounds[0]) * 0.7)   # thinner than │, so it never reads as L
    cap = font["OS/2"].sCapHeight
    x0 = round(w * 0.24)
    pen = TTGlyphPen(None)
    rect(pen, x0, 0, x0 + t, round(cap * 0.8))   # stem, below cap height
    rect(pen, x0 + t, 0, round(w * 0.98), t)   # foot (no overlap with the stem)
    g = pen.glyph()
    font["glyf"][name] = g
    g.recalcBounds(font["glyf"])
    font["hmtx"][name] = (w, g.xMin)
    return True


def clear_overlap_flags(font):
    """fontTools expands repeated flags and copies OVERLAP_SIMPLE (0x40) onto every
    point; OTS (browsers) rejects that. Keep it on the first point only."""
    glyf = font["glyf"]
    for name in glyf.keys():
        g = glyf[name]
        if getattr(g, "numberOfContours", 0) > 0:
            for i in range(1, len(g.flags)):
                g.flags[i] &= ~0x40


def main():
    for path in sys.argv[1:]:
        font = TTFont(path)
        if fix_corner(font):
            clear_overlap_flags(font)
            font.save(path)
            print(path, "⎿ redrawn")


if __name__ == "__main__":
    main()
