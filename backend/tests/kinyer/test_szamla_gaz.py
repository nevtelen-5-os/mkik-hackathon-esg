import sys
import types
from pathlib import Path

import pytest

try:  # a csomag __init__-je a beolvas-t importálja, ami párhuzamosan készül
    import esg.kinyer  # noqa: F401
except ModuleNotFoundError:
    _m = types.ModuleType("esg.kinyer.beolvas")
    _m.beolvas = None
    sys.modules["esg.kinyer.beolvas"] = _m

from esg.kinyer import szamla_gaz as G
from esg.kinyer.alap import Dokumentum, Oldal, Szo


def dok(sorok: list[str], ocr: bool = False, conf: float = 100.0) -> Dokumentum:
    szavak = []
    for y, sor in enumerate(sorok):
        x = 0.0
        for w in sor.split():
            szavak.append(Szo(w, x, y * 20.0, x + 8 * len(w), y * 20.0 + 10, conf=conf if ocr else 100.0))
            x += 8 * len(w) + 5
    o = Oldal("szamlak/foldgaz/x.pdf", 1, 600, 800, szavak, forras="ocr" if ocr else "szoveg")
    return Dokumentum("szamlak/foldgaz/x.pdf", [o], szkennelt=ocr)


FEJ = ["Földgázszámla", "Számla sorszáma KMG-2025-041001", "Elszámolási időszak 2025.01.01. – 2025.01.31."]


def egy(sorok, **kw):
    t = G.tetelek(dok(sorok, **kw))
    assert len(t) == 1
    return t[0]


def test_kwh_m3_hoertek_merooallas():
    t = egy(FEJ + ["Nyitó mérőállás 140 110 m³", "Záró mérőállás 144 190 m³", "Elfogyasztott gázmennyiség 4 080 m³",
                   "Elszámolási hőérték 34,05 MJ/m³", "Elszámolt energia 38 590 kWh",
                   "Földgáz energiadíj 38 590 kWh 21,40 Ft/kWh 825 826", "Nettó összesen 976 327"])
    assert (t.mennyiseg, t.egyseg) == (38590, "kWh")
    assert [(m.mennyiseg, m.egyseg) for m in t.tovabbi_mennyisegek] == [(4080, "m3")]
    assert t.hoertek_mj_m3 == 34.05
    assert (t.meroallas_nyito, t.meroallas_zaro) == (140110, 144190)
    assert (t.idoszak_tol, t.idoszak_ig, t.szamlaszam) == ("2025-01-01", "2025-01-31", "KMG-2025-041001")
    assert t.osszeg_ft == 976327 and t.megjegyzes is None


def test_mj_pont_ezres_es_cim_nem_hoertek():
    t = egy(["Mecsek Minta Gázhálózati Kft.", "7630 Pécs, Égéshő u. 11.", "Számlaszám MMG-2025-031001",
             "Elszámolási időszak 2025. 01. 01. – 2025. 01. 31.",
             "Mérőállás (induló / záró) 225.311 m³ / 230.674 m³", "Felhasznált gáz 5.363 m³",
             "Számlázott energia 184.005 MJ", "Földgáz energiadíj 184.005 MJ 5,944 Ft/MJ 1.093.726"])
    assert (t.mennyiseg, t.egyseg) == (184005, "MJ")
    assert t.hoertek_mj_m3 is None
    assert (t.meroallas_nyito, t.meroallas_zaro) == (225311, 230674)
    assert t.tovabbi_mennyisegek[0].mennyiseg == 5363
    assert t.idoszak_tol == "2025-01-01"


def test_csak_m3_es_hoertek():
    t = egy(FEJ + ["Nyitó mérőállás 96 296 m³", "Záró mérőállás 142 978 m³", "Elfogyasztott gázmennyiség 46 682 m³",
                   "Átlagos égéshő (elszámolási hőérték) 34,14 MJ/m³",
                   "Földgáz energiadíj 46 682 m³ 203,40 Ft/m³ 9 495 119"])
    assert (t.mennyiseg, t.egyseg, t.hoertek_mj_m3) == (46682, "m3", 34.14)
    assert "kWh" in t.megjegyzes


