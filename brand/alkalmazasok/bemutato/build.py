#!/usr/bin/env python3
"""Kamara ESG – 2 perces bemutató: működés, telepítés, előnyök.

    ./render.sh                    # dia.html -> render/dia-N.png (3840x2160)
    python build.py                # -> KamaraESG_bemutato.pptx, _probafutas.pptx, .pdf

A diák teljes képernyős képek (a Geist betű így minden gépen pontos), a beszéd az előadói jegyzetben,
másodpercre. A _probafutas változat magától lapoz a jegyzet szerinti időkkel: azzal lehet órára gyakorolni.
"""
import os, sys
from lxml import etree
from PIL import Image
from pptx import Presentation
from pptx.util import Emu

HERE = os.path.dirname(os.path.abspath(__file__))

# (másodperc, beszéd)
DIAK = [
    (6,  "Jó estét! Ez a Kamara ESG: számlákból ESG-jelentés, a cég saját gépén, nulla forintért."),
    (14, "A nagyvállalat ESG-adatot kér a beszállítóitól, a VSME szerint 54 adatpontot. Az adat ott van a kis cég "
         "évi nagyjából ötven számlájában, csak nincs, aki kiszámolja. Aki nem tud adatot adni, kiesik a láncból."),
    (22, "Telepíteni nem kell semmit. Egyetlen fájl: letölti, dupla kattintás, és fut Windowson és Macen, fiók és internet "
         "nélkül. Elfér egy e-mailben vagy pendrive-on, a könyvelő is továbbküldheti. Ha a kamara a saját szerverén kínálja, "
         "egy docker compose paranccsal fent van, és a számla akkor is a felhasználó gépén marad."),
    (28, "Hogyan működik? Beolvassa a PDF-számlát, az Excelt és a ferdén szkennelt képet is, helyben futó OCR-rel. "
         "Kiszámolja az 54 mezőt képlettel, nem nyelvi modellel, és közben elkapja a csapdákat: helyesbítő számla, "
         "hiányzó hónap, rossz mértékegység. Csak arra kérdez rá, ami a papírból nem derül ki. A végén PDF-jelentés, "
         "kitöltött beszállítói kérdőív, JSON és CSV. Egy 46 fájlos cég két másodperc."),
    (20, "És minden számnak forrása van. A földgáz 402 megawattóra: rákattintok, és látom a képletet, a számlákat és a "
         "kiemelt sort az eredeti PDF-en. A márciusi számlát helyesbítették: a program a helyes mennyiséget számolja, "
         "és meg is mutatja, miért."),
    (14, "A számla üzleti titok, ezért el sem hagyja a gépet: nulla hálózati kérés. Ha bármi mégis adatot próbálna "
         "kiküldeni, észleljük, pirosan jelezzük, és megakadályozzuk."),
    (10, "Az eredmény: mind a négy tesztcégen 30-ból 30 pont a hivatalos ellenőrzővel. Két másodperc, nulla forint."),
    (6,  "De ezt nem elhinni kell. Nézzük élőben, a Kovászos Kenyér Kft. mappájával."),
]
assert sum(s for s, _ in DIAK) == 120, sum(s for s, _ in DIAK)

P_NS = "http://schemas.openxmlformats.org/presentationml/2006/main"


def build(out, auto):
    prs = Presentation()
    prs.slide_width, prs.slide_height = Emu(12192000), Emu(6858000)  # 16:9
    blank = prs.slide_layouts[6]
    t = 0
    for i, (sec, beszed) in enumerate(DIAK, 1):
        img = os.path.join(HERE, "render", f"dia-{i}.png")
        if not os.path.exists(img):
            sys.exit(f"hiányzik: {img} – előbb ./render.sh")
        s = prs.slides.add_slide(blank)
        s.shapes.add_picture(img, 0, 0, prs.slide_width, prs.slide_height)
        s.notes_slide.notes_text_frame.text = f"{t // 60}:{t % 60:02d}–{(t + sec) // 60}:{(t + sec) % 60:02d}  ({sec} mp)\n\n{beszed}"
        t += sec
        if auto and i < len(DIAK):
            tr = etree.Element(f"{{{P_NS}}}transition")
            tr.set("advTm", str(sec * 1000))
            s._element.insert(2, tr)  # a <p:cSld>/<p:clrMapOvr> után, a <p:timing> előtt
    prs.core_properties.title = "Kamara ESG"
    prs.core_properties.author = "Kamara ESG csapat"
    prs.save(out)


build(os.path.join(HERE, "KamaraESG_bemutato.pptx"), auto=False)
build(os.path.join(HERE, "KamaraESG_bemutato_probafutas.pptx"), auto=True)
ims = [Image.open(os.path.join(HERE, "render", f"dia-{i}.png")).convert("RGB") for i in range(1, len(DIAK) + 1)]
ims[0].save(os.path.join(HERE, "KamaraESG_bemutato.pdf"), save_all=True, append_images=ims[1:], resolution=288)
print("kész:", len(DIAK), "dia,", sum(s for s, _ in DIAK), "mp")
