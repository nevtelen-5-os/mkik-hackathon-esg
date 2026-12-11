"""bemenet.py: fájl -> Dokumentum. Az OCR-t (ocr.oldal_ocr) helyi stand-in váltja ki, hogy a teszt gyors és
determinisztikus legyen; a valódi OCR-t a tesztcégeken futó integrációs ellenőrzés fedi."""
from __future__ import annotations

import importlib
import io
import sys
import types
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

BACKEND = Path(__file__).resolve().parents[2]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))
try:  # a csomag __init__-je a beolvas.py-t importálja – ha az még nincs meg, névtér-csomagként töltünk
    import esg.kinyer  # noqa: F401
except Exception:  # noqa: BLE001
    m = types.ModuleType("esg.kinyer")
    m.__path__ = [str(BACKEND / "esg" / "kinyer")]
    sys.modules["esg.kinyer"] = m

bemenet = importlib.import_module("esg.kinyer.bemenet")
from esg.kinyer.alap import Oldal, Szo  # noqa: E402

HIVASOK: list = []


@pytest.fixture(autouse=True)
def ocr_standin(monkeypatch):
    """ocr.oldal_ocr helyett: egy szó a kép méretével (így ellenőrizhető a forgatás / kicsinyítés)."""
    HIVASOK.clear()
    fake = types.ModuleType("esg.kinyer.ocr")

    def oldal_ocr(kep, rel, oldal):
        HIVASOK.append((kep.size, kep.mode, rel, oldal))
        return Oldal(rel, oldal, float(kep.width), float(kep.height), [Szo("OCR", 1, 1, 10, 10, conf=90)],
                     forras="ocr", kep=kep)

    fake.oldal_ocr = oldal_ocr
    monkeypatch.setitem(sys.modules, "esg.kinyer.ocr", fake)
    monkeypatch.setattr(sys.modules["esg.kinyer"], "ocr", fake, raising=False)
    yield


def _pdf(tmp_path, nev="a.pdf", szoveg=("Villamos energia számla", "Fogyasztás összesen: 12 345,6 kWh",
                                         "Fizetendő összeg: 1 234 567 Ft"), rotate=0, password=None, ures=False):
    import pypdfium2 as pdfium  # noqa: F401
    from reportlab.pdfgen import canvas  # type: ignore
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(595, 842))
    if password:
        c.setEncrypt(password)
    if not ures:
        y = 800
        for s in szoveg:
            c.setFont("Helvetica", 11)
            c.drawString(50, y, s)
            y -= 20
    c.showPage()
    c.save()
    data = buf.getvalue()
    if rotate:
        doc = pdfium.PdfDocument(data)
        for i in range(len(doc)):
            doc[i].set_rotation(rotate)
        b2 = io.BytesIO()
        doc.save(b2)
        doc.close()
        data = b2.getvalue()
    p = tmp_path / nev
    p.write_bytes(data)
    return p


reportlab = pytest.importorskip("reportlab")


def test_szoveges_pdf_szavak_es_ezres_tagolas(tmp_path):
    d = bemenet.dokumentum(_pdf(tmp_path), "szamlak/a.pdf")
    assert d.hiba is None and not d.szkennelt
    o = d.oldalak[0]
    assert o.forras == "szoveg" and o.fajl == "szamlak/a.pdf" and o.oldal == 1
    szavak = [s.szoveg for s in o.szavak]
    assert "12" in szavak and "345,6" in szavak and "kWh" in szavak
    s = next(s for s in o.szavak if s.szoveg == "Villamos")
    assert abs(s.x0 - 50) < 1 and 30 < s.y0 < 45  # pontban, bal felső saroktól
    assert o.szelesseg == 595 and o.magassag == 842


def test_ures_oldal_ocr_re_megy(tmp_path):
    d = bemenet.dokumentum(_pdf(tmp_path, ures=True), "b.pdf")
    assert d.szkennelt and d.oldalak[0].forras == "ocr"
    assert HIVASOK and abs(HIVASOK[0][0][0] - 595 / 72 * 300) < 2 and abs(HIVASOK[0][0][1] - 842 / 72 * 300) < 2


