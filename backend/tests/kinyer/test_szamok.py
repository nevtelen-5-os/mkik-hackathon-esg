import importlib.util
from pathlib import Path

import pytest

try:
    from esg.kinyer import szamok as sz
except Exception:  # a csomag __init__-je más (még készülő) modult húz be -> közvetlenül a fájlból
    _p = Path(__file__).resolve().parents[2] / "esg" / "kinyer" / "szamok.py"
    _spec = importlib.util.spec_from_file_location("kinyer_szamok", _p)
    sz = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(sz)


@pytest.mark.parametrize("s,v", [
    ("1 234,56", 1234.56), ("1.234,56", 1234.56), ("1234.56", 1234.56), ("31,957.00", 31957.0),
    ("1 234,5", 1234.5), ("1 234", 1234.0), ("1 234 567,89", 1234567.89),
    ("-12,5", -12.5), ("−12,5", -12.5), ("12,5-", -12.5), ("(12,5)", -12.5), ("- 850", -850.0),
    ("1.234", 1234.0), ("1,234", 1.234), ("0.123", 0.123), ("12.5", 12.5), ("1234.567", 1234.567),
    ("1.234.567", 1234567.0), ("1,234,567", 1234567.0), ("12 345 Ft", 12345.0), ("1.234,5 kWh", 1234.5),
    ("12,5 m3", 12.5), ("0", 0.0), ("0,000", 0.0), ("64,756", 64.756), (" 42 ", 42.0), (7, 7.0),
])
def test_szam(s, v):
    assert sz.szam(s) == pytest.approx(v)


@pytest.mark.parametrize("s", ["", "abc", None, "2025.01.31", "12 db 3 kg", "1.234.5", "12:30"])
def test_szam_none(s):
    assert sz.szam(s) is None


def test_szam_angol_kenyszer():
    assert sz.szam("1,234", angol=True) == 1234.0
    assert sz.szam("1.234", angol=True) == pytest.approx(1.234)


def test_sorban_oszlopok():
    r = sz.szamok_sorban("12 345,00 6 789,00")
    assert [x[0] for x in r] == [12345.0, 6789.0]
    assert [x[1] for x in r] == ["12 345,00", "6 789,00"]
    r = sz.szamok_sorban("Összesen: 1 234 567,89 kWh")
    assert [x[0] for x in r] == [1234567.89]
    s = "Összesen: 1 234 567,89 kWh"
    v, o, a, b = r[0]
    assert s[a:b] == o


def test_sorban_valos_sorok():
    # T-cégek / layoutok szöveg-PDF-jeiből
    s = "2025.01.18. M3 Füzesabony pihenő PSZ-401 Gázolaj 64,65 l 614,61 39 735"
    assert [x[0] for x in sz.szamok_sorban(s)] == [401.0, 64.65, 614.61, 39735.0]
    s = "Energiadíj – nappali (A1 zóna) 27.220 kWh 52,10 Ft/kWh 1.418.162"
    assert [x[0] for x in sz.szamok_sorban(s)] == [27220.0, 52.1, 1418162.0]
    s = "Ivóvíz díj 27 m³ 412,00 Ft/m³ 11 124"
    assert [x[0] for x in sz.szamok_sorban(s)] == [27.0, 412.0, 11124.0]
    s = "KPL-902 2025.04.28. 16:04 Szeged, Szabadkai út Autómosás 1 3 990,00 3 990"
    assert [x[0] for x in sz.szamok_sorban(s)] == [902.0, 1.0, 3990.0, 3990.0]
    s = "Gázolaj 79,22 liter × 614,82 Ft = 48 706 Ft"
    assert [x[0] for x in sz.szamok_sorban(s)] == [79.22, 614.82, 48706.0]
    s = "Villamos energia (zónaidő nélküli) 25 640 kWh 39,80 Ft/kWh 1 020 472"
    assert [x[0] for x in sz.szamok_sorban(s)] == [25640.0, 39.8, 1020472.0]


