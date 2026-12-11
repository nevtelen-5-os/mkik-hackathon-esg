"""Kamara ESG – a jel és a szóvédjegy geometriája.

Minden alak primitívekből (téglalap, kör, sokszög) épül; a végső kontúrt a skia-pathops
logikai műveletei adják. Nincs betűkészletből gépelt szöveg a logóban.
Koordináták: y felfelé, alapvonal = 0, egység: u = 100.
"""
import math
import pathops
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen

K = 0.5522847498
U_ = 100.0          # u: a szóvédjegy szárvastagsága
XH = 5 * U_         # x-magasság
CAP = 7 * U_        # verzálmagasság
ST = U_             # szár
BIG = 1e4


# ---------------------------------------------------------------- primitívek
def circle(cx, cy, r):
    p = pathops.Path()
    k = r * K
    p.moveTo(cx + r, cy)
    p.cubicTo(cx + r, cy + k, cx + k, cy + r, cx, cy + r)
    p.cubicTo(cx - k, cy + r, cx - r, cy + k, cx - r, cy)
    p.cubicTo(cx - r, cy - k, cx - k, cy - r, cx, cy - r)
    p.cubicTo(cx + k, cy - r, cx + r, cy - k, cx + r, cy)
    p.close()
    return p


def poly(pts):
    p = pathops.Path()
    p.moveTo(*pts[0])
    for q in pts[1:]:
        p.lineTo(*q)
    p.close()
    return p


def rect(x0, y0, x1, y1):
    return poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])


def union(*ps):
    out = ps[0]
    for q in ps[1:]:
        out = pathops.op(out, q, pathops.PathOp.UNION)
    return out


def diff(a, *bs):
    for b in bs:
        a = pathops.op(a, b, pathops.PathOp.DIFFERENCE)
    return a


def inter(a, b):
    return pathops.op(a, b, pathops.PathOp.INTERSECTION)


def ring(cx, cy, R, r):
    return diff(circle(cx, cy, R), circle(cx, cy, r))


def band(a, b, t):
    """t vastagságú sáv az a→b szakasz körül (a végein túlnyújtva, utólag vágjuk)."""
    (ax, ay), (bx, by) = a, b
    L = math.hypot(bx - ax, by - ay)
    dx, dy = (bx - ax) / L, (by - ay) / L
    nx, ny = -dy * t / 2, dx * t / 2
    e = 400
    ax, ay, bx, by = ax - dx * e, ay - dy * e, bx + dx * e, by + dy * e
    return poly([(ax + nx, ay + ny), (bx + nx, by + ny), (bx - nx, by - ny), (ax - nx, ay - ny)])


def shift(p, dx, dy=0, s=1.0):
    out = pathops.Path()
    pen = TransformPen(out.getPen(), (s, 0, 0, s, dx, dy))
    p.draw(pen)
    return out


def bounds(p):
    return p.bounds


def to_svg_d(p, dx=0, dy=0, s=1.0):
    """y-tükrözve SVG path-adat: (x, y) -> (dx + s·x, dy − s·y)."""
    pen = SVGPathPen(None, ntos=lambda v: ("%.3f" % v).rstrip("0").rstrip("."))
    p.draw(TransformPen(pen, (s, 0, 0, -s, dx, dy)))
    return pen.getCommands()


# ---------------------------------------------------------------- a jel: ZÁRÓSOR
# 8 × 8 egység. Három sor (2 magas), köztük 1 egység. Az utolsó sor: 5 széles sáv,
# 1 egység rés, 2 × 2 négyzet. Minden méret egész egység.
MARK_N = 8


def mark_parts(m=100.0):
    rows = union(rect(0, 6 * m, 8 * m, 8 * m),
                 rect(0, 3 * m, 8 * m, 5 * m),
                 rect(0, 0, 5 * m, 2 * m))
    cell = rect(6 * m, 0, 8 * m, 2 * m)
    return rows, cell


