#!/usr/bin/env python3
"""Lábnyom pitch deck generator.

Rerun after screenshots land in ../deck_assets/:
    cd labnyom/deck
    .venv/bin/python build_deck.py            # -> Labnyom.pptx
    .venv/bin/python build_deck.py --render   # + Labnyom.pdf + render/slide-N.png

(First time: python3 -m venv .venv && .venv/bin/pip install python-pptx)

Screenshot slots (file name in labnyom/deck_assets/, first match wins):
    slide 3  start      -> start*.png | *start*.png
    slide 3  questions  -> question*.png | kerdes*.png
    slide 3  results    -> result*.png | eredmeny*.png
    slide 4  trace      -> trace.png  (drawer only)
    slide 5  review     -> review.png (the "sum of rows = statement total" band)
    slide 6  privacy    -> privacy_blocked.png (red badge + popover)
    slide 7  cost       -> cost.png (the "Költség: 0 API-hívás, 0 Ft" block)
    slide 10 download   -> download.png (download page hero)
Crop boxes are in CROPS (px of a 2880x1800 screenshot). No device frames.
"""
import glob
import os
import subprocess
import sys

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.environ.get("LABNYOM_ASSETS", os.path.join(HERE, "..", "deck_assets"))
OUT = os.path.join(HERE, "Labnyom.pptx")

# ---------------------------------------------------------------------------
# Scores (official ellenorzo.py). While SCORES_CONFIRMED is False, slide 7
# shows a visible "IDEIGLENES" tag.
SCORES = [
    ("Kovászos Kenyér", "54/54", "30/30 pont · 2/2 anomália"),
    ("Precízfém", "54/54", "30/30 pont · 4/4 anomália"),
    ("Tiszaút Trans", "54/54", "30/30 pont · 4/4 anomália"),
    ("Stresszteszt-cég*", "54/54", "30/30 pont · 12/12 anomália"),
]
SCORES_CONFIRMED = True
# ---------------------------------------------------------------------------

SLOTS = {
    "start": ["start.png", "start*.png", "*start*.png"],
    "questions": ["questions.png", "question*.png", "kerdes*.png"],
    "results": ["result.png", "result*.png", "eredmeny*.png"],
    "trace": ["trace.png", "drawer*.png", "forras*.png"],
    "review": ["review.png", "review*.png"],
    "privacy": ["privacy_blocked.png", "privacy*.png"],
    "cost": ["cost.png"],
    "download": ["download.png"],
}

# Crop boxes (left, top, right, bottom) in px of a 2880x1800 screenshot;
# scaled to the real image size. Missing key = whole image.
CROPS = {
    "start": (300, 0, 2600, 1450),          # headline + the empty report
    "questions": (320, 0, 2560, 1425),      # yes/no rows inside the report
    "results": (300, 150, 2580, 1800),      # report head, four key figures, 30/30
    "trace": (1320, 0, 2880, 1800),         # the trace drawer only
    "review": (360, 505, 2520, 650),        # "sorok = végösszeg, egyezik" band
    "privacy": (1820, 0, 2880, 760),        # blocked-send bar + privacy popover
    "cost": (1930, 415, 2830, 855),         # popover "Költség" block: 0 API-hívás, 0 Ft
    "download": (300, 40, 1900, 791),       # download page hero
}

FONT = "Arial"  # metric-safe: Arial in PowerPoint/Keynote, Liberation Sans in LibreOffice
INK = RGBColor(0x11, 0x12, 0x11)
DARK_BG = RGBColor(0x0E, 0x10, 0x0F)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
GRAY = RGBColor(0x5F, 0x64, 0x61)        # secondary text on white
GRAY_ON_DARK = RGBColor(0xA3, 0xA9, 0xA5)
TINT = RGBColor(0xF3, 0xF5, 0xF3)        # card fill on white
TINT_DARK = RGBColor(0x1A, 0x1D, 0x1B)   # card fill on dark
LINE = RGBColor(0xDA, 0xDE, 0xDB)
GREEN = RGBColor(0x2E, 0x9E, 0x6B)       # the one accent

W, H = 13.333, 7.5
M = 0.75  # side margin


def find_asset(key):
    for pat in SLOTS[key]:
        hits = sorted(glob.glob(os.path.join(ASSETS, pat)))
        if hits:
            return hits[0]
    return None


