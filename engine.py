"""Bezier stroke engine for build.py skeletons.

Replaces the shapely polygon pen with smooth outlines:
  * each stroke's centreline is resampled, offset with a width that varies
    along the stroke, and the two offset edges are fitted with cubic Beziers
    (Schneider's algorithm), so outlines are real curves with few points;
  * width comes from an elliptical (optionally tilted) nib, thins where a
    stroke grows out of another one, and swells slightly at free ends
    (typewriter ink spread);
  * overlaps are removed with skia-pathops.

Use: install(build_module) swaps build.Glyph for BezGlyph, then build.build()
returns pathops.Path objects instead of shapely geometries.
"""
import math

import numpy as np
import pathops
import shapely
from shapely.geometry import LinearRing, LineString, Point

STEP = 5.0          # resampling step along a stroke, font units
FIT_ERR = 1.0       # max outline fitting error, font units
CORNER_DEG = 32     # split a polyline where it turns more than this


# ---------------------------------------------------------------- fitting
def _bez(ctrl, t):
    t = t[:, None]
    mt = 1 - t
    return (mt ** 3) * ctrl[0] + 3 * (mt ** 2) * t * ctrl[1] + 3 * mt * (t ** 2) * ctrl[2] + (t ** 3) * ctrl[3]


def _bez_d1(ctrl, t):
    t = t[:, None]
    mt = 1 - t
    return 3 * (mt ** 2) * (ctrl[1] - ctrl[0]) + 6 * mt * t * (ctrl[2] - ctrl[1]) + 3 * (t ** 2) * (ctrl[3] - ctrl[2])


def _bez_d2(ctrl, t):
    t = t[:, None]
    return 6 * (1 - t) * (ctrl[2] - 2 * ctrl[1] + ctrl[0]) + 6 * t * (ctrl[3] - 2 * ctrl[2] + ctrl[1])


def _unit(v):
    n = np.linalg.norm(v)
    return v / n if n > 1e-9 else v


def _chord_params(pts):
    d = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
    return d / d[-1] if d[-1] > 0 else d


def _gen_bezier(pts, u, t1, t2):
    p0, p3 = pts[0], pts[-1]
    A1 = t1[None, :] * (3 * (1 - u) ** 2 * u)[:, None]
    A2 = t2[None, :] * (3 * (1 - u) * u ** 2)[:, None]
    C = np.array([[np.sum(A1 * A1), np.sum(A1 * A2)], [np.sum(A1 * A2), np.sum(A2 * A2)]])
    base = _bez(np.array([p0, p0, p3, p3]), u)
    tmp = pts - base
    X = np.array([np.sum(A1 * tmp), np.sum(A2 * tmp)])
    det = C[0, 0] * C[1, 1] - C[0, 1] * C[1, 0]
    seg = np.linalg.norm(p3 - p0)
    if abs(det) < 1e-12:
        a1 = a2 = seg / 3
    else:
        a1 = (X[0] * C[1, 1] - X[1] * C[0, 1]) / det
        a2 = (C[0, 0] * X[1] - C[1, 0] * X[0]) / det
    if a1 < 1e-6 * seg or a2 < 1e-6 * seg or a1 > 2 * seg or a2 > 2 * seg:
        a1 = a2 = seg / 3
    return np.array([p0, p0 + t1 * a1, p3 + t2 * a2, p3])


