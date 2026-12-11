"""Bónusz (esg/bonusz): javaslat-szabályok a 01–03 mintacégen, források, determinizmus, előző évi összevetés.

Bemenet ugyanaz, mint a test_calc-ban: tests/fixtures/tetelek_0X.json + valódi xlsx + peldak/valaszok.
"""
import copy
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from esg import calc, extract, jelentes
from esg.bonusz import bonusz, elozo_betolt
from esg.bonusz.javaslatok import szabalyfajl, tamogatasfajl
from esg.katalogus import mezok
from esg.models import Tetel, Valaszok

GYOKER = Path(__file__).resolve().parents[2]
CSOMAG = GYOKER / "csomag" / "MKIK_ESG_versenyzoi_csomag"
FIX = Path(__file__).resolve().parent / "fixtures"
CEGEK = {"01": "01_Kovaszos_Kenyer_Kft", "02": "02_Precizfem_Kft", "03": "03_Tiszaut_Trans_Kft"}

VART = {
    "01": {"NAPELEM", "ZOLDARAM", "HOTECHNIKA", "FLOTTA", "ENERGIA_AUDIT", "HULLADEK_UJRAHASZNOSITAS",
           "HULLADEK_ARTALMATLANITAS", "MUNKABALESET", "BERSZAKADEK", "SZABALYZAT_P01", "SZABALYZAT_P02",
           "SZABALYZAT_P04", "SZABALYZAT_P05", "SZABALYZAT_P06"},
    "02": {"NAPELEM_BOVITES", "ZOLDARAM", "HOTECHNIKA", "MUNKABALESET", "BERSZAKADEK", "SZABALYZAT_P02",
           "SZABALYZAT_P05"},
    "03": {"ZOLDARAM", "FLOTTA", "ENERGIA_AUDIT", "HULLADEK_ARTALMATLANITAS", "VEDETT_TERULET", "BERSZAKADEK",
           "SZABALYZAT_P05", "SZABALYZAT_P06"},
}


@pytest.fixture(scope="module")
def adatok():
    out = {}
    for ceg, mappa in CEGEK.items():
        b = extract.beolvas(CSOMAG / "mintacegek" / mappa)
        b.tetelek = [Tetel(**t) for t in json.loads((FIX / f"tetelek_{ceg}.json").read_text(encoding="utf-8"))]
        v = Valaszok(**json.loads((GYOKER / "peldak" / "valaszok" / f"{ceg}.json").read_text(encoding="utf-8")))
        k = calc.szamol(b.tetelek, b.cegadatok, v, tablazatok=b.tablazatok, ceg=ceg)
        out[ceg] = (b, k)
    return out


@pytest.mark.parametrize("ceg", CEGEK)
def test_szabalyok_a_mintacegeken(adatok, ceg):
    b, k = adatok[ceg]
    e = bonusz(k, b.cegadatok, b.tetelek)
    assert {j["id"] for j in e["javaslatok"]} == VART[ceg]
    assert e["cegmeret"]["kategoria"] == "kis"


@pytest.mark.parametrize("ceg", CEGEK)
def test_kivalto_adat_es_forras(adatok, ceg):
    b, k = adatok[ceg]
    e = bonusz(k, b.cegadatok, b.tetelek)
    for j in e["javaslatok"]:
        assert j["kivalto_adat"] and j["kuszob_forras"]
        for x in j["kivalto_adat"]:
            assert {"mezo", "ertek", "feltetel", "keplet", "fajlok", "megnevezes"} <= x.keys()
            assert x["keplet"] or x["fajlok"], (j["id"], x)
        if j["id"] in ("NAPELEM", "HOTECHNIKA", "FLOTTA"):  # számlákból jövő adat: fájl szintű forrás
            assert any(x["fajlok"] for x in j["kivalto_adat"])
        h = j["hatas"]
        if h and h.get("tco2e"):
            assert "emisszios_tenyezok" in h["keplet"] and h["feltetelezes"]
        ids = {t["id"] for t in e["tamogatasok"]}
        assert set(j["tamogatasok"]) <= ids


def test_hatas_a_ceg_szamaibol(adatok):
    b, k = adatok["01"]
    e = bonusz(k, b.cegadatok, b.tetelek)
    nap = next(j for j in e["javaslatok"] if j["id"] == "NAPELEM")
    assert nap["hatas"]["mennyiseg"] == round(k.ertekek["E01"] * 1000 * 0.3, 1)
    assert nap["hatas"]["tco2e"] == round(k.ertekek["E01"] * 1000 * 0.3 * 0.23 / 1000, 2)
    assert nap["hatas"]["ft"] > 0 and "számla" in nap["hatas"]["ft_keplet"]
    hull = next(j for j in e["javaslatok"] if j["id"] == "HULLADEK_UJRAHASZNOSITAS")
    assert hull["hatas"]["mennyiseg"] == round(0.7 * k.ertekek["H01"] - k.ertekek["H04"], 3)


def test_tamogatasok_forrassal_hatarido_nelkul():
    for t in tamogatasfajl()["tamogatasok"]:
        assert t["forras_url"].startswith("https://") and t["nev"] and t["kiiro"] and t["allapot"]
        assert not {"hatarido", "osszeg", "keret"} & t.keys()
    assert any(t["kamarai"] for t in tamogatasfajl()["tamogatasok"])
    ismert = set(mezok())
    sz_ids = {d["id"] for d in szabalyfajl()["szarmaztatott"]}
    for sz in szabalyfajl()["szabalyok"]:
        for f in sz["feltetelek"]:
            assert f["mezo"] in ismert | sz_ids, f


