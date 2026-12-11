"""osztalyoz.py tesztjei: szintetikus dokumentumok (sor-szövegből) + néhány valódi teszt-PDF (pdfplumber szavak)."""
from __future__ import annotations

import sys
import types
from pathlib import Path

import pytest

# a csomag __init__ a beolvas-t importálja, ami lehet, hogy még nincs kész – helyi stand-in
try:  # pragma: no cover
    import esg.kinyer  # noqa: F401
except ModuleNotFoundError:
    _m = types.ModuleType("esg.kinyer.beolvas")
    _m.beolvas = None
    sys.modules["esg.kinyer.beolvas"] = _m

from esg.kinyer.alap import Dokumentum, Oldal, Szo  # noqa: E402
from esg.kinyer import osztalyoz as O  # noqa: E402


def dok(szoveg: str, fajl: str = "szamlak/x.pdf", conf: float = 100.0) -> Dokumentum:
    szavak = []
    for i, sor in enumerate(szoveg.strip().splitlines()):
        x = 10.0
        for w in sor.split():
            szavak.append(Szo(w, x, 20.0 * i, x + 6 * len(w), 20.0 * i + 10, conf))
            x += 6 * len(w) + 5
    return Dokumentum(fajl, [Oldal(fajl, 1, 600, 900, szavak)])


VILLANY_HULLADEKCEG = """
Duna-Tisza Minta Energia Zrt.
1095 Budapest, Mintakapu u. 1.
Villamosenergia-számla
Számla sorszáma DTM-2025-0133001
Vevő Újraélet Hulladékfeldolgozó Kft.
3700 Kazincbarcika, Bánya út 50.
Felhasználási hely 3700 Kazincbarcika, Bánya út 50.
POD azonosító HU000107F11-S7095832306
Elszámolási időszak 2025.01.01. – 2025.01.31.
Elszámolt fogyasztás 69 523 kWh
Villamos energia díj 69 523 kWh 48,60 Ft/kWh 3 378 818
Fizetendő bruttó 6 451 658
"""


def test_cegnev_nem_dont():
    d = dok(VILLANY_HULLADEKCEG, "szamlak/villamos_energia/2025-01.pdf")
    assert O.tipus(d) == "villamos_energia"
    assert O.szamlaszam(d) == "DTM-2025-0133001"
    assert not O.helyesbito(d)


def test_cegnev_nem_dont_rossz_mappaban_sem():
    # a mappa csak gyenge tipp: hulladék mappában is villany marad
    assert O.tipus(dok(VILLANY_HULLADEKCEG, "hulladek/valami.pdf")) == "villamos_energia"


def test_gaz_rossz_mappaban():
    d = dok("""
Kárpát Minta Gázszolgáltató Zrt.
Földgázszámla
Számla sorszáma KMG-2025-391009
Elszámolási időszak 2025.09.01. – 2025.09.30.
Elszámolt mennyiség 189 m³
Hőérték 34,30 MJ/m³
Elszámolt energia 1 803 kWh
""", "szamlak/villamos_energia/2025-09_foldgaz_szamla.pdf")
    assert O.tipus(d) == "foldgaz"


def test_gaz_gj_nem_tavho():
    d = dok("""
Hajdúsági Energiakereskedő Zrt.
Földgázszámla (nagyfelhasználói)
Számla sorszáma HEK-25-0412-07
Felhasznált földgáz 412,6 GJ
Energiadíj 412,6 GJ 7 450,00 Ft/GJ 3 073 870
Rendszerhasználati díj 412,6 GJ 1 080,00 Ft/GJ 445 608
""")
    assert O.tipus(d) == "foldgaz"


def test_tavho():
    d = dok("""
Városi Távhőszolgáltató Kft.
Távhő számla
Számla sorszáma TH-2025-001
Fűtési hőmennyiség 42,3 GJ
HMV 3,1 GJ
""")
    assert O.tipus(d) == "tavho"


def test_viz_es_csak_csatorna():
    viz = dok("""
Sárréti Víziközmű Kft.
Vízszámla
Számla sorszáma SVK-2025-0977
Ivóvíz 180 m³ 410 Ft/m³
Csatornahasználati díj 180 m³ 498 Ft/m³
""")
    assert O.tipus(viz) == "viz" and not O.csak_csatorna(viz)
    cs = dok("""
Pusztavidéki Csatornamű Kft.
Szennyvízelvezetési és -tisztítási számla
Számla sorszáma PCS-2025-Q2-0717
Elvezetett szennyvíz mennyisége (a vízfogyasztás alapján) 180 m³
Csatornahasználati díj 180 m³ 498,50 Ft/m³ 89 730
""")
    assert O.tipus(cs) == "viz" and O.csak_csatorna(cs)
    O.osztalyoz(cs)
    assert cs.tipus == "viz" and "csak_csatorna" in cs.oldalak[0].megjegyzesek