def test_gnm3_futoertek_elszamolt_a_fo():
    t = egy(FEJ + ["Mért mennyiség (gázmérő) 2 450 m³", "Korrekciós tényező 1,0213", "Elszámolt gázmennyiség 2 502 gnm³",
                   "Fűtőérték (gáztechnikai normál állapotban) 34,02 MJ/gnm³", "Földgáz díj 2 502 gnm³ 285,40 Ft/gnm³ 714 071"])
    assert (t.mennyiseg, t.egyseg, t.hoertek_mj_m3) == (2502, "m3", 34.02)


def test_gj_es_korrekcios_zarojeles():
    t = egy(FEJ + ["Felhasznált földgáz 412,6 GJ", "Energiadíj 412,6 GJ 7 450,00 Ft/GJ 3 073 870"])
    assert (t.mennyiseg, t.egyseg) == (412.6, "GJ")
    t = egy(FEJ + ["Mért gázmennyiség 3 210 m³", "Korrekciós (állapot-) tényező 0,9874",
                   "Normál állapotú mennyiség 3 169,6 nm³", "Égéshő 37,62 MJ/nm³",
                   "Elszámolt hőmennyiség (égéshő alapján) 33 122 kWh"])
    assert (t.mennyiseg, t.egyseg, t.hoertek_mj_m3) == (33122, "kWh", 37.62)
    assert t.tovabbi_mennyisegek[0].mennyiseg == 3169.6 and t.megjegyzes is None


def test_mj_csak_dijtetelben_kapacitas_nem():
    t = egy(FEJ + ["Mérőállások nyitó: 41 225 m³ · záró: 44 610 m³",
                   "Rendszerhasználati díj – kapacitás 12 m³/h 2 950 Ft/(m³/h) 35 400",
                   "Földgáz molekuladíj 125 430 MJ 6,12 Ft/MJ 767 632"])
    assert (t.mennyiseg, t.egyseg) == (125430, "MJ")
    assert (t.meroallas_nyito, t.meroallas_zaro) == (41225, 44610)


def test_eves_elszamolo_nem_a_kulonbozet():
    t = egy(FEJ + ["Elszámolt energia 412 300 kWh", "Részszámlákban már számlázott −380 000 kWh",
                   "Elszámolandó különbözet 32 300 kWh"])
    assert t.mennyiseg == 412300


def test_helyesbito_helyes_mennyiseg():
    t = egy(["Helyesbítő számla (földgáz)", "Számla sorszáma KMG-2025-H221006", "Helyesbített számla KMG-2025-221006",
             "Elszámolási időszak 2025.06.01. – 2025.06.30.", "Eredetileg elszámolt 2 835 m³ / 26 712 kWh",
             "Helyes mennyiség 2 405 m³ / 22 660 kWh", "Különbözet −430 m³ / −4 052 kWh"])
    assert (t.mennyiseg, t.egyseg) == (22660, "kWh")
    assert (t.eredeti_mennyiseg, t.kulonbozet) == (26712, -4052)
    assert t.szamlaszam == "KMG-2025-H221006" and t.helyesbitett_szamlaszam == "KMG-2025-221006"


def test_helyesbito_csak_kulonbozet():
    t = egy(["Helyesbítő számla – földgáz", "Számla sorszáma TGK-2025-H-00093",
             "Helyesbítéssel érintett számla TGK-2025-0602114", "Elszámolási időszak 2025.06.01. – 2025.06.30.",
             "Eredetileg számlázott mennyiség 38 400 kWh", "Különbözet −1 250 kWh",
             "Indoklás utólag pontosított égéshő (37,90 helyett 36,66 MJ/nm³)"])
    assert (t.mennyiseg, t.eredeti_mennyiseg, t.kulonbozet) == (37150, 38400, -1250)
    assert t.helyesbitett_szamlaszam == "TGK-2025-0602114" and t.hoertek_mj_m3 is None


def test_ocr_kulon_sorba_esett_ertek_es_m3_hibak():
    t = egy(["Számla sorszáma KMG-2025-131002", "Elszámolási időszak", "2025.02.01, - 2025.02.28.",
             "Nyitó mérőállás", "142 978 m?", "Záró mérőállás", "184526 m:", "Elfogyasztott gázmennyiség",
             "41 548 m?", "Átlagos égéshő (elszámolási hőérték)", "33,98 MJ/m?"], ocr=True, conf=80)
    assert (t.mennyiseg, t.egyseg, t.hoertek_mj_m3) == (41548, "m3", 33.98)
    assert (t.idoszak_tol, t.idoszak_ig) == ("2025-02-01", "2025-02-28")
    assert t.szkennelt and t.ocr_bizonyossag >= 0.9      # mérőállás-különbözet igazolta
    assert G.ALACSONY not in (t.megjegyzes or "")


