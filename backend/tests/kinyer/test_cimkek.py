"""cimkek.py tesztjei – szintetikus oldalakon (szavak koordinátával), PDF nélkül."""
from __future__ import annotations

import pytest

from esg.kinyer.alap import Oldal, Szo
from esg.kinyer import cimkek as C

H = 10.0          # szómagasság
CW = 5.5          # karakterszélesség


def sor(y: float, *darabok, conf: float = 100.0, dy_per_x: float = 0.0) -> list[Szo]:
    """darabok: (x, "szöveg több szóval") – a szavak egy szóköznyi hézaggal követik egymást."""
    ki = []
    for x, szoveg in darabok:
        for w in szoveg.split():
            ww = len(w) * CW
            yy = y + dy_per_x * x
            ki.append(Szo(w, x, yy, x + ww, yy + H, conf=conf))
            x += ww + 0.3 * H
    return ki


def oldal(*sorok, forras="szoveg", n=1) -> Oldal:
    szavak = [w for s in sorok for w in s]
    return Oldal("szamlak/teszt.pdf", n, 600, 800, szavak, forras=forras)


# ----------------------------------------------------------------- jobbra

def test_zarojeles_cimke_jobbra_egyseggel():
    o = oldal(
        sor(100, (40, "Mért gázmennyiség"), (200, "3 210 m³")),
        sor(115, (40, "Normál állapotú mennyiség"), (200, "3 169,6 nm³")),
        sor(130, (40, "Elszámolt hőmennyiség (égéshő alapján)"), (260, "33 122 kWh")),
    )
    t = C.ertek([o], ["Elszámolt hőmennyiség"], ["kWh"])
    assert t and t[0].ertek == 33122 and t[0].egyseg == "kWh" and t[0].mod == "jobbra"
    assert t[0].oldal == 1 and "33 122" in t[0].sor_szoveg
    # a teljes, zárójeles címkével is
    t2 = C.ertek([o], ["Elszámolt hőmennyiség (égéshő alapján)"], ["kWh"])
    assert t2[0].ertek == 33122
    # m³ kérésre a mért mennyiség, nem a kWh
    t3 = C.ertek([o], ["Mért gázmennyiség"], ["m3"])
    assert [x.ertek for x in t3] == [3210]


def test_ekezet_kisbetu_es_ocr_tures():
    o = oldal(sor(100, (40, "ELSZAMOLT FOGYASZTÄS:"), (250, "5 432 kWh")),
              sor(115, (40, "E1számolt fogyasztas"), (250, "777 kWh")))
    vals = sorted(t.ertek for t in C.ertek(o, ["Elszámolt fogyasztás"], ["kWh"]))
    assert vals == [777, 5432]


def test_rovid_cimke_nem_illeszkedik_hosszabb_szora():
    o = oldal(sor(100, (40, "Elszámolt hőmennyiség"), (250, "100 kWh")))
    assert C.ertek(o, ["Mennyiség"], ["kWh"]) == []


def test_osszetapadt_es_szetvalt_cimke():
    o = oldal(sor(100, (40, "Villamos energia"), (250, "1 000 kWh")),
              sor(115, (40, "Villamosenergia-díj"), (250, "2 000 kWh")))
    vals = sorted(t.ertek for t in C.ertek(o, ["Villamosenergia"], ["kWh"]))
    assert vals == [1000]
    vals2 = sorted(t.ertek for t in C.ertek(o, ["Villamosenergia díj"], ["kWh"]))
    assert vals2 == [2000]


def test_egysegar_atugrasa_es_egyseg_szuro():
    o = oldal(sor(100, (40, "Földgáz molekuladíj"), (200, "125 430 MJ"), (300, "6,12 Ft/MJ"), (400, "767 632")))
    t = C.ertek(o, ["Földgáz molekuladíj"], ["MJ"])
    assert t[0].ertek == 125430 and t[0].egyseg == "MJ"
    assert C.ertek(o, ["Földgáz molekuladíj"], ["kWh"]) == []


def test_datum_es_azonosito_nem_ertek():
    o = oldal(sor(100, (40, "Számla sorszáma"), (200, "TGK-2025-0202051")),
              sor(115, (40, "Elszámolási időszak"), (200, "2025.02.01. – 2025.02.28.")),
              sor(130, (40, "Vevő adószáma"), (200, "99100404-2-03")))
    assert C.ertek(o, ["Számla sorszáma", "Elszámolási időszak", "Vevő adószáma"]) == []


def test_masik_mezo_nem_ad_erteket():
    # "Vevő neve" mögött szöveg, aztán egy másik címke és szám – nem a Vevő neve értéke
    o = oldal(sor(100, (40, "Vevő neve"), (120, "Adverzária Teszt Kft."), (300, "Számlaszám"), (420, "BVM 2025 0800 5521")))
    assert C.ertek(o, ["Vevő neve"]) == []


