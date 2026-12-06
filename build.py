"""Parametric monospaced font family generator.

Every glyph is drawn as centerline strokes (lines, superellipse arcs, rings,
dots) and expanded with an elliptical pen (contrast), then optionally cut
(horizontal terminals), closed (bracketed serifs) and slanted (italics).
The result is written to TrueType with fontTools.
"""
import math
import sys
from pathlib import Path

from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from shapely import affinity
from shapely.geometry import LinearRing, LineString, Point, box
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

UPM = 1000
W = 600
CAP = 700
ASC = 760
DSC = -210
LINE_ASC, LINE_DSC = 1020, -300   # ~1.32 default line height
FAMILY = "Locus Mono"


class Style:
    def __init__(self, **kw):
        self.__dict__.update(kw)


SANS = dict(kind="Sans", w=80, contrast=1.08, m=62, xh=540, n=3.6, os=10,
            serif=False, cursive=False, slant=0, zero="dot", ell="tail",
            term="cut", close=0, a_single=False)
SERIF = dict(kind="Serif", w=76, contrast=1.45, m=70, xh=515, n=2.15, os=12,
             serif=True, cursive=False, slant=0, zero="slash", ell="bar",
             term="ball", close=16, a_single=False)
STYLES = {
    "Sans-Regular": Style(**SANS, style="Regular"),
    "Sans-Italic": Style(**{**SANS, "slant": 9, "a_single": True}, style="Italic"),
    "Serif-Regular": Style(**SERIF, style="Regular"),
    "Serif-Italic": Style(**{**SERIF, "slant": 11, "cursive": True, "a_single": True,
                             "close": 12}, style="Italic"),
}


def se(cx, cy, rx, ry, deg, n):
    t = math.radians(deg)
    c, s = math.cos(t), math.sin(t)
    e = 2.0 / n
    return (cx + rx * math.copysign(abs(c) ** e, c),
            cy + ry * math.copysign(abs(s) ** e, s))


class Glyph:
    def __init__(self, S, raw=False):
        self.S = S
        self.parts = []
        self.cuts = []
        self.clip = None
        self.raw = raw          # raw glyphs (box drawing) skip closing/slant

    def st(self, pts, wf=1.0, cap=None):
        cap = cap or getattr(self.S, "cap", "square")
        join = getattr(self.S, "join", "mitre")
        sx = self.S.contrast
        r = self.S.w * wf / 2 / sx
        P = [(x / sx, y) for x, y in pts]
        if len(P) == 1:   # dots stay round/square: no pen contrast
            rr = self.S.w * wf / 2 * (0.9 if self.S.serif else 1.0)
            self.parts.append(Point(pts[0]).buffer(rr, quad_segs=16, cap_style=cap))
            return self
        else:
            g = LineString(P).buffer(r, quad_segs=16, cap_style=cap,
                                     join_style=join, mitre_limit=2.5)
        self.parts.append(affinity.scale(g, sx, 1, origin=(0, 0)))
        return self

    def ring(self, pts, wf=1.0):
        sx = self.S.contrast
        r = self.S.w * wf / 2 / sx
        g = LinearRing([(x / sx, y) for x, y in pts]).buffer(r, quad_segs=16)
        self.parts.append(affinity.scale(g, sx, 1, origin=(0, 0)))
        return self

    def dot(self, x, y, f=1.2):
        rnd = self.S.serif or getattr(self.S, "round_dots", False)
        return self.st([(x, y)], wf=f, cap="round" if rnd else "square")

    def add(self, geom):
        self.parts.append(geom)
        return self

    def shape(self):
        """Union of parts, with cuts and clip applied (before closing/slant)."""
        g = unary_union(self.parts) if self.parts else None
        if g is None:
            return None
        for c in self.cuts:
            g = g.difference(c)
        if self.clip is not None:
            lo, hi = self.clip
            g = g.intersection(box(-300, lo, W + 300, hi))
        return g

    def geom(self):
        g = self.shape()
        if g is None or self.raw:
            return g
        if self.S.close:
            c = self.S.close
            g = g.buffer(c, quad_segs=8).buffer(-c, quad_segs=8)
        if self.S.slant:
            g = affinity.skew(g, xs=self.S.slant, origin=(W / 2, 270))
        return g


