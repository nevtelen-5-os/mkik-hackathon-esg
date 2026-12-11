"""B (kinyerés): extract.beolvas() kimenete a C célállapotával (tests/fixtures/tetelek_0X.json) összevetve.

A fixture a 01–03 mintacég számláinak tétellistája a szerződés szerint. A szkennelt (JPG) kivonat helyett ott egy
összesített, referenciából visszaszámolt tétel áll – azt külön, a liter-összeggel vetjük össze (OCR-tűréssel).
"""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

import pytest

from esg import extract
from esg.extract import pdf as pdfx

ITT = Path(__file__).resolve().parent
GYOKER = ITT.parents[1]
CSOMAG = GYOKER / "csomag" / "MKIK_ESG_versenyzoi_csomag"
CEGEK = {"01": "01_Kovaszos_Kenyer_Kft", "02": "02_Precizfem_Kft", "03": "03_Tiszaut_Trans_Kft"}
# a fixture-ben szereplő mezők közül ezeket hasonlítjuk (a megjegyzés és a forrás-szöveg formája szabad)
MEZOK = ["tipus", "alfajta", "mennyiseg", "egyseg", "idoszak_tol", "idoszak_ig", "osszeg_ft", "szamlaszam",
         "helyesbitett_szamlaszam", "datum", "rendszam", "termek", "meroallas_nyito", "meroallas_zaro",
         "hoertek_mj_m3", "palack_kg", "megujulo_igazolt", "eredeti_mennyiseg", "kulonbozet", "tovabbi_mennyisegek"]

_cache: dict = {}


def beolvasas(ceg):
    if ceg not in _cache:
        _cache[ceg] = extract.beolvas(CSOMAG / "mintacegek" / CEGEK[ceg])
    return _cache[ceg]


def _egyezik(a, b):
    if isinstance(a, float) or isinstance(b, float):
        return a is not None and b is not None and abs(float(a) - float(b)) < 1e-6
    return a == b


@pytest.mark.parametrize("ceg", list(CEGEK))
def test_tetelek_egyeznek_a_fixturevel(ceg):
    fix = json.loads((ITT / "fixtures" / f"tetelek_{ceg}.json").read_text(encoding="utf-8"))
    b = beolvasas(ceg)
    sajat = defaultdict(list)
    for t in b.tetelek:
        if not t.szkennelt:
            sajat[t.forras.fajl].append(t.model_dump())
    vart = defaultdict(list)
    for t in fix:
        if not t.get("szkennelt"):
            vart[t["forras"]["fajl"]].append(t)
    assert set(sajat) == set(vart), f"fájlok eltérnek: {set(sajat) ^ set(vart)}"
    hibak = []
    for fajl, lista in vart.items():
        if len(lista) != len(sajat[fajl]):
            hibak.append(f"{fajl}: {len(sajat[fajl])} tétel, várt {len(lista)}")
            continue
        for v, s in zip(lista, sajat[fajl]):
            assert s["forras"]["oldal"] == v["forras"]["oldal"]
            assert s["forras"]["szoveg"], "forras.szoveg mindig legyen kitöltve"
            for k in MEZOK:
                if k == "termek" and v.get(k) and (s.get(k) or "").startswith(v[k]):
                    continue  # a fixture a két sorba tört terméknévnek csak az első sorát tartalmazza
                if k in v and not _egyezik(s.get(k), v[k]):
                    hibak.append(f"{fajl} {k}: {s.get(k)!r} != {v[k]!r}")
    assert not hibak, "\n".join(hibak[:30])


