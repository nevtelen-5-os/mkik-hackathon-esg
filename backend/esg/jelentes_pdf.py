"""PDF-jelentés tiszta Pythonnal (fpdf2 + beágyazott DejaVu Sans): VSME B1–B11, anomáliák, nyitott kérdések,
beszállítói kérdőív, feldolgozott dokumentumok. Böngésző és rendszerkönyvtár nem kell; a betűkészlet részhalmaza
kerül a fájlba, így a PDF kicsi és minden gépen ugyanúgy néz ki."""
from __future__ import annotations

import datetime as _dt
from pathlib import Path

from fpdf import FPDF
from fpdf.fonts import FontFace

from .jelentes import _fmt, _forrasok_tomor, kerdoiv_valaszok, vsme_jelentes
from .katalogus import anomalia_kodok, mezok
from .models import Kimenet

BETUK = Path(__file__).parent / "betuk"
BETU = "DejaVu"
FEJLEC_STILUS = FontFace(emphasis="BOLD", fill_color=(232, 238, 240))
SZURKE = (85, 85, 85)


class _Pdf(FPDF):
    def __init__(self, cim: str):
        super().__init__(orientation="P", unit="mm", format="A4")
        self.cim = cim
        self.add_font(BETU, "", str(BETUK / "DejaVuSans.ttf"))
        self.add_font(BETU, "B", str(BETUK / "DejaVuSans-Bold.ttf"))
        self.set_margins(14, 14, 14)
        self.set_auto_page_break(True, margin=16)
        self.set_title(cim)
        self.set_author("KKV ESG-jelentés asszisztens")
        self.set_creator("fpdf2")
        self.set_lang("hu")

    def footer(self):
        self.set_y(-11)
        self.set_font(BETU, "", 7.5)
        self.set_text_color(*SZURKE)
        self.cell(0, 4, self.cim, align="L")
        self.set_x(self.l_margin)
        self.cell(0, 4, f"{self.page_no()} / {{nb}}", align="R")
        self.set_text_color(0)


def _cim(pdf: _Pdf, szoveg: str) -> None:
    if pdf.will_page_break(22):
        pdf.add_page()
    pdf.ln(3)
    pdf.set_font(BETU, "B", 11.5)
    pdf.multi_cell(0, 6, szoveg, new_x="LMARGIN", new_y="NEXT")
    pdf.set_draw_color(150)
    pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
    pdf.ln(1.5)
    pdf.set_font(BETU, "", 8)


def _tabla(pdf: _Pdf, fejlec: list[str], sorok: list[list[str]], szelessegek: tuple, igazitas: tuple,
           betumeret: float = 8) -> None:
    pdf.set_font(BETU, "", betumeret)
    pdf.set_draw_color(190)
    with pdf.table(col_widths=szelessegek, text_align=igazitas, line_height=betumeret * 0.48,
                   headings_style=FEJLEC_STILUS, repeat_headings=1, padding=(0.9, 1.4),
                   v_align="TOP") as t:
        t.row(fejlec)
        for s in sorok:
            t.row(s)


def _forras_cella(k: Kimenet, mid: str, keplet: str) -> str:
    reszek = [keplet] if keplet else []
    r = k.reszletek.get(mid)
    if r:
        fl = _forrasok_tomor(r.forrasok)
        reszek += fl[:8] + ([f"(+{len(fl) - 8} további forrás)"] if len(fl) > 8 else [])
        if r.megjegyzes:
            reszek.append(r.megjegyzes)
    return "\n".join(reszek)


