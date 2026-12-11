"""C – számítási motor: a 01–03 mintacég mind az 54 mezője és anomálialistája egyezik a referenciával.

Bemenet: tests/fixtures/tetelek_0X.json (a számlák tétellistája a szerződés szerint, B-től függetlenül)
+ a valódi xlsx-táblák (extract.xlsx) + peldak/valaszok. Összevetés az ellenorzo.py szabályával.
"""
import json
from datetime import date
from pathlib import Path

import pytest

from esg import calc, extract
from esg.calc import energia
from esg.calc.kozos import targyev_arany
from esg.katalogus import mezok
from esg.models import Forras, Tetel, Valaszok

GYOKER = Path(__file__).resolve().parents[2]
CSOMAG = GYOKER / "csomag" / "MKIK_ESG_versenyzoi_csomag"
FIX = Path(__file__).resolve().parent / "fixtures"
CEGEK = {"01": "01_Kovaszos_Kenyer_Kft", "02": "02_Precizfem_Kft", "03": "03_Tiszaut_Trans_Kft"}


def egyezik(f: dict, got, ref) -> bool:
    if f["tipus"] == "logikai":
        return got is ref
    if f["tipus"] == "egesz":
        return int(got) == int(ref)
    return abs(float(got) - float(ref)) <= 0.5 * 10 ** -f["tizedes"] + 1e-9


def futtat(ceg: str):
    b = extract.beolvas(CSOMAG / "mintacegek" / CEGEK[ceg])
    tetelek = [Tetel(**t) for t in json.loads((FIX / f"tetelek_{ceg}.json").read_text(encoding="utf-8"))]
    v = Valaszok(**json.loads((GYOKER / "peldak" / "valaszok" / f"{ceg}.json").read_text(encoding="utf-8")))
    return calc.szamol(tetelek, b.cegadatok, v, tablazatok=b.tablazatok, ceg=ceg)


def referencia(ceg: str) -> dict:
    return json.loads(next((CSOMAG / "fejlesztesi_referencia").glob(f"{ceg}_*.json")).read_text(encoding="utf-8"))


@pytest.mark.parametrize("ceg", sorted(CEGEK))
def test_54_mezo_egyezik(ceg):
    k, ref = futtat(ceg), referencia(ceg)
    rossz = [f"{m}: várt {ref['ertekek'][m]!r}, kapott {k.ertekek[m]!r}"
             for m, f in mezok().items() if not egyezik(f, k.ertekek[m], ref["ertekek"][m])]
    assert not rossz, "\n".join(rossz)


@pytest.mark.parametrize("ceg", sorted(CEGEK))
def test_anomaliak_egyeznek(ceg):
    assert sorted(futtat(ceg).anomaliak) == sorted(referencia(ceg)["anomaliak"])


@pytest.mark.parametrize("ceg", sorted(CEGEK))
def test_minden_mezonek_van_keplete(ceg):
    k = futtat(ceg)
    assert set(k.ertekek) == set(mezok())
    hianyzik = [m for m in mezok() if m not in k.reszletek or not k.reszletek[m].keplet]
    assert not hianyzik, hianyzik


@pytest.mark.parametrize("ceg", sorted(CEGEK))
def test_alfajta_nelkul_is_pontos(ceg):
    """Ha B csak a termék nevét adja (alfajta nélkül), C-nek akkor is ugyanazt kell számolnia."""
    b = extract.beolvas(CSOMAG / "mintacegek" / CEGEK[ceg])
    tetelek = []
    for x in json.loads((FIX / f"tetelek_{ceg}.json").read_text(encoding="utf-8")):
        if x["tipus"] == "uzemanyag" and not x.get("szkennelt"):
            x = {**x, "alfajta": None}
        tetelek.append(Tetel(**x))
    v = Valaszok(**json.loads((GYOKER / "peldak" / "valaszok" / f"{ceg}.json").read_text(encoding="utf-8")))
    k, ref = calc.szamol(tetelek, b.cegadatok, v, tablazatok=b.tablazatok, ceg=ceg), referencia(ceg)
    rossz = [m for m, f in mezok().items() if not egyezik(f, k.ertekek[m], ref["ertekek"][m])]
    assert not rossz, rossz
    assert sorted(k.anomaliak) == sorted(ref["anomaliak"])