def build(S):
    w = S.w
    hx = w / 2                    # half stem (vertical stroke) width
    hy = w / 2 / S.contrast       # half horizontal stroke thickness
    L, R, C = S.m + hx, W - S.m - hx, W / 2
    B, X, H, A, D = hy, S.xh - hy, CAP - hy, ASC - hy, DSC + hy
    o = S.os
    xo = S.xh
    n = S.n
    cut = S.term == "cut"
    ball_t = S.term == "ball"
    ls = S.serif and not S.cursive        # lowercase serifs
    book = getattr(S, "book", False)      # refined sans skeletons for the Bezier engine

    def tune(g, **kw):                    # per-stroke engine options (Bezier engine only)
        if hasattr(g, "strokes"):
            g.strokes[-1].update(kw)

    def arc(x0, y0, x1, y1, a0, a1, nn=None):
        nn = nn or n
        cx, cy, rx, ry = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2
        k = max(6, int(abs(a1 - a0) / 2.5))
        return [se(cx, cy, rx, ry, a0 + (a1 - a0) * i / k, nn) for i in range(k + 1)]

    def ringpts(x0, y0, x1, y1, nn=None):
        return arc(x0, y0, x1, y1, 0, 360, nn)[:-1]

    def xat(p, q, y):
        return p[0] + (q[0] - p[0]) * (y - p[1]) / (q[1] - p[1])

    def lobe(x0, y0, y1, xr, rx=None):
        ry = (y1 - y0) / 2
        rx = rx or min(ry * 1.05, (xr - x0) * 0.75)
        return [(x0, y1)] + arc(xr - 2 * rx, y0, xr, y1, 90, -90) + [(x0, y0)]

    def mirror(g):
        return affinity.scale(g, -1, 1, origin=(C, 0))

    G = {}

    def new(ch, raw=False):
        g = Glyph(S, raw)
        G[ch] = g
        return g

    def derived(ch, geom):
        g = Glyph(S)
        g.parts = [geom]
        G[ch] = g
        return g

    SLN = 62

    def ser(g, x, y, l=SLN, r=SLN, on=None):
        if (S.serif if on is None else on):
            g.st([(x - l, y), (x + r, y)], wf=0.9)

    def lser(g, x, y, l=SLN, r=SLN):
        ser(g, x, y, l, r, on=ls)

    def beak(g, x, y, dy):
        if S.serif:
            g.st([(x, y), (x, y + dy)], wf=0.85)

    def ball(g, pt, f=1.8):
        if ball_t:
            g.dot(pt[0], pt[1], f)

    dot_r = w * 1.2 / 2
    idot_y = xo + 75 + dot_r
    arch_ry = (R - L) / 2 * 0.95

    def arch(x0, x1, ytop, ry=None):
        ry = ry or arch_ry
        return arc(x0, ytop - 2 * ry, x1, ytop, 180, 0)

    def comma(g, x, y, flip=False, f=1.25):
        rd = w * f / 2
        tail = [(x + 0.45 * rd, y - 0.1 * rd), (x - 0.75 * rd, y - 2.5 * rd)]
        if flip:
            tail = [(2 * x - px, 2 * y - py) for px, py in tail]
        g.dot(x, y, f).st(tail, wf=0.72, cap="round")

    # ================= lowercase =================
    bowl = (L, B - o, R, X + o)
    cxb, cyb, ryb = C, (B + X) / 2, (X - B) / 2 + o

    g = new("a")
    if book and not S.a_single:
        ya = B + 0.55 * (X - B)           # lower bowl top: wider aperture
        abox = (L + 10, X + o - 2 * arch_ry * 0.92, R, X + o)
        g.st(arc(*abox, 140, 0) + [(R, B)])   # shorter top terminal: open a
        # bowl: leaves the stem flat at ya, rounds down the left, returns into the stem
        g.st([(R, ya)] + arc(L, B - o, R + 10, ya + 2, 90, 345), cap="butt")
        tune(g, thin=0.85)
    elif S.a_single:
        g.ring(ringpts(*bowl)).st([(R, X), (R, B)])
        lser(g, R, B, 0, 55)
    else:
        ya = B + 0.58 * (X - B)
        g.ring(ringpts(L, B - o, R, ya))
        abox = (L + 10, X + o - 2 * arch_ry * 0.9, R, X + o)
        if cut:
            g.st(arc(*abox, 170, 0) + [(R, B)])
            cya = (abox[1] + abox[3]) / 2
            ycut = se(0, cya, 1, (abox[3] - abox[1]) / 2, 148, n)[1]
            g.cuts.append(box(-300, ya + hy + 3, C - 20, ycut))
        else:
            pts = arc(*abox, 155, 0) + [(R, B)]
            g.st(pts)
            ball(g, pts[0])
        lser(g, R, B, 0, 55)

    g = new("b")
    g.st([(L, B), (L, A)]).ring(ringpts(*bowl))
    lser(g, L, A, SLN, 0)

    g = new("c")
    if cut:
        g.ring(ringpts(*bowl))
        g.cuts.append(box(cxb, cyb - 0.34 * ryb, W + 300, cyb + 0.34 * ryb))
    else:
        pts = arc(*bowl, 50, 310) if book else arc(*bowl, 45, 318)
        g.st(pts)
        ball(g, pts[0])

    g = new("d")
    g.st([(R, B), (R, A)]).ring(ringpts(*bowl))
    lser(g, R, A, SLN, 0)
    lser(g, R, B, 0, 55)

    g = new("e")
    if book:
        ey = cyb + 0.06 * ryb
        g.st([(L + 4, ey), (R - hx * 0.6, ey)], cap="butt")
        g.st(arc(*bowl, 0, 314))           # open e: the lower terminal stops early
        tune(g, thin=1.0)
    elif cut:
        ey = cyb + 0.05 * ryb
        g.ring(ringpts(*bowl)).st([(L, ey), (R, ey)])
        g.cuts.append(box(cxb, cyb - 0.52 * ryb, W + 300, ey - hy))
    else:
        g.st(arc(*bowl, 0, 328)).st([(L, cyb), (R, cyb)])

    fr = 120
    g = new("f")
    fx = C - 45
    g.st([(fx, B), (fx, A + o - fr)] + arc(fx, A + o - 2 * fr, fx + 2 * fr, A + o, 180, 90) + [(R + 5, A + o)])
    ball(g, (R + 5, A + o - 15), 1.3)
    g.st([(L + 5, X), (R - 15, X)])
    if ls:
        g.st([(L + 25, B), (R - 35, B)])

    hry = 105
    g = new("g")
    g.ring(ringpts(*bowl))
    pts = [(R, X)] + arc(L, D - o, R, D - o + 2 * hry, 0, -150 if book else -162)
    g.st(pts)
    ball(g, pts[-1])
    lser(g, R, X, 0, 55)

    g = new("h")
    g.st([(L, B), (L, A)]).st(arch(L, R, X + o) + [(R, B)])
    lser(g, L, A, SLN, 0); lser(g, L, B); lser(g, R, B)

    g = new("i")
    g.st([(C - 130, X), (C, X), (C, B)]).st([(L + 10, B), (R - 10, B)]).dot(C, idot_y)

    g = new("j")
    jx = C + 55
    pts = [(jx - 150, X), (jx, X)] + arc(L + 10, D - o, jx, D - o + 2 * hry, 0, -165)
    g.st(pts).dot(jx, idot_y)
    ball(g, pts[-1])

    g = new("k")
    g.st([(L, B), (L, A)])
    if book:
        arm = [(R + 5, xo + 60), (L, 0.33 * xo)]
        g.st(arm, cap="butt")
        p = (xat(*arm, 0.5 * xo), 0.5 * xo)
        g.st([p, (R + 15, -60)], cap="butt")
        g.cuts.append(box(L + hx + 2, xo, W + 300, ASC + 300))
        g.cuts.append(box(L + hx + 2, -300, W + 300, 0))
    else:
        arm = [(R + 5, xo), (L, 0.36 * xo)]
        g.st(arm, cap="round")
        p = (xat(*arm, 0.55 * xo), 0.55 * xo)
        g.st([p, (R + 10, 0)], cap="round")
    g.clip = (0, ASC)
    lser(g, L, A, SLN, 0); lser(g, L, B); lser(g, R + 5, X, 45, 45); lser(g, R + 10, B, 45, 45)

    g = new("l")
    if S.ell == "tail":
        lx, lr = C - 40, 130
        g.st([(L + 10, A), (lx, A), (lx, B - o + lr)] + arc(lx, B - o, lx + 2 * lr, B - o + 2 * lr, 180, 270) + [(R, B - o)])
    else:
        g.st([(C - 130, A), (C, A), (C, B)]).st([(L + 10, B), (R - 10, B)])

    g = new("m")
    mw = 0.8
    mry = (R - L) / 4 * 1.5
    g.st([(L, B), (L, X)], wf=mw)
    g.st(arc(L, X + o - 2 * mry, C, X + o, 180, 0) + [(C, B)], wf=mw)
    g.st(arc(C, X + o - 2 * mry, R, X + o, 180, 0) + [(R, B)], wf=mw)
    lser(g, L, X, 45, 0); lser(g, L, B, 40, 40); lser(g, R, B, 40, 40)

    g = new("n")
    g.st([(L, B), (L, X)]).st(arch(L, R, X + o) + [(R, B)])
    lser(g, L, X, SLN, 0); lser(g, L, B); lser(g, R, B)

    g = new("o")
    g.ring(ringpts(*bowl))

    g = new("p")
    g.st([(L, X), (L, D)]).ring(ringpts(*bowl))
    lser(g, L, X, SLN, 0); lser(g, L, D)

    g = new("q")
    g.st([(R, X), (R, D)]).ring(ringpts(*bowl))
    lser(g, R, D)

    g = new("r")
    rx0 = L + 45
    pts = arc(rx0, X + o - 2 * arch_ry, R + 25, X + o, 180, 50)
    g.st([(rx0, B), (rx0, X)]).st(pts)
    ball(g, pts[-1])
    lser(g, rx0, X, SLN, 0)
    if ls:
        g.st([(L, B), (R - 50, B)])

    def s_glyph(g, top_y, inset):
        mid = (B + top_y) / 2 + 6 * (top_y / X)
        ub = (L + inset, mid, R - inset, top_y + o)
        lb = (L, B - o, R, mid)
        if cut:
            g.st(arc(*ub, 0, 270) + arc(*lb, 90, -180)[1:])
            cyu, ryu = (ub[1] + ub[3]) / 2, (ub[3] - ub[1]) / 2
            cyl, ryl = (lb[1] + lb[3]) / 2, (lb[3] - lb[1]) / 2
            g.cuts.append(box(C, cyu - hy - 8, W + 300, cyu + 0.4 * ryu))
            g.cuts.append(box(-300, cyl - 0.4 * ryl, C, cyl + hy + 8))
            return None
        a0, a1 = (36, -144) if book or S.cursive else (28, -152)   # open terminals
        pts = arc(*ub, a0, 270) + arc(*lb, 90, a1)[1:]
        g.st(pts)
        return pts

    g = new("s")
    s_glyph(g, X, 18)

    g = new("t")
    tx, tr = C - 55, 120
    g.st([(tx, xo + 140), (tx, B - o + tr)] + arc(tx, B - o, tx + 2 * tr, B - o + 2 * tr, 180, 270) + [(R, B - o)])
    g.st([(L, X), (R - 25, X)])

    g = new("u")
    g.st([(L, X), (L, B - o + arch_ry)] + arc(L, B - o, R, B - o + 2 * arch_ry, 180, 360))
    tune(g, thin=0.7)
    g.st([(R, X), (R, B)])
    lser(g, L, X, SLN, 0); lser(g, R, X, SLN, 0); lser(g, R, B, 0, 55)

    g = new("v")
    g.st([(L - 10, xo), (C, 0), (R + 10, xo)])
    g.clip = (0, xo)
    lser(g, L - 10, X, 45, 45); lser(g, R + 10, X, 45, 45)

    g = new("w")
    g.st([(L - 22, xo), (L + 45, 0), (C, 0.62 * xo), (R - 45, 0), (R + 22, xo)], wf=0.8)
    g.clip = (0, xo)
    lser(g, L - 22, X, 35, 35); lser(g, R + 22, X, 35, 35)

    g = new("x")
    g.st([(L, xo), (R, 0)]).st([(R, xo), (L, 0)])
    g.clip = (0, xo)
    for xx in (L, R):
        lser(g, xx, X, 45, 45); lser(g, xx, B, 45, 45)

    g = new("y")
    ra = [(R + 10, xo), (L + 25, DSC)]
    g.st(ra)
    g.st([(L - 10, xo), (xat(*ra, 10), 10)], cap="round")
    g.clip = (DSC, xo)
    lser(g, L - 10, X, 45, 45); lser(g, R + 10, X, 45, 45); lser(g, L + 30, D, 55, 55)

    g = new("z")
    g.st([(L, X), (R, X), (L, B), (R, B)])
    if ls:
        beak(g, L, X, -80); beak(g, R, B, 80)

    # ================= cursive lowercase (serif italic) =================
    if S.cursive:
        er = 72

        def exit_(x, ytop):
            return [(x, ytop), (x, B - o + er)] + arc(x, B - o, x + 2 * er, B - o + 2 * er, 180, 305)

        def entry(g, x, y):
            g.st([(x - 85, y - 55), (x, y)], cap="round")

        def loop_stem(g, x):
            """A looped ascender: rises from the lower left, loops over the top, comes down as the stem."""
            ly0 = X - 20          # the loop lives in the ascender, clear of the bowl or arch
            # the up-stroke leaves the stem at the x-height (no bar across it) and runs into the loop
            g.st([(x + 4, X - 30)] + arc(x, ly0, x + 140, A + o, -40, 180) + [(x, B)])

        Rc = R - 55
        sbowl = (L, B - o, Rc, X + o)

        g = new("a")
        g.ring(ringpts(*sbowl)).st(exit_(Rc, X))

        g = new("b")
        loop_stem(g, L)
        g.ring(ringpts(*bowl))

        g = new("c")
        pts = arc(*bowl, 55, 305)
        g.st(pts)
        ball(g, pts[0])

        g = new("d")
        g.ring(ringpts(*sbowl)).st(exit_(Rc, A))

        g = new("e")
        # one handwritten stroke: a rising bar from the left into the eye, round, open exit
        g.st([(L + 8, cyb - 28)] + arc(*bowl, 10, 312), cap="round")

        g = new("f")
        fx, fr2 = C + 10, 105
        pts = [(R + 5, A + o)] + arc(fx, A + o - 2 * fr, fx + 2 * fr, A + o, 90, 180) + \
            [(fx, D - o + fr2)] + arc(fx - 2 * fr2, D - o, fx, D - o + 2 * fr2, 0, -150)
        g.st(pts)
        ball(g, (R + 5, A + o - 15), 1.3)
        ball(g, pts[-1])
        g.st([(L + 15, X), (R - 25, X)])

        g = new("h")
        loop_stem(g, L)
        g.st(arch(L, Rc, X + o) + exit_(Rc, X + o - arch_ry)[1:])

        g = new("i")
        ix = C - 25
        entry(g, ix, X)
        g.st(exit_(ix, X)).dot(ix, idot_y)

        g = new("j")
        jx = C + 55
        entry(g, jx, X)
        pts = [(jx, X)] + arc(L + 10, D - o, jx, D - o + 2 * hry, 0, -165)
        g.st(pts).dot(jx, idot_y)
        ball(g, pts[-1])

        g = new("k")
        entry(g, L, A)
        g.st([(L, B), (L, A)])
        arm = [(R - 15, xo - 20), (L, 0.36 * xo)]
        g.st(arm, cap="round")
        p = (xat(*arm, 0.55 * xo), 0.55 * xo)
        g.st([p, (R - 70, B + 25), (R + 25, B + 95)], cap="round")
        ball(g, (R - 15, xo - 20 - hy))
        g.clip = (0, ASC)

        g = new("l")
        lx = C - 25
        entry(g, lx, A)
        g.st(exit_(lx, A))

        g = new("m")
        Cm, Rm = C - 22, R - 45
        mry = (Rm - L) / 4 * 1.5
        entry(g, L, X)
        g.st([(L, B), (L, X)], wf=mw)
        g.st(arc(L, X + o - 2 * mry, Cm, X + o, 180, 0) + [(Cm, B)], wf=mw)
        g.st(arc(Cm, X + o - 2 * mry, Rm, X + o, 180, 0) + exit_(Rm, X + o - mry)[1:], wf=mw)

        g = new("n")
        entry(g, L, X)
        g.st([(L, B), (L, X)]).st(arch(L, Rc, X + o) + exit_(Rc, X + o - arch_ry)[1:])

        g = new("p")
        entry(g, L, X)
        g.st([(L, X), (L, D)]).ring(ringpts(*bowl))

        g = new("q")
        g.st([(R, X), (R, D)]).ring(ringpts(*bowl))

        g = new("r")
        entry(g, rx0, X)
        pts = arc(rx0, X + o - 2 * arch_ry, R + 25, X + o, 180, 22)    # drooping cursive shoulder
        g.st([(rx0, B), (rx0, X)]).st(pts)
        ball(g, pts[-1])

        g = new("s")
        pts = s_glyph(g, X, 18)
        ball(g, pts[0], 1.25)

        uy = (Rc - L) / 2 * 0.95
        g = new("u")
        entry(g, L, X)
        g.st([(L, X), (L, B - o + uy)] + arc(L, B - o, Rc, B - o + 2 * uy, 180, 360)).st(exit_(Rc, X))

        g = new("v")
        entry(g, L - 5, X)
        g.st([(L - 5, X), (C, 0), (R, X - 40)])
        ball(g, (R, X - 40 - hy), 1.6)
        g.clip = (0, xo)

        g = new("w")
        entry(g, L - 15, X)
        g.st([(L - 15, X), (L + 45, 0), (C, 0.62 * xo), (R - 45, 0), (R + 15, X - 40)], wf=0.8)
        ball(g, (R + 15, X - 40 - hy), 1.4)
        g.clip = (0, xo)

        g = new("x")
        k = 28
        s1 = arc(L - (C - L) - k, B - o, C + k, X + o, 90, -90, 2)
        s2 = arc(C - k, B - o, R + (R - C) + k, X + o, 90, 270, 2)
        g.st(s1).st(s2)
        ball(g, s1[0]); ball(g, s2[-1])

        g = new("y")
        entry(g, L, X)
        g.st([(L, X), (L, B - o + uy)] + arc(L, B - o, R, B - o + 2 * uy, 180, 360))
        pts = [(R, X)] + arc(L, D - o, R, D - o + 2 * hry, 0, -162)
        g.st(pts)
        ball(g, pts[-1])

        if getattr(S, "alts", False):
            # ss19 flourish alternates (Locus Mono Script)
            g = new("l.ss19")
            lx = C - 25
            ly0 = A - 280
            g.st([(L - 5, 0.3 * xo)] + arc(lx - 10, ly0, lx + 150, A + o, -35, 180)
                 + exit_(lx - 10, (ly0 + A + o) / 2)[1:])

            g = new("k.ss19")
            entry(g, L, A)
            g.st([(L, B), (L, A)])
            kb = arc(L + 10, 0.3 * xo, R - 25, X + o, 205, -95)
            g.st(kb + [(R - 70, B + 25), (R + 25, B + 95)])

            g = new("z.ss19")
            g.st([(L + 10, X), (R, X), (L + 25, B + 4), (C, B + 4)]
                 + arc(C - 150, D - o, R - 10, B + 4 + 2, 90, -150)[1:])

        if getattr(S, "flourish", False):
            # the flourish forms are the default; ss19 brings back the plain cursive forms
            for ch in "lkz":
                if f"{ch}.ss19" in G:
                    G[ch], G[f"{ch}.ss19"] = G[f"{ch}.ss19"], G[ch]

    if getattr(S, "only_lower", False) and not getattr(S, "figures", False):
        return {ch: gl.geom() for ch, gl in G.items()}

    # ================= uppercase =================
    Cb = (L, B - o, R, H + o)
    cyC, ryC = CAP / 2, (H - B) / 2 + o

    g = new("A")
    lt, rt = [(L - 10, 0), (C, CAP)], [(R + 10, 0), (C, CAP)]
    g.st([lt[0], lt[1], rt[0]])
    yb = 0.3 * CAP
    g.st([(xat(*lt, yb), yb), (xat(*rt, yb), yb)])
    g.clip = (0, CAP)
    ser(g, L - 10, B, 45, 45); ser(g, R + 10, B, 45, 45)

    g = new("B")
    yB = 0.53 * CAP
    g.st([(L, B), (L, H)]).st(lobe(L, yB, H, R - 28)).st(lobe(L, B, yB, R))
    ser(g, L, H, 45, 0); ser(g, L, B, 45, 0)

    g = new("C")
    if cut:
        g.ring(ringpts(*Cb))
        g.cuts.append(box(C, cyC - 0.4 * ryC, W + 300, cyC + 0.4 * ryC))
    else:
        pts = arc(*Cb, 40, 320)
        g.st(pts)
        beak(g, pts[0][0], pts[0][1], -80)

    g = new("D")
    g.st([(L, B), (L, H)]).st(lobe(L, B, H, R, rx=(R - L) * 0.62))
    ser(g, L, H, 45, 0); ser(g, L, B, 45, 0)

    g = new("E")
    g.st([(R, H), (L, H), (L, B), (R, B)]).st([(L, cyC + 10), (R - 30, cyC + 10)])
    ser(g, L, H, 45, 0); ser(g, L, B, 45, 0); beak(g, R, H, -80); beak(g, R, B, 80)

    g = new("F")
    g.st([(R, H), (L, H), (L, B)]).st([(L, cyC), (R - 30, cyC)])
    ser(g, L, H, 45, 0); ser(g, L, B, 45, 55); beak(g, R, H, -80)

    g = new("G")
    gy = cyC - 0.08 * ryC
    if cut:
        g.ring(ringpts(*Cb)).st([(C + 10, gy), (R, gy)])
        g.cuts.append(box(C, gy + hy, W + 300, cyC + 0.42 * ryC))
    else:
        pts = arc(*Cb, 42, 360)
        g.st(pts + [(R, B + 40)]).st([(C + 10, cyC), (R, cyC)])
        beak(g, pts[0][0], pts[0][1], -80)

    g = new("H")
    g.st([(L, B), (L, H)]).st([(R, B), (R, H)]).st([(L, cyC + 10), (R, cyC + 10)])
    for xx in (L, R):
        ser(g, xx, H, 40, 40); ser(g, xx, B, 40, 40)

    g = new("I")
    g.st([(C, B), (C, H)]).st([(L + 40, H), (R - 40, H)]).st([(L + 40, B), (R - 40, B)])

    g = new("J")
    jry = 160
    pts = [(C - 50, H), (R, H)] + arc(L, B - o, R, B - o + 2 * jry, 0, -175)
    g.st(pts)
    ball(g, pts[-1])

    g = new("K")
    g.st([(L, B), (L, H)])
    arm = [(R + 10, CAP), (L, 0.3 * CAP)]
    g.st(arm, cap="round")
    p = (xat(*arm, 0.5 * CAP), 0.5 * CAP)
    g.st([p, (R + 10, 0)], cap="round")
    g.clip = (0, CAP)
    ser(g, L, H, 40, 40); ser(g, L, B, 40, 40); ser(g, R + 5, H, 40, 40); ser(g, R + 10, B, 40, 40)

    g = new("L")
    g.st([(L, H), (L, B), (R, B)])
    ser(g, L, H, 40, 40); ser(g, L, B, 40, 0); beak(g, R, B, 80)

    g = new("M")
    g.st([(L, B), (L, H), (C, 0.38 * CAP), (R, H), (R, B)], wf=0.85)
    g.clip = (0, CAP)
    for xx in (L, R):
        ser(g, xx, B, 35, 35)
    ser(g, L, H, 35, 0); ser(g, R, H, 0, 35)

    g = new("N")
    g.st([(L, B), (L, H)]).st([(R, B), (R, H)]).st([(L, H), (R, B)], cap="round")
    g.clip = (0, CAP)
    ser(g, L, H, 40, 0); ser(g, L, B, 40, 40); ser(g, R, H, 40, 40)

    g = new("O")
    g.ring(ringpts(*Cb))

    g = new("P")
    yP = 0.44 * CAP
    g.st([(L, B), (L, H)]).st(lobe(L, yP, H, R))
    ser(g, L, H, 45, 0); ser(g, L, B, 45, 55)

    g = new("Q")
    g.ring(ringpts(*Cb)).st([(C + 30, 150), (R + 15, -110)], cap="round")
    g.clip = (-110, CAP + 40)

    g = new("R")
    g.st([(L, B), (L, H)]).st(lobe(L, yP, H, R))
    g.st([(C - 10, yP), (R + 10, 0)], cap="round")
    g.clip = (0, CAP)
    ser(g, L, H, 45, 0); ser(g, L, B, 45, 45); ser(g, R + 10, B, 40, 30)

    g = new("S")
    pts = s_glyph(g, H, 18)
    if pts:
        beak(g, pts[0][0], pts[0][1], -70)
        beak(g, pts[-1][0], pts[-1][1], 70)

    g = new("T")
    g.st([(L - 10, H), (R + 10, H)]).st([(C, H), (C, B)])
    beak(g, L - 10, H, -80); beak(g, R + 10, H, -80); ser(g, C, B, 60, 60)

    g = new("U")
    ury = 180
    g.st([(L, H), (L, B - o + ury)] + arc(L, B - o, R, B - o + 2 * ury, 180, 360) + [(R, H)])
    ser(g, L, H, 40, 40); ser(g, R, H, 40, 40)

    g = new("V")
    g.st([(L - 10, CAP), (C, 0), (R + 10, CAP)])
    g.clip = (0, CAP)
    ser(g, L - 10, H, 40, 40); ser(g, R + 10, H, 40, 40)

    g = new("W")
    g.st([(L - 20, CAP), (L + 35, 0), (C, 0.62 * CAP), (R - 35, 0), (R + 20, CAP)], wf=0.8)
    g.clip = (0, CAP)
    ser(g, L - 20, H, 30, 30); ser(g, R + 20, H, 30, 30)

    g = new("X")
    g.st([(L, CAP), (R, 0)]).st([(R, CAP), (L, 0)])
    g.clip = (0, CAP)
    for xx in (L, R):
        ser(g, xx, H, 40, 40); ser(g, xx, B, 40, 40)

    g = new("Y")
    yy = 0.45 * CAP
    g.st([(L - 10, CAP), (C, yy), (R + 10, CAP)]).st([(C, yy), (C, B)])
    g.clip = (0, CAP)
    ser(g, L - 10, H, 40, 40); ser(g, R + 10, H, 40, 40); ser(g, C, B, 60, 60)

    g = new("Z")
    g.st([(L, H), (R, H), (L, B), (R, B)])
    beak(g, L, H, -80); beak(g, R, B, 80)

    # ================= figures =================
    g = new("0")
    g.ring(ringpts(*Cb))
    if S.zero == "dot":
        g.dot(C, cyC, 1.3)
    else:
        g.st([(R - 55, CAP * 0.72), (L + 55, CAP * 0.28)], wf=0.9, cap="round")

    g = new("1")
    g.st([(L + 25, H - 150), (C + 20, H), (C + 20, B)]).st([(L + 25, B), (R - 25, B)])

    g = new("2")
    t2 = 0.62 * CAP
    pts = arc(L, t2 - (H + o - t2), R, H + o, 150, -28) + [(L, B), (R, B)]
    g.st(pts)
    ball(g, pts[0])

    g = new("3")
    m3 = 0.55 * CAP
    pts = arc(L + 22, m3, R - 15, H + o, 140, -90) + arc(L, B - o, R, m3, 90, -140)[1:]
    g.st(pts).st([(C - 70, m3), (C, m3)])
    ball(g, pts[0]); ball(g, pts[-1])

    g = new("4")
    y4 = 0.3 * CAP
    g.st([(R - 55, B), (R - 55, H), (L, y4), (R + 15, y4)])
    g.clip = (0, CAP)
    ser(g, R - 55, B, 60, 60)

    g = new("5")
    t5 = 0.63 * CAP
    p5 = arc(L, B - o, R, t5, 142, -138)
    g.st([(R - 10, H), (p5[0][0], H)] + p5)
    ball(g, p5[-1]); beak(g, R - 10, H, -70)

    g = new("6")
    t6 = 0.6 * CAP
    cy6 = (B - o + t6) / 2
    pts = arc(L, cy6 - (H + o - cy6), R + 10, H + o, 180, 58)   # open 6 (and 9)
    g.ring(ringpts(L, B - o, R, t6)).st(pts)
    ball(g, pts[-1])

    g = new("7")
    g.st([(L, H), (R, H), (C - 40, 0)])
    g.clip = (0, CAP)
    beak(g, L, H, -80)

    g = new("8")
    m8 = 0.56 * CAP
    g.ring(ringpts(L + 28, m8 - 12, R - 28, H + o)).ring(ringpts(L, B - o, R, m8 + 12))

    if hasattr(G["6"], "strokes"):      # Bezier engine: rotate the pathops outline
        g = new("9")
        g.add(G["6"].shape().transform(-1, 0, 0, -1, 2 * C, CAP))
    else:
        derived("9", affinity.rotate(G["6"].shape(), 180, origin=(C, CAP / 2)))
    if getattr(S, "only_lower", False):
        keep = set("abcdefghijklmnopqrstuvwxyz0123456789") | {k for k in G if "." in k}
        return {ch: gl.geom() for ch, gl in G.items() if ch in keep}

    # ================= punctuation =================
    new(" ")

    g = new("!")
    g.st([(C, H), (C, 260)]).dot(C, dot_r)

    g = new('"')
    g.st([(C - 85, A), (C - 85, 520)]).st([(C + 85, A), (C + 85, 520)])

    g = new("'")
    g.st([(C, A), (C, 520)])

    g = new("#")
    hw = 0.78
    g.st([(C - 90, 40), (C - 90, 660)], wf=hw).st([(C + 90, 40), (C + 90, 660)], wf=hw)
    g.st([(L - 10, 235), (R + 10, 235)], wf=hw).st([(L - 10, 465), (R + 10, 465)], wf=hw)

    g = new("$")
    g.add(G["S"].shape()).st([(C, -80), (C, 780)], wf=0.85)

    g = new("%")
    pw = 0.72
    g.ring(ringpts(L - 10, 420, C - 5, H + 5), wf=pw).ring(ringpts(C + 5, B - 5, R + 10, 280), wf=pw)
    g.st([(R, H + 10), (L, B - 10)], wf=pw, cap="round")

    g = new("&")
    aw = 0.85
    g.ring(ringpts(L + 35, 400, R - 95, H + o), wf=aw)
    up = se((L + 35 + R - 95) / 2, (400 + H + o) / 2, (R - 95 - L - 35) / 2, (H + o - 400) / 2, 230, n)
    g.st([up, (R + 15, 0)], wf=aw, cap="round")
    g.st(arc(L, B - o, R - 40, 450, 130, 375) + [(R + 15, 340)], wf=aw)
    g.clip = (0, CAP + 40)

    g = new("(")
    g.st(arc(C - 75, 340 - 530, C + 545, 340 + 530, 122, 238, 2))
    derived(")", mirror(G["("].shape()))

    g = new("*")
    cx, cy, r = C, 470, 165
    for a in (90, 210, 330):
        ca, sa = math.cos(math.radians(a)), math.sin(math.radians(a))
        g.st([(cx - r * ca, cy - r * sa), (cx + r * ca, cy + r * sa)], wf=0.8)

    g = new("+")
    g.st([(L + 5, 330), (R - 5, 330)]).st([(C, 330 - (R - L - 10) / 2), (C, 330 + (R - L - 10) / 2)])

    g = new(",")
    comma(g, C, dot_r * 1.04)

    g = new("-")
    g.st([(L + 40, 330), (R - 40, 330)])

    g = new(".")
    g.dot(C, dot_r)

    g = new("/")
    g.st([(R, 800), (L, -100)])
    g.clip = (-100, 800)
    derived("\\", mirror(G["/"].shape()))

    g = new(":")
    g.dot(C, dot_r).dot(C, xo - dot_r)

    g = new(";")
    g.dot(C, xo - dot_r)
    comma(g, C, dot_r * 1.04)

    g = new("<")
    g.st([(R - 20, 600), (L + 20, 335), (R - 20, 70)])
    derived(">", mirror(G["<"].shape()))

    g = new("=")
    g.st([(L + 10, 235), (R - 10, 235)]).st([(L + 10, 435), (R - 10, 435)])

    g = new("?")
    pts = arc(L + 15, 320, R - 15, H + o, 160, -90) + [(C, 260)]
    g.st(pts).dot(C, dot_r)
    ball(g, pts[0])

    g = new("@")
    qw = 0.72
    g.ring(ringpts(L + 95, 175, R - 40, 470), wf=qw)
    g.st([(R - 40, 470), (R - 40, 200)] + arc(L - 5, -40, R + 5, 650, -20, 300), wf=qw)

    g = new("[")
    g.st([(C + 130, 790), (C - 60, 790), (C - 60, -110), (C + 130, -110)])
    derived("]", mirror(G["["].shape()))

    g = new("^")
    g.st([(L + 20, 380), (C, CAP), (R - 20, 380)])
    g.clip = (0, CAP)

    g = new("_")
    g.st([(L - 15, -150), (R + 15, -150)])

    g = new("`")
    g.st([(C - 60, 790), (C + 50, 650)])

    g = new("{")
    br, bx = 90, C - 20
    g.st([(C + 140, 790)] + arc(bx, 790 - 2 * br, bx + 2 * br, 790, 90, 180, 2) + [(bx, 400), (C - 140, 340), (bx, 280)]
         + arc(bx, -110, bx + 2 * br, -110 + 2 * br, 180, 270, 2) + [(C + 140, -110)])
    derived("}", mirror(G["{"].shape()))

    g = new("|")
    g.st([(C, -150), (C, 840)])

    g = new("~")
    g.st([(L + (R - L) * i / 40, 330 + 55 * math.sin(2 * math.pi * i / 40)) for i in range(41)])

    # ================= symbols common in generated prose =================
    g = new("—")  # em dash spans the cell so runs read as one rule
    g.st([(0, 330), (W, 330)], cap="flat")
    g = new("–")
    g.st([(L - 10, 330), (R + 10, 330)])
    qy = A - 1.2 * dot_r
    g = new("’")
    comma(g, C, qy)
    g = new("‘")
    comma(g, C, qy - 2.1 * dot_r, flip=True)
    g = new("”")
    comma(g, C - 85, qy); comma(g, C + 85, qy)
    g = new("“")
    comma(g, C - 85, qy - 2.1 * dot_r, flip=True); comma(g, C + 85, qy - 2.1 * dot_r, flip=True)
    g = new("…")
    for xx in (W / 6, C, W * 5 / 6):
        g.dot(xx, dot_r * 0.9, 1.05)
    g = new("•")
    g.st([(C, 340)], wf=3.0, cap="round")
    g = new("·")
    g.dot(C, 340)
    g = new("→")
    g.st([(L - 40, 330), (R + 25, 330)]).st([(R - 165, 515), (R + 30, 330), (R - 165, 145)])
    derived("←", mirror(G["→"].shape()))
    g = new("≤")
    g.st([(R - 20, 650), (L + 20, 440), (R - 20, 230)]).st([(L + 20, 80), (R - 20, 80)])
    derived("≥", mirror(G["≤"].shape()))
    g = new("≠")
    g.add(G["="].shape()).st([(R - 50, 620), (L + 50, 50)])
    g = new("×")
    g.st([(C - 150, 180), (C + 150, 480)]).st([(C - 150, 480), (C + 150, 180)])
    g = new("±")
    g.st([(L + 5, 400), (R - 5, 400)]).st([(C, 180), (C, 620)]).st([(L + 5, 80), (R - 5, 80)])
    g = new("°")
    g.ring(ringpts(C - 95, 470, C + 95, 660, 2), wf=0.75)
    g = new("✓")
    g.st([(L - 5, 360), (L + 140, 120), (R + 15, 640)])

    # box drawing: full cell height, no slant/closing, so tables join up
    y0 = (LINE_ASC + LINE_DSC) / 2
    bw = w * 0.75
    segs = {"l": [(0, y0), (C, y0)], "r": [(C, y0), (W, y0)],
            "u": [(C, y0), (C, LINE_ASC)], "d": [(C, LINE_DSC), (C, y0)]}
    for ch, ways in {"─": "lr", "│": "ud", "┌": "rd", "┐": "ld",
                     "└": "ru", "┘": "lu", "├": "udr", "┤": "udl",
                     "┬": "lrd", "┴": "lru", "┼": "lrud"}.items():
        g = new(ch, raw=True)
        for k in ways:
            g.parts.append(LineString(segs[k]).buffer(bw / 2, cap_style="flat"))
        g.parts.append(box(C - bw / 2, y0 - bw / 2, C + bw / 2, y0 + bw / 2))

    return {ch: gl.geom() for ch, gl in G.items()}


