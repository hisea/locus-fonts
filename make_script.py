"""Locus Mono Script: a book-like sans upright + a sans-serif cursive italic.

Upright and base italic come from the Iosevka plan LocusMonoScript
(out/scriptbase/). In the italics, lowercase a-z is replaced by cursive
glyphs drawn with build.py. Cell width, x-height, ascender, descender,
stem weight, margins and slant are measured from the base fonts so the
cursive always lines up with the upright.
"""
import math
from pathlib import Path

from fontTools.pens.boundsPen import BoundsPen
from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont
from shapely import affinity

import build as B
import engine as E

ROOT = Path(__file__).parent
BASE = ROOT / "out" / "scriptbase"
OUT = ROOT / "out" / "script"
WEIGHTS = ["Regular", "Book"]
BEZIER = True          # smooth, modulated outlines from engine.py
# stroke modulation: nib contrast/angle, thinning where curves leave stems, ink swell at ends
MOD = dict(contrast=1.3, nib_angle=22, join_thin=0.6, join_ramp=1.6, ink=1.1)   # "medium"
# upright a-z redrawn with the same engine (typewriter modulation); None keeps Iosevka's
UPRIGHT = dict(cap="square", contrast=1.4, nib_angle=12, join_thin=0.5, join_ramp=1.8, ink=1.0)


def bounds(font, ch):
    gs, cm = font.getGlyphSet(), font.getBestCmap()
    bp = BoundsPen(gs)
    gs[cm[ord(ch)]].draw(bp)
    return bp.bounds


def stem_width(path, upm, asc):
    """Rasterize 'n' at 1px/unit and measure its left stem at y=200."""
    f = ImageFont.truetype(str(path), upm)
    img = Image.new("L", (upm, int(upm * 1.6)), 0)
    ImageDraw.Draw(img).text((0, 0), "n", fill=255, font=f)
    row, run = asc - 200, 0
    for x in range(upm):
        if img.getpixel((x, row)) > 127:
            run += 1
        elif run:
            return run
    return run


def measure(upright_path, italic_path):
    up, it = TTFont(upright_path), TTFont(italic_path)
    upm = up["head"].unitsPerEm
    width = up["hmtx"][up.getBestCmap()[ord("n")]][0]
    xh = round(bounds(up, "x")[3])
    asc = round(bounds(up, "l")[3])
    dsc = round(bounds(up, "p")[1])
    cap = round(bounds(up, "H")[3])
    margin = round(bounds(up, "n")[0])
    stem = stem_width(upright_path, upm, up["hhea"].ascent)
    # slant and shear centre from the H bounds (straight stems, no overshoot)
    ub, ib = bounds(up, "H"), bounds(it, "H")
    tan = ((ib[2] - ib[0]) - (ub[2] - ub[0])) / (ub[3] - ub[1])
    slant = math.degrees(math.atan(tan))
    shift = (ib[0] + ib[2]) / 2 - (ub[0] + ub[2]) / 2
    y0 = (ub[1] + ub[3]) / 2 - shift / tan
    return dict(width=width, xh=xh, asc=asc, dsc=dsc, cap=cap, margin=margin,
                stem=stem, slant=slant, origin=(width / 2, y0))


def cursive_geoms(M):
    B.W, B.CAP, B.ASC, B.DSC = M["width"], M["cap"], M["asc"], M["dsc"]
    S = B.Style(kind="Script", style="Italic", w=M["stem"], m=M["margin"],
                xh=M["xh"], n=2.3, os=8, serif=False, cursive=True, slant=0, zero="dot",
                ell="tail", term="plain", close=0, a_single=True, cap="round",
                join="round", round_dots=True, only_lower=True, alts=True, flourish=True,
                **MOD)
    if BEZIER:
        E.install(B)
    return B.build(S)


def upright_geoms(M):
    B.W, B.CAP, B.ASC, B.DSC = M["width"], M["cap"], M["asc"], M["dsc"]
    mod = dict(UPRIGHT)
    S = B.Style(kind="Script", style="Regular", w=M["stem"], m=M["margin"],
                xh=M["xh"], n=2.3, os=8, serif=False, cursive=False, slant=0, zero="dot",
                ell="tail", term="plain", close=0, a_single=False,
                join="mitre", round_dots=True, only_lower=True, book=True, figures=True, **mod)
    E.install(B)
    return B.build(S)


def _glyph(g, M, slant):
    if BEZIER:
        return E.to_glyph(E.skew(g, M["slant"], M["origin"]) if slant else g)
    return B.to_glyph(affinity.skew(g, xs=M["slant"], origin=M["origin"]) if slant else g)


