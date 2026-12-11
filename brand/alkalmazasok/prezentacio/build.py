#!/usr/bin/env python3
"""Kamara ESG – 2 perces prezentáció.

    ./render.sh                    # dia.html -> render/dia-N.png (3840x2160)
    python build.py                # -> KamaraESG_prezentacio.pptx, _probafutas.pptx, .pdf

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
    (8,  "Jó estét! Ez a Kamara ESG: számlákból ESG-jelentés, a cég saját gépén, nulla forintért."),
    (22, "A nagyvállalatoknak kötelező az ESG-jelentés, és az adatot a beszállítóiktól kérik. A VSME szerint ez 54 adatpont: "
         "energia, kibocsátás, víz, hulladék, munkaerő. Az adat megvan, ott van egy kis cég évi nagyjából ötven számlájában és "
         "táblázatában, csak nincs, aki kiszámolja. Aki pedig nem tud adatot adni, kiesik a beszállítói láncból."),
    (18, "Nálunk ez három lépés. Behúzza a cég mappáját, akár ferdén szkennelt papírral együtt. A program csak arra kérdez rá, "
         "ami a papírokból nem derül ki, például hogy van-e környezetvédelmi szabályzat. És kész: az 54 mező JSON-ban és CSV-ben, "
         "PDF-jelentés, kitöltött beszállítói kérdőív."),
    (24, "Amiben másképp csináltuk: minden számnak forrása van. A földgáz 402,44 megawattóra. Rákattintok, és látom, melyik "
         "számla melyik sorából jön. A márciusi számlát helyesbítették: ezt felismeri, és csak a helyes mennyiséget számolja. "
         "A számot képlet adja, nem nyelvi modell, ezért ugyanabból a mappából mindig ugyanaz jön ki."),
    (23, "A második: a számla üzleti titok, ezért el sem hagyja a gépet. Nulla hálózati kérés, nincs szerver, nincs felhő, "
         "az OCR is helyben fut. Ha mégis bármi adatot próbálna kiküldeni, észleljük, pirosan kiírjuk, és megakadályozzuk."),
    (17, "Az eredmény: mindhárom mintacégen 54-ből 54 mező egyezik, és 30-ból 30 pont a hivatalos ellenőrzővel, egy direkt "
         "csapdákkal teli stresszteszt-cégen is. Futásonként nulla forintért."),
    (8,  "De ezt nem elhinni kell. Nézzük élőben, a Kovászos Kenyér Kft. mappájával."),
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
            tr = etree.SubElement(s._element, f"{{{P_NS}}}transition")
            tr.set("advTm", str(sec * 1000))
            # a <p:transition> a <p:cSld>/<p:clrMapOvr> után áll, a <p:timing> előtt
            s._element.remove(tr)
            s._element.insert(2, tr)
    prs.core_properties.title = "Kamara ESG"
    prs.core_properties.author = "Kamara ESG csapat"
    prs.save(out)


build(os.path.join(HERE, "KamaraESG_prezentacio.pptx"), auto=False)
build(os.path.join(HERE, "KamaraESG_prezentacio_probafutas.pptx"), auto=True)
ims = [Image.open(os.path.join(HERE, "render", f"dia-{i}.png")).convert("RGB") for i in range(1, len(DIAK) + 1)]
ims[0].save(os.path.join(HERE, "KamaraESG_prezentacio.pdf"), save_all=True, append_images=ims[1:], resolution=288)
print("kész:", len(DIAK), "dia,", sum(s for s, _ in DIAK), "mp")