# ================= font output =================
NAMES = {" ": "space", "!": "exclam", '"': "quotedbl", "#": "numbersign", "$": "dollar",
         "%": "percent", "&": "ampersand", "'": "quotesingle", "(": "parenleft",
         ")": "parenright", "*": "asterisk", "+": "plus", ",": "comma", "-": "hyphen",
         ".": "period", "/": "slash", ":": "colon", ";": "semicolon", "<": "less",
         "=": "equal", ">": "greater", "?": "question", "@": "at", "[": "bracketleft",
         "\\": "backslash", "]": "bracketright", "^": "asciicircum", "_": "underscore",
         "`": "grave", "{": "braceleft", "|": "bar", "}": "braceright", "~": "asciitilde",
         "0": "zero", "1": "one", "2": "two", "3": "three", "4": "four", "5": "five",
         "6": "six", "7": "seven", "8": "eight", "9": "nine"}


def gname(ch):
    if ch in NAMES:
        return NAMES[ch]
    if ch.isascii():
        return ch
    return f"uni{ord(ch):04X}"


def polys(g):
    if g is None or g.is_empty:
        return []
    if g.geom_type == "Polygon":
        return [g]
    out = []
    for p in getattr(g, "geoms", []):
        out.extend(polys(p))
    return out


def to_glyph(geom):
    pen = TTGlyphPen(None)
    ps = [p for p in polys(geom) if p.area > 4]
    for p in ps:
        p = orient(p.simplify(0.6), sign=-1.0)
        for ringc in [p.exterior, *p.interiors]:
            pts = [(round(x), round(y)) for x, y in ringc.coords[:-1]]
            clean = [pt for i, pt in enumerate(pts) if pt != pts[i - 1]]
            if len(clean) < 3:
                continue
            pen.moveTo(clean[0])
            for pt in clean[1:]:
                pen.lineTo(pt)
            pen.closePath()
    xmin = round(min(p.bounds[0] for p in ps)) if ps else 0
    return pen.glyph(), xmin


