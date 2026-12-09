"""Sample screenshots: python tools/samples.py [en] -> assets/sample-{agent,python,typescript}[-en].png

1080x1350 (4:5), to share with the posters: agent output with mixed Chinese and
English, and highlighted Python and TypeScript. Set in the built CN fonts (out/),
rendered by headless Chrome at 2x like tools/poster.py.
"""
import html
import re
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "out"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
VERSION = "0.1.5"
COLS = 62                                   # cells that fit the panel at 24px

FACES = "\n".join(
    f"@font-face {{ font-family: '{fam}'; src: url('file://{OUT / d / f'{ps}-{st}.ttf'}'); "
    f"font-weight: {w}; font-style: {sty}; }}"
    for fam, d, ps in (("Locus", "cn", "LocusMonoCN"), ("Square", "square-cn", "LocusMonoSquareCN"))
    for st, w, sty in (("Regular", 400, "normal"), ("Bold", 700, "normal"), ("Italic", 400, "italic"))
)

CSS = """
* { margin: 0; padding: 0; box-sizing: border-box; }
:root { --bg: #0f1114; --ink: #e4e7eb; --muted: #7d8691; --line: #262b31; --accent: #4cc5a4; --panel: #16191d; }
html, body { background: var(--bg); color: var(--ink); font-family: var(--face); }
body { width: 1080px; height: 1350px; padding: 64px; display: flex; flex-direction: column; overflow: hidden; }
.top { display: flex; justify-content: space-between; font-size: 22px; letter-spacing: 0.16em; color: var(--muted);
       padding-bottom: 18px; border-bottom: 3px solid var(--accent); }
.top b { color: var(--accent); font-weight: 400; }
.lede { font-size: 34px; line-height: 1.45; margin: 34px 0 30px; }
.lede em { font-style: normal; color: var(--accent); }
.win { flex: 1; background: var(--panel); border: 2px solid var(--line); display: flex; flex-direction: column; min-height: 0; }
.tab { display: flex; gap: 28px; font-size: 18px; color: var(--muted); padding: 14px 24px; border-bottom: 2px solid var(--line); }
.tab b { color: var(--ink); font-weight: 400; }
pre { font-family: inherit; font-size: 24px; line-height: 1.32; padding: 22px 24px; white-space: pre; color: #cfd4da; overflow: hidden; }
.ln { color: #3f4650; }
.kw { color: #f08d71; } .st { color: #a9d07a; } .nu { color: #e7b96b; } .fn { color: #7cc4f0; }
.ty { color: #4cc5a4; } .de { color: #c79bf0; }
.co { color: #6f7883; font-style: italic; }
.a { color: var(--accent); } .m { color: var(--muted); } .b { font-weight: 700; color: var(--ink); }
.add { background: #173326; color: #9fe0b9; display: inline-block; width: 100%; }
.del { background: #3a1c1f; color: #f0a3a3; display: inline-block; width: 100%; }
.foot { display: flex; justify-content: space-between; align-items: baseline; font-size: 26px; margin-top: 26px; }
.foot .url { color: var(--accent); }
.foot .m { font-size: 20px; letter-spacing: 0.12em; }
"""


def width(s):
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in s)

def pad(s, n):
    return s + " " * (n - width(s))


# ---------- a small highlighter: good enough for the samples below ----------

LANGS = {
    "py": dict(
        comment=r"#[^\n]*",
        string=r'"""[\s\S]*?"""|f?"[^"\n]*"|f?\'[^\'\n]*\'',
        keywords="from import def class return for in if else not and or with as yield async await None True False lambda",
        deco=r"@\w+",
    ),
    "ts": dict(
        comment=r"//[^\n]*",
        string=r'"[^"\n]*"|\'[^\'\n]*\'|`[^`]*`',
        keywords="type interface export async function const let return await if throw new for of yield true false",
        deco=r"(?!x)x",
    ),
}
BUILTINS = {"str", "int", "sum", "max", "print", "string", "number", "fetch"}


