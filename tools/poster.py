"""Social posters: python tools/poster.py [en] -> assets/poster-{portrait,landscape}[-en].png

portrait  1080x1350 (4:5): WeChat Moments and X
landscape 1600x900 (16:9): X
Laid out in HTML with the built fonts (out/), rendered by headless Chrome at 2x.
"""
import subprocess
import sys
import tempfile
from pathlib import Path

from fontTools.pens.boundsPen import BoundsPen
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "out"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


def metrics():
    f = TTFont(OUT / "sans" / "LocusMono-Regular.ttf")
    gs, cm = f.getGlyphSet(), f.getBestCmap()
    def ink(ch, i):
        bp = BoundsPen(gs)
        gs[cm[ord(ch)]].draw(bp)
        return round(bp.bounds[i])
    o, hh, upm = f["OS/2"], f["hhea"], f["head"].unitsPerEm
    # with line-height 1, CSS puts the baseline this far below the line box top (in em)
    base_em = (1 - (hh.ascent - hh.descent) / upm) / 2 + hh.ascent / upm
    return dict(asc=ink("l", 3), cap=o.sCapHeight, x=o.sxHeight, desc=ink("p", 1), base_em=base_em)


M = metrics()

FACES = "\n".join(
    f"@font-face {{ font-family: '{fam}'; src: url('file://{OUT / d / f'{ps}-{st}.ttf'}'); "
    f"font-weight: {w}; font-style: {sty}; }}"
    for fam, d, ps in (("Locus", "cn", "LocusMonoCN"), ("Square", "square-cn", "LocusMonoSquareCN"))
    for st, w, sty in (("Regular", 400, "normal"), ("Bold", 700, "normal"), ("Italic", 400, "italic"))
)

CSS = """
* { margin: 0; padding: 0; box-sizing: border-box; }
:root { --bg: #0f1114; --ink: #e4e7eb; --muted: #7d8691; --line: #262b31; --accent: #4cc5a4; --panel: #181b20; }
html, body { background: var(--bg); color: var(--ink); font-family: 'Locus'; font-variant-ligatures: none; }
body { width: var(--w); height: var(--h); padding: var(--m); display: flex; flex-direction: column; overflow: hidden; }
.top { display: flex; justify-content: space-between; font-size: 22px; letter-spacing: 0.16em; color: var(--muted);
       padding-bottom: 18px; border-bottom: 3px solid var(--accent); }
.top b { color: var(--accent); font-weight: 400; }
/* one line of the name on its metric grid; --s is the font size in px */
.name { position: relative; height: calc(var(--s) * 1.05); margin-top: calc(var(--s) * 0.1); }
.name .rule { position: absolute; left: 0; right: 0; height: 2px; background: var(--line); }
.name .rule.base { background: #4a525c; }
.name .lab { position: absolute; right: 0; font-size: 18px; letter-spacing: 0.12em; color: var(--accent); transform: translateY(-130%); }
.name .word { position: absolute; left: 0; font-size: var(--s); line-height: 1; white-space: pre; }
.cols { position: absolute; inset: 0; display: flex; }
.cols i { flex: none; width: calc(var(--s) * 0.6); border-left: 2px solid var(--line); }
.lede { font-size: 34px; line-height: 1.45; }
.lede em { font-style: normal; color: var(--accent); }
.term { font-family: inherit; background: var(--panel); padding: 26px 30px; font-size: 23px; line-height: 1.55; white-space: pre; color: #cfd4da; }
.term .a { color: var(--accent); } .term .m { color: var(--muted); }
.facts { display: grid; grid-template-columns: repeat(4, 1fr); gap: 20px; border-top: 2px solid var(--line); padding-top: 22px; }
.facts p { font-size: 20px; color: var(--muted); line-height: 1.4; }
.facts b { display: block; font-size: 40px; font-weight: 400; color: var(--ink); margin-bottom: 6px; }
.facts .sq b { font-family: 'Square'; }
.metrics { display: grid; grid-template-columns: 1fr 1fr; gap: 14px 24px; margin-top: 30px; }
.metrics dt { font-size: 16px; letter-spacing: 0.14em; color: var(--muted); }
.metrics dd { font-size: 44px; color: var(--accent); }
.foot { display: flex; justify-content: space-between; align-items: baseline; font-size: 26px; }
.foot .url { color: var(--accent); }
.foot .m { color: var(--muted); font-size: 20px; letter-spacing: 0.12em; }
"""


def name_line(word, size, width_cells=None):
    """The word on its own baseline, x-height, cap and descender lines, one column per cell."""
    s = size / 1000
    top = size * 0.05                      # where the ascender line sits inside the block
    base = top + M["asc"] * s
    rules = [("ASC", M["asc"]), ("CAP", M["cap"]), ("X", M["x"]), ("BASE", 0), ("DESC", M["desc"])]
    out = [f'<div class="name" style="--s:{size}px; height:{base - M["desc"] * s + 16:.0f}px">']
    out.append('<div class="cols">' + "<i></i>" * (width_cells or len(word) + 1) + "</div>")
    for k, v in rules:
        y = base - v * s
        out.append(f'<div class="rule{" base" if k == "BASE" else ""}" style="top:{y:.1f}px"></div>')
    out.append(f'<div class="word" style="top:{base - M["base_em"] * size:.1f}px">{word}</div>')
    out.append("</div>")
    return "".join(out)