def test_szkennelt_kivonat_ocr():
    """03: a szkennelt kivonat soronként tétel, szkennelt=True, bizonyossággal, forrással."""
    b = beolvasas("03")
    szk = [t for t in b.tetelek if t.szkennelt]
    assert len(szk) > 50
    for t in szk:
        assert t.ocr_bizonyossag is not None and 0 <= t.ocr_bizonyossag <= 1
        assert t.forras.oldal in (1, 2, 3) and t.forras.szoveg
        assert t.tipus == "uzemanyag"
    fix = json.loads((ITT / "fixtures" / "tetelek_03.json").read_text(encoding="utf-8"))
    vart = sum(t["mennyiseg"] for t in fix if t.get("szkennelt") and t["alfajta"] == "gazolaj")
    kapott = sum(t.mennyiseg for t in szk if t.alfajta == "gazolaj")
    assert abs(kapott - vart) / vart < 0.05, (kapott, vart)


def test_szovegparszer_altalanos_mintak():
    """A rejtett céghez: távhő GJ, MJ-ben elszámolt gáz, csak m³ + hőérték, zöldáram, hulladék t/db, MWh."""
    tavho = ("Távhőszolgáltatási számla\nSzámla sorszáma TH-2025-001\nElszámolási időszak 2025.01.01. – 2025.01.31.\n"
             "Nyitó mérőállás 1 200,5 GJ\nZáró mérőállás 1 245,7 GJ\nElszámolt hőmennyiség 45,2 GJ\n"
             "Hődíj 45,2 GJ 6 500,00 Ft/GJ 293 800\nNettó összesen 293 800")
    t, tip = pdfx.szoveg_tetelek([tavho], "szamlak/tavho/2025-01.pdf")
    assert tip == "tavho" and len(t) == 1
    assert (t[0].mennyiseg, t[0].egyseg, t[0].meroallas_zaro, t[0].osszeg_ft) == (45.2, "GJ", 1245.7, 293800)

    gaz_mj = "Földgázszámla\nSzámla sorszáma G-1\nElszámolt energia 152 400 MJ\nNettó összesen 100 000"
    t, _ = pdfx.szoveg_tetelek([gaz_mj], "szamlak/foldgaz/x.pdf")
    assert (t[0].tipus, t[0].mennyiseg, t[0].egyseg) == ("foldgaz", 152400, "MJ")

    gaz_m3 = "Földgázszámla\nElfogyasztott gázmennyiség 1 250 m³\nElszámolási hőérték 34,2 MJ/m³"
    t, _ = pdfx.szoveg_tetelek([gaz_m3], "szamlak/foldgaz/y.pdf")
    assert (t[0].mennyiseg, t[0].egyseg, t[0].hoertek_mj_m3) == (1250, "m3", 34.2)

    zold = ("Villamosenergia-számla\nElszámolt fogyasztás 12 000 kWh\n"
            "A felhasznált energia 100%-ban megújuló forrásból származik (származási garancia).")
    t, _ = pdfx.szoveg_tetelek([zold], "szamlak/villamos_energia/z.pdf")
    assert t[0].megujulo_igazolt and t[0].alfajta == "halozat"

    hull = ("Hulladék átvételi igazolás\n15 01 01 Papír csomagolási hulladék 2,35 t\n"
            "16 06 01* Ólomakkumulátor 4 db\n")
    t, tip = pdfx.szoveg_tetelek([hull], "hulladek/igazolas.pdf")
    assert tip == "hulladek"
    assert [(x.mennyiseg, x.egyseg, x.termek) for x in t] == [(2.35, "t", "15 01 01"), (4, "db", "16 06 01*")]


# ---------------------------------------------------------------- az ellenőri lista (általános minták)
def _egy(szoveg, rel="szamlak/villamos_energia/x.pdf"):
    t, _ = pdfx.szoveg_tetelek([szoveg], rel)
    return t


def test_szokoz_variansok_es_pontos_ezres():
    for sp in (" ", " ", " ", " "):
        t = _egy(f"Villamosenergia-számla\nElszámolt fogyasztás 10{sp}870 kWh\nNettó összesen 807{sp}315")
        assert (t[0].mennyiseg, t[0].osszeg_ft) == (10870, 807315), repr(sp)
    assert _egy("Villamosenergia-számla\nElszámolt fogyasztás 10.870 kWh")[0].mennyiseg == 10870
    assert _egy("Villamosenergia-számla\nElszámolt fogyasztás 1.234,5 kWh")[0].mennyiseg == 1234.5