def highlight(code, lang):
    L = LANGS[lang]
    kws = set(L["keywords"].split())
    tok = re.compile(
        rf"(?P<co>{L['comment']})|(?P<st>{L['string']})|(?P<de>{L['deco']})"
        r"|(?P<nu>\b\d+(?:\.\d+)?\b)|(?P<id>[A-Za-z_]\w*)|(?P<other>[\s\S])"
    )
    out = []
    for m in tok.finditer(code):
        k, t = m.lastgroup, m.group()
        cls = None
        if k in ("co", "st", "nu", "de"):
            cls = k
        elif k == "id":
            rest = code[m.end():]
            if t in kws:
                cls = "kw"
            elif t[0].isupper() or t in BUILTINS:
                cls = "ty"
            elif rest.startswith("(") or rest.startswith("*") and "function" in code[max(0, m.start() - 12):m.start()]:
                cls = "fn"
        e = html.escape(t)
        out.append(f'<span class="{cls}">{e}</span>' if cls else e)
    return "".join(out)


def numbered(code, lang):
    lines = highlight(code.strip("\n"), lang).split("\n")
    for raw in code.strip("\n").split("\n"):
        assert width(raw) + 4 <= COLS, f"too wide ({width(raw) + 4}): {raw}"
    return "\n".join(f'<span class="ln">{i:>2}</span>  {l}' for i, l in enumerate(lines, 1))


# ---------- the samples ----------

PY = '''
from unicodedata import east_asian_width

def display_width(s: str) -> int:
    """终端里的显示宽度：汉字两格，ASCII 一格。"""
    return sum(2 if east_asian_width(c) in "WF" else 1
               for c in s)

def pad(s: str, n: int) -> str:
    return s + " " * (n - display_width(s))

rows = [("纯英文", "pass", 0.02),
        ("中英混排 mixed", "pass", 0.03),
        ("全角符号！？", "skip", 0)]

w = max(display_width(r[0]) for r in rows)
for name, state, secs in rows:
    # len() 会把一个汉字算成一格，右边框就歪了
    print(f"│ {pad(name, w)} │ {state} │ {secs:.2f}s │")
'''

PY_OUT = [("纯英文", "pass", 0.02), ("中英混排 mixed", "pass", 0.03), ("全角符号！？", "skip", 0)]

TS = '''
type Role = "user" | "assistant";

interface Message {
  role: Role;
  content: string;   // 可能是中文，也可能是代码
  tokens?: number;
}

export async function* stream(
  url: string,
  signal?: AbortSignal,
): AsyncGenerator<string> {
  const res = await fetch(url, { signal });
  if (!res.ok) throw new Error(`请求失败：${res.status}`);
  const reader = res.body!.getReader();
  const dec = new TextDecoder("utf-8");
  for (;;) {
    const { done, value } = await reader.read();
    if (done) return;
    yield dec.decode(value, { stream: true });
  }
}

// 每条回复只留前 40 个字，做成摘要
const summary = (msgs: Message[]) =>
  msgs.map((m) => m.content.slice(0, 40)).join("\\n");
'''


def agent_term():
    e = html.escape
    rows = [("用例", "状态", "耗时"), ("纯英文", "✓ pass", "0.02s"),
            ("中英混排 mixed", "✓ pass", "0.03s"), ("全角符号！？", "○ skip", "—")]
    ws = [max(width(r[i]) for r in rows) for i in range(3)]
    bar = lambda l, m, r: "  " + l + m.join("─" * (w + 2) for w in ws) + r
    def row(r, head=False):
        cells = []
        for i, (c, w) in enumerate(zip(r, ws)):
            t = e(pad(c, w))
            if head:
                t = f'<span class="b">{t}</span>'
            elif i == 1:
                t = t.replace("✓", '<span class="a">✓</span>').replace("○", '<span class="m">○</span>')
            cells.append(f" {t} ")
        return "  │" + "│".join(cells) + "│"
    table = [bar("┌", "┬", "┐"), row(rows[0], True), bar("├", "┼", "┤")] + [row(r) for r in rows[1:]] + [bar("└", "┴", "┘")]
    lines = [
        '<span class="m">&gt;</span> <span class="b">帮我看看 CI 上 test_table 为什么挂了</span>',
        "",
        '<span class="a">⏺</span> 我先跑一下这个测试，看报什么错。',
        "",
        '<span class="a">⏺</span> <span class="b">Bash</span>(pytest tests/test_table.py -x -q)',
        '  <span class="m">⎿</span>  FAILED test_table::test_cjk_width',
        '     AssertionError: assert 9 == 10',
        "",
        '<span class="a">⏺</span> 问题在 <span class="fn">display_width()</span>：它用 len() 算宽度，',
        "  一个汉字只算了 1 格。终端里汉字占 2 格，",
        "  所以表格右边框对不齐。",
        "",
        '<span class="a">⏺</span> <span class="b">Update</span>(src/table.py)',
        '  <span class="m">⎿</span>  1 addition, 1 removal',
        '<span class="del">     12 -    return len(s)</span>',
        '<span class="add">     12 +    return sum(2 if wide(c) else 1 for c in s)</span>',
        "",
        '<span class="a">⏺</span> 改完重新跑一遍：',
    ] + table + [
        '<span class="a">✻</span> 2 passed, 1 skipped <span class="m">·</span> 0.41s <span class="m">·</span> 改动 1 个文件',
    ]
    return "\n".join(lines)