TERM = """<span class="a">⏺</span> Bash(python make_cn.py cn)
  ⎿  LocusMonoCN-Regular.ttf  glyphs 48767
<span class="a">✻</span> 合并霞鹜文楷等宽：一个汉字，两个字格
  <span class="a">●</span> done  <span class="m">○</span> pending  <span class="a">✓</span> 0O 1lI |! {} []"""

LANG = "en" if "en" in sys.argv[1:] else "zh"
TEXT = {
    "zh": dict(
        facts=("圆弧饱满", "更方，开口更平", "一字两格", "免费开源"),
        lede_p="为读代码、读 agent 输出设计的等宽字体。<br>中文合入<em>霞鹜文楷等宽</em>，一个汉字正好两格。",
        lede_l="为读代码、读 agent 输出设计的等宽字体。中文合入<em>霞鹜文楷等宽</em>，一个汉字正好两格。"),
    "en": dict(
        facts=("Round arches", "Squarer, flatter", "Two cells each", "Free and open"),
        lede_p="Monospace for reading code and agent output.<br>Hanzi from <em>LXGW WenKai Mono</em>, two cells.",
        lede_l="Monospace for reading code and agent output. Chinese from <em>LXGW WenKai Mono</em>, one hanzi in exactly two cells."),
}[LANG]

FACTS = """<div class="facts">
  <p><b>Locus</b>{0}</p>
  <p class="sq"><b>Square</b>{1}</p>
  <p><b>汉字</b>{2}</p>
  <p><b>OFL</b>{3}</p>
</div>""".format(*TEXT["facts"])


def portrait():
    w, h, m = 1080, 1350, 64
    size = (w - 2 * m) / (5 * 0.6) * 0.86          # "Locus" fills most of the width
    body = f"""
<div class="top"><b>LOCUS MONO</b><span>TYPE SPECIMEN</span><span>v0.1.5</span></div>
<div style="margin-top:44px">{name_line("Locus", size, 6)}</div>
<div style="margin-top:-4px">{name_line("Mono", size, 6)}</div>
<p class="lede" style="margin-top:34px">{TEXT["lede_p"]}</p>
<pre class="term" style="margin-top:34px">{TERM}</pre>
<div style="margin-top:auto">{FACTS}</div>
<div class="foot" style="margin-top:26px"><span class="url">hisea.me/locus-mono</span><span class="m">SIL OFL 1.1</span></div>
"""
    return w, h, m, body


def landscape():
    w, h, m = 1600, 900, 64
    size = 236
    body = f"""
<div class="top"><b>LOCUS MONO</b><span>TYPE SPECIMEN</span><span>SIL OFL 1.1</span></div>
<div style="display:grid; grid-template-columns: 860px 1fr; gap: 64px; margin-top: 34px; align-items: start">
  <div>
    {name_line("Locus", size, 6)}
    <div style="margin-top:-4px">{name_line("Mono", size, 6)}</div>
  </div>
  <div style="padding-top: 18px">
    <p class="lede" style="font-size:30px">{TEXT["lede_l"]}</p>
    <pre class="term" style="margin-top:28px; font-size:17px; padding: 20px 22px">{TERM}</pre>
    <dl class="metrics">
      <div><dt>ASCENDER</dt><dd>{M["asc"]}</dd></div><div><dt>CAP HEIGHT</dt><dd>{M["cap"]}</dd></div>
      <div><dt>X-HEIGHT</dt><dd>{M["x"]}</dd></div><div><dt>DESCENDER</dt><dd>{M["desc"]}</dd></div>
    </dl>
  </div>
</div>
<div style="margin-top:auto">{FACTS}</div>
<div class="foot" style="margin-top:22px"><span class="url">hisea.me/locus-mono</span><span class="m">v0.1.5</span></div>
"""
    return w, h, m, body


def render(name, spec):
    w, h, m, body = spec()
    html = (f"<!doctype html><meta charset=utf-8><style>{FACES}{CSS}"
            f":root{{--w:{w}px;--h:{h}px;--m:{m}px}}</style><body>{body}</body>")
    with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False) as t:
        t.write(html)
    dst = ROOT / "assets" / f"poster-{name}{'-en' if LANG == 'en' else ''}.png"
    subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                    "--allow-file-access-from-files", "--force-device-scale-factor=2",
                    f"--window-size={w},{h}", "--virtual-time-budget=5000",
                    f"--screenshot={dst}", f"file://{t.name}"], check=True, capture_output=True)
    print(dst)


if __name__ == "__main__":
    render("portrait", portrait)
    render("landscape", landscape)
