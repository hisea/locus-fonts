"""Check that the symbols coding agents print are in our fonts, one cell wide.

Lists come from Claude Code (status, spinner, todo), Codex and radian's TUI
(its ADR 0027 glyph tables). A glyph missing from the font is drawn by a
fallback font with other metrics, so it sits off the baseline or breaks lines.
Usage: python tools/check_symbols.py FONT.ttf [FONT.ttf ...]
"""
import sys
from fontTools.ttLib import TTFont

GROUPS = {
    "claude code": "⏺⎿✔✓✗✘✻✳✶✢✽·●○◯☐☒☑⏵⏸↯⚠⧉▶▷◆◇★☆✦✧",
    "codex": "•◦›↳└├│⋮▌▎─",
    "radian unicode": "R@»*#↑↓~✓×•│╭╰…·━─▖▘▝▗❯◉○→",
    "radian exceptions": "⏺◼◻▨◜◝◞◟⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏",
    "radian replaced": "⌂◷◫◐⛁⬡⟲⟳✔✘✗▸▶▼㎭",
    "box & blocks": "┌┐└┘├┤┬┴┼╭╮╯╰═║╔╗╚╝━┃▀▄█▌▐░▒▓▁▂▃▅▆▇",
    "arrows & math": "←→↑↓↔⇐⇒⇔↩↪⟵⟶≤≥≠≈±×÷∞∑√∈∉∅∧∨¬⊂⊃",
}


def check(path):
    f = TTFont(path, lazy=True)
    cmap, hmtx = f.getBestCmap(), f["hmtx"]
    cell = hmtx[cmap[ord("n")]][0]
    print(f"\n{path.split('/')[-1]}  (cell {cell})")
    bad_all = []
    for name, chars in GROUPS.items():
        missing = [c for c in dict.fromkeys(chars) if ord(c) not in cmap]
        wide = [c for c in dict.fromkeys(chars)
                if ord(c) in cmap and hmtx[cmap[ord(c)]][0] != cell]
        status = "ok" if not missing and not wide else ""
        print(f"  {name:18s} {len(set(chars)):3d}  missing: {''.join(missing) or '-'}"
              f"  not one cell: {''.join(wide) or '-'}  {status}")
        bad_all += missing + wide
    return bad_all


if __name__ == "__main__":
    for p in sys.argv[1:]:
        check(p)