def test_rotate_szoveg_es_render(tmp_path):
    d = bemenet.dokumentum(_pdf(tmp_path, rotate=90), "r.pdf")
    o = d.oldalak[0]
    assert o.szelesseg == 842 and o.magassag == 595
    assert all(0 <= s.x0 <= 842 and 0 <= s.y0 <= 595 for s in o.szavak)
    d = bemenet.dokumentum(_pdf(tmp_path, nev="r2.pdf", rotate=90, ures=True), "r2.pdf")
    assert HIVASOK[-1][0][0] > HIVASOK[-1][0][1]  # fekvő render


def test_szemet_szovegreteg():
    assert bemenet.szemet("Villamos energia számla, fogyasztás összesen 1 234 kWh, fizetendő 45 000 Ft") is None
    assert bemenet.szemet("(cid:12)(cid:44)(cid:3)(cid:99) " * 10)
    assert bemenet.szemet("Xq#7 lk;:,~ zzv9Q pp@@1 ;:;:.,~ Qx7zR Wq8%k jjjjQ 9zX#a ~~;: lKq8Z") is not None


def test_jelszavas_es_serult(tmp_path):
    d = bemenet.dokumentum(_pdf(tmp_path, password="titok"), "p.pdf")
    assert d.hiba and "JELSZÓ" in d.hiba
    p = tmp_path / "rossz.pdf"
    p.write_bytes(b"%PDF-1.4\n garbage garbage")
    d = bemenet.dokumentum(p, "rossz.pdf")
    assert d.hiba and d.oldalak == [] or all(not o.szavak for o in d.oldalak)
    p = tmp_path / "ures.pdf"
    p.write_bytes(b"")
    assert "üres" in bemenet.dokumentum(p, "ures.pdf").hiba
    p = tmp_path / "x.pdf"
    p.write_bytes(b"hello world, ez nem pdf")
    assert "ismeretlen" in bemenet.dokumentum(p, "x.pdf").hiba
    assert bemenet.dokumentum(tmp_path / "nincs.pdf", "nincs.pdf").hiba


def test_mas_kiterjesztes_tartalom_dont(tmp_path):
    p = tmp_path / "kep.pdf"
    Image.new("RGB", (800, 1100), "white").save(p, "JPEG")
    d = bemenet.dokumentum(p, "kep.pdf")
    assert d.szkennelt and d.hiba is None and HIVASOK[0][0] == (800, 1100)


def test_exif_forgatas_alfa_es_tobboldalas_tiff(tmp_path):
    im = Image.new("RGB", (1000, 600), "white")
    ex = Image.Exif()
    ex[274] = 6  # 90°-kal forgatva
    p = tmp_path / "f.jpg"
    im.save(p, "JPEG", exif=ex.tobytes())
    d = bemenet.dokumentum(p, "f.jpg")
    assert HIVASOK[-1][0] == (600, 1000)
    assert any("EXIF" in m for m in d.oldalak[0].megjegyzesek)

    a = Image.new("RGBA", (500, 700), (0, 0, 0, 0))
    ImageDraw.Draw(a).text((10, 10), "x", fill=(0, 0, 0, 255))
    p = tmp_path / "a.png"
    a.save(p)
    bemenet.dokumentum(p, "a.png")
    assert HIVASOK[-1][1] == "RGB"

    lapok = [Image.new("L", (850, 1100), 255) for _ in range(3)]
    p = tmp_path / "t.tiff"
    lapok[0].save(p, save_all=True, append_images=lapok[1:])
    d = bemenet.dokumentum(p, "t.tiff")
    assert [o.oldal for o in d.oldalak] == [1, 2, 3] and d.szkennelt


def test_dekompresszios_bomba_nem_dob(tmp_path, monkeypatch):
    monkeypatch.setattr(bemenet, "MAX_DEKOD_PIXEL", 1000)
    p = tmp_path / "nagy.png"
    Image.new("L", (100, 100), 255).save(p)
    d = bemenet.dokumentum(p, "nagy.png")
    assert d.hiba and "bomba" in "".join(m for o in d.oldalak for m in o.megjegyzesek)


def test_nagy_kep_kicsinyitve(tmp_path, monkeypatch):
    monkeypatch.setattr(bemenet, "MAX_OLDAL_PIXEL", 250_000)
    p = tmp_path / "n.png"
    Image.new("L", (1000, 1000), 255).save(p)
    bemenet.dokumentum(p, "n.png")
    w, h = HIVASOK[-1][0]
    assert w * h <= 250_000 * 1.01


