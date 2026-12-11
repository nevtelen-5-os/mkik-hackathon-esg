import sys
import types

import pytest
from PIL import Image, ImageDraw, ImageFont

try:
    import esg.kinyer  # noqa: F401
except ImportError:  # a csomag __init__-je még hiányzó modult importálhat
    m = types.ModuleType("esg.kinyer.beolvas")
    m.beolvas = lambda *a, **k: None
    sys.modules["esg.kinyer.beolvas"] = m

from esg.kinyer import ocr  # noqa: E402

pytestmark = pytest.mark.skipif(not ocr.elerheto()[0], reason="nincs tesseract")


def _font(meret):
    for p in ("/System/Library/Fonts/Supplemental/Arial.ttf", "/Library/Fonts/Arial.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(p, meret)
        except OSError:
            continue
    return ImageFont.load_default()


def _lap(dpi=200):
    w, h = int(8.27 * dpi), int(11.69 * dpi)
    im = Image.new("L", (w, h), 255)
    d = ImageDraw.Draw(im)
    f = _font(int(dpi * 0.16))
    sorok = ["Villamos energia számla", "Számla sorszáma: VE-2025-001234", "Fogyasztás összesen: 12 345,67 kWh",
             "Elszámolási időszak: 2025.01.01 - 2025.01.31", "Fizetendő összeg: 1 234 567 Ft"]
    for i, s in enumerate(sorok):
        d.text((int(dpi * 0.8), int(dpi * (1 + i * 0.5))), s, fill=0, font=f)
    im.info["dpi"] = (dpi, dpi)
    return im


def test_oldal_ocr_szavak_es_dobozok():
    im = _lap(200)
    o = ocr.oldal_ocr(im, "szamlak/x.png", 1)
    assert o.forras == "ocr" and o.oldal == 1 and o.fajl == "szamlak/x.png"
    assert (o.szelesseg, o.magassag) == (float(o.kep.width), float(o.kep.height))
    szoveg = o.szoveg
    assert "kWh" in szoveg and "számla" in szoveg.lower()
    assert "12 345,67" in szoveg or "12345,67" in szoveg.replace(" ", "")
    for s in o.szavak:
        assert 0 <= s.x0 < s.x1 <= o.szelesseg + 1 and 0 <= s.y0 < s.y1 <= o.magassag + 1
        assert 0 <= s.conf <= 100


def test_alacsony_dpi_felskalazas_koordinatak_a_normalizalt_kepen():
    im = _lap(100)
    o = ocr.oldal_ocr(im, "a.jpg", 2)
    assert any("felskálázva" in m for m in o.megjegyzesek)
    assert o.dpi and o.dpi < 200
    # dobozok a normalizált (nem a felskálázott) kép pixeleiben
    assert max(s.x1 for s in o.szavak) <= o.szelesseg + 1
    assert "kWh" in o.szoveg


def test_ures_oldal_hangos():
    o = ocr.oldal_ocr(Image.new("RGB", (800, 1100), "white"), "u.png", 1)
    assert o.szavak == [] and any("nem található" in m for m in o.megjegyzesek)


def test_cella_szam_valtozatok():
    im = Image.new("L", (400, 80), 255)
    ImageDraw.Draw(im).text((10, 15), "391,42", fill=0, font=_font(40))
    ol = ocr.cella(im, (5, 10, 200, 65), szam=True)
    assert ol and ol[0][0].replace(" ", "") == "391,42"
    assert all(0 <= c <= 100 for _t, c in ol)
    assert [c for _t, c in ol] == sorted((c for _t, c in ol), reverse=True)


def test_cellak_kotegelt_sorrend_es_rossz_doboz():
    im = Image.new("L", (600, 200), 255)
    d = ImageDraw.Draw(im)
    d.text((10, 10), "1 890", fill=0, font=_font(36))
    d.text((300, 110), "625,78", fill=0, font=_font(36))
    res = ocr.cellak(im, [(5, 5, 200, 60), (295, 105, 520, 160), (0, 0, 0, 0)], szam=True)
    assert len(res) == 3
    assert res[0][0][0].replace(" ", "") == "1890"
    assert res[1][0][0] == "625,78"
    assert res[2] == []


def test_nincs_tesseract(monkeypatch):
    ocr._exe.cache_clear()
    ocr._nyelv.cache_clear()
    monkeypatch.setenv("TESSERACT_CMD", "/nincs/ilyen")
    monkeypatch.setattr(ocr.shutil, "which", lambda *_a: None)
    monkeypatch.setattr(ocr.Path, "is_file", lambda self: False)
    try:
        with pytest.raises(ocr.OcrNemElerheto, match="brew install tesseract"):
            ocr.oldal_ocr(Image.new("L", (100, 100), 255), "x", 1)
    finally:
        monkeypatch.undo()
        ocr._exe.cache_clear()
        ocr._nyelv.cache_clear()


def test_nincs_nyelvi_modell(monkeypatch, tmp_path):
    ocr._nyelv.cache_clear()
    monkeypatch.setenv("ESG_TESSDATA", str(tmp_path))
    try:
        with pytest.raises(ocr.OcrNemElerheto, match="hun"):
            ocr.oldal_ocr(Image.new("L", (300, 400), 255), "x", 1)
    finally:
        monkeypatch.undo()
        ocr._nyelv.cache_clear()
