"""Dokumentum-renderelők a tesztcégekhez: számla- és kivonat-PDF (reportlab, a versenyzői csomag stílusában),
szkennelt változat (JPG oldalak vagy csak képet tartalmazó PDF), Excel-táblák (openpyxl)."""
from __future__ import annotations

import random
import shutil
import subprocess
import tempfile
from pathlib import Path

import openpyxl
from openpyxl.styles import Font
from PIL import Image, ImageEnhance, ImageFilter, ImageOps
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

GYOKER = Path(__file__).resolve().parents[2]
BETUK = GYOKER / "backend" / "esg" / "betuk"
FEJLEC = "FIKTÍV TESZTADAT – BELSŐ TESZTCÉG – NEM VALÓS DOKUMENTUM"
LABLEC = "FIKTÍV TESZTADAT – belső tesztcég a csapat saját méréséhez, nem valós dokumentum."
XLSX_LABLEC = "FIKTÍV TESZTADAT – BELSŐ TESZTCÉG"

pdfmetrics.registerFont(TTFont("DV", str(BETUK / "DejaVuSans.ttf")))
pdfmetrics.registerFont(TTFont("DVB", str(BETUK / "DejaVuSans-Bold.ttf")))
pdfmetrics.registerFontFamily("DV", normal="DV", bold="DVB", italic="DV", boldItalic="DVB")

S_NORM = ParagraphStyle("n", fontName="DV", fontSize=8.5, leading=11)
S_CEL = ParagraphStyle("c", fontName="DV", fontSize=8, leading=10)
S_CELB = ParagraphStyle("cb", fontName="DVB", fontSize=8, leading=10)
S_H1 = ParagraphStyle("h1", fontName="DVB", fontSize=15, leading=19, spaceBefore=6, spaceAfter=6)
S_SZOLG = ParagraphStyle("sz", fontName="DV", fontSize=9, leading=12)


def hu(x, d: int = 0, ezres: str = " ", tized: str = ",") -> str:
    """Magyar számformátum: 1 234,56 (vagy ezres='.' a B-stílusú szolgáltatóknál)."""
    s = f"{abs(float(x)):,.{d}f}".replace(",", "\0").replace(".", tized).replace("\0", ezres)
    return ("-" if float(x) < 0 else "") + s


def _oldal(fejlec: str):
    def rajzol(c, doc):
        c.saveState()
        c.setFont("DVB", 7.5)
        c.setFillColor(colors.HexColor("#c0392b"))
        c.drawCentredString(A4[0] / 2, A4[1] - 12 * mm, fejlec)
        c.setFont("DV", 6.5)
        c.setFillColor(colors.HexColor("#777777"))
        c.drawString(18 * mm, 10 * mm, LABLEC)
        c.drawRightString(A4[0] - 18 * mm, 10 * mm, f"{doc.page}. oldal")
        c.restoreState()
    return rajzol


def _p(x, bold=False):
    return Paragraph(str(x).replace("\n", "<br/>"), S_CELB if bold else S_CEL)


def _racs(ts: list, fejlec_sor: bool):
    st = [("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#999999")),
          ("VALIGN", (0, 0), (-1, -1), "TOP"),
          ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]
    if fejlec_sor:
        st.append(("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e4e8ef")))
    return TableStyle(st + ts)


def szamla_pdf(ut: Path, szolg: dict, cim: str, kv: list[tuple[str, str]], tetelek: list[list[str]],
               osszesitok: list[tuple[str, str]], megjegyzes: str | None = None):
    """Közműszámla a csomag stílusában: szolgáltató, cím, kulcs–érték táblázat, tételtábla, összesítő."""
    ut.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(str(ut), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=22 * mm, bottomMargin=18 * mm, title=cim, author=szolg["nev"], pageCompression=1)
    t = [Paragraph(f"<b>{szolg['nev']}</b><br/>{szolg['cim']}<br/>Adószám: {szolg['adoszam']} (fiktív)", S_SZOLG),
         Spacer(1, 4 * mm), Paragraph(cim, S_H1)]
    kvt = Table([[_p(a), _p(b, bold=a.startswith("Különbözet"))] for a, b in kv], colWidths=[60 * mm, 114 * mm])
    kvt.setStyle(_racs([], False))
    t += [kvt, Spacer(1, 5 * mm)]
    fej = ["Tétel", "Mennyiség", "Egységár (nettó)", "Nettó összeg (Ft)"]
    sorok = [[_p(h, True) for h in fej]] + [[_p(c) for c in s] for s in tetelek]
    for i, (a, b) in enumerate(osszesitok):
        utolso = i == len(osszesitok) - 1
        sorok.append(["", "", _p(a, utolso), _p(b, utolso)])
    tt = Table(sorok, colWidths=[64 * mm, 34 * mm, 38 * mm, 38 * mm], repeatRows=1)
    tt.setStyle(_racs([], True))
    t.append(tt)
    if megjegyzes:
        t += [Spacer(1, 5 * mm), Paragraph(megjegyzes, S_NORM)]
    doc.build(t, onFirstPage=_oldal(FEJLEC), onLaterPages=_oldal(FEJLEC))