def test_heic(tmp_path):
    pillow_heif = pytest.importorskip("pillow_heif")
    pillow_heif.register_heif_opener()
    p = tmp_path / "k.heic"
    Image.new("RGB", (640, 900), "white").save(p, "HEIF")
    d = bemenet.dokumentum(p, "k.heic")
    assert d.hiba is None and d.szkennelt and HIVASOK[-1][0] == (640, 900)


def test_csoportosit_es_tobbfajlos_dokumentum(tmp_path):
    utak = []
    for n in (2, 1, 3):
        p = tmp_path / f"2025-05_kivonat_SZKENNELT_{n}.oldal.jpg"
        Image.new("RGB", (850, 1100), "white").save(p, "JPEG")
        utak.append(p)
    masik = tmp_path / "villany.pdf"
    masik.write_bytes(b"%PDF-")
    cs = bemenet.csoportosit(utak + [masik])
    assert len(cs) == 2
    assert [p.name for p in cs[0]] == [f"2025-05_kivonat_SZKENNELT_{n}.oldal.jpg" for n in (1, 2, 3)]
    assert cs[1] == [masik]
    d = bemenet.dokumentum(cs[0], "kivonat")
    assert [o.oldal for o in d.oldalak] == [1, 2, 3] and all(o.fajl == "kivonat" for o in d.oldalak)
    # hiányzó oldal hangosan
    d = bemenet.dokumentum([cs[0][0], cs[0][2]], "kivonat")
    assert any("HIÁNYZÓ OLDAL" in m for m in d.oldalak[0].megjegyzesek)


def test_ocr_hiba_nem_dob(tmp_path, monkeypatch):
    def rossz(kep, rel, oldal):
        raise RuntimeError("tesseract nincs")
    monkeypatch.setattr(sys.modules["esg.kinyer.ocr"], "oldal_ocr", rossz)
    p = tmp_path / "s.png"
    Image.new("L", (850, 1100), 255).save(p)
    d = bemenet.dokumentum(p, "s.png")
    assert d.hiba and "OCR-HIBA" in d.hiba


def _kep_pdf(tmp_path, lathatatlan: bool):
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas
    kep = Image.new("L", (600, 850), 255)
    ImageDraw.Draw(kep).text((50, 50), "Fizetendo 5 168 642 Ft", fill=0)
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(595, 842))
    c.drawImage(ImageReader(kep), 0, 0, 595, 842)
    t = c.beginText(50, 790)
    t.setFont("Helvetica", 10)
    t.setTextRenderMode(3 if lathatatlan else 0)
    for s in ("Földgáz számla", "Számla kelte 2567.02.07.", "Fizetendő bruttó 5 168 642 Ft",
              "Elszámolt hőmennyiség 35 313 kWh"):
        t.textLine(s)
    c.drawText(t)
    c.showPage()
    c.save()
    p = tmp_path / ("l.pdf" if lathatatlan else "v.pdf")
    p.write_bytes(buf.getvalue())
    return p


def test_szkenner_ocr_reteg_nem_megbizhato(tmp_path):
    """Szkennelt kép + láthatatlan (hibás számjegyű) szkenner-OCR réteg -> saját OCR, a réteget eldobjuk."""
    d = bemenet.dokumentum(_kep_pdf(tmp_path, True), "l.pdf")
    o = d.oldalak[0]
    assert d.szkennelt and o.forras == "ocr" and [s.szoveg for s in o.szavak] == ["OCR"]
    assert any("szkenner-OCR" in m for m in o.megjegyzesek)
    # látható szöveg teljes oldalas képen: vegyes oldal – a pontos szövegréteg szavai + a kép OCR-ja (pixelben)
    d = bemenet.dokumentum(_kep_pdf(tmp_path, False), "v.pdf")
    o = d.oldalak[0]
    szavak = [s.szoveg for s in o.szavak]
    assert "kelte" in szavak and "642" in szavak and "OCR" in szavak
    f = next(s for s in o.szavak if s.szoveg == "Földgáz")
    assert abs(f.x0 - 50 * 300 / 72) < 3  # pontból pixelre skálázva, a kép koordinátáival egységes