def py_output():
    w = max(width(r[0]) for r in PY_OUT)
    return "\n".join(html.escape(f"│ {pad(n, w)} │ {s:<4} │ {t:.2f}s │") for n, s, t in PY_OUT)


def page(face, label, kind, lede, tab, body, extra=""):
    return f"""
<div class="top"><b>{label}</b><span>{kind}</span><span>v{VERSION}</span></div>
<p class="lede">{lede}</p>
<div class="win"><div class="tab">{tab}</div><pre>{body}</pre>{extra}</div>
<div class="foot"><span class="url">hisea.me/locus-mono</span><span class="m">{face} · 24PX</span></div>
"""


LANG = "en" if "en" in sys.argv[1:] else "zh"
LEDE = {
    "zh": dict(agent="读 agent 输出：中文、代码、符号，<br>表格里的汉字也<em>正好两格</em>。",
               python="中文注释、中文字符串，<br>斜体注释用的是<em>同一套字</em>。",
               typescript="Square 版本：更方，开口更平，<br>同样<em>一个汉字两格</em>。"),
    "en": dict(agent="Reading agent output: Chinese, code, symbols.<br>Hanzi in tables: <em>exactly two cells</em>.",
               python="Chinese comments, Chinese strings.<br>Italic comments, <em>same family</em>.",
               typescript="Square: squarer, with flatter openings.<br>Still <em>two cells per hanzi</em>."),
}[LANG]

SAMPLES = {
    "agent": ("Locus", page(
        "LOCUS MONO CN", "LOCUS MONO CN", "AGENT OUTPUT",
        LEDE["agent"],
        "<b>~/project</b><span>agent session</span>", agent_term())),
    "python": ("Locus", page(
        "LOCUS MONO CN", "LOCUS MONO CN", "PYTHON",
        LEDE["python"],
        "<b>table.py</b><span>python</span>", numbered(PY, "py"),
        '<div class="tab" style="border-top:2px solid var(--line)"><b>output</b></div>'
        f'<pre style="padding-top:14px">{py_output()}</pre>')),
    "typescript": ("Square", page(
        "LOCUS MONO SQUARE CN", "LOCUS MONO SQUARE CN", "TYPESCRIPT",
        LEDE["typescript"],
        "<b>stream.ts</b><span>typescript</span>", numbered(TS, "ts"))),
}


def render(name, face, body):
    doc = (f"<!doctype html><meta charset=utf-8><style>{FACES}{CSS}"
           f":root{{--face:'{face}'}}</style><body>{body}</body>")
    with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False) as t:
        t.write(doc)
    dst = ROOT / "assets" / f"sample-{name}{'-en' if LANG == 'en' else ''}.png"
    subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                    "--allow-file-access-from-files", "--force-device-scale-factor=2",
                    "--window-size=1080,1350", "--virtual-time-budget=5000",
                    f"--screenshot={dst}", f"file://{t.name}"], check=True, capture_output=True)
    print(dst)


if __name__ == "__main__":
    for name, (face, body) in SAMPLES.items():
        render(name, face, body)