def test_01_hianyzo_majusi_villany_potolva_es_nincs_kerdes_ha_valaszolt():
    k = futtat("01")
    assert "pótolva" in k.reszletek["E01"].keplet
    assert not any(q.kulcs == "egyeb.hianyzo_villamos_2025_05" for q in k.kerdesek)


# ---------- egységtesztek a kockázatos szabályokra ----------

F = Forras(fajl="x.pdf", oldal=1)


def t(**kw):
    kw.setdefault("forras", F)
    return Tetel(**kw)


def test_idoarany_atnyulo_szamla():
    assert targyev_arany(date(2024, 12, 1), date(2025, 1, 31)) == pytest.approx(31 / 62)
    assert targyev_arany(date(2025, 12, 1), date(2026, 1, 31)) == pytest.approx(31 / 62)
    assert targyev_arany(date(2024, 1, 1), date(2024, 12, 31)) == 0


def test_mertekegysegek_kwh_ra():
    assert energia.kwh(t(tipus="foldgaz", mennyiseg=3600, egyseg="MJ")) == pytest.approx(1000)
    assert energia.kwh(t(tipus="tavho", mennyiseg=2, egyseg="GJ")) == pytest.approx(555.56)
    assert energia.kwh(t(tipus="foldgaz", mennyiseg=100, egyseg="m3", hoertek_mj_m3=36)) == pytest.approx(1000)


def test_helyesbito_felulirja_az_eredetit():
    s = energia.sorozat([
        t(tipus="foldgaz", mennyiseg=100, egyseg="kWh", szamlaszam="A", idoszak_tol="2025-01-01", idoszak_ig="2025-12-31"),
        t(tipus="foldgaz", mennyiseg=80, egyseg="kWh", szamlaszam="H", helyesbitett_szamlaszam="A",
          idoszak_tol="2025-01-01", idoszak_ig="2025-12-31"),
    ], "gáz")
    assert s.osszeg == pytest.approx(80)


def test_pb_palack_es_nem_uzemanyag():
    d = energia.elokeszit([
        t(tipus="pb_gaz", mennyiseg=10, egyseg="db", palack_kg=11.5, idoszak_tol="2025-01-01", idoszak_ig="2025-03-31"),
        t(tipus="uzemanyag", mennyiseg=50, egyseg="l", termek="AdBlue", datum="2025-02-01"),
        t(tipus="uzemanyag", mennyiseg=40, egyseg="l", termek="Gázolaj", datum="2025-02-01"),
        t(tipus="uzemanyag", mennyiseg=40, egyseg="l", termek="Gázolaj", datum="2024-12-31"),
    ], [])
    assert d.lpg_kg == pytest.approx(115)
    assert d.liter["gazolaj"] == pytest.approx(40)
    assert len(d.kizart) == 1


@pytest.mark.parametrize("ceg", sorted(CEGEK))
def test_hivatalos_pont_30(ceg):
    """Ugyanazzal a szabállyal, mint a hackx (tools/osszevet.py): 30/30 pont."""
    import sys
    sys.path.insert(0, str(GYOKER / "tools"))
    from osszevet import osszevet
    e = osszevet(futtat(ceg).beadando(), referencia(ceg))
    assert e["pont"] == 30, (e["pont"], e["anomalia_hianyzik"], e["anomalia_felesleges"])


# ---------- a 100 fős drill (drill/OKOKOZAT-1.md) találatainak regressziós tesztjei ----------

def _vill(ho, menny, nyito, zaro, szam=None, **kw):
    utolso = {2: 28, 4: 30, 6: 30, 9: 30, 11: 30}.get(ho, 31)
    return t(tipus="villamos_energia", alfajta="halozat", mennyiseg=menny, egyseg="kWh",
             idoszak_tol=f"2025-{ho:02d}-01", idoszak_ig=f"2025-{ho:02d}-{utolso}",
             meroallas_nyito=nyito, meroallas_zaro=zaro, szamlaszam=szam or f"V{ho}",
             forras=Forras(fajl=f"v{ho}.pdf", oldal=1, szoveg=f"{menny} kWh"), **kw)


def test_negativ_meroallas_kulonbseg_nem_potol():
    s = energia.sorozat([_vill(4, 100, 0, 100), _vill(6, 100, 50, 150)], "villamos", "villamos")
    assert s.osszeg == pytest.approx(200) and s.hianyzo  # mérőcsere: nincs negatív pótlás, kérdés marad