def test_kivonat_lpg_sorokkal_nem_pb():
    sorok = "\n".join(f"2025.03.{i:02d} MOL Szolnok ABC-{100 + i} LPG autógáz {30 + i},50 l 345,90 10 548"
                      for i in range(1, 12))
    d = dok("Üzemanyagkártya tranzakciós kivonat\nKivonat száma UMF-K-202503-07\n" + sorok)
    assert O.tipus(d) == "uzemanyag_kivonat"


def test_pb_gaz():
    d = dok("""
Propángáz Kereskedelmi Kft.
Számla – PB-gáz palackcsere
Számla sorszáma PB-2025-114
PB gázpalack 11,5 kg 12 db 9 800 Ft/db
""")
    assert O.tipus(d) == "pb_gaz"


def test_helyesbito_es_hivatkozas():
    d = dok("""
Voltaréti Áramkereskedő Zrt.
HELYESBÍTŐ SZÁMLA (villamos energia)
Számla sorszáma VAZ-2025-H-000127
Az eredetileg kiállított bizonylat sorszáma VAZ-2025-004417
Sztornó – eredeti tétel: villamos energia −6 694 kWh 48,60 Ft/kWh
Helyesbített tétel: villamos energia 6 194 kWh 48,60 Ft/kWh
""")
    assert O.tipus(d) == "villamos_energia"
    assert O.helyesbito(d)
    assert O.szamlaszam(d) == "VAZ-2025-H-000127"
    assert O.helyesbitett_szamlaszam(d) == "VAZ-2025-004417"


def test_helyesbitessel_erintett_nem_mennyiseg():
    d = dok("""
Tiszamenti Gázkereskedő Zrt.
Helyesbítő számla – földgáz
Számla sorszáma TGK-2025-H-00093
Helyesbítéssel érintett számla TGK-2025-0602114
Eredetileg számlázott mennyiség 38 400 kWh
""")
    assert O.helyesbito(d)
    assert O.helyesbitett_szamlaszam(d) == "TGK-2025-0602114"


def test_kivonat_sztorno_sor_nem_helyesbito():
    d = dok("""
Üzemanyagkártya kivonat
2025.09.10. Szolnok KPL-902 Gázolaj -45,20 l 612,90 -27 703 SZTORNÓ (téves
2025.09.10. Szolnok KPL-902 Gázolaj 42,50 l 612,90 26 048 helyesbített tranzakció
""")
    assert not O.helyesbito(d)


def test_ocr_zajos_villany():
    d = dok("""
Vi11amosenergia-szárnla
Szárnla sorszárna DTM-2025-0133001
P0D azonosító HU000107F11
E1számolt fogyasztás 69 523 kWh
Vi1lamos energia díj 69 523 kWh 48,60 Ft/kWh
""", conf=60)
    assert O.tipus(d) == "villamos_energia"


@pytest.mark.parametrize("szoveg", [
    "Árajánlat\nTisztelt Partnerünk!\nVillamos energia ellátásra 48,60 Ft/kWh egységáron, 120 000 kWh/év",
    "Tisztelt Ügyfelünk!\nTájékoztatjuk, hogy a földgáz ára 2026-tól változik. 21,40 Ft/kWh",
    "SZERZŐDÉS\nvillamos energia vásárlására\nA felek megállapodnak: 48,60 Ft/kWh",
    "Prospektus\nNapelemes rendszerek – 10 kWp, évi 12 000 kWh termelés",
])
def test_zajfajl_egyeb(szoveg):
    assert O.tipus(dok(szoveg)) == "egyeb"


def test_szamla_szerzodes_szammal_nem_zaj():
    d = dok("Szerződés száma SZ-123456\n" + VILLANY_HULLADEKCEG)
    assert O.tipus(d) == "villamos_energia"