def test_determinisztikus_es_nem_modositja_a_beadandot(adatok):
    b, k = adatok["02"]
    elotte = copy.deepcopy(k.beadando())
    e1 = json.dumps(bonusz(k, b.cegadatok, b.tetelek), ensure_ascii=False, sort_keys=True)
    e2 = json.dumps(bonusz(k, b.cegadatok, b.tetelek), ensure_ascii=False, sort_keys=True)
    assert e1 == e2
    assert k.beadando() == elotte and len(k.ertekek) == 54


def test_nincs_elozo_ev(adatok):
    b, k = adatok["01"]
    ev = bonusz(k, b.cegadatok, b.tetelek)["evek_osszevetese"]
    assert ev["van_adat"] is False and ev["sorok"] == [] and "--elozo" in ev["uzenet"]
    # 03: egy villanyszámla 2024-12-re is átnyúlik -> részleges előző évi adat, időarányosan
    b3, k3 = adatok["03"]
    r = bonusz(k3, b3.cegadatok, b3.tetelek)["evek_osszevetese"]["reszleges_elozo_ev_szamlak"]
    assert r == [{"tipus": "villamos_energia", "egyseg": "kWh", "idoszak": "2024-12-01 – 2025-01-31",
                  "elozo_evre_eso": 2652.5, "keplet": "5305 × 31 / 62 nap",
                  "forras": "szamlak/villamos_energia/2025-01_villamos_energia_szamla.pdf",
                  "szamlaszam": "DTM-2025-0103001"}]


def test_elozo_evi_osszevetes(adatok):
    b, k = adatok["01"]
    elozo = elozo_betolt(json.dumps({"formatum": "MKIK-ESG-2026", "ceg": "01", "targyev": 2024,
                                     "ertekek": {"E01": 100.0, "E05": 80.0, "E06": 20.0, "V01": 733, "H07": 50.0}}),
                         "kimenet_2024.json")
    ev = bonusz(k, b.cegadatok, b.tetelek, elozo)["evek_osszevetese"]
    assert ev["van_adat"] and ev["elozo_ev"] == 2024 and ev["elozo_fajl"] == "kimenet_2024.json"
    s = {x["mezo"]: x for x in ev["sorok"]}
    assert set(s) == {"E01", "E05", "E06", "V01", "H07", "UZEMANYAG"}
    assert s["E01"]["valtozas"] == round(k.ertekek["E01"] - 100, 4)
    assert s["E01"]["valtozas_szazalek"] == round((k.ertekek["E01"] - 100) / 100 * 100, 1)
    assert s["V01"]["valtozas_szazalek"] == 0.0
    assert s["E01"]["forras_elozo"] == "kimenet_2024.json: ertekek.E01" and s["E01"]["forras_aktualis"]["fajlok"]
    assert s["UZEMANYAG"]["elozo"] == 100.0
    with pytest.raises(ValueError):
        elozo_betolt("{}")


def test_havi_bontas(adatok):
    b, k = adatok["01"]
    hb = bonusz(k, b.cegadatok, b.tetelek)["havi_bontas"]
    assert hb["villamos_energia"]["hianyzo_honapok"] == ["2025-05"]
    assert hb["viz"]["osszesen"] == k.ertekek["V01"]
    assert sum(hb["viz"]["negyedeves"].values()) == pytest.approx(k.ertekek["V01"])
    assert hb["foldgaz"]["osszesen"] == pytest.approx(k.ertekek["E03"] * 1000)  # helyesbítő: eredeti nélkül
    assert all(hb["viz"]["forrasok"][h] for h in hb["viz"]["forrasok"])


def test_jelentes_szakasz(adatok):
    b, k = adatok["01"]
    h = jelentes.html_jelentes(k, b.cegadatok)
    assert "Fejlesztési javaslatok és támogatások" in h and "https://www.kavosz.hu" in h


def test_api(adatok, monkeypatch):
    import esg.api.szerver as m
    b, k = adatok["03"]
    monkeypatch.setitem(m._FUTASOK, "bonuszteszt", (b, k))
    c = TestClient(m.app)
    d = c.get("/api/futtatas/bonuszteszt/bonusz").json()
    assert {j["id"] for j in d["javaslatok"]} == VART["03"] and not d["evek_osszevetese"]["van_adat"]
    elozo = json.dumps({"formatum": "MKIK-ESG-2026", "ceg": "03", "ertekek": {"E05": 3000.0}}).encode()
    d = c.post("/api/futtatas/bonuszteszt/bonusz/elozo", files={"fajl": ("e.json", elozo)}).json()
    assert d["evek_osszevetese"]["van_adat"] and d["evek_osszevetese"]["sorok"][0]["mezo"] == "E05"
    assert c.post("/api/futtatas/bonuszteszt/bonusz/elozo", files={"fajl": ("e.json", b"[]")}).status_code == 422
    assert "Széchenyi" in c.get("/api/futtatas/bonuszteszt/bonusz.csv").text
    assert not c.delete("/api/futtatas/bonuszteszt/bonusz/elozo").json()["evek_osszevetese"]["van_adat"]
    assert c.get("/api/futtatas/nincs/bonusz").status_code == 404