def kivonat_pdf(ut: Path, szolg: dict, cim: str, kv: list[tuple[str, str]], fej: list[str],
                sorok: list[list[str]], szelessegek: list[float], zaro: str):
    """Üzemanyagkártya-kivonat: fejadatok + tranzakciós tábla (több oldalra törik, ismételt fejléccel)."""
    ut.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(str(ut), pagesize=A4, leftMargin=14 * mm, rightMargin=14 * mm,
                            topMargin=22 * mm, bottomMargin=18 * mm, title=cim, author=szolg["nev"], pageCompression=1)
    t = [Paragraph(f"<b>{szolg['nev']}</b><br/>{szolg['cim']}", S_SZOLG), Spacer(1, 3 * mm), Paragraph(cim, S_H1)]
    kvt = Table([[_p(a), _p(b)] for a, b in kv], colWidths=[40 * mm, 120 * mm])
    kvt.setStyle(_racs([], False))
    t += [kvt, Spacer(1, 4 * mm)]
    tab = Table([[_p(h, True) for h in fej]] + [[_p(c) for c in s] for s in sorok],
                colWidths=[w * mm for w in szelessegek], repeatRows=1)
    tab.setStyle(_racs([], True))
    t += [tab, Spacer(1, 4 * mm), Paragraph(zaro, S_NORM)]
    doc.build(t, onFirstPage=_oldal(FEJLEC), onLaterPages=_oldal(FEJLEC))


# ---------------------------------------------------------------- szkennelés

def _ront(img: Image.Image, rng: random.Random, minoseg: str) -> Image.Image:
    """Szkenner-hatás: szürkeárnyalat, enyhe forgatás, zaj, elmosás, kontraszt; a 'rossz' erősebb."""
    img = img.convert("L")
    rossz = minoseg == "rossz"
    szog = rng.uniform(-2.6, 2.6) if rossz else rng.uniform(-0.9, 0.9)
    img = img.rotate(szog, resample=Image.BICUBIC, expand=True, fillcolor=255)
    zaj = Image.effect_noise(img.size, 38 if rossz else 18).convert("L")
    img = Image.blend(img, zaj, 0.16 if rossz else 0.07)
    if rossz:
        img = img.filter(ImageFilter.GaussianBlur(0.9))
        img = ImageEnhance.Contrast(img).enhance(0.75)
        img = ImageEnhance.Brightness(img).enhance(0.93)
    else:
        img = img.filter(ImageFilter.GaussianBlur(0.35))
    # enyhe szürke szegély, mint a lapadagolós szkennereknél
    img = ImageOps.expand(img, border=rng.randint(4, 14), fill=rng.randint(200, 235))
    return img


def szkennel(pdf: Path, cel_alap: Path, rng: random.Random, minoseg: str = "kozepes", mod: str = "jpg") -> list[Path]:
    """A kész PDF-et képpé alakítja (szöveges réteg nélkül). mod='jpg': oldalanként JPG
    (<alap>_SZKENNELT_<n>.oldal.jpg vagy egyoldalasnál <alap>.jpg); mod='pdf': csak képet tartalmazó PDF."""
    if not shutil.which("pdftoppm"):
        raise SystemExit("A szkennelt változathoz kell a pdftoppm (poppler): brew install poppler")
    dpi = 100 if minoseg == "rossz" else 112
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["pdftoppm", "-r", str(dpi), "-png", str(pdf), f"{tmp}/o"], check=True)
        oldalak = sorted(Path(tmp).glob("o-*.png"))
        kepek = [_ront(Image.open(o), rng, minoseg) for o in oldalak]
    pdf.unlink()
    q = 38 if minoseg == "rossz" else 70
    if mod == "pdf":
        cel = cel_alap.with_suffix(".pdf")
        c = rl_canvas.Canvas(str(cel), pagesize=A4)
        with tempfile.TemporaryDirectory() as tmp:
            for i, k in enumerate(kepek):
                kp = Path(tmp) / f"{i}.jpg"
                k.save(kp, "JPEG", quality=q)
                c.drawImage(str(kp), 0, 0, width=A4[0], height=A4[1])
                c.showPage()
        c.save()
        return [cel]
    ki = []
    for i, k in enumerate(kepek, 1):
        cel = (cel_alap.parent / f"{cel_alap.name}_{i}.oldal.jpg") if len(kepek) > 1 else cel_alap.with_suffix(".jpg")
        k.save(cel, "JPEG", quality=q)
        ki.append(cel)
    return ki


# ---------------------------------------------------------------- Excel

def xlsx(ut: Path, lapok: list[tuple[str, str | None, list, list[list]]]):
    """lapok: (lapnév, címsor vagy None, fejléc, adatsorok). Mint a csomagban: cím, fejléc, adatok, FIKTÍV sor."""
    ut.parent.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for nev, cim, fej, sorok in lapok:
        ws = wb.create_sheet(nev)
        if cim:
            ws.append([cim] + [None] * (len(fej) - 1))
            ws.cell(1, 1).font = Font(bold=True)
        ws.append(fej)
        for c in ws[ws.max_row]:
            c.font = Font(bold=True)
        for s in sorok:
            ws.append(s)
        ws.append([XLSX_LABLEC] + [None] * (len(fej) - 1))
        for i, h in enumerate(fej, 1):
            ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = max(12, min(48, len(str(h)) + 4))
    wb.save(ut)
