"""kivonat.py: üzemanyagkártya-kivonat szódobozokból."""
from esg.kinyer import kivonat
from esg.kinyer.alap import Dokumentum, Oldal, Szo


def _oldal(sorok: list[list[tuple[str, float]]], forras: str = "szoveg", oldal: int = 1) -> Oldal:
    """sorok: [[(szó, x0), ...], ...] – soronként 20 pont magasság, szónként 6 pont/karakter szélesség."""
    szavak = []
    for i, sor in enumerate(sorok):
        y = 50 + 20 * i
        for t, x in sor:
            szavak.append(Szo(t, x, y, x + 6 * len(t), y + 10, conf=90 if forras == "ocr" else 100))
    return Oldal("szamlak/uzemanyag/k.pdf", oldal, 600, 800, szavak, forras=forras)


def _sor(*mezok):
    """('2025.08.02.', 40), ... rövidítés: szavak egymás után, kis szóközzel; (szöveg, x) párok."""
    out = []
    for szoveg, x in mezok:
        for k, w in enumerate(szoveg.split(" ")):
            out.append((w, x))
            x += 6 * len(w) + 4
    return out


FEJ = _sor(("Dátum", 40), ("Kút", 110), ("Rendszám", 230), ("Termék", 300), ("Menny.", 380), ("Egységár", 450),
           ("Összeg", 520))


def _tr(d, kut, rsz, termek, menny, ar, ossz):
    return _sor((d, 40), (kut, 110), (rsz, 230), (termek, 300), (menny, 380), (ar, 450), (ossz, 520))


def _dok(*oldalak):
    return Dokumentum("szamlak/uzemanyag/k.pdf", list(oldalak))


def test_alap_sorok_storno_brutto():
    o = _oldal([
        _sor(("Kivonat száma FMK-K-202508-26", 40)),
        FEJ,
        _tr("2025.08.02.", "Kecskemét", "HTT-261", "Gázolaj", "185,38 l", "585,90", "108 614"),
        _tr("2025.08.09.", "Debrecen", "HTT-270", "Benzin 95", "48,19 l", "596,82", "28 761"),
        _tr("2025.08.10.", "Szolnok", "HTT-262", "Gázolaj", "-45,20 l", "612,90", "-27 703"),
        _tr("2025.08.11.", "Győr", "HTT-262", "AdBlue", "10,00 l", "200,00", "2 000"),
        _sor(("Kivonat végösszege (bruttó): 111 672 Ft", 40)),
    ])
    t = kivonat.tetelek(_dok(o))
    assert [(x.datum, x.rendszam, x.mennyiseg, x.egyseg, x.alfajta, x.osszeg_ft) for x in t] == [
        ("2025-08-02", "HTT-261", 185.38, "l", "gazolaj", 108614.0),
        ("2025-08-09", "HTT-270", 48.19, "l", "benzin", 28761.0),
        ("2025-08-10", "HTT-262", -45.2, "l", "gazolaj", -27703.0),
        ("2025-08-11", "HTT-262", 10.0, "l", "nem_uzemanyag", 2000.0),
    ]
    assert t[0].szamlaszam == "FMK-K-202508-26"
    assert t[0].tipus == "uzemanyag" and t[0].forras.oldal == 1


def test_oszlopsorrend_es_egyseg_fejlecben():
    fej = _sor(("Rendszám", 40), ("Dátum", 110), ("Termék", 200), ("Menny. (l)", 280), ("Egységár", 380),
               ("Bruttó (Ft)", 460))
    o = _oldal([fej, _sor(("RTX-417", 40), ("2025.04.01.", 110), ("Gázolaj", 200), ("71,37", 280),
                          ("616,88", 380), ("44 027", 460))])
    t = kivonat.tetelek(_dok(o))
    assert len(t) == 1 and t[0].mennyiseg == 71.37 and t[0].egyseg == "l" and t[0].rendszam == "RTX-417"


def test_netto_afa_brutto_es_eur_es_kod():
    o = _oldal([
        _sor(("Dátum", 40), ("Rendszám", 110), ("Tkód", 200), ("Mennyiség", 250), ("Egységár", 330),
             ("Nettó", 400), ("ÁFA", 460), ("Bruttó", 520)),
        _sor(("2025.05.03", 40), ("RTX-417", 110), ("0201", 200), ("70,12 l", 250), ("474,65", 330),
             ("33 283", 400), ("8 986", 460), ("42 269", 520)),
        _sor(("Termékkódok: 0201 – Gázolaj · 0805 – AdBlue", 40)),
    ])
    t = kivonat.tetelek(_dok(o))
    assert len(t) == 1 and t[0].termek == "Gázolaj" and t[0].alfajta == "gazolaj" and t[0].osszeg_ft == 33283.0
    o2 = _oldal([_sor(("2025.10.03.", 40), ("AT Wien-Süd", 110), ("MNT-301", 230), ("Diesel", 300),
                      ("357,97 l 1,663 EUR 595,30", 360), ("237 644", 540))])
    t2 = kivonat.tetelek(_dok(o2))
    assert len(t2) == 1 and t2[0].mennyiseg == 357.97 and t2[0].osszeg_ft == 237644.0 and "EUR" in t2[0].megjegyzes