def test_targyeven_kivul_es_atnyulo():
    kint = dok(VILLANY_HULLADEKCEG.replace("2025.01.01. – 2025.01.31.", "2026.01.01. – 2026.01.31."))
    assert O.tipus(kint) == "egyeb"
    assert O.tipus(kint, targyev=None) == "villamos_energia"
    at = dok(VILLANY_HULLADEKCEG.replace("2025.01.01. – 2025.01.31.", "2025.12.15. – 2026.01.14."))
    assert O.tipus(at) == "villamos_energia"
    at2 = dok(VILLANY_HULLADEKCEG.replace("2025.01.01. – 2025.01.31.", "2024.12.01. – 2025.02.28."))
    assert O.tipus(at2) == "villamos_energia"


def test_ures_es_ismeretlen():
    assert O.tipus(Dokumentum("x.pdf", [])) == "ismeretlen"
    assert O.tipus(dok("Lorem ipsum dolor sit amet")) == "ismeretlen"


def test_rezsi_tovabbszamlazas_tobb_tipus():
    d = dok("""
Kitalált Ingatlanhasznosító Kft.
Számla – bérleti díj és közüzemi díjak továbbszámlázása
Számla sorszáma KIH-2025-0311
Irodabérleti díj – 2025. március 1 hó 620 000 Ft/hó 620 000
Villamos energia továbbszámlázása (almérő 2 041 → 3 861) 1 820 kWh 68,00 Ft/kWh 123 760
Víz- és csatornadíj továbbszámlázása (almérő) 34 m³ 910,50 Ft/m³ 30 957
""")
    t = O.tipusok(d)
    assert "villamos_energia" in t and "viz" in t
    assert O.tipus(d) in t
    assert not O.csak_csatorna(d)


# ---------------------------------------------------------------- valódi teszt-PDF-ek (ha elérhetők)
TC = Path("/private/tmp/claude-501/-Users-patrik/7045e67b-fc92-44cb-8a4c-e0e8a0982892/scratchpad/tc/tesztcegek/cegek")


def _pdf_dok(p: Path, rel: str) -> Dokumentum:
    import pdfplumber
    oldalak = []
    with pdfplumber.open(p) as pdf:
        for i, pg in enumerate(pdf.pages, 1):
            ws = [Szo(w["text"], w["x0"], w["top"], w["x1"], w["bottom"]) for w in pg.extract_words()]
            oldalak.append(Oldal(rel, i, pg.width, pg.height, ws))
    return Dokumentum(rel, oldalak)


@pytest.mark.skipif(not TC.exists(), reason="tesztcég-korpusz nincs meg")
def test_valodi_tesztcegek_mintavetel():
    MAP = {"uzemanyag": "uzemanyag_kivonat"}
    hibak = []
    n = 0
    for ceg in ("T33_Ujraelet_Hulladekfeldolgozo_Kft", "T39_Kaosz_Es_Tarsa_Kft", "T34_Szatmari_Palinkafozde_Bt"):
        for p in sorted((TC / ceg / "szamlak").rglob("*.pdf")):
            if "SZKENNELT" in p.name:
                continue
            rel = str(p.relative_to(TC / ceg))
            mappa = rel.split("/")[1]
            elvart = MAP.get(mappa, mappa)
            if p.name == "2025-09_foldgaz_szamla.pdf" and mappa == "villamos_energia":
                elvart = "foldgaz"   # csapda: rossz mappába tett gázszámla
            t = O.tipus(_pdf_dok(p, rel))
            n += 1
            if t != elvart and not (t == "egyeb" and p.name[:4] in ("2024", "2026")):
                hibak.append((rel, elvart, t))
    assert n > 30
    assert not hibak, hibak


def test_lablec_helyesbito_emlites_nem_helyesbito():
    lab = "\n".join(f"Tétel {i} 100 kWh 48,60 Ft/kWh 4 860" for i in range(30))
    d = dok(VILLANY_HULLADEKCEG + lab + "\nHa a számla adatai hibásak, kérjük jelezze, és helyesbítő számlát állítunk ki "
            "a reklamáció beérkezését követő 15 napon belül ügyfélszolgálatunkon.")
    assert not O.helyesbito(d)


def test_megszolitassal_kezdodo_szamla_nem_zaj():
    d = dok("Tisztelt Ügyfelünk!\nPOD azonosító HU000107F11\nSzámla sorszáma DTM-2025-01\n"
            "Elszámolási időszak 2025.01.01. – 2025.01.31.\nElszámolt fogyasztás 69 523 kWh\n"
            "Villamos energia díj 69 523 kWh 48,60 Ft/kWh")
    assert O.tipus(d) == "villamos_energia"