# ---------------------------------------------------------------- betűk
def g_K():
    stem = rect(0, 0, ST, CAP)
    box = rect(ST - 1, 0, 2000, CAP)
    t = 108
    arm_a, arm_b = (ST, 250), (505, CAP)          # a kar tengelye
    arm = inter(band(arm_a, arm_b, t), box)
    # a láb a kar tengelyének egy pontjából indul
    k = 0.30
    c = (arm_a[0] + (arm_b[0] - arm_a[0]) * k, arm_a[1] + (arm_b[1] - arm_a[1]) * k)
    leg = inter(band(c, (530, 0), t + 6), box)
    # a láb csak a kar alsó éle alatt látszik
    ax, ay = arm_a
    bx, by = arm_b
    below = poly([(ax - 600, ay - 600 * (by - ay) / (bx - ax)), (bx + 600, by + 600 * (by - ay) / (bx - ax)),
                  (bx + 600, -BIG), (ax - 600, -BIG)])
    leg = inter(leg, below)
    g = union(stem, arm, leg)
    return g, bounds(g)[2]


def g_a():
    R, r = 250, 150
    g = union(ring(R, R, R + 6, r), rect(2 * R - ST, 0, 2 * R, XH))
    g = diff(g, rect(2 * R, -50, 2 * R + 50, XH + 50))
    return g, 2 * R


def arch(cx, R=200, r=100, cy=300):
    half = inter(ring(cx, cy, R, r), rect(cx - R - 1, cy, cx + R + 1, cy + R + 1))
    return half


def g_m():
    g = union(rect(0, 0, ST, XH),
              arch(200), rect(300, 0, 400, 300),
              arch(500), rect(600, 0, 700, 300))
    return g, 700


def g_r():
    # a váll vízszintes vágással zárul (y = 370), mint az S végződései
    a = diff(arch(200), rect(200, 0, 900, 370))
    g = union(rect(0, 0, ST, XH), a)
    return g, bounds(g)[2]


def g_E():
    g = union(rect(0, 0, ST, CAP), rect(0, CAP - ST, 450, CAP), rect(0, 300, 410, 400), rect(0, 0, 450, ST))
    return g, 450


def g_S():
    # két érintő gyűrű: felső R 190, alsó R 210; közös sávjuk y = 320…420
    cx = 210
    up = diff(ring(cx, 510, 190, 90), rect(cx, 0, 900, 545))     # jobb alsó negyed ki, vízszintes végződés
    lo = diff(ring(cx, 210, 210, 110), rect(-100, 175, cx, 900))  # bal felső negyed ki, vízszintes végződés
    return union(up, lo), 420


def g_G():
    R, r, c = 355, 255, 350
    g = diff(ring(c, c, R, r), rect(c + 40, c, 900, 545))          # nyílás, vízszintes végződés
    bar = inter(rect(c + 30, c - ST, 900, c), circle(c, c, R))    # vízszintes kar
    return union(g, bar), c + R


GLYPHS = {"K": g_K, "a": g_a, "m": g_m, "r": g_r, "E": g_E, "S": g_S, "G": g_G}

# betűközök (a megelőző betű jobb széle és a következő bal széle között), kézzel kiegyenlítve
SPACING = [("K", 0), ("a", 28), ("m", 78), ("a", 62), ("r", 78), ("a", 22),
           ("E", 300), ("S", 62), ("G", 58)]


def wordmark():
    """A teljes „Kamara ESG" szóvédjegy egyetlen kontúrként + a betűk pozíciói."""
    x = 0.0
    parts, pos = [], []
    for ch, gap in SPACING:
        g, adv = GLYPHS[ch]()
        x += gap
        parts.append(shift(g, x))
        pos.append((ch, x, adv))
        x += adv
    return union(*parts), x, pos


if __name__ == "__main__":
    wm, w, pos = wordmark()
    print("szóvédjegy szélesség:", w, "határok:", bounds(wm))
    for p in pos:
        print(p)