def test_sorban_nem_kot_ossze():
    assert [x[0] for x in sz.szamok_sorban("100  200")] == [100.0, 200.0]   # dupla szóköz = oszlophatár
    assert [x[0] for x in sz.szamok_sorban("Benzin 95 136,37 l")] == [95.0, 136.37]
    assert [x[0] for x in sz.szamok_sorban("m3 120")] == [120.0]            # m3 '3'-a nem szám
    assert [x[0] for x in sz.szamok_sorban("10-20")] == [10.0, 20.0]       # tartomány, nem negatív
    assert [x[0] for x in sz.szamok_sorban("HTT-262 12,5")] == [262.0, 12.5]


def test_sorban_angol_sor():
    r = sz.szamok_sorban("31,957.00 1,234 2.5")
    assert [x[0] for x in r] == [31957.0, 1234.0, 2.5]


def test_sorban_datum_ido_kimarad():
    r = sz.szamok_sorban("Fogyasztás 2025.01.01-2025.01.31 1 234 m3 12,50 Ft/m3 15 425 Ft 08:34")
    assert [x[0] for x in r] == [1234.0, 12.5, 15425.0]


@pytest.mark.parametrize("s,e", [
    ("kWh", "kWh"), ("kwh", "kWh"), ("KWh", "kWh"), ("kVVh", "kWh"), ("KWH", "kWh"), ("MWh", "MWh"),
    ("m3", "m3"), ("m³", "m3"), ("m^3", "m3"), ("nm3", "m3"), ("Nm3", "m3"), ("gnm3", "m3"), ("l", "l"),
    ("L", "l"), ("liter", "l"), ("MJ", "MJ"), ("GJ", "GJ"), ("kg", "kg"), ("t", "t"), ("tonna", "t"),
    ("db", "db"), ("palack", "db"), ("kWh-ban", "kWh"), ("(m3)", "m3"), ("[kWh]", "kWh"), ("liter.", "l"),
])
def test_egyseg(s, e):
    assert sz.egyseg(s) == e


@pytest.mark.parametrize("s", ["Ft", "", None, "HUF", "%", "I", "|"])
def test_egyseg_none(s):
    assert sz.egyseg(s) is None


def test_egysegek_sorban():
    r = sz.egysegek_sorban("Gázolaj 64,65 l 614,61 Ft/l; 27 m³ víz; 1 250 kWh")
    assert [x[0] for x in r] == ["l", "m3", "kWh"]   # a 'Ft/l' l-je nem szám után áll


@pytest.mark.parametrize("s,d", [
    ("2025.01.31.", "2025-01-31"), ("2025-01-31", "2025-01-31"), ("2025. január 31.", "2025-01-31"),
    ("31.01.2025", "2025-01-31"), ("Kelt: 2025. 02. 3.", "2025-02-03"), ("2025. febr. 28.", "2025-02-28"),
    ("2025/03/05", "2025-03-05"), ("Teljesítés: 20250415", "2025-04-15"), ("2025. Augusztus 1.", "2025-08-01"),
])
def test_datum(s, d):
    assert sz.datum(s) == d


@pytest.mark.parametrize("s", ["2025.02.30", "nincs", "1 234,56", ""])
def test_datum_none(s):
    assert sz.datum(s) is None


@pytest.mark.parametrize("s,p", [
    ("2025.01.01–2025.01.31", ("2025-01-01", "2025-01-31")),
    ("2025.01.01-tól 2025.01.31-ig", ("2025-01-01", "2025-01-31")),
    ("Időszak: 2025.10.01.-tól 2025.10.31.-ig", ("2025-10-01", "2025-10-31")),
    ("Elszámolási időszak: 2025. január", ("2025-01-01", "2025-01-31")),
    ("Elszámolási időszak 2025.01.01. – 2025.03.31.", ("2025-01-01", "2025-03-31")),
    ("2025. január 1. – január 31.", ("2025-01-01", "2025-01-31")),
    ("01.01.2025 - 31.01.2025", ("2025-01-01", "2025-01-31")),
    ("2025/02", ("2025-02-01", "2025-02-28")),
    ("2024. február", ("2024-02-01", "2024-02-29")),
    ("2025. I. negyedév", ("2025-01-01", "2025-03-31")),
    ("Q3 2025", ("2025-07-01", "2025-09-30")),
])
def test_idoszak(s, p):
    assert sz.idoszak(s) == p


