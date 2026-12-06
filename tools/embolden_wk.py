"""Run with FontForge: fontforge -lang=py -script tools/embolden_wk.py SRC.ttf DST.ttf STROKE

WenKai Mono has no Bold, so the CJK of Locus Mono CN Bold is WenKai Mono
Medium made heavier with FontForge's CJK emboldening (keeps glyphs in the em box).
Only outlines, advances and cmap of the result are used by make_cn.py.
"""
import sys
import fontforge

src, dst, stroke = sys.argv[1], sys.argv[2], float(sys.argv[3])
f = fontforge.open(src)
f.is_quadratic = False          # quadratic splines trip changeWeight
f.selection.all()
f.changeWeight(stroke, "CJK", 0, 0, "squish")
f.generate(dst)
