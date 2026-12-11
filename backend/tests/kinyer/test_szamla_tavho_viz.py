import sys
import types

try:
    import esg.kinyer  # noqa: F401
except ModuleNotFoundError:  # beolvas.py még készül – helyi stand-in
    _b = types.ModuleType("esg.kinyer.beolvas")
    _b.beolvas = None
    sys.modules["esg.kinyer.beolvas"] = _b

from esg.kinyer.alap import Dokumentum, Oldal, Szo
from esg.kinyer.szamla_tavho_viz import tetelek


def dok(szoveg: str, tipus: str, conf: float = 100.0) -> Dokumentum:
    szavak = []
    for i, sor in enumerate(szoveg.strip().splitlines()):
        x = 10.0
        for w in sor.split():
            szavak.append(Szo(w, x, i * 20.0, x + 8 * len(w), i * 20.0 + 10, conf=conf))
            x += 8 * len(w) + 6
    return Dokumentum(fajl="szamlak/x.pdf", oldalak=[Oldal("szamlak/x.pdf", 1, 600, 800, szavak)], tipus=tipus)


FEJ = """Számla sorszáma ABC-2025-001
Elszámolási időszak 2025.01.01. – 2025.01.31.
"""


def m(ts):
    return sorted((t.mennyiseg, t.egyseg) for t in ts)


def test_tavho_ket_hosor_es_alapdij():
    ts = tetelek(dok(FEJ + """Tétel Mennyiség Egységár Nettó (Ft)
Fűtési hőenergia (hőmennyiségmérő) 38,412 GJ 6 120,00 Ft/GJ 235 081
Használati melegvíz-készítés hőenergiája 6,118 GJ 6 120,00 Ft/GJ 37 442
Alapdíj (fűtött légtérfogat) 1 250 lm³ 41,20 Ft/lm³/hó 51 500
Nettó összesen 324 023 Ft""", "tavho"))
    assert m(ts) == [(6.118, "GJ"), (38.412, "GJ")]
    assert ts[0].szamlaszam == "ABC-2025-001" and ts[0].idoszak_tol == "2025-01-01"


def test_tavho_osszesito_es_hodij_nem_duplaz():
    ts = tetelek(dok(FEJ + """Hőmennyiségmérő HM-751981
Elszámolt hőmennyiség 103,434 GJ (fűtés + HMV)
Légköbméter (alapdíj alapja) 14 000 lm³
Hődíj 103,434 GJ 11 850,00 Ft/GJ 1 225 693
Alapdíj (havi) 14 000 lm³ 41,20 Ft/lm³ 576 800""", "tavho"))
    assert m(ts) == [(103.434, "GJ")]


def test_tavho_mwh_kwh():
    ts = tetelek(dok(FEJ + """Elszámolt hő 12,45 MWh
Hődíj 12,45 MWh 22 030 Ft/MWh 274 274
Alapdíj 1 hó 38 000 Ft/hó 38 000""", "tavho"))
    assert m(ts) == [(12450.0, "kWh")]
    assert "MWh" in ts[0].megjegyzes


def test_tavho_csak_alapdij_nulla():
    ts = tetelek(dok(FEJ + """Alapdíj (fűtött légtérfogat) 1 250 lm³ 41,20 Ft/lm³/hó 51 500
Teljesítménydíj 0,145 MW 310 000 Ft/MW/hó 44 950
Hődíj (fűtési idényen kívül) 0,000 GJ 6 120,00 Ft/GJ 0""", "tavho"))
    assert m(ts) == [(0.0, "GJ")]


def test_tavho_csak_alapdij_nincs_tetel():
    ts = tetelek(dok(FEJ + "Alapdíj (fűtött légtérfogat) 1 250 lm³ 41,20 Ft/lm³/hó 51 500", "tavho"))
    assert ts == []