def test_idoszak_none():
    assert sz.idoszak("Számla kelte: 2025.02.05.") is None
    assert sz.idoszak("semmi") is None


def _ertekek(j):
    return [v for v, _ in j]


def test_jeloltek_betuk():
    j = sz.jeloltek("1O2,5O", 2)
    assert j[0][0] == pytest.approx(102.5)
    assert sz.jeloltek("l 234")[0][0] == 1234.0
    assert sz.jeloltek("-l2,5", 1)[0][0] == -12.5
    assert sz.jeloltek("S8,3B", 2)[0][0] == pytest.approx(58.38)
    assert sz.jeloltek("Z1g", 0)[0][0] == 219.0


def test_jeloltek_elveszett_elvalaszto_es_zaj():
    j = sz.jeloltek("12345", 2)
    assert j[0][0] == pytest.approx(123.45)
    assert 12345.0 in _ertekek(j)
    j = sz.jeloltek("1234,561", 2)
    assert j[0][0] == pytest.approx(1234.56)
    assert sz.jeloltek("398,27 1", 2)[0][0] == pytest.approx(398.27)
    assert sz.jeloltek("398,27 l", 2)[0][0] == pytest.approx(398.27)


def test_jeloltek_szamjegycsere_dragabb():
    j = dict(sz.jeloltek("638", 0))
    assert j[638.0] == 0
    assert 688.0 in j and j[688.0] > 0.5   # 3<->8 csere elérhető, de drágább
    assert sz.jeloltek("12.50", 2)[0] == (12.5, 0.0)


def test_jeloltek_ures():
    assert sz.jeloltek("") == []
    assert sz.jeloltek(None) == []
    assert sz.jeloltek("abc xyz") == []


def test_elojel_csak_egyertelmuen():
    assert [x[0] for x in sz.szamok_sorban("Díj - 12 345 Ft")] == [12345.0]   # elválasztó kötőjel, nem mínusz
    assert [x[0] for x in sz.szamok_sorban("Összeg: - 1 200")] == [-1200.0]
    assert [x[0] for x in sz.szamok_sorban("Jóváírás -27 m³")] == [-27.0]
    assert sz.szam("12 345,- Ft") == 12345.0


def test_egyseg_per():
    assert sz.egyseg("kWh/hó") == "kWh"
    assert sz.egyseg("Ft/kWh") is None
    assert sz.egyseg("Ft/m3") is None


def test_datum_ocr_betuk():
    assert sz.datum("2O25.0l.3l.") == "2025-01-31"
    assert sz.datum("Kelt: 2025.O2.l4.") == "2025-02-14"


def test_idoszak_ido_es_evszam_nelkuli_masodik():
    assert sz.idoszak("2025.01.01. 0:00 – 2025.01.31. 24:00") == ("2025-01-01", "2025-01-31")
    assert sz.idoszak("2025. 01. 01 – 01. 31.") == ("2025-01-01", "2025-01-31")
    assert sz.idoszak("2025.01.31 12.15") is None          # nem időszak: dátum + szám


@pytest.mark.parametrize("s,t,v", [
    ("39 735", 0, 39735.0), ("1.418.162", 0, 1418162.0), ("614 61", 2, 614.61), ("1 234,5O", 2, 1234.5),
    ("64,65 l", 2, 64.65), ("1,234", 0, 1234.0),
])
def test_jeloltek_tipikus_ocr(s, t, v):
    assert sz.jeloltek(s, t)[0][0] == pytest.approx(v)


def test_ocr_keret_nem_minusz():
    assert [x[0] for x in sz.szamok_sorban("gazsi 58764 — ) 110265— 4")] == [58764.0, 110265.0, 4.0]
    assert [x[0] for x in sz.szamok_sorban("hely —7 7 3700")] == [7.0, 7.0, 3700.0]
    assert sz.szamok_sorban("[70—")[0][:2] == (70.0, "70")
    assert sz.szam("12,5−") == -12.5
    assert sz.szam("–12,5") == -12.5


def test_tomor_datum_vesszovel():
    assert sz.datum("20250404, Hatvan") == "2025-04-04"
    assert sz.szamok_sorban("20250404, Hatvan") == []


def _w(t, x0, x1):
    return {"text": t, "x0": x0, "x1": x1}