def graft(font, geoms, M, slant=True, chars=None):
    """Replace the glyphs of `chars` (default: every single character in geoms)."""
    glyf, hmtx, cmap = font["glyf"], font["hmtx"], font.getBestCmap()
    for ch in chars or [k for k in geoms if len(k) == 1]:
        glyph, xmin = _glyph(geoms[ch], M, slant)
        nm = cmap[ord(ch)]
        glyf[nm] = glyph
        hmtx[nm] = (M["width"], xmin)


ALT_TAG = "ss19"      # the only stylistic-set tag Iosevka leaves free


def add_alternates(font, geoms, M, tag=ALT_TAG):
    """Add `x.ss19` glyphs as new glyphs and a single-substitution feature for them."""
    from fontTools.ttLib.tables import otTables as ot
    glyf, hmtx, cmap = font["glyf"], font["hmtx"], font.getBestCmap()
    order = list(font.getGlyphOrder())
    mapping = {}
    for key in sorted(k for k in geoms if k.endswith("." + tag)):
        base = cmap[ord(key[0])]
        name = f"{base}.locus{tag}"
        glyph, xmin = _glyph(geoms[key], M, True)
        if name not in order:
            order.append(name)
        glyf.glyphs[name] = glyph
        hmtx[name] = (M["width"], xmin)
        mapping[base] = name
    font.setGlyphOrder(order)
    glyf.glyphOrder = order

    gsub = font["GSUB"].table
    sub = ot.SingleSubst()
    sub.mapping = mapping
    lookup = ot.Lookup()
    lookup.LookupType, lookup.LookupFlag, lookup.SubTable = 1, 0, [sub]
    lookup.SubTableCount = 1
    gsub.LookupList.Lookup.append(lookup)
    gsub.LookupList.LookupCount = len(gsub.LookupList.Lookup)
    li = len(gsub.LookupList.Lookup) - 1

    feat = ot.Feature()
    feat.FeatureParams, feat.LookupListIndex, feat.LookupCount = None, [li], 1
    rec = ot.FeatureRecord()
    rec.FeatureTag, rec.Feature = tag, feat
    recs = gsub.FeatureList.FeatureRecord
    pos = next((i for i, r in enumerate(recs) if r.FeatureTag > tag), len(recs))
    recs.insert(pos, rec)
    gsub.FeatureList.FeatureCount = len(recs)
    langsys = []
    for sr in gsub.ScriptList.ScriptRecord:
        if sr.Script.DefaultLangSys:
            langsys.append(sr.Script.DefaultLangSys)
        langsys += [lr.LangSys for lr in sr.Script.LangSysRecord]
    for ls in langsys:
        ls.FeatureIndex = sorted([i + 1 if i >= pos else i for i in ls.FeatureIndex] + [pos])
        ls.FeatureCount = len(ls.FeatureIndex)
    if getattr(gsub, "FeatureVariations", None):
        raise RuntimeError("FeatureVariations present: feature indices would need remapping")


def fix_overlap_flags(font):
    """fontTools expands repeated flags; keep OVERLAP_SIMPLE (0x40) only on the first
    point, otherwise OTS (browsers) rejects the font."""
    glyf = font["glyf"]
    for name in glyf.keys():
        g = glyf[name]                    # expands it (save would expand it anyway)
        if getattr(g, "numberOfContours", 0) <= 0:
            continue                      # composite or empty
        for i in range(1, len(g.flags)):
            g.flags[i] &= ~0x40


def save(font, path):
    fix_overlap_flags(font)
    font.save(path)
    try:
        import ots
        r = ots.sanitize(str(path), "/dev/null", capture_output=True)
        if r.returncode != 0:
            raise RuntimeError(f"OTS rejected {path.name}: {r.stdout.decode()}{r.stderr.decode()}")
    except ImportError:
        pass


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for wt in WEIGHTS:
        it_name = "Italic" if wt == "Regular" else f"{wt}Italic"
        up_path, it_path = BASE / f"LocusMonoScript-{wt}.ttf", BASE / f"LocusMonoScript-{it_name}.ttf"
        M = measure(up_path, it_path)
        print(wt, {k: (round(v, 2) if isinstance(v, float) else v) for k, v in M.items()})
        up = TTFont(up_path)
        ug = upright_geoms(M) if UPRIGHT else None
        if ug:
            graft(up, ug, M, slant=False)
        save(up, OUT / up_path.name)
        it = TTFont(it_path)
        cg = cursive_geoms(M)
        graft(it, cg, M, chars="abcdefghijklmnopqrstuvwxyz")
        if ug:
            graft(it, ug, M, chars="0123456789")      # italic figures = slanted upright figures
        add_alternates(it, cg, M)
        save(it, OUT / it_path.name)
    (OUT / "OFL.txt").write_text((ROOT / "OFL.txt").read_text())


if __name__ == "__main__":
    main()