def test_viz_meroallas_es_csatorna():
    ts = tetelek(dok(FEJ + """Nyitó mérőállás 21 049 m³
Záró mérőállás 21 231 m³
Vízfogyasztás 182 m³
Csatornahasználat 182 m³
Ivóvíz díj 182 m³ 412,00 Ft/m³ 74 984
Csatornadíj 182 m³ 498,50 Ft/m³ 90 727""", "viz"))
    assert m(ts) == [(182.0, "m3")]
    assert (ts[0].meroallas_nyito, ts[0].meroallas_zaro) == (21049.0, 21231.0)
    assert not ts[0].megjegyzes


def test_viz_ivoviz_tetelsor_csatorna_elter():
    ts = tetelek(dok(FEJ + """Ivóvíz-szolgáltatás alapdíja 3 hó 1 850 Ft/hó 5 550
Ivóvíz 212 m³ 412,00 Ft/m³ 87 344
Szennyvízelvezetés (locsolási kedvezmény: 22 m³) 190 m³ 498,50 Ft/m³ 94 715""", "viz"))
    assert m(ts) == [(212.0, "m3")]


def test_viz_ket_mero_tabla():
    ts = tetelek(dok(FEJ + """Mérő Gyári szám Nyitó Záró Fogyasztás (m³)
Főmérő VZ-1120448 2 881 3 061 180
Locsolási mellékmérő VZ-3300127 412 452 40
Tétel Mennyiség Egységár Nettó (Ft)
Vízdíj 220 m³ 412,00 Ft/m³ 90 640
Csatornadíj (csak főmérő) 180 m³ 498,50 Ft/m³ 89 730""", "viz"))
    assert m(ts) == [(40.0, "m3"), (180.0, "m3")]
    fo = next(t for t in ts if t.mennyiseg == 180)
    assert (fo.meroallas_nyito, fo.meroallas_zaro) == (2881.0, 3061.0)


def test_csak_csatorna_szamla_nem_viz():
    ts = tetelek(dok(FEJ + """Szennyvízelvezetési és -tisztítási számla
Elvezetett szennyvíz mennyisége (a vízfogyasztás alapján) 180 m³
Csatornahasználati díj 180 m³ 498,50 Ft/m³ 89 730
Alapdíj 3 hó 1 450 Ft/hó 4 350""", "viz"))
    assert ts == []


def test_viz_ocr_m3_valtozatok_es_bizonyossag():
    ts = tetelek(dok(FEJ + """Vízfogyasztás 2 871 m?
Ivóvíz díj 2 871 m" 412,00 Ft/m? 1 182 852
Csatornadíj 2 871 m3 498,50 Ft/m3 1 431 194""", "viz", conf=80.0))
    assert m(ts) == [(2871.0, "m3")]
    assert ts[0].ocr_bizonyossag == 0.8


def test_viz_tobb_mero_tetelsor_osszeg():
    ts = tetelek(dok(FEJ + """Vízfogyasztás összesen 150 m³
Ivóvíz 1. mérő 100 m³ 412,00 Ft/m³ 41 200
Ivóvíz 2. mérő 50 m³ 412,00 Ft/m³ 20 600""", "viz"))
    assert m(ts) == [(50.0, "m3"), (100.0, "m3")]


def test_viz_elteres_hangos():
    ts = tetelek(dok(FEJ + """Nyitó mérőállás 100 m³
Záró mérőállás 300 m³
Vízfogyasztás 182 m³""", "viz"))
    assert m(ts) == [(182.0, "m3")]
    assert "eltér" in ts[0].megjegyzes


def test_hibas_dokumentum():
    d = Dokumentum(fajl="x.pdf", oldalak=[], hiba="nem olvasható", tipus="viz")
    assert tetelek(d) == []