def test_tovabbi_cimkek():
    assert _egy("Villamosenergia-számla\nElszámolt villamos energia 5 120 kWh")[0].mennyiseg == 5120
    assert _egy("Villamosenergia-számla\nFogyasztott mennyiség 3 300 kWh")[0].mennyiseg == 3300
    t = _egy("Földgázszámla\nGázmennyiség (m³): 3 870\nHőérték 34,20 MJ/Nm³", "szamlak/foldgaz/x.pdf")
    assert (t[0].mennyiseg, t[0].egyseg, t[0].hoertek_mj_m3) == (3870, "m3", 34.2)
    t = _egy("Villamosenergia-számla\nElszámolási időszak 2025. július 1. – 2025. július 31.\n"
             "Elszámolt fogyasztás 100 kWh\nNettó összeg: 807 315 Ft")
    assert (t[0].idoszak_tol, t[0].idoszak_ig, t[0].osszeg_ft) == ("2025-07-01", "2025-07-31", 807315)


def test_helyesbito_mas_cimkevel_es_indoklassal():
    sz = ("Helyesbítő számla (villamos energia)\nSzámla sorszáma DTM-2025-H0001\nHelyesbített számla kelte 2025.05.02.\n"
          "Helyesbített számla DTM-2025-0001\nHelyesbítés oka: a helyes mennyiség a mérő szerint 99 352 kWh lenne\n"
          "Eredetileg elszámolt fogyasztás 30 462 kWh\nHelyesbített mennyiség 28 082 kWh\nKülönbözet −2 380 kWh")
    t = _egy(sz)
    assert len(t) == 1
    assert (t[0].mennyiseg, t[0].eredeti_mennyiseg, t[0].kulonbozet) == (28082, 30462, -2380)
    assert t[0].helyesbitett_szamlaszam == "DTM-2025-0001"


def test_tranzakcio_valtozatok():
    fej = "Üzemanyagkártya havi tranzakciós kivonat\nKivonat száma FMK-K-1\n"
    sorok = ("2025.01.02. Budaörs MNT-401 Gázolaj 41,87 L 613,99 Ft/l 25 708\n"
             "2025.01.03. Budaörs MNT-401 HVO100 10,00 l 700,00 7 000\n"
             "2025.01.04. Budaörs MNT-401 Shell V-Power D 20,00 l 700,00 14 000\n"
             "2025.01.05. Budaörs MNT-401 Gázolaj -5,00 l 600,00 -3 000\n"
             "2025.01.06. Budaörs MNT-402 Benzin 95 E10 10,00 l 600,00 6 000\n")
    t, _ = pdfx.szoveg_tetelek([fej + sorok], "szamlak/uzemanyag/k.pdf")
    assert [x.alfajta for x in t] == ["gazolaj", "gazolaj", "gazolaj", "gazolaj", "benzin"]
    assert [x.mennyiseg for x in t] == [41.87, 10, 20, -5, 10]
    assert all(x.szamlaszam == "FMK-K-1" for x in t)


def test_pb_palack_valtozatok():
    for sor in ("PB-gáz 11,5 kg-os palack töltetcsere 23 db 9 850,00 Ft/db 226 550",
                "23 db targoncagáz palack (11,5 kg) 9 850,00 Ft/db 226 550"):
        t = _egy("Számla – PB-gáz palackcsere\n" + sor, "szamlak/pb_gaz/x.pdf")
        assert (t[0].mennyiseg, t[0].egyseg, t[0].palack_kg, t[0].alfajta) == (23, "db", 11.5, "palack"), sor


def test_ures_pdf_figyelmeztetes(tmp_path):
    (tmp_path / "szamlak").mkdir()
    from PIL import Image
    Image.new("RGB", (200, 200), "white").save(tmp_path / "szamlak" / "ures.pdf")
    b = extract.beolvas(tmp_path)
    assert b.fajlok[0].hiba and b.figyelmeztetesek