def test_hiany_potlasa_szammal_adott_valaszbol():
    s = energia.sorozat([_vill(4, 100, None, None), _vill(6, 100, None, None)], "villamos", "villamos",
                        {"hianyzo_villamos_2025_05": "6 500 kWh"})
    assert s.osszeg == pytest.approx(6700) and not any("2025-05" in h for h in s.hianyzo)
    s = energia.sorozat([_vill(4, 100, None, None), _vill(6, 100, None, None)], "villamos", "villamos",
                        {"hianyzo_villamos_2025_05": "Elveszett, a júniusi számlán rajta van."})
    assert s.osszeg == pytest.approx(200) and any("2025-05" in h for h in s.hianyzo)


def test_helyesbito_lanc_es_irasmod():
    a = t(tipus="foldgaz", mennyiseg=100, egyseg="kWh", szamlaszam="KMG-1", idoszak_tol="2025-01-01", idoszak_ig="2025-01-31")
    h1 = t(tipus="foldgaz", mennyiseg=90, egyseg="kWh", szamlaszam="H1", helyesbitett_szamlaszam="kmg-1 ",
           idoszak_tol="2025-01-01", idoszak_ig="2025-01-31")
    h2 = t(tipus="foldgaz", mennyiseg=95, egyseg="kWh", szamlaszam="H2", helyesbitett_szamlaszam="H1",
           idoszak_tol="2025-01-01", idoszak_ig="2025-01-31")
    assert energia.sorozat([a, h1, h2], "gáz").osszeg == pytest.approx(95)


def test_duplikalt_szamla_es_tranzakcio_egyszer_szamit():
    v = _vill(1, 100, 0, 100)
    assert energia.sorozat([v, v], "villamos").osszeg == pytest.approx(100)
    tr = t(tipus="uzemanyag", mennyiseg=40, egyseg="l", termek="Gázolaj", datum="2025-02-01",
           forras=Forras(fajl="k.pdf", oldal=1, szoveg="2025.02.01. Győr MNT-1 Gázolaj 40,00 l"))
    assert energia.elokeszit([tr, tr], []).liter["gazolaj"] == pytest.approx(40)


def test_markas_benzin_alfajta_nelkul():
    for nev in ("EVO 95", "Shell V-Power 100", "Super 95 E10"):
        assert energia.uzemanyag_fajta(t(tipus="uzemanyag", mennyiseg=1, egyseg="l", termek=nev)) == "benzin", nev
    assert energia.uzemanyag_fajta(t(tipus="uzemanyag", mennyiseg=1, egyseg="l", termek="Shell V-Power Diesel")) == "gazolaj"


def _havi(tipus, ho, menny, egys, nyito, zaro):
    utolso = {2: 28, 4: 30, 6: 30, 9: 30, 11: 30}.get(ho, 31)
    return t(tipus=tipus, mennyiseg=menny, egyseg=egys, idoszak_tol=f"2025-{ho:02d}-01",
             idoszak_ig=f"2025-{ho:02d}-{utolso}", meroallas_nyito=nyito, meroallas_zaro=zaro, szamlaszam=f"{tipus}{ho}",
             hoertek_mj_m3=34.0, forras=Forras(fajl=f"{tipus}{ho}.pdf", oldal=1))


def test_gj_tavho_es_mj_gaz_hianyzo_honap_meroallasbol():
    # távhő GJ-ban, mérőállás GJ-ban: a hiányzó május 10 GJ = 2777,8 kWh
    s = energia.sorozat([_havi("tavho", 4, 10, "GJ", 0, 10), _havi("tavho", 6, 10, "GJ", 20, 30)], "távhő", "tavho")
    assert s.osszeg == pytest.approx(3 * 10 * 277.78)
    # gáz MJ-ban, mérőállás MJ-ban (hőérték is van, de nem m³): a hiányzó május 36 000 MJ = 10 000 kWh
    s = energia.sorozat([_havi("foldgaz", 4, 36000, "MJ", 0, 36000), _havi("foldgaz", 6, 36000, "MJ", 72000, 108000)],
                        "földgáz", "foldgaz")
    assert s.osszeg == pytest.approx(30000)


def test_valasz_mertekegysege_es_ezres_pont():
    from esg.calc.kozos import szam
    assert energia.valasz_szam({"k": "30 GJ"}, "k") == pytest.approx(30 * 277.78)
    assert energia.valasz_szam({"k": "1000 m3"}, "k") is None
    assert energia.valasz_szam({"k": "1000 m3"}, "k", viz=True) == 1000
    assert szam("375.500") == 375500 and szam("3,161") == pytest.approx(3.161) and szam("nan") is None