def pdf_jelentes(k: Kimenet, cegadatok: dict, fajlok: list | None = None,
                 figyelmeztetesek: list[str] | None = None) -> bytes:
    """A4 PDF bájtokban; tartalma megegyezik a html_jelentes()-sel."""
    kat = mezok()
    cegnev = cegadatok.get("cegnev") or f"Cég {k.ceg}"
    pdf = _Pdf(f"ESG-jelentés 2025 – {cegnev}")
    pdf.add_page()

    pdf.set_font(BETU, "B", 15)
    pdf.multi_cell(0, 7.5, f"VSME alapmodul (B1–B11) – {cegnev}", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font(BETU, "", 8.5)
    pdf.set_text_color(*SZURKE)
    pdf.multi_cell(0, 4.5, f"Tárgyév: 2025 · Cégazonosító: {k.ceg} · Formátum: {k.formatum} · "
                           f"Készült: {_dt.date.today().isoformat()}", new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(0)

    for sz in vsme_jelentes(k, cegadatok):
        _cim(pdf, f"{sz['kod']} – {sz['cim']}")
        if not sz["mezok"]:
            pdf.set_text_color(*SZURKE)
            pdf.cell(0, 5, "Nem releváns / nincs adat.", new_x="LMARGIN", new_y="NEXT")
            pdf.set_text_color(0)
            continue
        sorok = []
        for m in sz["mezok"]:
            mid = m["id"]
            sorok.append([mid if mid in kat else "", m["megnevezes"], _fmt(m["ertek"], kat.get(mid)),
                          m.get("mertekegyseg") or "", _forras_cella(k, mid, m.get("keplet") or "")])
        _tabla(pdf, ["Mező", "Megnevezés", "Érték", "Egység", "Képlet és forrás"], sorok,
               (11, 42, 26, 15, 88), ("LEFT", "LEFT", "RIGHT", "LEFT", "LEFT"))

    _cim(pdf, "Anomáliák")
    if k.anomaliak:
        ak = anomalia_kodok()
        _tabla(pdf, ["Kód", "Jelentés"], [[a, ak.get(a, "")] for a in k.anomaliak], (14, 168), ("LEFT", "LEFT"))
    else:
        pdf.cell(0, 5, "Nincs.", new_x="LMARGIN", new_y="NEXT")

    if k.kerdesek:
        _cim(pdf, "Megválaszolatlan kérdések")
        for q in k.kerdesek:
            pdf.multi_cell(0, 4.2, f"• {q.kerdes}", new_x="LMARGIN", new_y="NEXT")

    _cim(pdf, "Beszállítói ESG-kérdőív")
    sorok = []
    for q in kerdoiv_valaszok(k):
        mez = kat.get(q["mezo"]) if q["mezo"] else None
        val = _fmt(q["valasz"], mez)
        if mez and q["valasz"] is not None and not isinstance(q["valasz"], bool):
            val += f" {mez['mertekegyseg']}"
        sorok.append([q["id"], q.get("terulet", ""), q["kerdes"], val, q["mezo"] or ""])
    _tabla(pdf, ["#", "Terület", "Kérdés", "Válasz", "Mező"], sorok, (9, 26, 103, 32, 12),
           ("LEFT", "LEFT", "LEFT", "RIGHT", "LEFT"))

    _javaslatok(pdf, k, cegadatok)

    if fajlok:
        _cim(pdf, "Feldolgozott dokumentumok")
        sorok = []
        for f in fajlok:
            all_ = "hiba: " + f.hiba if f.hiba else ("OCR" if f.szkennelt else
                                                    ("feldolgozva" if f.feldolgozva else "kihagyva"))
            sorok.append([f.fajl, f.formatum, all_])
        _tabla(pdf, ["Fájl", "Formátum", "Állapot"], sorok, (128, 18, 36), ("LEFT", "LEFT", "LEFT"), 7.5)
    if figyelmeztetesek:
        _cim(pdf, "Figyelmeztetések")
        for w in figyelmeztetesek:
            pdf.multi_cell(0, 4.2, f"• {w}", new_x="LMARGIN", new_y="NEXT")
    return bytes(pdf.output())


def _javaslatok(pdf: _Pdf, k: Kimenet, cegadatok: dict) -> None:
    """„Fejlesztési javaslatok és támogatások” (esg/bonusz); hiba esetén a szakasz kimarad."""
    try:
        from .bonusz.javaslatok import jelentes_sorok
        js = jelentes_sorok(k, cegadatok)
    except Exception:  # noqa: BLE001 – a bónusz nem ronthatja el a jelentést
        return
    if not js["javaslatok"]:
        return
    _cim(pdf, "Fejlesztési javaslatok és támogatások")
    pdf.set_text_color(*SZURKE)
    pdf.multi_cell(0, 4.2, js["cegmeret"], new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(0)
    pdf.ln(1)
    _tabla(pdf, ["Javaslat", "Kiváltó adat", "Becsült hatás", "Támogatás"], js["javaslatok"],
           (38, 44, 58, 42), ("LEFT", "LEFT", "LEFT", "LEFT"), 7.5)
    pdf.ln(2)
    _tabla(pdf, ["Támogatás", "Kiíró", "Forrás", "Állapot"], js["tamogatasok"],
           (48, 46, 50, 38), ("LEFT", "LEFT", "LEFT", "LEFT"), 7.5)
