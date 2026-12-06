"""Nerd Font variants: out/{sans,script,cn} -> out/nf/*NF-*.ttf.

The official Nerd Fonts font-patcher (vendor/nerd-fonts, run with FontForge)
scales and aligns every icon set to our cell. FontForge 20251009 writes a
broken GSUB (OTS rejects it, ligatures lost), so its output is used only as an
icon source: the icon outlines are grafted into our own fonts with fontTools,
and everything else (ligatures, CJK, names) stays ours.

Rules: a code point the target already draws keeps its glyph (Iosevka has its
own Powerline and box glyphs), except glyphs that came from WenKai (wk.*),
whose private-use code points collide with the Material Design range.
Icons are not slanted in the italics.
"""
import shutil
import subprocess
from pathlib import Path

from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont

from make_script import save

ROOT = Path(__file__).parent
OUT = ROOT / "out"
NF = OUT / "nf"
PATCHER = ROOT / "vendor" / "nerd-fonts"
SUFFIX = " NF"
# icon source per metric set (icons depend on cell and line metrics, not on weight)
GROUPS = [
    (OUT / "sans" / "LocusMono-Regular.ttf", [OUT / "sans", OUT / "cn"]),
    (OUT / "square" / "LocusMonoSquare-Regular.ttf", [OUT / "square", OUT / "square-cn"]),
    (OUT / "script" / "LocusMonoScript-Regular.ttf", [OUT / "script"]),
]


def icon_source(src):
    tmp = NF / ".icons"
    tmp.mkdir(parents=True, exist_ok=True)
    for old in tmp.glob(src.stem.split("-")[0] + "*"):
        old.unlink()
    subprocess.run(["fontforge", "-script", "font-patcher", "--complete", "--quiet",
                    "--no-progressbars", "-out", str(tmp), str(src)],
                   cwd=PATCHER, check=True, capture_output=True)
    (patched,) = tmp.glob(src.stem.split("-")[0] + "*.ttf")
    return TTFont(patched)


def graft_icons(font, icons):
    cmap, glyf, hmtx = font.getBestCmap(), font["glyf"], font["hmtx"]
    icm, igs = icons.getBestCmap(), icons.getGlyphSet()
    order = list(font.getGlyphOrder())
    names, done = set(order), {}
    for u, src in sorted(icm.items()):
        own = cmap.get(u)
        if own and not own.startswith("wk."):
            continue
        if src not in done:
            pen = TTGlyphPen(None)
            igs[src].draw(pen)
            g = pen.glyph()
            name = f"nf.{u:04X}"
            while name in names:
                name += "_"
            names.add(name)
            order.append(name)
            glyf.glyphs[name] = g
            g.recalcBounds(glyf)
            hmtx[name] = (icons["hmtx"][src][0], getattr(g, "xMin", 0))
            done[src] = name
        for t in font["cmap"].tables:
            if t.isUnicode() and (t.format in (12, 13) or u <= 0xFFFF):
                t.cmap[u] = done[src]
    if len(order) > 65535:
        raise RuntimeError(f"too many glyphs: {len(order)}")
    font.setGlyphOrder(order)
    glyf.glyphOrder = order
    return len(done)


def rename(font):
    name = font["name"]
    fam = name.getDebugName(16) or name.getDebugName(1)
    ps_fam = fam.replace(" ", "")
    for rec in name.names:
        if rec.nameID in (0, 13, 14):
            continue
        s = rec.toUnicode()
        hy = fam.replace(" ", "-")      # Iosevka writes PostScript names with hyphens
        s = (s.replace(fam, fam + SUFFIX).replace(ps_fam, ps_fam + SUFFIX.strip())
             .replace(hy, hy + SUFFIX.replace(" ", "-")))
        rec.string = s
    for rec in name.names:
        if rec.nameID == 0:
            rec.string = rec.toUnicode() + "\nIcons: Nerd Fonts glyph sets, see licenses/."
    return ps_fam + SUFFIX.strip()


def main():
    """python make_nerd.py [dir names...]: limit to out/<dir>, e.g. `cn`."""
    import sys
    only = set(sys.argv[1:])
    NF.mkdir(parents=True, exist_ok=True)
    for src, dirs in GROUPS:
        dirs = [d for d in dirs if not only or d.name in only]
        if not dirs:
            continue
        icons = icon_source(src)
        for d in dirs:
            if not d.exists():
                continue
            for path in sorted(d.glob("*.ttf")):
                font = TTFont(path)
                n = graft_icons(font, icons)
                ps = rename(font)
                dst = NF / f"{ps}-{path.stem.split('-', 1)[1]}.ttf"
                save(font, dst)
                print(dst.name, "icons", n, "glyphs", len(font.getGlyphOrder()))
    lic = NF / "licenses"
    lic.mkdir(exist_ok=True)
    for f in (PATCHER / "src" / "glyphs").rglob("LICENSE*"):
        shutil.copy(f, lic / f"{f.parent.name}-{f.name}")
    overview = PATCHER / "LICENSE-nerd-fonts"      # Nerd Fonts' own license and audit pointer
    if overview.exists():
        shutil.copy(overview, lic / "nerd-fonts-LICENSE.md")
    shutil.copy(ROOT / "OFL.txt", NF / "OFL.txt")
    if (OUT / "cn" / "OFL-LXGW-WenKai.txt").exists():
        shutil.copy(OUT / "cn" / "OFL-LXGW-WenKai.txt", NF / "OFL-LXGW-WenKai.txt")


if __name__ == "__main__":
    main()
