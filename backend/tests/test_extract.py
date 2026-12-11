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