def test_szamok_szavakbol_oszlopok():
    # U02_netto_afa_brutto_oszlopok.pdf valós szókoordinátái: nettó 3 360 | ÁFA 907 | bruttó 4 267
    sor = [_w("AdBlue", 186.3, 204.8), _w("19,79", 281.3, 295.6), _w("l", 299.6, 300.9), _w("169,78", 354.6, 372.2),
           _w("3", 406.0, 409.2), _w("360", 410.8, 420.4), _w("907", 453.3, 462.9), _w("4", 499.5, 502.7),
           _w("267", 504.3, 513.9)]
    r = sz.szamok_szavakbol(sor)
    assert [x[0] for x in r] == [19.79, 169.78, 3360.0, 907.0, 4267.0]
    assert r[2][2:] == (406.0, 420.4)
    assert [x[0] for x in sz.szamok_sorban(sz.sor_szoveg(sor)[0])] == [19.79, 169.78, 3360.0, 907.0, 4267.0]


def test_szamok_szavakbol_alap_szo():
    try:
        from esg.kinyer.alap import Szo
    except Exception:
        pytest.skip("alap nem importálható")
    sor = [Szo("1", 10, 0, 14, 10), Szo("234,56", 15.5, 0, 40, 10), Szo("kWh", 43, 0, 58, 10)]
    assert sz.szamok_szavakbol(sor) == [(1234.56, "1 234,56", 10, 40)]


def test_osszeolvadt_oszlopok_szovegben():
    s = "2025.10.01. HU Szeged, Szabadkai út MNT-305 Gázolaj 385,43 l 622,02 HUF 239 745 239 745"
    assert [x[0] for x in sz.szamok_sorban(s)] == [305.0, 385.43, 622.02, 239745.0, 239745.0]
    assert [x[0] for x in sz.szamok_sorban("2025. január 104 220 113 340 9 120")] == [2025.0, 104220.0, 113340.0, 9120.0]
    assert [x[0] for x in sz.szamok_sorban("RTX-417 285,51 l 163 677")] == [417.0, 285.51, 163677.0]
    r = sz.szamok_sorban("Összesen 239 745 239 745")
    assert [(o, a, b) for _, o, a, b in r] == [("239 745", 9, 16), ("239 745", 17, 24)]


def test_szamok_szavakbol_monospace():
    # U03: fix szélességű betű, az ezres szóköz = egy karakter
    sor = [_w("Gázolaj", 47.4, 81.0), _w("79,22", 85.8, 109.8), _w("liter", 114.6, 138.6), _w("×", 143.4, 148.2),
           _w("614,82", 153.0, 181.8), _w("Ft", 186.6, 196.2), _w("=", 201.0, 205.8), _w("48", 210.6, 220.2),
           _w("706", 225.0, 239.4), _w("Ft", 244.2, 253.8)]
    assert [x[0] for x in sz.szamok_szavakbol(sor)] == [79.22, 614.82, 48706.0]
    # V02: főmérő 2 881 | 3 061 | 180
    sor = [_w("Főmérő", 47.4, 74.3), _w("VZ-1120448", 189.1, 230.5), _w("2", 347.3, 351.5), _w("881", 353.9, 366.5),
           _w("3", 426.7, 430.9), _w("061", 433.3, 445.9), _w("180", 535.3, 547.9)]
    assert [x[0] for x in sz.szamok_szavakbol(sor)] == [1120448.0, 2881.0, 3061.0, 180.0]


def test_egysegek_nevezo_nem():
    assert [x[0] for x in sz.egysegek_sorban("Energiadíj 630 kWh 52,10 Ft/kWh")] == ["kWh"]
    assert [x[0] for x in sz.egysegek_sorban("Fűtőérték 34,56 MJ/m3")] == ["MJ"]
    assert [x[0] for x in sz.egysegek_sorban("25 kg/palack x 4 db")] == ["kg", "db"]


def test_jeloltek_ketertelmu_elvalaszto():
    j = dict(sz.jeloltek("1,234"))
    assert j[1.234] == 0 and j[1234.0] == 0.5
    j = dict(sz.jeloltek("1.234"))
    assert j[1234.0] == 0 and j[1.234] == 0.5