def test_kozbulso_cimke_kettospont():
    o = oldal(sor(100, (40, "Mérőállások"), (150, "nyitó: 41 225 m³ · záró: 44 610 m³")))
    t = C.ertek(o, ["záró"], ["m3"])
    assert t[0].ertek == 44610


def test_zarojeles_szam_a_cimke_utan_nem_ertek():
    o = oldal(sor(100, (40, "PB-gáz palack (11,5 kg)"), (260, "12 db")))
    t = C.ertek(o, ["PB-gáz palack"], ["db"])
    assert [x.ertek for x in t] == [12]


# ----------------------------------------------------------------- alatta / oszlop

def test_osszesito_doboz_cimke_folott_ertek_alatta():
    o = oldal(
        sor(180, (56, "Fizetendő összeg"), (317, "Elszámolt fogyasztás")),
        sor(197, (191, "403 570 Ft"), (452, "5 432 kWh")),
        sor(215, (56, "Fizetési határidő: 2025.09.20."), (317, "Előző időszak: 5 980 kWh")),
    )
    t = C.ertek(o, ["Elszámolt fogyasztás"], ["kWh"])
    assert [x.ertek for x in t] == [5432] and t[0].mod in ("alatta", "oszlop")
    t2 = C.ertek(o, ["Fizetendő összeg"])
    assert [x.ertek for x in t2] == [403570]


def test_tablazat_oszlop_es_osszesen():
    o = oldal(
        sor(100, (40, "Hónap"), (200, "Nyitó mérőállás"), (320, "Záró mérőállás"), (440, "Fogyasztás (kWh)")),
        sor(115, (40, "2025. január"), (220, "104 220"), (340, "113 340"), (460, "9 120")),
        sor(130, (40, "2025. február"), (220, "113 340"), (340, "121 880"), (460, "8 540")),
        sor(145, (40, "2025. március"), (220, "121 880"), (340, "129 860"), (460, "7 980")),
        sor(160, (40, "Negyedév összesen"), (455, "25 640")),
    )
    t = C.ertek(o, ["Fogyasztás"], ["kWh"])
    oszlop = [x.ertek for x in t if x.mod == "oszlop"]
    ossz = [x.ertek for x in t if x.mod == "osszesen"]
    assert sorted(oszlop) == [7980, 8540, 9120]
    assert ossz == [25640]
    assert t[0].mod == "osszesen" and t[0].egyseg == "kWh"


def test_egyseg_oszlopfejben_szogletes():
    o = oldal(
        sor(100, (40, "Tétel"), (250, "Mennyiség [kWh]"), (350, "Egységár [Ft/kWh]"), (460, "Összeg [Ft]")),
        sor(115, (40, "Villamos energia – nappali zóna"), (265, "3.080"), (370, "45,10"), (470, "138.908")),
        sor(130, (40, "Rendszerhasználat"), (265, "4.210"), (370, "18,40"), (475, "77.464")),
        sor(145, (40, "Összesen"), (265, "4.210"), (470, "251.628")),
    )
    t = C.ertek(o, ["Mennyiség"], ["kWh"])
    assert all(x.egyseg == "kWh" for x in t)
    assert [x.ertek for x in t if x.mod == "osszesen"] == [4210]
    assert sorted(x.ertek for x in t if x.mod == "oszlop") == [3080, 4210]


def test_ures_sav_lezarja_a_tablat():
    o = oldal(
        sor(100, (40, "Megnevezés"), (250, "Menny. (db)"), (350, "Egységár (Ft)")),
        sor(115, (40, "Palack töltet"), (260, "12"), (360, "9 850,00")),
        sor(400, (40, "Valami más"), (260, "99")),
    )
    t = C.ertek(o, ["Menny."], ["db"])
    assert [x.ertek for x in t] == [12] and t[0].egyseg == "db"


# ----------------------------------------------------------------- OCR: ferdeség, zaj

def test_ferde_ocr_oldal_sorai():
    d = 0.02  # ~1,1° maradék ferdeség
    o = oldal(
        sor(100, (40, "Földgáz molekuladíj"), (300, "125 430 MJ"), (420, "6,12 Ft/MJ"), dy_per_x=d),
        sor(118, (40, "Rendszerhasználati díj"), (300, "99 999 MJ"), dy_per_x=d),
        sor(136, (40, "Mérőállás"), (300, "1 111"), dy_per_x=d),
        forras="ocr",
    )
    t = C.ertek(o, ["Földgáz molekuladíj"], ["MJ"])
    assert [x.ertek for x in t] == [125430]