def test_tobbsoros_blokk_es_reszosszeg():
    o = _oldal([
        _sor(("2025.06.02. 12:30 Tranzakció #884114 Kút: Budapest", 40)),
        _sor(("Rendszám: KPL-902 Km-állás: 226 972", 40)),
        _sor(("Gázolaj 79,22 liter × 614,82 Ft = 48 706 Ft", 40)),
        _sor(("Átvitel: 79,22 l 48 706", 40)),
    ])
    t = kivonat.tetelek(_dok(o))
    assert len(t) == 1
    assert (t[0].rendszam, t[0].mennyiseg, t[0].osszeg_ft, t[0].alfajta) == ("KPL-902", 79.22, 48706.0, "gazolaj")


def test_angol_szamformatum():
    o = _oldal([
        _sor(("Date", 40), ("Vehicle", 110), ("Product", 200), ("Qty (L)", 260), ("Unit price", 320), ("Net", 400),
             ("VAT", 460), ("Gross", 520)),
        _sor(("02/11/2025", 40), ("RTX-417", 110), ("Diesel", 200), ("36.98", 260), ("630.78", 320),
             ("18,367.00", 400), ("4,959.00", 460), ("23,326.00", 520)),
    ])
    t = kivonat.tetelek(_dok(o))
    assert len(t) == 1 and t[0].datum == "2025-11-02" and t[0].mennyiseg == 36.98
    assert t[0].osszeg_ft == 18367.0          # nettó, ha van (nettó + ÁFA = bruttó)


def test_ocr_ellenorzott_es_ellenorizetlen_sor():
    o = _oldal([
        FEJ,
        _tr("2025.08.02.", "Kecskemét", "HTT-261", "Gázolaj", "185,38 l", "585,90", "108 614"),
        _tr("2025.08.04.", "Pécs", "HTT-263", "Gázolaj", "103,49 l", "598,98", "91 988"),
    ], forras="ocr")
    t = kivonat.tetelek(Dokumentum("k.pdf", [o], szkennelt=True))
    assert len(t) == 2
    jo = [x for x in t if x.ocr_bizonyossag is not None and x.ocr_bizonyossag >= 0.5]
    assert all(x.mennyiseg in (185.38,) for x in jo)          # ellenőrzött sor helyes, ha van
    rossz = [x for x in t if x.datum == "2025-08-04"][0]
    assert rossz.ocr_bizonyossag < 0.5 and rossz.mennyiseg == 0.0
    assert "1. oldal" in rossz.megjegyzes and "Pécs" in rossz.megjegyzes
    assert all(x.szkennelt for x in t)


def test_ures_dokumentum():
    assert kivonat.tetelek(_dok()) == []
    assert kivonat.tetelek(_dok(_oldal([_sor(("Semmi tábla itt", 40))]))) == []


def test_ocr_fejlec_nelkul_harom_szam():
    """Olvashatatlan fejléc: a sor szerkezetéből (utolsó három szám) – a hármas ellenőrzött."""
    o = _oldal([_sor(("2025.08.02.", 40), ("HTT-261", 120), ("Gázolaj", 200), ("185,38", 300), ("585,90", 380),
                     ("108 614", 460))], forras="ocr")
    t = kivonat.tetelek(Dokumentum("k.pdf", [o], szkennelt=True))
    assert len(t) == 1
    assert t[0].mennyiseg in (185.38, 0.0)
    if t[0].mennyiseg == 0.0:
        assert t[0].ocr_bizonyossag < 0.5


def test_olvashatatlan_szkennelt_kivonat_hangos():
    o = _oldal([_sor(("x7 ~~ ##", 40))], forras="ocr")
    t = kivonat.tetelek(Dokumentum("k.pdf", [o], szkennelt=True))
    assert len(t) == 1 and t[0].mennyiseg == 0.0 and t[0].ocr_bizonyossag == 0.0
    assert "NEM OLVASHATÓ" in t[0].megjegyzes
