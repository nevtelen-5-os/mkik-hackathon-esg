"""B (kinyerés): extract.xlsx – nyers Excel-táblák a szerződés 2. pontja szerint (fejléc, Excel-sorszám, kategória)."""
from __future__ import annotations

from pathlib import Path

import openpyxl
import pytest

from esg.calc.munkaero import dolgozok_beolvas
from esg.extract.xlsx import xlsx_tablazatok

CSOMAG = Path(__file__).resolve().parents[2] / "csomag" / "MKIK_ESG_versenyzoi_csomag" / "mintacegek"
FIKTIV = "FIKTÍV MINTAADAT – MKIK AI HACKATON"


def _xlsx(tmp_path: Path, sorok: list[list], lap: str = "HR") -> Path:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = lap
    for r in sorok:
        ws.append(r)
    ut = tmp_path / "t.xlsx"
    wb.save(ut)
    return ut


HR_FEJLEC = ["Törzsszám", "Nem", "Belépés dátuma", "Kilépés dátuma", "Munkaszerződés", "Heti munkaóra",
             "Havi bruttó alapbér (Ft)"]


def test_egy_lapon_ket_tabla_szetvalik(tmp_path):
    ut = _xlsx(tmp_path, [
        ["Minta Kft. – létszám-összesítő 2025"],          # 1
        [],                                               # 2
        HR_FEJLEC,                                        # 3
        ["E1", "nő", "2020-01-01", None, "határozatlan", 40, 400000],    # 4
        ["E2", "férfi", "2021-03-01", None, "határozott", 40, 450000],   # 5
        [],                                               # 6
        ["Ledolgozott órák 2025"],                        # 7
        ["Hónap", "Ledolgozott órák"],                    # 8
        ["január", 300],                                  # 9
        ["február", 310],                                 # 10
        [],                                               # 11
        [FIKTIV],                                         # 12
    ])
    t = xlsx_tablazatok(ut, "hr/berszamfejtesi_letszam_osszesito_2025.xlsx")
    assert [x.kategoria for x in t] == ["hr_munkavallalok", "hr_ledolgozott_orak"]
    assert [s.sor for s in t[0].sorok] == [4, 5]
    assert t[0].fejlec == HR_FEJLEC
    assert t[1].cim == "Ledolgozott órák 2025"
    assert t[1].fejlec == ["Hónap", "Ledolgozott órák"]
    assert [(s.sor, s.ertekek["Ledolgozott órák"]) for s in t[1].sorok] == [(9, 300), (10, 310)]
    assert len(dolgozok_beolvas(t).dolgozok) == 2


def test_cim_nelkuli_masodik_tabla_a_fejlecbol_kap_kategoriat(tmp_path):
    ut = _xlsx(tmp_path, [
        HR_FEJLEC,
        ["E1", "nő", "2020-01-01", None, "határozatlan", 40, 400000],
        [],
        ["Hónap", "Ledolgozott órák összesen"],
        ["január", 300],
    ])
    t = xlsx_tablazatok(ut, "hr/berszamfejtesi_letszam_osszesito_2025.xlsx")
    assert [x.kategoria for x in t] == ["hr_munkavallalok", "hr_ledolgozott_orak"]
    assert [s.sor for s in t[1].sorok] == [5]


def test_lablejegyzet_ismetelt_fejlec_es_tabla_kozepi_ures_sor(tmp_path):
    ut = _xlsx(tmp_path, [
        ["Minta Kft. – hulladékátadási igazolások"],      # 1
        ["Átadás dátuma", "Hulladékkód (HAK)", "Mennyiség", "Mértékegység"],   # 2
        ["2025-01-03", "20 03 01", 579, "kg"],            # 3
        [],                                               # 4  (tábla közepi üres sor)
        ["2025-02-03", "15 01 01", 120, "kg"],            # 5
        ["Átadás dátuma", "Hulladékkód (HAK)", "Mennyiség", "Mértékegység"],   # 6 (ismételt fejléc)
        ["2025-03-03", "15 01 02", 1.2, "t"],             # 7
        ["Összesen", None, 1899, None],                   # 8 (nyersen marad, C szűri)
        [],                                               # 9
        ["Megjegyzés: a mennyiség a mérlegjegy szerinti."],  # 10 (lábjegyzet)
        [FIKTIV],                                         # 11
    ], lap="Szállítások")
    t = xlsx_tablazatok(ut, "hulladek/hulladekatadasi_igazolasok_2025.xlsx")
    assert len(t) == 1 and t[0].kategoria == "hulladek"
    assert [s.sor for s in t[0].sorok] == [3, 5, 7, 8]


def test_csak_szoveges_adatsor_nem_lesz_uj_tabla(tmp_path):
    ut = _xlsx(tmp_path, [
        ["Rendszám / azonosító", "Típus", "Üzemanyag"],
        ["MNT-1", "Ford Transit", "gázolaj"],
        [],
        ["MNT-2", "Iveco Daily", "gázolaj"],
        ["MNT-3", "Linde targonca", "PB-gáz"],
    ], lap="Flotta")
    t = xlsx_tablazatok(ut, "flotta/flottalista_2025.xlsx")
    assert len(t) == 1 and t[0].kategoria == "flotta"
    assert [s.sor for s in t[0].sorok] == [2, 4, 5]


@pytest.mark.skipif(not CSOMAG.exists(), reason="nincs versenyzői csomag")
@pytest.mark.parametrize("fajl,vart", [
    ("hr/berszamfejtesi_letszam_osszesito_2025.xlsx",
     [("Munkavállalók", "hr_munkavallalok", 4, 24), ("Ledolgozott órák", "hr_ledolgozott_orak", 2, 13)]),
    ("hr/munkabaleseti_nyilvantartas_2025.xlsx", [("Munkabalesetek", "munkabaleset", 4, 4)]),
    ("hulladek/hulladekatadasi_igazolasok_2025.xlsx", [("Szállítások", "hulladek", 4, 57)]),
    ("flotta/flottalista_2025.xlsx", [("Flotta", "flotta", 4, 7)]),
])
def test_mintaceg_01(fajl, vart):
    t = xlsx_tablazatok(CSOMAG / "01_Kovaszos_Kenyer_Kft" / fajl, fajl)
    kapott = [(x.lap, x.kategoria, x.sorok[0].sor, x.sorok[-1].sor) for x in t]
    assert kapott == vart
    for x in t:  # egymást követő Excel-sorok, nincs kimaradt adatsor
        assert [s.sor for s in x.sorok] == list(range(x.sorok[0].sor, x.sorok[-1].sor + 1))