def _tabla(kat, fejlec, sorok):
    from esg.models import Tablazat, TablazatSor
    return Tablazat(kategoria=kat, fajl=f"{kat}.xlsx", lap="L", fejlec=fejlec,
                    sorok=[TablazatSor(sor=i + 2, ertekek=dict(zip(fejlec, r))) for i, r in enumerate(sorok)])


def _gyujt(fn, *args):
    from esg.calc.gyujto import Gyujto
    g = Gyujto()
    fn(g, *args)
    return g.ertekek


def test_hulladek_tonna_fejlecben_suly_fejlec_es_osszesito_sor():
    from esg.calc import hulladek
    tb = _tabla("hulladek", ["HAK", "Mennyiség (t)", "Kezelés"],
                [["15 01 01", "2,5", "R3 hasznosítás"], ["08 03 12*", "0,5", "D10"], ["Éves összesen", "3", ""]])
    e = _gyujt(lambda g: hulladek._hulladek(g, [], [tb]))
    assert e["H01"] == pytest.approx(3.0) and e["H02"] == pytest.approx(0.5)
    assert e["H04"] == pytest.approx(2.5) and e["H06"] == pytest.approx(0.5)
    tb2 = _tabla("hulladek", ["Kód", "Súly (kg)"], [["15 01 01", "1 175 kg"]])
    assert _gyujt(lambda g: hulladek._hulladek(g, [], [tb2]))["H01"] == pytest.approx(1.175)
    # tétel (PDF-ből) tonnában, ha nincs tábla
    tt = t(tipus="hulladek", mennyiseg=2, egyseg="t", datum="2025-06-01", termek="15 01 01 papír R3")
    e3 = _gyujt(lambda g: hulladek._hulladek(g, [tt], []))
    assert e3["H01"] == pytest.approx(2.0) and e3["H04"] == pytest.approx(2.0)


def test_hr_ismeretlen_nem_es_baleset_targyev():
    from esg.calc import munkaero
    hr = _tabla("hr_munkavallalok", ["Törzsszám", "Nem", "Jogviszony kezdete", "Kilépés oka", "Kilépés dátuma"],
                [["1", "ffi", "2020.01.01", "", ""], ["2", "Női", "2021.01.01", "", ""], ["3", "?", "2022.01.01", "", ""],
                 ["4", "F", "15.03.2019", "felmondás", "2025.06.30"]])
    bal = _tabla("munkabaleset", ["Baleset napja", "Keresőképtelen napok", "Kimenetel"],
                 [["2024.12.20", "6 nap", "gyógyult"], ["2025.03.02", "6 nap", "gyógyult"], ["2025.05.05", "0", "halálos"]])
    e = _gyujt(munkaero.szamol, [hr, bal])
    assert (e["M01"], e["M02"], e["M03"], e["M09"]) == (3, 1, 1, 1)
    assert (e["S01"], e["S02"]) == (2, 1)


def test_napelem_termelt_minusz_betaplalt():
    d = energia.elokeszit([], [_tabla("napelem", ["Hónap", "Termelt (kWh)", "Betáplált (kWh)"],
                                      [["2025-06", "1000", "300"], ["2025-07", "1200", "500"]])])
    assert d.napelem_kwh == pytest.approx(1400)


def test_hianyzo_kerdes_csak_szamvalaszra_tunik_el_es_nincs_villanyszamla():
    from esg.calc import anomaliak
    sor = [_vill(4, 100, None, None), _vill(6, 100, None, None)]
    kulcs = "egyeb.hianyzo_villamos_2025_05"
    szoveges = anomaliak.kerdesek(sor, [], Valaszok(egyeb={"hianyzo_villamos_2025_05": "Elveszett."}))
    assert any(q.kulcs == kulcs for q in szoveges)  # szöveges válaszra a hiány nem pótlódik, a kérdés marad
    szammal = anomaliak.kerdesek(sor, [], Valaszok(egyeb={"hianyzo_villamos_2025_05": "6 500 kWh"}))
    assert not any(q.kulcs == kulcs for q in szammal)
    ures = anomaliak.kerdesek([], [], Valaszok())
    assert any(q.kulcs == "egyeb.villamos_nincs_szamla" for q in ures)  # 0 számla: nem csendes E01 = 0
