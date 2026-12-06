"""Locus Mono + a CJK font, one cell per Latin character, two per hanzi.

Profiles (python make_cn.py [profile] [styles...], default: every profile):
  cn         Locus Mono CN = Locus Mono + LXGW WenKai Mono (SIL OFL 1.1)
  square-cn  Locus Mono Square CN = Locus Mono Square + the same WenKai
A profile may name a CJK font under another license via `license`; its README
then marks the fonts as personal use only (e.g. IPA-licensed fonts, which are
incompatible with the OFL). Neo XiHei was tried this way and dropped.

Latin, symbols, box drawing and Braille stay Locus Mono. Every code point
the Sans lacks (hanzi, kana, hangul, fullwidth punctuation, ...) is taken from
the CJK font; its cells follow Unicode East Asian Width (W/F = 2 cells = 1220).
The CJK is scaled by `scale` (relative to its em) and moved so the median
hanzi bottom sits just below the Latin baseline. Bold CJK is the regular CJK
emboldened by FontForge (tools/embolden_wk.py). CJK stays upright in italics.

To stay under the 65535-glyph limit, the Sans is subset without its cv/ss
character variants (the chosen design is already the default).
"""
import statistics
import subprocess
import sys
from pathlib import Path
from unicodedata import east_asian_width

from fontTools import subset
from fontTools.pens.areaPen import AreaPen
from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont

from make_script import save

ROOT = Path(__file__).parent
BOTTOM = -50          # median hanzi ink bottom: a little below the baseline, so the hanzi centre sits near the Latin cap middle (-12 made the Latin look sunk, -130 the hanzi)
SAMPLE = "的一是在不了有和人这中大为上个国我以要他时来用们生到作地于出就分对成会可主发年动同工也能下过子说产种"

PROFILES = {
    "cn": dict(
        family="Locus Mono CN", out="cn", label="LXGW WenKai Mono",
        base="Locus Mono", src="sans",
        # pinned release, fetched by build-all.sh; Regular reads too light next to the Sans
        regular=ROOT / "vendor" / "wenkai" / "LXGWWenKaiMono-Medium.ttf",
        scale=1.07,           # 1.00 read smaller than the Latin, 1.14 too dense
        bold_stroke=16,       # per 1000 units; WenKai Mono has no Bold
        license=None,
        # shipped with the fonts: WenKai's OFL (its copyright and Reserved Font Names
        # 霞鹜/LXGW, which our names must not use)
        ofl=ROOT / "vendor" / "wenkai" / "OFL.txt",
        # WenKai 1.530 added all 11172 Hangul syllables; with them CN NF passes the
        # 65535-glyph limit, and the system Korean font covers Hangul anyway
        skip=[(0xAC00, 0xD7AF)]),
    "square-cn": dict(
        family="Locus Mono Square CN", out="square-cn", label="LXGW WenKai Mono",
        base="Locus Mono Square", src="square",
        # pinned release, fetched by build-all.sh; Regular reads too light next to the Sans
        regular=ROOT / "vendor" / "wenkai" / "LXGWWenKaiMono-Medium.ttf",
        scale=1.07,           # 1.00 read smaller than the Latin, 1.14 too dense
        bold_stroke=16,       # per 1000 units; WenKai Mono has no Bold
        license=None,
        # shipped with the fonts: WenKai's OFL (its copyright and Reserved Font Names
        # 霞鹜/LXGW, which our names must not use)
        ofl=ROOT / "vendor" / "wenkai" / "OFL.txt",
        # WenKai 1.530 added all 11172 Hangul syllables; with them CN NF passes the
        # 65535-glyph limit, and the system Korean font covers Hangul anyway
        skip=[(0xAC00, 0xD7AF)]),
}


def cjk_font(P, bold):
    if not bold:
        return TTFont(P["regular"])
    src = P["regular"]
    upm = TTFont(src, lazy=True)["head"].unitsPerEm
    stroke = round(P["bold_stroke"] * upm / 1000)
    path = ROOT / "out" / ".cache" / f"{src.stem}-Bold{P['bold_stroke']}.ttf"   # shared by profiles
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["fontforge", "-lang=py", "-script", str(ROOT / "tools" / "embolden_wk.py"),
                        str(src), str(path), str(stroke)], check=True, capture_output=True)
    return TTFont(path)


def placement(cjk, scale):
    """(s, ty): CJK units -> Sans units, and the vertical move that seats the hanzi."""
    s = scale * 1000 / cjk["head"].unitsPerEm
    cm, gs = cjk.getBestCmap(), cjk.getGlyphSet()
    bottoms = []
    for ch in SAMPLE:
        bp = BoundsPen(gs)
        gs[cm[ord(ch)]].draw(bp)
        bottoms.append(bp.bounds[1])
    return s, BOTTOM - statistics.median(bottoms) * s


def subset_sans(font):
    tags = set()
    for t in ("GSUB", "GPOS"):
        if t in font:
            tags |= {r.FeatureTag for r in font[t].table.FeatureList.FeatureRecord}
    o = subset.Options()
    o.layout_features = sorted(t for t in tags if not t.startswith(("cv", "ss")))
    o.glyph_names = o.notdef_outline = o.name_legacy = True
    o.name_IDs = o.name_languages = ["*"]
    o.prune_unicode_ranges = o.prune_codepage_ranges = False
    s = subset.Subsetter(o)
    s.populate(unicodes=font.getBestCmap().keys())
    s.subset(font)


def _area(gs, name):
    pen = AreaPen(gs)
    gs[name].draw(pen)
    return abs(pen.value)