def notdef():
    pen = TTGlyphPen(None)
    for pts in ([(80, 0), (80, 700), (520, 700), (520, 0)], [(140, 60), (460, 60), (460, 640), (140, 640)]):
        pen.moveTo(pts[0])
        for p in pts[1:]:
            pen.lineTo(p)
        pen.closePath()
    return pen.glyph()


# Character variants: (feature, char, style override that draws the alternate)
VARIANTS = [
    ("cv01", "0", lambda S: {"zero": "slash" if S.zero == "dot" else "dot"}),
    ("cv02", "a", lambda S: {"a_single": not S.a_single}),
    ("cv03", "l", lambda S: {"ell": "bar" if S.ell == "tail" else "tail"}),
]


def make_font(key, out_dir):
    from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
    S = STYLES[key]
    geoms = build(S)
    order = [".notdef"] + [gname(c) for c in geoms]
    glyphs = {".notdef": notdef()}
    metrics = {".notdef": (W, 80)}
    cmap = {}
    for ch, geom in geoms.items():
        gl, xmin = to_glyph(geom)
        nm = gname(ch)
        glyphs[nm] = gl
        metrics[nm] = (W, xmin)
        cmap[ord(ch)] = nm
    fea = []
    for tag, ch, override in VARIANTS:
        alt = build(Style(**{**S.__dict__, **override(S)}))[ch]
        nm = f"{gname(ch)}.{tag}"
        glyphs[nm], xmin = to_glyph(alt)
        metrics[nm] = (W, xmin)
        order.append(nm)
        fea.append(f"feature {tag} {{ sub {gname(ch)} by {nm}; }} {tag};")
    family = f"{FAMILY} {S.kind}"
    italic = S.style == "Italic"
    fb = FontBuilder(UPM, isTTF=True)
    fb.setupGlyphOrder(order)
    fb.setupCharacterMap(cmap)
    fb.setupGlyf(glyphs)
    fb.setupHorizontalMetrics(metrics)
    fb.setupHorizontalHeader(ascent=LINE_ASC, descent=LINE_DSC)
    fb.setupNameTable({"familyName": family, "styleName": S.style})
    fb.setupOS2(sTypoAscender=LINE_ASC, sTypoDescender=LINE_DSC, sTypoLineGap=0,
                usWinAscent=LINE_ASC, usWinDescent=-LINE_DSC, sxHeight=S.xh, sCapHeight=CAP,
                xAvgCharWidth=W, fsSelection=(0x01 if italic else 0x40) | 0x80)
    fb.font["OS/2"].panose.bFamilyType = 2
    fb.font["OS/2"].panose.bProportion = 9
    fb.setupPost(isFixedPitch=1, underlinePosition=-150, underlineThickness=S.w,
                 italicAngle=-S.slant if italic else 0)
    fb.font["head"].macStyle = 0x02 if italic else 0
    addOpenTypeFeaturesFromString(fb.font, "languagesystem DFLT dflt;\nlanguagesystem latn dflt;\n" + "\n".join(fea))
    path = Path(out_dir) / f"LocusMono{S.kind}-{S.style}.ttf"
    fb.save(str(path))
    return path


if __name__ == "__main__":
    out = Path(__file__).parent / "out"
    out.mkdir(exist_ok=True)
    # Sans is now built from Iosevka (see build-all.sh); default to the serif styles.
    for key in (sys.argv[1:] or [k for k in STYLES if k.startswith("Serif")]):
        print(make_font(key, out))
