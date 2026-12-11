"""kinyer.kivonat_sor: sor-döntés zajos cellajelöltekből, termékosztály, végösszeg-egyeztetés."""
import sys
import types

try:
    import esg.kinyer  # noqa: F401
except ImportError:  # a csomag többi modulja párhuzamosan készül: helyi stand-in a beolvas-hoz
    m = types.ModuleType("esg.kinyer.beolvas")
    m.beolvas = lambda *a, **k: None
    sys.modules["esg.kinyer.beolvas"] = m

from esg.kinyer.kivonat_sor import HATAR, dont, egyeztet, kontextus, termek  # noqa: E402

NY = "2025.05.01. Debrecen KKT-601 Gázolaj"


def _c(q, p, a, t="Gázolaj"):
    cel = {"mennyiseg": [(x, 90) for x in q], "osszeg": [(x, 90) for x in a], "termek": [(t, 95)]}
    if p is not None:
        cel["egysegar"] = [(x, 90) for x in p]
    return cel


def test_tiszta_sor_ellenorzott():
    d = dont(_c(["391,42 l"], ["625,78"], ["244 943"]), NY)
    assert (d.mennyiseg, d.egysegar, d.osszeg, d.egyseg) == (391.42, 625.78, 244943.0, "l")
    assert d.bizonyossag >= 0.9 and d.alfajta == "gazolaj" and d.datum == "2025-05-01" and d.rendszam == "KKT-601"


def test_javitott_olvasat_vegosszeg_nelkul_nem_ellenorzott():
    d = dont(_c(["39,42 l"], ["625,78"], ["244 943"]), NY)  # kiesett számjegy
    assert d.mennyiseg == 391.42 and d.bizonyossag < HATAR and d.megerositendo
    e = egyeztet([d], None)
    assert e[0].bizonyossag < HATAR and "végösszeg" in e[0].indok


def test_javitott_olvasat_vegosszeggel_megerositve():
    jo = dont(_c(["50,00 l"], ["600,00"], ["30 000"]), NY)
    jav = dont(_c(["39,42 l"], ["625,78"], ["244 943"]), NY)
    e = egyeztet([jo, jav], 274943, 2)
    assert e[1].mennyiseg == 391.42 and e[1].bizonyossag >= HATAR and e[0].bizonyossag >= 0.9


def test_tranzakcioszam_elteres_lefokoz():
    jo = dont(_c(["50,00 l"], ["600,00"], ["30 000"]), NY)
    jav = dont(_c(["39,42 l"], ["625,78"], ["244 943"]), NY)
    e = egyeztet([jo, jav], 274943, 3)
    assert e[0].bizonyossag >= 0.9 and e[1].bizonyossag < HATAR and "tranzakció" in e[1].indok


def test_vegosszeg_elteres_jelol():
    jo = dont(_c(["50,00 l"], ["600,00"], ["30 000"]), NY)
    jav = dont(_c(["39,42 l"], ["625,78"], ["244 943"]), NY)
    e = egyeztet([jo, jav], 999999, 2)
    assert e[1].bizonyossag < HATAR


def test_ketertelmu_sor_jelolve():
    d = dont(_c(["391,42 l"], ["625,78"], ["244 948"]), NY)
    assert d.bizonyossag < HATAR and d.indok


def test_termek_es_ar_ellentmondas():
    d = dont(_c(["1,00 db"], ["4 990,00"], ["4 990"]), NY)
    assert d.bizonyossag < HATAR


def test_sztorno():
    d = dont(_c(["-5,00 l"], ["600,00"], ["-3 000"]), NY)
    assert (d.mennyiseg, d.osszeg) == (-5.0, -3000.0) and d.bizonyossag >= 0.9


def test_napi_ar_megerosit():
    sorok = [dont(_c(["50,00 l"], ["600,00"], ["30 000"]), f"2025.05.01. X KKT-60{i}") for i in range(3)]
    k = kontextus(sorok)
    d = dont(_c(["40,00 l"], ["608,00"], ["24 000"]), "2025.05.01. X KKT-609", k)  # 600 -> 608
    assert d.mennyiseg == 40.0 and d.bizonyossag >= HATAR


def test_ures_es_hianyzo_cellak():
    d = dont({}, "")
    assert d.bizonyossag < HATAR and d.mennyiseg is None
    d = dont({"mennyiseg": [("50,00 l", 80)], "termek": [("Gázolaj", 90)]}, NY)
    assert d.bizonyossag < HATAR and "összeg" in d.indok
    assert egyeztet([], 100) == []


def test_termek():
    for s, v in [("Gázolaj", ("gazolaj", "l")), ("Gazo1aj", ("gazolaj", "l")), ("Diesel", ("gazolaj", "l")),
                 ("HVO100", ("gazolaj", "l")), ("Shell V-Power D", ("gazolaj", "l")), ("Evo D", ("gazolaj", "l")),
                 ("Benzin 95", ("benzin", "l")), ("98", ("benzin", "l")), ("Benzin 95 E10", ("benzin", "l")),
                 ("LPG autógáz", ("lpg", "l")), ("Autógáz", ("lpg", "l")), ("AdBlue", ("nem_uzemanyag", "l")),
                 ("Motorolaj 5W-30", ("nem_uzemanyag", "l")), ("Téli ablakmosó folyadék", ("nem_uzemanyag", "db")),
                 ("Autómosó – prémium", ("nem_uzemanyag", "db")), ("Kávé, szendvics", ("nem_uzemanyag", "db")),
                 ("E-matrica", ("nem_uzemanyag", "db")), ("Parkolás", ("nem_uzemanyag", "db"))]:
        assert termek(s) == v, s
    assert termek("") == (None, None) and termek("xyzzy") == (None, None)


def test_motorolaj_literben_nem_uzemanyag():
    d = dont(_c(["4,00 l"], ["3 990,00"], ["15 960"], t="Motorolaj 5W-40"), NY)
    assert d.alfajta == "nem_uzemanyag" and d.egyseg == "l" and d.bizonyossag >= 0.9
