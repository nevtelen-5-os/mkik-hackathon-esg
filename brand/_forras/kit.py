"""Kamara ESG – közös készlet: színek, kontraszt, logó-SVG-k, szöveg→kontúr."""
import os
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
import geo

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FONTS = os.path.join(ROOT, "fonts")

# ---------------------------------------------------------------- színek
MKIK = [  # a mkik.hu app.css-ből és a nyitóoldal jelöléséből mért értékek
    ("#5DB47C", "Fő zöld", "gombok, kiemelt címek, nyelvválasztó (27 előfordulás)"),
    ("#367F5C", "Sötét zöld", "űrlapgombok, aktív menüpont (15 előfordulás)"),
    ("#232C31", "Szén", "hírcímek, naptár"),
    ("#566369", "Palaszürke", "folyószöveg, alcímek"),
]
C = {
    "tinta": "#12181A",
    "grafit": "#4A5358",
    "ko": "#667074",
    "vonal": "#E1E5E4",
    "papir": "#F4F6F5",
    "feher": "#FFFFFF",
    "zold": "#1B7F54",
    "zold_mely": "#0F5A3A",
    "zold_vil": "#5DB47C",
    "zold_tint": "#E6F2EB",
    "borostyan": "#8F5400",
    "borostyan_tint": "#FBF0DA",
}
NAMES = {
    "tinta": ("Tinta", "Ink"), "grafit": ("Grafit", "Graphite"), "ko": ("Kő", "Stone"),
    "vonal": ("Vonal", "Rule"), "papir": ("Papír", "Paper"), "feher": ("Fehér", "White"),
    "zold": ("Kamarazöld", "Chamber green"), "zold_mely": ("Mélyzöld", "Deep green"),
    "zold_vil": ("Világos zöld", "Light green"), "zold_tint": ("Zöld alap", "Green tint"),
    "borostyan": ("Borostyán", "Amber"), "borostyan_tint": ("Borostyán alap", "Amber tint"),
}


def rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def lum(h):
    def f(c):
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = rgb(h)
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def contrast(a, b):
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def cmyk(h):
    r, g, b = [v / 255 for v in rgb(h)]
    k = 1 - max(r, g, b)
    if k >= 0.999:
        return (0, 0, 0, 100)
    return tuple(round(100 * v) for v in ((1 - r - k) / (1 - k), (1 - g - k) / (1 - k), (1 - b - k) / (1 - k), k))


# ---------------------------------------------------------------- logó
M = geo.CAP / geo.MARK_N            # a jel egysége a lockupban: 87,5
ROWS, CELL = geo.mark_parts(100)    # önálló jel: 800 × 800
WM, WM_W, WM_POS = geo.wordmark()
GAP = 3 * M                         # jel–szó távolság
LOCK_W = 8 * M + GAP + WM_W
PAD = 8                             # túlfutás (G, S, a) a viewBoxban


def mark_svg(rows=C["tinta"], cell=C["zold"], attrs=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 800" {attrs}>'
            f'<path fill="{rows}" d="{geo.to_svg_d(ROWS, 0, 800)}"/>'
            f'<path fill="{cell}" d="{geo.to_svg_d(CELL, 0, 800)}"/></svg>')


def wordmark_svg(ink=C["tinta"], attrs=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{-PAD} {-PAD} {WM_W + 2 * PAD:.1f} {700 + 2 * PAD}" {attrs}>'
            f'<path fill="{ink}" d="{geo.to_svg_d(WM, 0, 700)}"/></svg>')


def lockup_inner(ink, cell, x=0, y=0):
    rows, c = geo.mark_parts(M)
    return (f'<path fill="{ink}" d="{geo.to_svg_d(rows, x, y + 700)}"/>'
            f'<path fill="{cell}" d="{geo.to_svg_d(c, x, y + 700)}"/>'
            f'<path fill="{ink}" d="{geo.to_svg_d(WM, x + 8 * M + GAP, y + 700)}"/>')


def lockup_svg(ink=C["tinta"], cell=C["zold"], attrs=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{-PAD} {-PAD} {LOCK_W + 2 * PAD:.1f} {700 + 2 * PAD}" {attrs}>'
            + lockup_inner(ink, cell) + '</svg>')


# ---------------------------------------------------------------- szöveg → kontúr (Geist, OFL)
_fonts = {}


def _font(wght, mono=False):
    key = (wght, mono)
    if key not in _fonts:
        f = TTFont(os.path.join(FONTS, "GeistMono[wght].ttf" if mono else "Geist[wght].ttf"))
        _fonts[key] = instancer.instantiateVariableFont(f, {"wght": wght})
    return _fonts[key]


def text_path(text, size, wght=500, track=0.0, x=0, y=0, mono=False):
    """A szöveg SVG path-adata (alapvonal: y), és a szélessége. Nem marad benne betűkészlet-hivatkozás."""
    f = _font(wght, mono)
    gs, cmap, upm = f.getGlyphSet(), f.getBestCmap(), f["head"].unitsPerEm
    s = size / upm
    pen = SVGPathPen(gs, ntos=lambda v: ("%.2f" % v).rstrip("0").rstrip("."))
    cx = x
    for ch in text:
        g = cmap.get(ord(ch))
        if g is None:
            continue
        gs[g].draw(TransformPen(pen, (s, 0, 0, -s, cx, y)))
        cx += gs[g].width * s + track * size
    return pen.getCommands(), cx - x - track * size


ENDORSE = "MKIK ESG Hackathon 2026"
ENDORSE_CAP = 1.5 * geo.U_          # a sor verzálmagassága: 1,5u


def endorse_svg(ink=C["tinta"], cell=C["zold"], sub=None, attrs=""):
    """Lockup + alatta a leíró sor szövegként (Geist Medium, kontúrrá alakítva),
    balra a szóvédjegy K szárához igazítva; verzálmagasság 1,5u, távolság 3 jel-egység."""
    sub = sub or ink
    size = ENDORSE_CAP / 0.71
    d, _ = text_path(ENDORSE, size, 500, 0.02, x=8 * M + GAP, y=700 + 3 * M + ENDORSE_CAP)
    h = 700 + 3 * M + ENDORSE_CAP
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{-PAD} {-PAD} {LOCK_W + 2 * PAD:.1f} {h + 2 * PAD:.1f}" {attrs}>'
            + lockup_inner(ink, cell) + f'<path fill="{sub}" d="{d}"/></svg>'), h, size


def icon_svg(size=1024, bg=C["tinta"], rows="#FFFFFF", cell=C["zold_vil"], radius=0.2237, attrs=""):
    m = size / 16                       # a jel a felület felét tölti ki: 8 egység a 16-ból
    r, c = geo.mark_parts(m)
    o = 4 * m
    rr = size * radius
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" {attrs}>'
            f'<rect width="{size}" height="{size}" rx="{rr:.1f}" fill="{bg}"/>'
            f'<path fill="{rows}" d="{geo.to_svg_d(r, o, o + 8 * m)}"/>'
            f'<path fill="{cell}" d="{geo.to_svg_d(c, o, o + 8 * m)}"/></svg>')


def favicon_svg():
    # 16 × 16 képpont: 1 egység = 2 px, minden él képpontrácsra esik; sötét módban világos sorok
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">'
            '<style>.r{fill:#12181A}.c{fill:#1B7F54}@media(prefers-color-scheme:dark){.r{fill:#fff}.c{fill:#5DB47C}}</style>'
            '<path class="r" d="M0 0h16v4H0zM0 6h16v4H0zM0 12h10v4H0z"/><path class="c" d="M12 12h4v4h-4z"/></svg>')