def test_ocr_elnyelt_tizedes_dijtetel_javitja():
    t = egy(FEJ + ["Felhasznált földgáz 4126 GJ", "Energiadíj 412,6 GJ 7 450,00 Ft/GJ 3 073 870"], ocr=True, conf=70)
    assert t.mennyiseg == 412.6 and "javítva" in t.megjegyzes


def test_ocr_ellenorizetlen_alacsony_bizonyossag():
    t = egy(FEJ + ["Felhasznált földgáz 4126 GJ"], ocr=True, conf=60)
    assert t.mennyiseg == 4126 and t.ocr_bizonyossag <= 0.5 and G.ALACSONY in t.megjegyzes


def test_nincs_mennyiseg_ures():
    assert G.tetelek(dok(FEJ + ["Nettó összesen 1 000 Ft"])) == []
    assert G.tetelek(Dokumentum("x.pdf", [])) == []


ORIG = Path("/private/tmp/claude-501/-Users-patrik/7045e67b-fc92-44cb-8a4c-e0e8a0982892/scratchpad/layoutok/szoveg/"
            "szamlak/foldgaz")


@pytest.mark.skipif(not ORIG.exists(), reason="layout-korpusz nincs meg")
def test_valodi_layoutok_szovegretegbol():
    pdfplumber = pytest.importorskip("pdfplumber")
    vart = {"G01": (33122, "kWh"), "G02": (125430, "MJ"), "G03": (2502, "m3"), "G04": (412.6, "GJ"),
            "G05": (37150, "kWh"), "G06": (412300, "kWh")}
    for p in sorted(ORIG.glob("G0*.pdf")):
        with pdfplumber.open(p) as pdf:
            ol = [Oldal(p.name, i, pg.width, pg.height,
                        [Szo(w["text"], w["x0"], w["top"], w["x1"], w["bottom"]) for w in pg.extract_words()])
                  for i, pg in enumerate(pdf.pages, 1)]
        t = G.tetelek(Dokumentum(p.name, ol))
        assert (t[0].mennyiseg, t[0].egyseg) == vart[p.name[:3]], p.name


def test_ocr_tablavonal_vezeto_egyes_merooallas_javitja():
    t = egy(FEJ + ["Nyitó mérőállás 96 296 m³", "Záró mérőállás 142 978 m³", "Elfogyasztott gázmennyiség 146 682 m³",
                   "Átlagos égéshő (elszámolási hőérték) 34,14 MJ/m³"], ocr=True, conf=70)
    assert t.mennyiseg == 46682 and "javítva" in t.megjegyzes and "46682 m³ × 34.14" in t.megjegyzes
    assert t.ocr_bizonyossag >= 0.9


def test_ocr_vezeto_egyes_dijtetel_javitja():
    t = egy(FEJ + ["Elszámolt energia 135 313 kWh", "Földgáz energiadíj 35 313 kWh 21,40 Ft/kWh 755 698"], ocr=True)
    assert t.mennyiseg == 35313


def test_ocr_helyesbito_osszeadodik_igazolt():
    t = egy(["Helyesbítő számla (földgáz)", "Számla sorszáma KMG-2025-H221006", "Helyesbített számla KMG-2025-221006",
             "Eredetileg elszámolt 2 835 m³ / 26 712 kWh", "Helyes mennyiség 2 405 m³ / 22 660 kWh",
             "Különbözet −430 m³ / −4 052 kWh"], ocr=True, conf=80)
    assert t.mennyiseg == 22660 and t.ocr_bizonyossag >= 0.9 and G.ALACSONY not in (t.megjegyzes or "")


def test_eves_elszamolo_dijtetel_kulonbozet_nem_fo_mennyiseg():
    # az "Elszámolt energia" sor olvashatatlan: a különbözet-díjtétel NEM lehet a fő mennyiség
    assert G.tetelek(dok(FEJ + ["Éves elszámoló számla – földgáz",
                                "Földgáz energiadíj – éves elszámolás 32 300 kWh 21,40 Ft/kWh 691 220"], ocr=True)) == []