def test_ocr_zaj_a_cimke_es_ertek_kozott():
    o = oldal(sor(100, (40, "Földgáz molekuladíj"), (230, "!"), (300, "125 430 MJ")), forras="ocr")
    assert [x.ertek for x in C.ertek(o, ["Földgáz molekuladíj"], ["MJ"])] == [125430]


def test_alacsony_ocr_conf_csokkenti_a_bizonyossagot():
    jo = oldal(sor(100, (40, "Fogyasztás"), (200, "500 kWh")))
    rossz = oldal(sor(100, (40, "Fogyasztás"), (200, "500 kWh"), conf=40))
    assert C.ertek(rossz, ["Fogyasztás"])[0].bizonyossag < C.ertek(jo, ["Fogyasztás"])[0].bizonyossag


def test_tobb_oldal_es_dokumentum_bemenet():
    from esg.kinyer.alap import Dokumentum
    o1 = oldal(sor(100, (40, "Fogyasztás"), (200, "500 kWh")), n=1)
    o2 = oldal(sor(100, (40, "Fogyasztás"), (200, "700 kWh")), n=2)
    t = C.ertek(Dokumentum("x.pdf", [o1, o2]), ["Fogyasztás"], ["kWh"])
    assert sorted((x.oldal, x.ertek) for x in t) == [(1, 500), (2, 700)]


def test_ures_oldal():
    assert C.ertek([oldal()], ["Fogyasztás"]) == []
    assert C.tabla(oldal(), ["Mennyiség"]) == []


# ----------------------------------------------------------------- egység-normalizálás

@pytest.mark.parametrize("be,ki", [("kWh", "kWh"), ("m³", "m3"), ("nm³", "m3"), ("m?", "m3"), ("MJ/nm³", "MJ/m3"),
                                   ("Ft/kWh", "Ft/kWh"), ("(kWh)", "kWh"), ("GJ", "GJ"), ("liter", "l"), ("db", "db"),
                                   ("valami", None)])
def test_egyseg_norm(be, ki):
    assert C.egyseg_norm(be) == ki


# ----------------------------------------------------------------- tabla()

def test_tabla():
    o = oldal(
        sor(100, (40, "Megnevezés"), (300, "Menny. (db)"), (380, "Egységár (Ft)"), (480, "Nettó (Ft)")),
        sor(115, (40, "Propán-bután töltet, 11,5 kg-os palack"), (320, "12"), (390, "9 850,00"), (490, "118 200")),
        sor(130, (40, "Palackletét (új palack)"), (325, "2"), (385, "15 000,00"), (495, "30 000")),
        sor(145, (300, "Nettó összesen"), (480, "148 200 Ft")),
        sor(160, (40, "ÁFA 27%"), (480, "40 014 Ft")),
    )
    rows = C.tabla(o, ["Megnevezés", "Menny.", "Egységár", "Nettó"])
    assert len(rows) == 3
    assert rows[0]["_szamok"]["Menny."] == 12 and rows[0]["_szamok"]["Nettó"] == 118200
    assert rows[1]["Megnevezés"].startswith("Palackletét")
    assert rows[1]["_szamok"]["Egységár"] == 15000
    assert rows[2]["_osszesen"] and rows[2]["_szamok"]["Nettó"] == 148200


def test_ocr_egyseg_tevesztesek_es_ismeretlen_egyseg():
    o = oldal(
        sor(100, (40, "Tétel"), (250, "Mennyiség"), (350, "Egységár"), (460, "Nettó (Ft)")),
        sor(115, (40, "Ivóvíz-szolgáltatás alapdíja"), (255, "3 hó"), (350, "1 850 Ft/hó"), (470, "5 550")),
        sor(130, (40, "Ivóvíz"), (255, "212m"), (350, "412,00 Ft/m?"), (470, "87 344")),
        sor(145, (40, "Villamos energia"), (255, "1820 kwn"), (350, "68,00 Ft/kWh"), (470, "123 760")),
        forras="ocr",
    )
    assert [x.ertek for x in C.ertek(o, ["Mennyiség"], ["m3"])] == [212]
    assert [x.ertek for x in C.ertek(o, ["Mennyiség"], ["kWh"])] == [1820]


def test_osszesen_sor_utan_nem_olvas_tovabb():
    o = oldal(
        sor(100, (40, "Megnevezés"), (250, "Mennyiség"), (350, "Egységár"), (460, "Nettó")),
        sor(115, (40, "Áram"), (255, "1 000 kWh"), (350, "40,00"), (465, "40 000")),
        sor(130, (300, "Nettó összesen"), (465, "40 000")),
        sor(145, (300, "Fizetendő bruttó"), (255, "50 800")),
    )
    assert [x.ertek for x in C.ertek(o, ["Mennyiség"])] == [1000]