def _reparam(ctrl, pts, u):
    d = _bez(ctrl, u) - pts
    d1, d2 = _bez_d1(ctrl, u), _bez_d2(ctrl, u)
    num = np.sum(d * d1, axis=1)
    den = np.sum(d1 * d1 + d * d2, axis=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        nu = np.where(np.abs(den) > 1e-12, u - num / den, u)
    return np.clip(nu, 0, 1)


def _fit(pts, t1, t2, err, depth=0):
    if len(pts) == 2 or depth > 12:
        dist = np.linalg.norm(pts[-1] - pts[0]) / 3
        return [np.array([pts[0], pts[0] + t1 * dist, pts[-1] + t2 * dist, pts[-1]])]
    u = _chord_params(pts)
    ctrl = _gen_bezier(pts, u, t1, t2)
    for _ in range(12):
        dists = np.linalg.norm(_bez(ctrl, u) - pts, axis=1)
        if dists.max() < err:
            return [ctrl]
        u = _reparam(ctrl, pts, u)
        ctrl = _gen_bezier(pts, u, t1, t2)
    dists = np.linalg.norm(_bez(ctrl, u) - pts, axis=1)
    if dists.max() < err:
        return [ctrl]
    split = int(np.clip(np.argmax(dists), 1, len(pts) - 2))
    tc = _unit(pts[split - 1] - pts[split + 1])
    return _fit(pts[:split + 1], t1, tc, err, depth + 1) + _fit(pts[split:], -tc, t2, err, depth + 1)


def fit_open(pts, err=FIT_ERR):
    pts = np.asarray(pts, float)
    t1 = _unit(pts[min(2, len(pts) - 1)] - pts[0])
    t2 = _unit(pts[max(-3, -len(pts))] - pts[-1])
    return _fit(pts, t1, t2, err)


# ---------------------------------------------------------------- geometry helpers
def resample(pts, closed=False, step=STEP):
    P = np.asarray(pts, float)
    if closed:
        P = np.vstack([P, P[:1]])
    out = [P[0]]
    for a, b in zip(P[:-1], P[1:]):
        seg = np.linalg.norm(b - a)
        k = max(1, int(math.ceil(seg / step)))
        for i in range(1, k + 1):
            out.append(a + (b - a) * i / k)
    out = np.array(out)
    keep = np.concatenate([[True], np.linalg.norm(np.diff(out, axis=0), axis=1) > 1e-6])
    out = out[keep]
    if closed:
        out = out[:-1]
    return out


def tangents(P, closed=False, span=2):
    n = len(P)
    T = np.zeros_like(P)
    for i in range(n):
        if closed:
            a, b = P[(i - span) % n], P[(i + span) % n]
        else:
            a, b = P[max(0, i - span)], P[min(n - 1, i + span)]
        T[i] = _unit(b - a)
    return T


def split_corners(pts, limit=CORNER_DEG):
    P = [np.asarray(p, float) for p in pts]
    pieces, cur = [], [P[0]]
    for i in range(1, len(P) - 1):
        cur.append(P[i])
        a, b = _unit(P[i] - P[i - 1]), _unit(P[i + 1] - P[i])
        ang = math.degrees(math.acos(float(np.clip(np.dot(a, b), -1, 1))))
        if ang > limit:
            pieces.append(cur)
            cur = [P[i]]
    cur.append(P[-1])
    pieces.append(cur)
    return [p for p in pieces if len(p) >= 2]


def _smooth(v, closed, radius=6):
    """Gaussian smoothing of a per-sample width profile (ends held)."""
    k = np.exp(-0.5 * (np.arange(-2 * radius, 2 * radius + 1) / radius) ** 2)
    k /= k.sum()
    pad = len(k) // 2
    if closed:
        ext = np.concatenate([v[-pad:], v, v[:pad]])
    else:
        ext = np.concatenate([np.full(pad, v[0]), v, np.full(pad, v[-1])])
    return np.convolve(ext, k, mode="valid")


def smoothstep(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def circle_path(path, cx, cy, r, ry=None):
    ry = ry or r
    k = 0.5522847498
    path.moveTo(cx + r, cy)
    path.cubicTo(cx + r, cy + ry * k, cx + r * k, cy + ry, cx, cy + ry)
    path.cubicTo(cx - r * k, cy + ry, cx - r, cy + ry * k, cx - r, cy)
    path.cubicTo(cx - r, cy - ry * k, cx - r * k, cy - ry, cx, cy - ry)
    path.cubicTo(cx + r * k, cy - ry, cx + r, cy - ry * k, cx + r, cy)
    path.close()


def _arc_cubics(c, r, a0, a1):
    """Circular arc from angle a0 to a1 (radians) as cubic segments."""
    n = max(1, int(math.ceil(abs(a1 - a0) / (math.pi / 2))))
    out = []
    for i in range(n):
        s = a0 + (a1 - a0) * i / n
        e = a0 + (a1 - a0) * (i + 1) / n
        k = 4 / 3 * math.tan((e - s) / 4)
        p0 = c + r * np.array([math.cos(s), math.sin(s)])
        p3 = c + r * np.array([math.cos(e), math.sin(e)])
        p1 = p0 + k * r * np.array([-math.sin(s), math.cos(s)])
        p2 = p3 - k * r * np.array([-math.sin(e), math.cos(e)])
        out.append((p1, p2, p3))
    return out


def _mitre_patch(pc, a, b, le, re, ls, rs, limit=3.0):
    """Fill the outer wedge between two butt-capped pieces meeting at pc."""
    cross = a[0] * b[1] - a[1] * b[0]
    if abs(cross) < 1e-6:
        return None
    A, Bp = (re, rs) if cross > 0 else (le, ls)   # outer side is opposite the turn
    M = np.linalg.solve(np.array([a, -b]).T, Bp - A)
    mpt = A + a * M[0]
    hw = max(np.linalg.norm(A - pc), np.linalg.norm(Bp - pc))
    poly = [pc, A, mpt, Bp] if np.linalg.norm(mpt - pc) <= limit * hw else [pc, A, Bp]
    path = pathops.Path()
    path.moveTo(*poly[0])
    for q in poly[1:]:
        path.lineTo(*q)
    path.close()
    return pathops.simplify(path, fix_winding=True)


# ---------------------------------------------------------------- glyph
class BezGlyph:
    """Drop-in for build.Glyph that renders smooth, modulated outlines."""

    def __init__(self, S, raw=False):
        self.S = S
        self.raw = raw
        self.strokes = []      # dicts: pts, wf, cap, closed
        self.dots = []         # (x, y, r, round)
        self.extra = []        # ready-made pathops.Path
        self.cuts = []
        self.clip = None
        self.parts = self      # build.py appends shapely parts in a few places; unsupported here

    # build.py API -------------------------------------------------------
    def st(self, pts, wf=1.0, cap=None):
        cap = cap or getattr(self.S, "cap", "square")
        if len(pts) == 1:
            rnd = self.S.serif or getattr(self.S, "round_dots", False)
            self.dots.append((pts[0][0], pts[0][1], self.S.w * wf / 2 * 0.95, rnd))
        else:
            self.strokes.append(dict(pts=[tuple(p) for p in pts], wf=wf, cap=cap, closed=False))
        return self

    def ring(self, pts, wf=1.0):
        self.strokes.append(dict(pts=[tuple(p) for p in pts], wf=wf, cap=None, closed=True))
        return self

    def dot(self, x, y, f=1.2):
        return self.st([(x, y)], wf=f)

    def append(self, geom):  # build.py: g.parts.append(...)
        raise NotImplementedError("shapely parts are not supported by the Bezier engine")

    def add(self, geom):
        if isinstance(geom, pathops.Path):
            self.extra.append(geom)
            return self
        raise NotImplementedError("shapely geometry is not supported by the Bezier engine")

    # width model --------------------------------------------------------
    def _half_width(self, T, wf):
        """Half width of an elliptical nib swept along tangent T."""
        S = self.S
        rx = S.w * wf / 2                       # vertical stems get the full stem width
        ry = rx / S.contrast
        ang = math.radians(getattr(S, "nib_angle", 0.0))
        N = np.stack([-T[:, 1], T[:, 0]], axis=1)          # unit normals
        c, s = math.cos(ang), math.sin(ang)
        nx = N[:, 0] * c + N[:, 1] * s                     # normal in the nib frame
        ny = -N[:, 0] * s + N[:, 1] * c
        return np.sqrt((rx * nx) ** 2 + (ry * ny) ** 2), N

    def _approx(self, st):
        r = self.S.w * st["wf"] / 2
        if st["closed"]:
            return LinearRing(st["pts"]).buffer(r * 0.98)
        return LineString(st["pts"]).buffer(r * 0.98, cap_style="round")

    def _modulate(self, P, T, st, others, closed):
        """Per-sample width factor: thin at junctions, swell at free ends."""
        S = self.S
        n = len(P)
        f = np.ones(n)
        thin = st.get("thin", getattr(S, "join_thin", 1.0))
        if closed:                       # bowls meeting a stem thin only half as much
            thin = 1 - (1 - thin) * 0.5
        ink = getattr(S, "ink", 1.0)
        L = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
        if others is not None and thin < 1.0:
            inside = shapely.contains_xy(others, P[:, 0], P[:, 1])
            if inside.any() and not inside.all():
                runs = []
                i = 0
                while i < n:
                    if inside[i]:
                        j = i
                        while j + 1 < n and inside[j + 1]:
                            j += 1
                        runs.append((i, j))
                        i = j + 1
                    else:
                        i += 1
                if not closed:   # open strokes thin only where they grow out of another stroke
                    runs = [r for r in runs if r[0] == 0 or r[1] == n - 1]
                ramp = getattr(S, "join_ramp", 1.3) * S.w

                def curved_near(a, b):
                    # tangent change over the ramp zone just outside the run
                    idx = [i for i in range(n) if not inside[i]
                           and min(abs(L[i] - L[a]), abs(L[i] - L[b])) < ramp]
                    if len(idx) < 2:
                        return False
                    ang = np.degrees(np.arctan2(T[idx, 1], T[idx, 0]))
                    ang = np.unwrap(np.radians(ang))
                    return np.degrees(ang.max() - ang.min()) > 12

                runs = [r for r in runs if curved_near(*r)]
                for a, b in runs:
                    for idx in range(n):
                        if a <= idx <= b:      # hidden inside the other stroke: stay thin, no jump
                            f[idx] = min(f[idx], thin)
                            continue
                        if inside[idx]:
                            continue
                        d = min(abs(L[idx] - L[a]), abs(L[idx] - L[b]))
                        f[idx] = min(f[idx], thin + (1 - thin) * smoothstep(d / ramp))
            free_start = not (others.contains(Point(P[0])) if others is not None else False)
            free_end = not (others.contains(Point(P[-1])) if others is not None else False)
        else:
            free_start = free_end = True
        if ink > 1.0 and not closed:
            zone = 0.9 * S.w
            if free_start:
                f *= 1 + (ink - 1) * smoothstep(1 - L / zone)
            if free_end:
                f *= 1 + (ink - 1) * smoothstep(1 - (L[-1] - L) / zone)
        return f

    @staticmethod
    def _sides(T, h, f, closed, span=3):
        """Split modulated width into left/right offsets.

        Where a stroke thins (f < 1) the convex (outer) edge stays where it
        would be at full width and only the concave (counter) side moves in,
        so shoulders thin from inside without notching the outline.
        """
        n = len(T)
        idx = np.arange(n)
        a = T[(idx - span) % n] if closed else T[np.clip(idx - span, 0, n - 1)]
        b = T[(idx + span) % n] if closed else T[np.clip(idx + span, 0, n - 1)]
        cross = a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]      # >0: bends toward the left normal
        k = np.clip(np.abs(cross) / 0.04, 0, 1)             # 0 on straights, 1 on curves
        sgn = np.sign(cross)
        total = 2 * h * f
        outer = h * (1 - k) * f + h * k                     # curves keep the outer edge
        outer = np.minimum(outer, total * 0.97)
        inner = total - outer
        hl = np.where(sgn > 0, inner, outer)
        hr = np.where(sgn > 0, outer, inner)
        straight = k == 0
        hl[straight] = hr[straight] = h[straight] * f[straight]
        return _smooth(hl, closed), _smooth(hr, closed)

    def _stroke_path(self, st, others):
        out = []
        pieces = [st["pts"]] if st["closed"] else split_corners(st["pts"])
        mitre = getattr(self.S, "join", "mitre") == "mitre"
        ends = []                         # (start, end) edge info per piece, for mitre joins
        for k, pc in enumerate(pieces):
            closed = st["closed"]
            P = resample(pc, closed=closed)
            if len(P) < 3:
                P = resample(pc, closed=closed, step=1.0)
            T = tangents(P, closed=closed)
            h, N = self._half_width(T, st["wf"])
            f = self._modulate(P, T, st, others, closed)
            hl, hr = self._sides(T, h, f, closed)
            h = (hl + hr) / 2
            left, right = P + N * hl[:, None], P - N * hr[:, None]
            path = pathops.Path()
            if closed:
                for edge in (left, right[::-1]):
                    E = np.vstack([edge, edge[:1]])
                    segs = fit_open(E)
                    path.moveTo(*segs[0][0])
                    for c in segs:
                        path.cubicTo(*c[1], *c[2], *c[3])
                    path.close()
                out.append(pathops.simplify(path, fix_winding=True))
                continue
            # caps: internal corner splits get round caps (or butt + mitre patch)
            inner_cap = "butt" if mitre else "round"
            cap_s = inner_cap if k > 0 else st["cap"]
            cap_e = inner_cap if k < len(pieces) - 1 else st["cap"]
            ends.append(((P[0], T[0], left[0].copy(), right[0].copy()),
                         (P[-1], T[-1], left[-1].copy(), right[-1].copy())))
            Ls, Rs = fit_open(left), fit_open(right[::-1])
            path.moveTo(*Ls[0][0])
            for c in Ls:
                path.cubicTo(*c[1], *c[2], *c[3])
            self._cap(path, P[-1], T[-1], h[-1], cap_e, left[-1], right[-1], forward=True)
            for c in Rs:
                path.cubicTo(*c[1], *c[2], *c[3])
            self._cap(path, P[0], -T[0], h[0], cap_s, right[0], left[0], forward=True)
            path.close()
            out.append(pathops.simplify(path, fix_winding=True))
        if mitre:
            for (_, (pc, a, le, re)), ((_, b, ls, rs), _) in zip(ends[:-1], ends[1:]):
                patch = _mitre_patch(pc, a, b, le, re, ls, rs)
                if patch is not None:
                    out.append(patch)
        return out

    @staticmethod
    def _cap(path, c, t, h, kind, frm, to, forward=True):
        c = (np.asarray(frm) + np.asarray(to)) / 2      # sides may be asymmetric
        h = float(np.linalg.norm(np.asarray(frm) - np.asarray(to))) / 2
        if kind == "round":
            a0 = math.atan2(*(frm - c)[::-1])
            a1 = a0 - math.pi
            for p1, p2, p3 in _arc_cubics(c, h, a0, a1):
                path.cubicTo(*p1, *p2, *p3)
        elif kind == "butt":
            path.lineTo(*to)
        elif kind == "square":
            path.lineTo(*(frm + t * h))
            path.lineTo(*(to + t * h))
            path.lineTo(*to)
        else:
            path.lineTo(*to)

    # result -------------------------------------------------------------
    def shape(self):
        approx = [self._approx(s) for s in self.strokes]
        builder = pathops.OpBuilder(fix_winding=True, keep_starting_points=False)
        for i, st in enumerate(self.strokes):
            others = shapely.union_all([a for j, a in enumerate(approx) if j != i]) if len(approx) > 1 else None
            for p in self._stroke_path(st, others):
                builder.add(p, pathops.PathOp.UNION)
        for x, y, r, rnd in self.dots:
            p = pathops.Path()
            if rnd:
                circle_path(p, x, y, r)
            else:
                p.moveTo(x - r, y - r); p.lineTo(x + r, y - r); p.lineTo(x + r, y + r); p.lineTo(x - r, y + r); p.close()
            builder.add(p, pathops.PathOp.UNION)
        for p in self.extra:
            builder.add(p, pathops.PathOp.UNION)
        g = builder.resolve()
        for c in self.cuts:
            x0, y0, x1, y1 = c.bounds
            r = pathops.Path()
            r.moveTo(x0, y0); r.lineTo(x1, y0); r.lineTo(x1, y1); r.lineTo(x0, y1); r.close()
            g = pathops.op(g, r, pathops.PathOp.DIFFERENCE)
        if self.clip is not None:
            lo, hi = self.clip
            r = pathops.Path()
            r.moveTo(-300, lo); r.lineTo(1300, lo); r.lineTo(1300, hi); r.lineTo(-300, hi); r.close()
            g = pathops.op(g, r, pathops.PathOp.INTERSECTION)
        return g

    def geom(self):
        g = self.shape()
        if self.S.slant and not self.raw:
            g = skew(g, self.S.slant, (300, 270))
        return g


def skew(path, deg, origin):
    tan = math.tan(math.radians(deg))
    return path.transform(1.0, 0.0, tan, 1.0, -tan * origin[1], 0.0)


def to_glyph(path):
    """pathops.Path -> (TrueType glyph, xMin)."""
    from fontTools.pens.cu2quPen import Cu2QuPen
    from fontTools.pens.ttGlyphPen import TTGlyphPen
    pen = TTGlyphPen(None)
    path.draw(Cu2QuPen(pen, max_err=1.0, reverse_direction=True))
    glyph = pen.glyph()
    b = path.bounds
    return glyph, (round(b[0]) if b else 0)


def install(B):
    B.Glyph = BezGlyph