def merge(font, wk, s, ty, ref=None, skip=()):
    """ref: the font wk was emboldened from; a glyph that came out no heavier than
    its ref glyph (FontForge drops a few contours) is taken from ref instead."""
    rcm, rgs = (ref.getBestCmap(), ref.getGlyphSet()) if ref else ({}, None)
    fallback = 0
    cell = font["hmtx"][font.getBestCmap()[ord("n")]][0]
    wcm, wgs = wk.getBestCmap(), wk.getGlyphSet()
    cmap = font.getBestCmap()
    glyf, hmtx = font["glyf"], font["hmtx"]
    order = list(font.getGlyphOrder())
    known = set(order)
    added = {}
    for u in sorted(wcm):
        if u in cmap or any(a <= u <= b for a, b in skip):
            continue
        src = wcm[u]
        if src not in added:
            adv = wk["hmtx"][src][0]
            # cells follow Unicode East Asian Width, as terminals count them (wcwidth):
            # W/F take two cells, everything else one; 0 for combining marks
            cells = 0 if adv == 0 else (2 if east_asian_width(chr(u)) in "WF" else 1)
            new_adv = cell * cells
            # keep one-cell glyphs at a size that fits the narrower cell
            sc = s if cells != 1 else min(s, cell / adv)
            dx = 0 if cells == 0 else (new_adv - adv * sc) / 2
            gs, gname = wgs, src
            if u in rcm and _area(wgs, src) <= _area(rgs, rcm[u]) * 1.01:
                gs, gname = rgs, rcm[u]
                fallback += 1
            pen = TTGlyphPen(None)
            rec = DecomposingRecordingPen(gs)      # some CJK fonts use composite glyphs
            gs[gname].draw(rec)
            rec.replay(TransformPen(pen, (sc, 0, 0, sc, dx, ty)))
            g = pen.glyph()
            name = f"wk.{src}"
            while name in known:
                name += "_"
            known.add(name)
            order.append(name)
            glyf.glyphs[name] = g
            g.recalcBounds(glyf)
            hmtx[name] = (new_adv, getattr(g, "xMin", 0))
            added[src] = name
        for t in font["cmap"].tables:
            if t.isUnicode() and (t.format in (12, 13) or u <= 0xFFFF):
                t.cmap[u] = added[src]
    font.setGlyphOrder(order)
    glyf.glyphOrder = order
    if not any(t.format == 12 for t in font["cmap"].tables):
        from fontTools.ttLib.tables._c_m_a_p import CmapSubtable
        t = CmapSubtable.newSubtable(12)
        t.platformID, t.platEncID, t.language = 3, 10, 0
        t.cmap = dict(font.getBestCmap())
        font["cmap"].tables.append(t)
    if ref:
        print(f"  {fallback} glyphs kept un-emboldened (FontForge stroke failed)")
    return len(added)


def rename(font, wk, P):
    fam = P["family"]
    note = f"{wk['name'].getDebugName(0)} ({P['label']}, CJK glyphs)"
    if P["license"]:
        note += ("\nCJK under the IPA Font License 1.0, which is incompatible with the OFL:"
                 " personal use only, do not redistribute this font.")
    # legacy Mac Roman records cannot hold WenKai's copyright (it names 霞鹜); modern
    # systems read the Windows Unicode records only
    font["name"].names = [r for r in font["name"].names if r.platformID != 1]
    for rec in font["name"].names:
        t = rec.toUnicode()
        if rec.nameID == 0:
            t = t + "\n" + note
        else:
            b = P["base"]
            t = (t.replace(b, fam).replace(b.replace(" ", ""), fam.replace(" ", ""))
                  .replace(b.replace(" ", "-"), fam.replace(" ", "-")))   # PostScript name
        rec.string = t
    os2 = font["OS/2"]
    os2.recalcUnicodeRanges(font)
    os2.recalcCodePageRanges(font)


def build(name, only=()):
    P = PROFILES[name]
    out = ROOT / "out" / P["out"]
    out.mkdir(parents=True, exist_ok=True)
    regular = cjk_font(P, False)
    s, ty = placement(regular, P["scale"])
    base_ps = P["base"].replace(" ", "")
    for path in sorted((ROOT / "out" / P["src"]).glob(f"{base_ps}-*.ttf")):
        style = path.stem.split("-", 1)[1]
        if only and style not in only:
            continue
        bold = style.startswith("Bold")
        font = TTFont(path)
        subset_sans(font)
        wk = cjk_font(P, bold)
        n = merge(font, wk, s, ty, regular if bold else None, P.get("skip", ()))
        rename(font, wk, P)
        dst = out / f"{P['family'].replace(' ', '')}-{style}.ttf"
        save(font, dst)
        print(dst.name, "glyphs", len(font.getGlyphOrder()), "cjk", n)
    (out / "OFL.txt").write_text((ROOT / "OFL.txt").read_text())
    if P.get("ofl"):
        (out / "OFL-LXGW-WenKai.txt").write_text(P["ofl"].read_text())
    if P["license"]:
        (out / "LICENSE-IPA.md").write_text(P["license"].read_text())
        (out / "README.md").write_text(
            f"{P['family']}: Locus Mono (SIL OFL 1.1) + {P['label']} (IPA Font License 1.0).\n"
            "The two licenses are incompatible: these fonts are for personal use only.\n"
            "Do not redistribute them.\n")


def main():
    args = sys.argv[1:]
    names = [a for a in args if a in PROFILES] or list(PROFILES)
    only = [a for a in args if a not in PROFILES]
    for name in names:
        build(name, only)


if __name__ == "__main__":
    main()