def test_pont_tizedes_ar_alapjan():
    ts = tetelek(dok(FEJ + "Hődíj 12.45 MWh 22 030 Ft/MWh 274 274", "tavho"))
    assert m(ts) == [(12450.0, "kWh")]
    ts = tetelek(dok(FEJ + "Hődíj 38.412 GJ 6 120,00 Ft/GJ 235 081", "tavho"))
    assert m(ts) == [(38.412, "GJ")]
    ts = tetelek(dok(FEJ + "Ivóvíz díj 1.182 m³ 412,00 Ft/m³ 486 984", "viz"))
    assert m(ts) == [(1182.0, "m3")]


def test_ures_hangos_jelzes():
    d = dok(FEJ + "Valami olvashatatlan", "tavho")
    assert tetelek(d) == []
    assert any("nem található" in x for x in d.oldalak[0].megjegyzesek)
    d = dok(FEJ + "Szennyvízelvezetési számla\nCsatornahasználati díj 180 m³ 498,50 Ft/m³ 89 730", "viz")
    assert tetelek(d) == [] and not d.oldalak[0].megjegyzesek


def test_ocr_hianyzo_hosor_es_vezeto_nulla_jelzes():
    ts = tetelek(dok(FEJ + """Fűtési hőenergia 6 12000 Ft/G) 235 081
Használati melegvíz-készítés hőenergiája 6,118 GJ 6 120,00 Ft/GJ 37 442""", "tavho"))
    assert m(ts) == [(6.118, "GJ")] and "hiányozhat" in ts[0].megjegyzes
    d = dok(FEJ + "Hődíj (fűtési idényen kívül) 0600 GJ 6 120,00 Ft/GJ 0", "tavho")
    assert tetelek(d) == [] and d.oldalak[0].megjegyzesek


def test_osszesito_ocr_hibas_tetelsor_ar_stimmel():
    ts = tetelek(dok(FEJ + "Elszámolt hő 1245 MWh\nHődíj 12,45 MWh 22 030 Ft/MWh 274 274", "tavho"))
    assert m(ts) == [(12450.0, "kWh")] and "ellenőrizendő" in ts[0].megjegyzes


def test_osszesito_elveszett_tizedes():
    ts = tetelek(dok(FEJ + "Elszámolt hő 1245 MWh\n] 12.45 MWh [ 22 030 FUMWHh ]", "tavho"))
    assert m(ts) == [(12450.0, "kWh")] and "ellenőrizendő" in ts[0].megjegyzes


def test_ar_alapu_helyreallitas():
    ts = tetelek(dok(FEJ + """[Fűtési hőenergia (hőmennyiségmérő) j 384126] 6 120,00 Ft/GJ)
235 081
Használati melegvíz-készítés hőenergiája j 61186)! 6120,00Ft/GJ/ 37 442
Alapdíj (fűtött légtérfogat) ! 1 250 Im3 41,20 Ft/lm3/hó / i 51 500""", "tavho"))
    assert m(ts) == [(6.118, "GJ"), (38.412, "GJ")]
    assert all("nettó ÷ egységár" in t.megjegyzes for t in ts)
    ts = tetelek(dok(FEJ + """"Ivóvíz j 212 mi] 41200 Ft/m?! 87 344
Szennyvízelvezetés (locsolási kedvezmény: 22 m?) j 190 m?! 498,50 Ft/m? 94715""", "viz"))
    assert m(ts) == [(212.0, "m3")]


def test_tablazatkeret_egyes_javitas():
    ts = tetelek(dok(FEJ + """Nyitó mérőállás 18837 m8
Záró mérőállás 19177 ms
" Vízfogyasztás 1340 m:
, Csatornahasználat 1340 m?
( Ivóvíz díj 1340 m: 1412,00 Ft/m? 1140 080""", "viz"))
    assert m(ts) == [(340.0, "m3")]
    # mindkét mérőállás elején ott a keret-'1' -> a különbség (340) így is stimmel, azokat nem írjuk át
    assert ts[0].meroallas_zaro - ts[0].meroallas_nyito == 340
    assert "ellenőrizendő" in ts[0].megjegyzes