def bg(slide, color):
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def text(slide, x, y, w, h, runs, size=16, color=INK, bold=False,
         align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, spacing=None, line=None):
    """runs: str | list of paragraphs; paragraph = str | list of (text, opts)."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = anchor
    paras = runs if isinstance(runs, list) else [runs]
    for i, p in enumerate(paras):
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        para.alignment = align
        if spacing is not None and i > 0:
            para.space_before = Pt(spacing)
        if line is not None:
            para.line_spacing = line
        segs = p if isinstance(p, list) else [(p, {})]
        for seg, o in segs:
            r = para.add_run()
            r.text = seg
            f = r.font
            f.name = FONT
            f.size = Pt(o.get("size", size))
            f.bold = o.get("bold", bold)
            f.color.rgb = o.get("color", color)
    return tb


def rect(slide, x, y, w, h, fill, radius=0.08, line=None):
    shp = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE,
                                 Inches(x), Inches(y), Inches(w), Inches(h))
    if radius:
        shp.adjustments[0] = radius
    shp.fill.solid()
    shp.fill.fore_color.rgb = fill
    if line is None:
        shp.line.fill.background()
    else:
        shp.line.color.rgb = line
        shp.line.width = Pt(0.75)
    _nostyle(shp)
    return shp


def _nostyle(shp):
    """Drop the theme style ref so no renderer adds the default shadow."""
    st = shp._element.find('{http://schemas.openxmlformats.org/presentationml/2006/main}style')
    if st is not None:
        shp._element.remove(st)


def dot(slide, x, y, d, color):
    shp = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x), Inches(y), Inches(d), Inches(d))
    shp.fill.solid()
    shp.fill.fore_color.rgb = color
    shp.line.fill.background()
    _nostyle(shp)
    return shp


def screenshot(slide, key, x, y, w, h, dark=False):
    path = find_asset(key)
    if not path:
        r = rect(slide, x, y, w, h, TINT_DARK if dark else TINT, radius=0.03)
        r.name = f"SLOT_{key}"
        text(slide, x, y, w, h, f"képernyőkép: {key}", size=12,
             color=GRAY_ON_DARK if dark else GRAY, align=PP_ALIGN.CENTER,
             anchor=MSO_ANCHOR.MIDDLE)
        return False
    iw, ih = Image.open(path).size
    sc = iw / 2880.0
    l, t, r, b = [v * sc for v in CROPS.get(key, (0, 0, iw / sc, ih / sc))]
    l, t, r, b = max(0, l), max(0, t), min(iw, r), min(ih, b)
    slot_ratio = w / h
    box_ratio = (r - l) / (b - t)
    if box_ratio > slot_ratio:      # box too wide: trim its right side
        r = l + (b - t) * slot_ratio
    else:                           # box too tall: trim its bottom
        b = t + (r - l) / slot_ratio
    pic = slide.shapes.add_picture(path, Inches(x), Inches(y), Inches(w), Inches(h))
    pic.crop_left, pic.crop_top = l / iw, t / ih
    pic.crop_right, pic.crop_bottom = 1 - r / iw, 1 - b / ih
    pic.line.color.rgb = LINE if not dark else TINT_DARK
    pic.line.width = Pt(0.75)
    pic.name = f"SHOT_{key}"
    return True


def header(slide, eyebrow, title, dark=False, w=None):
    text(slide, M, 0.62, w or W - 2 * M, 0.35, eyebrow, size=15, color=GREEN, bold=True)
    text(slide, M, 1.0, w or W - 2 * M, 1.2, title, size=38, bold=True,
         color=WHITE if dark else INK, line=1.05)


def notes(slide, s):
    slide.notes_slide.notes_text_frame.text = s


# ---------------------------------------------------------------------------
prs = Presentation()
prs.slide_width = Inches(W)
prs.slide_height = Inches(H)
BLANK = prs.slide_layouts[6]
used = {}

# 1 — Title --------------------------------------------------------------------
s = prs.slides.add_slide(BLANK)
bg(s, DARK_BG)
text(s, M, 2.05, 11, 0.4, "ESG-jelentés kisvállalkozásoknak", size=18, color=GREEN, bold=True)
text(s, M, 2.5, 11, 1.6, "Lábnyom", size=110, bold=True, color=WHITE)
text(s, M, 4.45, 11, 1.0,
     "A számlákból kész jelentés. Egyetlen fájl, teljesen offline.",
     size=28, color=GRAY_ON_DARK)
text(s, M, 6.55, 11, 0.35, "MKIK AI Hackathon  ·  2026. december 11.", size=14, color=GRAY_ON_DARK)
notes(s, "Jó estét! Ez a Lábnyom. Egy kisvállalkozás odaadja neki az éves számláit, "
         "Excel-nyilvántartásait, akár szkennelt papírokat is, és pár perc alatt kész ESG-jelentést kap belőle, "
         "a VSME 54 adatpontjával. Az egész egyetlen HTML-fájl: dupla kattintás, bármilyen böngészőben fut, "
         "internet nélkül. Nincs telepítés, nincs fiók, és semmi nem hagyja el a laptopot. "
         "A következő pár percben megmutatom, mit csinál, és miért lehet megbízni a számaiban.")

# 2 — Problem ----------------------------------------------------------------
s = prs.slides.add_slide(BLANK)
bg(s, WHITE)
header(s, "A probléma", "A megrendelő ESG-adatot kér.\nA kisvállalkozásnak nincs rá embere.")
cw = (W - 2 * M - 2 * 0.5) / 3
stats = [
    ("54", "adatpont, amit a nagyvállalat a VSME szerint elvárhat"),
    ("≈50", "dokumentum egy évben: számlák, Excelek, szkennelt kivonatok"),
    ("0", "IT-osztály, tanácsadó vagy ESG-szakértő a cégnél"),
]
for i, (n, lbl) in enumerate(stats):
    x = M + i * (cw + 0.5)
    text(s, x, 3.15, cw, 1.3, n, size=80, bold=True, color=GREEN if i == 0 else INK)
    text(s, x, 4.55, cw - 0.3, 0.9, lbl, size=17, color=GRAY, line=1.1)
text(s, M, 6.1, W - 2 * M, 0.5,
     "Aki nem tud adatot adni, kiesik a beszállítói láncból.", size=22, bold=True)
notes(s, "A nagyvállalatoknak kötelező az ESG-jelentés, és ezt a beszállítóiktól kérik be. "
         "A VSME-szabvány 54 adatpontot jelent: energia, kibocsátás, víz, hulladék, munkaerő, irányítás. "
         "Az adat megvan, ott van a számlákban, egy kis cégnél évente nagyjából ötven dokumentumban. "
         "Csak nincs, aki kiszámolja: nincs IT-osztály, nincs fenntarthatósági szakember. "
         "Aki pedig nem tud adatot adni, az kiesik a beszállítói láncból. Ezt a rést zárjuk be.")

# 3 — Demo flow ---------------------------------------------------------------
s = prs.slides.add_slide(BLANK)
bg(s, WHITE)
header(s, "Így működik", "Három lépés. Nincs telepítés, nincs fiók.")
gap = 0.45
cw = (W - 2 * M - 2 * gap) / 3
steps = [
    ("1", "Húzd be a mappát", "PDF-számlák, Excel-nyilvántartások, szkennelt kivonatok.", "start"),
    ("2", "Igen/nem kérdések", "Csak arra kérdez rá, amit a papírokból nem lehet tudni.", "questions"),
    ("3", "Kész a jelentés", "54 VSME-mező, JSON/CSV, PDF-riport, kitöltött beszállítói kérdőív.", "results"),
]
for i, (n, t, d, key) in enumerate(steps):
    x = M + i * (cw + gap)
    text(s, x, 2.05, cw, 0.5, [[(n + "  ", {"color": GREEN}), (t, {})]], size=24, bold=True)
    text(s, x, 2.6, cw, 0.8, d, size=16, color=GRAY, line=1.1)
    used[key] = screenshot(s, key, x, 3.6, cw, cw / 1.6)
notes(s, "Három lépés az egész. Egy: a vállalkozó behúzza a cég mappáját, benne PDF-számlák, Excel-táblák, "
         "akár ferdén szkennelt üzemanyag-kivonat is. Kettő: a program csak azt kérdezi meg, amit a papírokból "
         "nem lehet tudni, például van-e írásos környezetvédelmi szabályzat, igen vagy nem. "
         "Három: kész a jelentés: az 54 mező, a beadható JSON és CSV, egy PDF-riport, "
         "és a megrendelő beszállítói kérdőíve kitöltve. Most megmutatom élőben.")

# 4 — Traceability --------------------------------------------------------------
s = prs.slides.add_slide(BLANK)
bg(s, WHITE)
header(s, "Visszakövethetőség", "Minden szám kattintható,\negészen a számlasorig.", w=6.7)
chain = [
    ("Mező · E01", "Villamos energia · 28,562 MWh"),
    ("Képlet", "Σ elszámolt kWh, tárgyévre arányosítva"),
    ("Tétel · 2025-01 számla", "5 305 kWh × 31/62 nap = 2 652,5 kWh"),
    ("Forrás", "a számla PDF-oldala, a sor kiemelve"),
]
lx, ly, step = M, 2.75, 0.95
ln = s.shapes.add_connector(1, Inches(lx + 0.09), Inches(ly + 0.2),
                            Inches(lx + 0.09), Inches(ly + 0.2 + step * 3))
ln.line.color.rgb = LINE
ln.line.width = Pt(1.5)
_nostyle(ln)
for i, (k, v) in enumerate(chain):
    y = ly + i * step
    dot(s, lx, y + 0.11, 0.18, GREEN)
    text(s, lx + 0.45, y, 5.6, 0.3, k, size=13, color=GRAY, bold=True)
    text(s, lx + 0.45, y + 0.3, 5.6, 0.5, v, size=18, bold=True)
text(s, M, 6.55, 5.8, 0.4, "Tiszaút Trans Kft., mintacég · évhatáron átnyúló számla", size=12, color=GRAY)
TW = 4.9
used["trace"] = screenshot(s, "trace", W - M - TW, 0.62, TW, TW * 1800 / 1520)
notes(s, "A zsűri szúrópróbát fog csinálni, és ugyanezt teszi majd a megrendelő könyvvizsgálója is. "
         "Nálunk minden szám kattintható. Például a villamos energia: 28,562 megawattóra. Rákattintok, látom a képletet, "
         "alatta minden számlát. Az első számla decembertől januárig tart, ezért csak a januári 31 nap számít: "
         "5305 kilowattóra fele. És ott helyben megjelenik az eredeti PDF oldala, a sor sárgán kiemelve. "
         "Szkennelt kivonatnál ugyanígy a beolvasott kép sorát mutatja. Két kattintás a mezőtől a papírig.")

# 5 — Traps ---------------------------------------------------------------------
s = prs.slides.add_slide(BLANK)
bg(s, WHITE)
header(s, "Csapdák", "Amit a papírok elrontanak, észrevesszük.")
traps = [
    ("Hiányzó számla", "Pótlás a szomszédos mérőállásokból, jelezve."),
    ("Helyesbítő számla", "Csak a helyesbített mennyiség számít."),
    ("Évhatáron átnyúló", "A 2025-re eső rész, napok arányában."),
    ("Mértékegységek", "MJ, GJ, m³ × hőérték, tonna, PB-palack."),
    ("Nem üzemanyag", "AdBlue, autómosás, ablakmosó kiszűrve."),
    ("Rossz szkennelés", "Soronként liter × egységár = összeg."),
    ("Flottaváltozás", "Új és eladott rendszám: rákérdezünk."),
    ("Minimálbér", "Alatta lévő alapbér, óraszámmal arányosítva."),
]
g = 0.3
cw = (W - 2 * M - 3 * g) / 4
ch = 1.35
for i, (t, d) in enumerate(traps):
    col, row = i % 4, i // 4
    x = M + col * (cw + g)
    y = 2.3 + row * (ch + 0.25)
    rect(s, x, y, cw, ch, TINT, radius=0.06)
    text(s, x + 0.25, y + 0.2, cw - 0.5, 0.4, t, size=18, bold=True,
         color=GREEN if t == "Rossz szkennelés" else INK)
    text(s, x + 0.25, y + 0.62, cw - 0.5, 0.7, d, size=14, color=GRAY, line=1.1)
text(s, M, 5.5, W - 2 * M, 0.3,
     "Tiszaút Trans, augusztusi szkennelt kivonat: 3 oldal, 119/119 sor offline OCR-rel, a végösszeg forintra egyezik.",
     size=13, color=GRAY)
SW = W - 2 * M
used["review"] = screenshot(s, "review", M, 5.88, SW, SW * (583 - 416) / (2678 - 202))
notes(s, "A mintacégekbe szándékosan csapdákat tettek, és egy valódi cég papírjai is pont ilyenek. "
         "Hiányzik egy havi gázszámla: a mérőállásokból pótoljuk, és szólunk. Helyesbítő számla: nem adjuk össze az "
         "eredetivel. Évhatáron átnyúló számla: napok arányában osztjuk. MJ, GJ, tonna, PB-palack: átváltjuk. "
         "Az AdBlue nem üzemanyag. A legnehezebb a rosszul szkennelt, háromoldalas augusztusi kivonat: "
         "mind a 119 sort offline felismerjük, minden sorban liter szorozva egységár kell kiadja az összeget, "
         "és a sorok összege forintra egyezik a kivonat végösszegével.")

# 6 — Privacy -------------------------------------------------------------------
s = prs.slides.add_slide(BLANK)
bg(s, DARK_BG)
header(s, "Adatvédelem", "Az adat el sem indul a laptopról.", dark=True)
text(s, M, 2.0, W - 2 * M, 1.4, [[("0", {"size": 96, "bold": True, "color": GREEN}),
                                   ("   hálózati kérés. Nincs szerver, nincs felhő.", {"size": 24})]],
     color=WHITE)
PW = 4.2
px = W - M - PW
rows = [
    ("Megakadályoz", "CSP-szabály: a böngésző semmilyen kimenő kapcsolatot nem enged."),
    ("Észlel", "Minden kiküldési kísérletet elkapunk, mielőtt elindulna."),
    ("Jelez", "Pirosan kiírjuk, mi próbált kimenni, és hogy megállítottuk."),
]
for i, (t, d) in enumerate(rows):
    y = 3.75 + i * 0.95
    text(s, M, y, px - M - 0.5, 0.4, t, size=19, bold=True, color=WHITE)
    text(s, M, y + 0.4, px - M - 0.5, 0.6, d, size=15, color=GRAY_ON_DARK, line=1.1)
used["privacy"] = screenshot(s, "privacy", px, 3.45, PW, PW * 730 / (2880 - 1850), dark=True)
text(s, M, 6.7, W - 2 * M, 0.4,
     "Nincs EU-n kívüli adatfeldolgozó, mert nincs adatfeldolgozó. Nincs fiók, nincs API-kulcs.",
     size=16, color=GRAY_ON_DARK)
notes(s, "A számlák üzleti titkot tartalmaznak. A legjobb adatvédelem az, ha az adat el sem indul. "
         "A Lábnyom nulla hálózati kérést küld: a fájlba épített Content-Security-Policy a böngészővel tiltatja "
         "az összes kimenő kapcsolatot. Ha mégis bármi megpróbálna adatot kiküldeni, például egy amerikai AI-szerverre, "
         "elkapjuk, pirosan kiírjuk, és megállítjuk: észlel, jelez, megakadályoz, ahogy a feladat kérte. "
         "A felületen egy gombbal ki is lehet próbálni. Nincs EU-n kívüli feldolgozó, mert egyáltalán nincs feldolgozó.")

# 7 — Cost (data: labnyom/data/koltseg.json, docs/koltseg.md) --------------------------
s = prs.slides.add_slide(BLANK)
bg(s, WHITE)
header(s, "Költség", "1 000 cég egy éve: ≈7 Ft áram.")
cols_x = [M, M + 3.35, M + 4.95, M + 6.25]   # name | where | Ft/doc | Ft/1000 cég/év
cols_w = [3.25, 1.5, 1.2, 1.4]
TX_R = M + 7.65
rows = [
    ("Megoldás", "Adat helye", "Ft / dok.", "Ft / 1 000 cég / év", "head"),
    ("Lábnyom, helyben", "a saját gép", "≈0,0001", "≈7", "us"),
    ("Legolcsóbb EU-s felhő-OCR", "EU", "0,57", "26 100", ""),
    ("Claude Sonnet 5.5 (LLM)", "global / US", "3,12", "148 800", ""),
    ("AWS Textract Tables+Forms", "EU (Frankfurt)", "24,7", "1 132 100", ""),
]
ty, rh = 2.2, 0.52
for r, row in enumerate(rows):
    kind = row[4]
    y = ty + r * rh
    for c in range(4):
        if kind == "head":
            opts = dict(size=12, bold=True, color=GRAY)
        elif kind == "us":
            opts = dict(size=16, bold=True, color=GREEN)
        else:
            opts = dict(size=16, bold=(c == 0), color=INK if c != 1 else GRAY)
        text(s, cols_x[c], y, cols_w[c], rh, row[c], anchor=MSO_ANCHOR.MIDDLE,
             align=PP_ALIGN.RIGHT if c >= 2 else PP_ALIGN.LEFT, **opts)
    if r < len(rows) - 1:
        ln = s.shapes.add_connector(1, Inches(M), Inches(y + rh), Inches(TX_R), Inches(y + rh))
        ln.line.color.rgb = LINE if r else GRAY
        ln.line.width = Pt(0.75)
        _nostyle(ln)
CWD = W - M - (TX_R + 0.5)
used["cost"] = screenshot(s, "cost", TX_R + 0.5, 2.2, CWD, CWD * (870 - 505) / (2827 - 2077))
text(s, TX_R + 0.5, 2.3 + CWD * (870 - 505) / (2827 - 2077), CWD, 0.6,
     "Az eszköz minden futásnál kiírja.", size=12, color=GRAY, line=1.1)
text(s, M, 5.15, W - 2 * M, 0.4,
     "A felhő is olcsó. A valódi különbség: a számla el sem hagyja a gépet.", size=19, bold=True)
text(s, M, 5.65, W - 2 * M, 0.7,
     "Ha egyszer mégis szerver kellene: csak a ki nem bogozható szkennelt oldalak (≈2 / cég) mennének "
     "Google Document AI OCR-re, EU-régióba, hozzájárulással. ≈1 Ft / cég, az ingyenes kereten belül. "
     "Nyelvi modellt tartaléknak sem: számot találhat ki.", size=14, color=GRAY, line=1.1)
text(s, M, 6.7, W - 2 * M, 0.3,
     "Listaárak 2026. 12. 11-én olvasva · MNB-árfolyam: 1 USD = 339,83 Ft · helyi költség: 30 W × mért idő × 80 Ft/kWh "
     "· cégenként ≈51 dokumentum · részletek: docs/koltseg.md", size=10, color=GRAY)
notes(s, "Mennyibe kerül? Megmértük. Egy cég feldolgozása a laptopon tíz másodperc, ez áramban kevesebb mint "
         "egy fillér; ezer cég egy éve nagyjából hét forint. A legolcsóbb európai felhős szövegfelismerővel ugyanez "
         "huszonhatezer forint, egy nyelvi modellel százötvenezer, a legdrágább felhős táblázatfelismerővel egymillió felett. "
         "De legyünk őszinték: a felhő is olcsó. A valódi különbség az, hogy a számla el sem hagyja a gépet. "
         "Ha egyszer mégis kellene szerver, csak a kibogozhatatlan szkennelt oldalakat küldenénk EU-s OCR-re, "
         "nagyjából egy forint cégenként, nyelvi modellt pedig tartaléknak sem, mert számot találhat ki.")

# 8 — Accuracy & tests --------------------------------------------------------------
s = prs.slides.add_slide(BLANK)
bg(s, WHITE)
header(s, "Pontosság", "Mezőre pontosan, minden cégen.")
gap = 0.4
cw = (W - 2 * M - 3 * gap) / 4
for i, (name, score, detail) in enumerate(SCORES):
    x = M + i * (cw + gap)
    text(s, x, 2.15, cw, 1.0, score, size=60, bold=True, color=GREEN)
    text(s, x, 3.15, cw, 0.4, name, size=18, bold=True)
    text(s, x, 3.52, cw, 0.6, detail.split(" · "), size=14, color=GRAY, line=1.05)
text(s, M, 4.3, W - 2 * M, 0.5,
     "* Saját tesztcég a rejtett cég mintájára: távhő GJ-ban, MJ-os gáz, évhatáron átnyúló és helyesbítő számla, "
     "hiányzó hónap, zöldáram, LPG, PB-palack, részmunkaidős minimálbér.", size=12, color=GRAY, line=1.1)
if not SCORES_CONFIRMED:
    tag = rect(s, W - M - 2.6, 0.6, 2.6, 0.42, RGBColor(0xC0, 0x39, 0x2B), radius=0.3)
    tag.name = "PLACEHOLDER_TAG"
    text(s, W - M - 2.6, 0.6, 2.6, 0.42, "IDEIGLENES · megerősítendő", size=12, bold=True,
         color=WHITE, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
facts = [
    ("Determinisztikus", "Ugyanaz a mappa, ugyanaz az eredmény. Nyelvi modell nem számol."),
    ("Tesztelt", "node test/run_refs.js: mind a négy cég, a szervezői ellenőrző logikájával."),
    ("Gyors", "Beolvasás és számítás ≈0,5 mp. OCR ≈3 mp/oldal a háttérben, amíg a tulajdonos válaszol."),
]
fg = 0.5
fw = (W - 2 * M - 2 * fg) / 3
ln = s.shapes.add_connector(1, Inches(M), Inches(5.0), Inches(W - M), Inches(5.0))
ln.line.color.rgb = LINE
ln.line.width = Pt(1)
_nostyle(ln)
for i, (t, d) in enumerate(facts):
    x = M + i * (fw + fg)
    text(s, x, 5.25, fw, 0.4, t, size=18, bold=True)
    text(s, x, 5.7, fw, 0.9, d, size=15, color=GRAY, line=1.1)
notes(s, "Pontosság: a hivatalos ellenőrző szkript szerint mindhárom mintacégen 54-ből 54 mező egyezik, "
         "30-ból 30 pont, és minden anomáliát megtalálunk. A rejtett cégre is készültünk: építettünk egy saját "
         "tesztcéget távhővel, MJ-os gázzal, helyesbítő és hiányzó számlával, azon is 54 a 54-ből, 12 anomáliával. "
         "Ez azért lehetséges, mert nyelvi modell nem számol: a módszertan minden szabálya kódban van. "
         "Egy cég beolvasása és kiszámítása fél másodperc, a szkennelt oldalak a háttérben futnak, amíg a tulajdonos válaszol.")

# 9 — Architecture ----------------------------------------------------------------
s = prs.slides.add_slide(BLANK)
bg(s, WHITE)
header(s, "Felépítés", "Miért egyetlen fájl?")
bx, by, bw = M, 2.3, 5.9
layers = [
    ("Felület", "mappa, kérdések, eredmény"),
    ("Számítómotor", "54 mező, anomáliák"),
    ("pdf.js", "PDF-szöveg és oldalkép"),
    ("SheetJS", "Excel-nyilvántartások"),
    ("Tesseract (wasm)", "OCR, magyar nyelvi modell"),
]
bh = 0.62 + len(layers) * 0.72 + 0.12
rect(s, bx, by, bw, bh, WHITE, radius=0.04, line=LINE)
text(s, bx + 0.3, by + 0.2, bw - 0.6, 0.4,
     [[("Labnyom.html", {}), ("   ≈6,8 MB", {"color": GRAY, "bold": False, "size": 15})]],
     size=18, bold=True, color=GREEN)
for i, (t, d) in enumerate(layers):
    y = by + 0.7 + i * 0.72
    rect(s, bx + 0.3, y, bw - 0.6, 0.6, TINT, radius=0.12)
    text(s, bx + 0.5, y, 2.4, 0.6, t, size=15, bold=True, anchor=MSO_ANCHOR.MIDDLE)
    text(s, bx + 2.85, y, bw - 3.25, 0.6, d, size=13, color=GRAY, anchor=MSO_ANCHOR.MIDDLE)
rx = 7.4
reasons = [
    ("Szűz laptopon is fut", "Dupla kattintás modern böngészőben, offline."),
    ("Nincs mit feltörni", "Nincs szerver, adatbázis, API-kulcs."),
    ("Továbbadható", "E-mailben, pendrive-on, a könyvelőtől."),
    ("Fejlesztőknek", "Magyar README, tesztek, Docker (nginx)."),
]
for i, (t, d) in enumerate(reasons):
    y = 2.45 + i * 1.1
    text(s, rx, y, W - M - rx, 0.4, t, size=20, bold=True)
    text(s, rx, y + 0.43, W - M - rx, 0.6, d, size=15, color=GRAY, line=1.1)
notes(s, "Miért egyetlen fájl? Mert a feladat szerint szűz laptopon fogják kipróbálni. Minden benne van, "
         "nagyjából 7 megabájtban: a PDF-olvasó, az Excel-olvasó, a szövegfelismerő WebAssemblyben a magyar nyelvi "
         "modellel, és a számítómotor. Dupla kattintás, és fut bármelyik modern böngészőben, internet nélkül. "
         "Nincs szerver, amit üzemeltetni vagy feltörni kellene. Aki mégis szerveren akarja, annak van Docker, "
         "a repóban magyar README és automata tesztek.")

# 10 — Download -------------------------------------------------------------------
s = prs.slides.add_slide(BLANK)
bg(s, WHITE)
header(s, "Kipróbálás", "Letöltés, dupla katt, húzd rá a mappát.")
steps = [
    ("1", "Töltsd le", "Labnyom.html, ≈6,8 MB (ZIP-ben 4,2 MB)."),
    ("2", "Dupla katt", "Megnyílik a böngészőben, Windowson és Macen, internet nélkül."),
    ("3", "Húzd rá a céged mappáját", "Pár kérdés, és kész a jelentés, minden szám forrásával."),
]
DW = 5.9
dx = W - M - DW
for i, (n, t, d) in enumerate(steps):
    y = 2.35 + i * 1.3
    text(s, M, y, dx - M - 0.5, 0.5, [[(n + "  ", {"color": GREEN}), (t, {})]], size=24, bold=True)
    text(s, M + 0.45, y + 0.52, dx - M - 0.95, 0.7, d, size=16, color=GRAY, line=1.1)
used["download"] = screenshot(s, "download", dx, 2.35, DW, DW * (833 - 107) / (2213 - 666))
text(s, dx, 2.35 + DW * (833 - 107) / (2213 - 666) + 0.2, DW, 0.4,
     "Nincs telepítés, fiók vagy rendszergazda.", size=14, color=GRAY)
notes(s, "Hogyan jut el egy vállalkozóhoz? Letölti a Lábnyom HTML-fájlt, nagyjából hét megabájt, "
         "vagy megkapja ZIP-ben e-mailben, pendrive-on a könyvelőjétől vagy a kamarától. Dupla kattintás, "
         "megnyílik a böngészőben, Windowson és Macen is, internet nélkül. Ráhúzza a cég mappáját, "
         "válaszol pár kérdésre, és kész a jelentés, minden szám forrásával. Nincs telepítés, fiók, rendszergazda.")

# 11 — Next steps (+ bonus) -----------------------------------------------------------
s = prs.slides.add_slide(BLANK)
bg(s, DARK_BG)
header(s, "Tovább", "A jelentéstől a döntésig.", dark=True)
text(s, M, 2.3, 5.6, 0.4, "Mi változtatna a legtöbbet?", size=18, bold=True, color=WHITE)
text(s, M, 2.75, 5.6, 1.4, "98%", size=96, bold=True, color=GREEN)
text(s, M, 4.4, 5.4, 0.8, "Tiszaút Trans: a Scope 1+2 kibocsátás ennyi része a gázolajból jön.",
     size=16, color=GRAY_ON_DARK, line=1.1)
text(s, M, 5.35, 5.6, 0.5, "10% kevesebb gázolaj = −91,5 tCO2e évente", size=18, bold=True, color=WHITE)
rx = 7.0
text(s, rx, 2.3, W - M - rx, 0.4, "Következő lépések", size=18, bold=True, color=WHITE)
nexts = [
    "NAV Online Számla XML beolvasása",
    "Több év összevetése, bázisévhez mérve",
    "Nagyvállalati kérdőívek sablonként",
    "Terjesztés könyvelőkön, kamarán át",
]
for i, t in enumerate(nexts):
    y = 2.9 + i * 0.68
    dot(s, rx, y + 0.1, 0.14, GREEN)
    text(s, rx + 0.4, y, W - M - rx - 0.4, 0.5, t, size=18, color=WHITE)
text(s, M, 6.55, W - 2 * M, 0.4, "Lábnyom  ·  egy fájl, nulla felhő, minden szám visszakövethető",
     size=14, color=GRAY_ON_DARK)
notes(s, "A jelentés csak az első lépés. A program meg is mutatja, mi változtatna a legtöbbet. "
         "A fuvarozó mintacégnél a kibocsátás 98 százaléka gázolaj: ha tíz százalékkal kevesebbet fogyasztanak, "
         "az évente 91 és fél tonna CO2 megtakarítás. Ezt egy tulajdonos érti, és dönteni tud róla. "
         "Következő lépésként a NAV Online Számla adatait olvasnánk be közvetlenül, több évet hasonlítanánk össze, "
         "és könyvelőkön, a kamarán keresztül juttatnánk el a kisvállalkozásokhoz. Köszönjük!")

prs.save(OUT)
print("wrote", OUT)
print("screenshot slots:", {k: ("filled" if v else "EMPTY") for k, v in used.items()})
if not SCORES_CONFIRMED:
    print("NOTE: SCORES_CONFIRMED=False -> slide 7 shows IDEIGLENES tag")

if "--render" in sys.argv:
    subprocess.run(["soffice", "--headless", "--convert-to", "pdf", "--outdir", HERE, OUT],
                   check=True, stdout=subprocess.DEVNULL)
    rdir = os.path.join(HERE, "render")
    os.makedirs(rdir, exist_ok=True)
    for f in glob.glob(os.path.join(rdir, "slide-*.png")):
        os.remove(f)
    subprocess.run(["pdftoppm", "-png", "-r", "110", os.path.join(HERE, "Labnyom.pdf"),
                    os.path.join(rdir, "slide")], check=True)
    print("rendered:", sorted(os.listdir(rdir)))
