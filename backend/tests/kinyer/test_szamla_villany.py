"""szamla_villany.tetelek – szintetikus Dokumentumokon (szavak soronként, mint a szövegréteg / OCR)."""
from esg.kinyer.alap import Dokumentum, Oldal, Szo
from esg.kinyer.szamla_villany import tetelek


def _dok(sorok: list[str], ocr: bool = False, conf: float = 100.0) -> Dokumentum:
    szavak = []
    for i, sor in enumerate(sorok):
        x = 10.0
        for w in sor.split():
            szavak.append(Szo(w, x, 20.0 * i, x + 6 * len(w), 20.0 * i + 10, conf=conf))
            x += 6 * len(w) + 4
    o = Oldal("szamlak/villamos_energia/x.pdf", 1, 600, 900, szavak, forras="ocr" if ocr else "szoveg")
    return Dokumentum("szamlak/villamos_energia/x.pdf", [o], szkennelt=ocr)


def test_osszesito_cimke_es_fejadatok():
    t = tetelek(_dok(["Számla sorszáma: ABC-2025/001", "Elszámolási időszak: 2025.03.01. – 2025.03.31.",
                      "Elszámolt fogyasztás 6 191 kWh", "Nettó összesen 300 000 Ft"]))
    assert len(t) == 1
    assert (t[0].mennyiseg, t[0].egyseg, t[0].alfajta) == (6191, "kWh", "halozat")
    assert (t[0].szamlaszam, t[0].idoszak_tol, t[0].idoszak_ig, t[0].osszeg_ft) == \
        ("ABC-2025/001", "2025-03-01", "2025-03-31", 300000)


def test_mwh_kwh_ra():
    t = tetelek(_dok(["Elszámolt mennyiség 142,385 MWh"]))
    assert t[0].mennyiseg == 142385 and t[0].egyseg == "kWh" and "MWh" in t[0].megjegyzes


def test_meroallas_szorzoval():
    t = tetelek(_dok(["Mérési mód közvetett – szorzó: 80",
                      "41207719 1.8.0 hatásos 12 345,6 12 498,1 152,5 80 12 200 kWh",
                      "Mért fogyasztás (hatásos): 12 200 kWh"]))
    assert t[0].mennyiseg == 12200 and t[0].meroallas_nyito == 12345.6 and t[0].meroallas_zaro == 12498.1


def test_tobb_mero_helyenkent():
    t = tetelek(_dok(["POD HU000140F11-S0000000000771201", "Nyitó mérőállás 51 220 kWh", "Záró mérőállás 54 430 kWh",
                      "Elszámolt fogyasztás 3 210 kWh",
                      "POD HU000140F11-S0000000000771202", "Nyitó mérőállás 120 880 kWh",
                      "Záró mérőállás 124 985 kWh", "Elszámolt fogyasztás 4 105 kWh"]))
    assert [x.mennyiseg for x in t] == [3210, 4105]
    assert (t[1].meroallas_nyito, t[1].meroallas_zaro) == (120880, 124985)


def test_havi_bontas():
    t = tetelek(_dok(["Hónap Nyitó mérőállás Záró mérőállás Fogyasztás (kWh)",
                      "2025. január 104 220 113 340 9 120", "2025. február 113 340 121 880 8 540",
                      "Negyedév összesen 17 660"]))
    assert [(x.mennyiseg, x.idoszak_tol, x.idoszak_ig) for x in t] == \
        [(9120, "2025-01-01", "2025-01-31"), (8540, "2025-02-01", "2025-02-28")]


def test_helyesbito_es_zold():
    t = tetelek(_dok(["HELYESBÍTŐ SZÁMLA", "Az eredetileg kiállított bizonylat sorszáma VAZ-2025-004417",
                      "Sztornó – eredeti tétel: villamos energia −6 694 kWh 48,60 Ft/kWh −325 328",
                      "Helyesbített tétel: villamos energia 6 194 kWh 48,60 Ft/kWh 301 028",
                      "Származási garancia (SG) – 100% megújuló forrás 6 194 kWh"]))
    assert len(t) == 1 and t[0].mennyiseg == 6194
    assert t[0].helyesbitett_szamlaszam == "VAZ-2025-004417" and t[0].megujulo_igazolt


def test_tetelsor_osszeg_fejlec_egyseggel():
    t = tetelek(_dok(["Tétel Mennyiség [kWh] Egységár [Ft/kWh] Összeg [Ft]",
                      "Villamos energia – nappali zóna 3.080 45,10 138.908",
                      "Villamos energia – éjszakai zóna 1.130 31,20 35.256", "Rendszerhasználat 4.210 18,40 77.464"]))
    assert t[0].mennyiseg == 4210


def test_ocr_nem_megerositheto_jelolve():
    t = tetelek(_dok(["Elszámolt fogyasztás 5 432 kWh"], ocr=True, conf=90))
    assert t[0].szkennelt and t[0].ocr_bizonyossag < 0.5 and "ELLENŐRIZENDŐ" in t[0].megjegyzes


def test_ocr_meroallas_javit():
    t = tetelek(_dok(["Nyitó mérőállás 88 120", "Záró mérőállás 93 552", "Elszámolt fogyasztás 5 482 kWh",
                      "Energiadíj 5 432 kWh 40,20 Ft/kWh"], ocr=True, conf=80))
    assert t[0].mennyiseg == 5432 and "OCR-javítás" in t[0].megjegyzes and t[0].ocr_bizonyossag >= 0.5


def test_csak_meroallas():
    t = tetelek(_dok(["Nyitó mérőállás 1 000", "Záró mérőállás 1 750"]))
    assert t[0].mennyiseg == 750 and "mérőállásból" in t[0].megjegyzes


def test_napelem_betaplalt():
    t = tetelek(_dok(["Hálózatból vételezett energia 2 000 kWh", "Hálózatba betáplált energia 700 kWh"]))
    assert [(x.mennyiseg, x.alfajta) for x in t] == [(2000, "halozat"), (700, "napelem_betaplalt")]


def test_ures():
    assert tetelek(Dokumentum("x.pdf", [])) == []


def test_nem_villany_dokumentum():
    assert tetelek(_dok(["Földgáz számla", "Elszámolt energia 4 010 kWh"])) == []
    d = _dok(["Elszámolt fogyasztás 100 kWh"])
    d.tipus = "foldgaz"
    assert tetelek(d) == []
