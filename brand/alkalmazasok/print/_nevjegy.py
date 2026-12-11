"""Névjegy SVG-k (85 × 55 mm, szöveg kontúrként). Futtatás: PYTHONDONTWRITEBYTECODE=1 python3 _nevjegy.py"""
import os, re
HERE = os.path.dirname(os.path.abspath(__file__))
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
BRAND = os.path.join(HERE, "..", "..")
C = {"tinta": "#12181A", "grafit": "#4A5358", "ko": "#667074", "zold": "#1B7F54", "zold_vil": "#5DB47C"}
_f = {}

def text_path(text, size, wght, track, x, y, mono=False):
    k = (wght, mono)
    if k not in _f:
        _f[k] = instancer.instantiateVariableFont(TTFont(os.path.join(BRAND, "fonts", "GeistMono[wght].ttf" if mono else "Geist[wght].ttf")), {"wght": wght})
    f = _f[k]
    gs, cmap, s = f.getGlyphSet(), f.getBestCmap(), size / f["head"].unitsPerEm
    pen = SVGPathPen(gs, ntos=lambda v: ("%.3f" % v).rstrip("0").rstrip("."))
    cx = x
    for ch in text:
        g = cmap[ord(ch)]
        gs[g].draw(TransformPen(pen, (s, 0, 0, -s, cx, y)))
        cx += gs[g].width * s + track * size
    return pen.getCommands(), cx - x - track * size

def lockup(name):
    """A márkalogó path-jai (0 0 origó, cap-magasság 700), és a lockup szélessége."""
    t = open(os.path.join(BRAND, "logo", name)).read()
    vb = [float(v) for v in re.search(r'viewBox="([^"]+)"', t).group(1).split()]
    return re.search(r'<svg[^>]*>(.*)</svg>', t, re.S).group(1), vb[2] + 2 * vb[0]
W, H, MG = 85, 55, 6

def tp(text, size, wght, color, x, y, mono=False, anchor="start", track=0.0):
    d, w = text_path(text, size, wght, track, 0, 0, mono)
    if anchor == "end":
        x -= w
    return f'<path fill="{color}" transform="translate({x:.3f} {y:.3f})" d="{d}"/>'

def svg(bg, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}mm" height="{H}mm" viewBox="0 0 {W} {H}">'
            f'<rect width="{W}" height="{H}" fill="{bg}"/>{body}</svg>\n')

# előlap
lh = 3.4                       # lockup magassága (mm) = cap-magasság 700 egység
s = lh / 700
front = (f'<g transform="translate({MG} {MG}) scale({s:.6f})">{lockup("kamaraesg_lockup.svg")[0]}</g>'
         + tp("Név Vezetéknév", 3.6, 600, C["tinta"], MG, 43.6, track=-0.01)
         + tp("Csapattag", 2.6, 400, C["grafit"], MG, H - MG)
         + tp("kamaraesg.hu", 2.6, 500, C["zold"], W - MG, H - MG, anchor="end"))
# hátlap: fehér lockup középen
lw = 40
s2 = lw / lockup("kamaraesg_lockup_feher.svg")[1]
x0, y0 = (W - lw) / 2, (H - 700 * s2) / 2
back = f'<g transform="translate({x0:.3f} {y0:.3f}) scale({s2:.6f})">{lockup("kamaraesg_lockup_feher.svg")[0]}</g>'
open(os.path.join(HERE, "nevjegy_elo.svg"), "w").write(svg("#FFFFFF", front))
open(os.path.join(HERE, "nevjegy_hat.svg"), "w").write(svg(C["tinta"], back))
