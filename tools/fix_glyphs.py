"""Glyph fixes applied to the Iosevka output: python tools/fix_glyphs.py out/sans/*.ttf

U+23BF ⎿  Claude Code draws its tool-result tree with it ("  ⎿  Read 218 lines").
          Iosevka draws it as a bracket piece spanning the whole line (-320..1000),
          so it towers over the text and its foot sits far below the baseline.
          Most monospaced fonts lack it and macOS falls back to Apple Symbols,
          a small corner standing on the baseline: that is the shape people know.
          Redrawn here: a stem from cap height to the baseline and a foot on the
          baseline running towards the text, in the light box-drawing stroke.

j          Iosevka's j leans left: its top serif is short and its stem sits left of
          where the hook leaves room, so text after j looks gappy ("jo", "json").
          As in JetBrains Mono, the top serif now reaches as far left as the hook,
          and the stem, the dot and any marks move right by J_STEM_SHIFT; the hook
          tip stays put. Applied to the dotless j that j, ĵ, ǰ and ј are built from.
"""
import math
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


J_STEM_SHIFT = 35


def fix_j(font):
    glyf = font["glyf"]
    cmap = font.getBestCmap()
    name = cmap.get(0x237)                     # ȷ dotless j
    if not name or glyf[name].isComposite():
        return False
    g = glyf[name]
    pts = list(g.coordinates)
    hook_x = min(x for x, y in pts)            # vertical end of the hook, below the baseline
    top = max(y for x, y in pts)
    serif_x = min(x for x, y in pts if y == top)
    hook = [i for i, (x, y) in enumerate(pts) if x == hook_x and y < 0]
    serif = [i for i, (x, y) in enumerate(pts) if x == serif_x and y > 0]
    if len(hook) != 2 or len(serif) != 2:
        raise SystemExit(f"j: unexpected outline in {font.reader.file.name}")
    # slant from the stem's right edge (top-right point to the next point down);
    # the serif tip goes where the hook tip is, measured along that slant
    i = max((i for i, (x, y) in enumerate(pts) if y == top), key=lambda i: pts[i][0])
    (x0, y0), (x1, y1) = pts[i], pts[i + 1]
    slant = (x0 - x1) / (y0 - y1)
    mid = lambda ix: sum(pts[k][1] for k in ix) / 2
    target = hook_x + (mid(serif) - mid(hook)) * slant
    if abs(serif_x - target) < 1:
        return False                           # already done
    for i, (x, y) in enumerate(pts):
        if i in serif:
            pts[i] = (round(target), y)
        elif i not in hook:
            pts[i] = (x + J_STEM_SHIFT, y)
    g.coordinates = type(g.coordinates)(pts)
    g.recalcBounds(glyf)
    font["hmtx"][name] = (font["hmtx"][name][0], g.xMin)
    for n in glyf.keys():
        c = glyf[n]
        if c.isComposite() and any(k.glyphName == name for k in c.components):
            for k in c.components:
                if k.glyphName != name:
                    k.x += J_STEM_SHIFT
            c.recalcBounds(glyf)
            font["hmtx"][n] = (font["hmtx"][n][0], c.xMin)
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
        done = [n for n, fix in (("⎿", fix_corner), ("j", fix_j)) if fix(font)]
        if done:
            clear_overlap_flags(font)
            font.save(path)
            print(path, " ".join(done), "fixed")


if __name__ == "__main__":
    main()
