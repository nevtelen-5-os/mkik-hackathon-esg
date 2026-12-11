"""helyesbito.rendez: helyesbítő számlák, duplikátumok, tárgyéven kívüli dokumentumok."""
from __future__ import annotations

import glob
import os

import pytest

from esg import models
from esg.kinyer.helyesbito import rendez

TC = "/private/tmp/claude-501/-Users-patrik/7045e67b-fc92-44cb-8a4c-e0e8a0982892/scratchpad/tc/tesztcegek"


def T(fajl, mennyiseg, tipus="villamos_energia", egyseg="kWh", **kw):
    return models.Tetel(tipus=tipus, mennyiseg=mennyiseg, egyseg=egyseg, forras=models.Forras(fajl=fajl), **kw)


def havi(fajl, ho, m, szam=None, **kw):
    import calendar
    nap = calendar.monthrange(2025, ho)[1]
    kw.setdefault("alfajta", "halozat")
    return T(fajl, m, idoszak_tol=f"2025-{ho:02d}-01", idoszak_ig=f"2025-{ho:02d}-{nap}", szamlaszam=szam, **kw)


def kartya(fajl, nap, liter, szam="K-1", **kw):
    return T(fajl, liter, tipus="uzemanyag", egyseg="l", datum=nap, idoszak_tol=nap, idoszak_ig=nap,
             szamlaszam=szam, alfajta="gazolaj", **kw)


# ---------------------------------------------------------------- helyesbítő

def test_helyesbito_szamlaszammal_lecsereli_az_eredetit():
    ts = [havi("a/11.pdf", 11, 22655, "DTM-0101011"),
          havi("a/11_H.pdf", 11, 19763, "DTM-H0101011", helyesbitett_szamlaszam="DTM-0101011",
               eredeti_mennyiseg=22655, kulonbozet=-2892),
          havi("a/12.pdf", 12, 20000, "DTM-0101012")]
    out, fig = rendez(ts)
    assert sorted(t.mennyiseg for t in out) == [19763, 20000]
    assert any("helyesbítő" in f for f in fig)
    assert ts[0].mennyiseg == 22655 and len(ts) == 3  # bemenet érintetlen


def test_helyesbito_ocr_tevesztett_hivatkozas():
    ts = [havi("a/3.pdf", 3, 1000, "KMG-2025-391003", tipus="foldgaz", alfajta=None),
          havi("a/3H.pdf", 3, 900, "KMG-2025-H391003", tipus="foldgaz", alfajta=None,
               helyesbitett_szamlaszam="KMG-2O25-391OO3")]
    out, _ = rendez(ts)
    assert [t.mennyiseg for t in out] == [900]
    assert out[0].helyesbitett_szamlaszam == "KMG-2025-391003"  # a calc pontos egyezést keres


def test_helyesbito_szam_nelkul_idoszak_alapjan():
    ts = [havi("a/5.pdf", 5, 5000, "X-5"), havi("a/4.pdf", 4, 4000, "X-4"),
          havi("a/5H.pdf", 5, 5200, None, eredeti_mennyiseg=5000, kulonbozet=200)]
    out, fig = rendez(ts)
    assert sorted(t.mennyiseg for t in out) == [4000, 5200]
    h = next(t for t in out if t.mennyiseg == 5200)
    assert h.helyesbitett_szamlaszam == "X-5"


def test_helyesbito_kulonbozet_mint_mennyiseg_visszaallitva():
    ts = [havi("a/2.pdf", 2, 21188, "D-2"),
          havi("a/2H.pdf", 2, 8474, "D-H2", helyesbitett_szamlaszam="D-2", eredeti_mennyiseg=21188, kulonbozet=8474)]
    out, _ = rendez(ts)
    assert [t.mennyiseg for t in out] == [29662]


def test_helyesbito_eredeti_nelkul_marad_es_szol():
    ts = [havi("a/2H.pdf", 2, 29662, "D-H2", helyesbitett_szamlaszam="D-2")]
    out, fig = rendez(ts)
    assert [t.mennyiseg for t in out] == [29662]
    assert any("nincs a mappában" in f for f in fig)


def test_tobb_jelolt_azonos_idoszakkal_hangos():
    ts = [havi("site1/5.pdf", 5, 5000, None), havi("site2/5.pdf", 5, 7000, None),
          havi("x/5H.pdf", 5, 5100, None, kulonbozet=100)]
    out, fig = rendez(ts)
    assert len(out) == 3
    assert any("több lehetséges eredeti" in f for f in fig)


def test_sztorno_mindkettot_kiveszi():
    ts = [havi("a/6.pdf", 6, 3000, "S-6"), havi("a/6S.pdf", 6, -3000, "S-6S", helyesbitett_szamlaszam="S-6"),
          havi("a/6uj.pdf", 6, 3100, "S-6U")]
    out, fig = rendez(ts)
    assert [t.mennyiseg for t in out] == [3100]
    assert any("sztornó" in f for f in fig)


def test_helyesbito_lanc():
    ts = [havi("a/7.pdf", 7, 100, "L-7"),
          havi("a/7H1.pdf", 7, 110, "L-H7", helyesbitett_szamlaszam="L-7"),
          havi("a/7H2.pdf", 7, 120, "L-HH7", helyesbitett_szamlaszam="L-H7")]
    out, _ = rendez(ts)
    assert [t.mennyiseg for t in out] == [120]


# ---------------------------------------------------------------- duplikátumok

def test_ugyanaz_a_szamla_ketszer_egyszer_szamit():
    ts = [havi("v/2025-04 (1).pdf", 4, 23443, "DTM-0139004"), havi("v/2025-04.pdf", 4, 23443, "DTM-0139004"),
          havi("v/2025-05.pdf", 5, 23000, "DTM-0139005")]
    out, fig = rendez(ts)
    assert sorted(t.forras.fajl for t in out) == ["v/2025-04.pdf", "v/2025-05.pdf"]
    assert any("(1).pdf" in f and "egyszer számít" in f for f in fig)


def test_szkennelt_es_pdf_a_pdf_marad_elteres_hangos():
    ts = [havi("v/scan.jpg", 4, 23448, "DTM-0139004", szkennelt=True, ocr_bizonyossag=0.7),
          havi("masik/2025-04.pdf", 4, 23443, "DTM-0139004")]
    out, fig = rendez(ts)
    assert [t.mennyiseg for t in out] == [23443]
    assert any("eltérnek" in f for f in fig)


def test_szomszedos_szamlaszamok_nem_duplikatumok():
    ts = [havi("v/a.pdf", 4, 100, "DTM-2025-0139004"), havi("v/b.pdf", 5, 100, "DTM-2025-0139005")]
    out, _ = rendez(ts)
    assert len(out) == 2


def test_ket_mero_azonos_idoszak_nem_duplikatum():
    ts = [havi("s1/5.pdf", 5, 5000, None), havi("s2/5.pdf", 5, 7000, None)]
    out, _ = rendez(ts)
    assert len(out) == 2


def test_kivonat_ketszer_es_ket_oldal_azonos_szammal():
    a = [kartya("u/11.pdf", f"2025-11-{d:02d}", 40 + d) for d in range(1, 11)]
    b = [kartya("u/11_scan.jpg", f"2025-11-{d:02d}", 40 + d + (0.01 if d == 3 else 0), szkennelt=True)
         for d in range(1, 11)]
    # ugyanannak a kivonatnak két különböző oldala (azonos kivonatszám) NEM duplikátum
    c1 = [kartya("u/12_1.jpg", f"2025-12-{d:02d}", 30 + d, szam="K-12") for d in range(1, 6)]
    c2 = [kartya("u/12_2.jpg", f"2025-12-{d:02d}", 50 + d, szam="K-12") for d in range(6, 11)]
    out, fig = rendez(a + b + c1 + c2)
    fajlok = {t.forras.fajl for t in out}
    assert fajlok == {"u/11.pdf", "u/12_1.jpg", "u/12_2.jpg"}
    # ugyanazon kivonaton belül két azonos tankolás (ugyanaz a nap, liter) megmarad
    d = [kartya("u/1.pdf", "2025-01-05", 40), kartya("u/1.pdf", "2025-01-05", 40)]
    out, _ = rendez(d)
    assert len(out) == 2


def test_helyesbito_es_eredeti_nem_duplikatum_egymasnak():
    ts = [havi("a/8.pdf", 8, 1803, "G-8"),
          havi("a/8H.pdf", 8, 1803, "G-H8", helyesbitett_szamlaszam="G-8", eredeti_mennyiseg=1803, kulonbozet=0)]
    out, _ = rendez(ts)
    assert [t.forras.fajl for t in out] == ["a/8H.pdf"]


# ---------------------------------------------------------------- tárgyév

def test_targyeven_kivuli_kivonatok_kiesnek_atnyulo_szamla_marad():
    ts = ([kartya("u/2024-12.pdf", f"2024-12-{d:02d}", 40) for d in (2, 15)]
          + [kartya("u/2026-01.pdf", f"2026-01-{d:02d}", 40) for d in (2, 15)]
          + [kartya("u/2025-01.pdf", "2025-01-03", 41)]
          + [T("v/atnyulo.pdf", 24180, idoszak_tol="2025-12-15", idoszak_ig="2026-01-14", szamlaszam="D-13"),
             T("v/regi.pdf", 9000, idoszak_tol="2024-11-01", idoszak_ig="2024-11-30", szamlaszam="D-0")])
    out, fig = rendez(ts)
    assert sorted(t.forras.fajl for t in out) == ["u/2025-01.pdf", "v/atnyulo.pdf"]
    at = next(t for t in out if t.forras.fajl == "v/atnyulo.pdf")
    assert (at.idoszak_tol, at.idoszak_ig, at.mennyiseg) == ("2025-12-15", "2026-01-14", 24180)  # nincs arányosítva
    assert sum("teljes egészében" in f for f in fig) == 3


def test_csatlakozo_meroallasos_szamla_marad():
    t = T("v/2024-12.pdf", 900, idoszak_tol="2024-12-01", idoszak_ig="2024-12-31", meroallas_nyito=1000,
          meroallas_zaro=1900)
    out, _ = rendez([t])
    assert len(out) == 1 and "mérőállás" in out[0].megjegyzes


def test_ocr_felreolvasott_ev_javitva():
    ts = [kartya("u/11.jpg", f"2025-11-{d:02d}", 40 + d) for d in range(1, 10)] + [kartya("u/11.jpg", "2075-11-21", 55)]
    out, fig = rendez(ts)
    assert len(out) == 10 and any(t.datum == "2025-11-21" and t.idoszak_tol == "2025-11-21" for t in out)
    assert any("OCR" in f for f in fig)


def test_datum_nelkuli_tetel_fajlnev_alapjan():
    out, fig = rendez([T("u/2024-12_kivonat.pdf", 50, tipus="uzemanyag", egyseg="l"),
                       T("u/2025-Q1_pb.pdf", 10, tipus="pb_gaz", egyseg="db")])
    assert [t.forras.fajl for t in out] == ["u/2025-Q1_pb.pdf"]


def test_ures():
    assert rendez([]) == ([], [])


# ---------------------------------------------------------------- integráció: régi extractor kimenete

def _ceg(kod):
    m = glob.glob(f"{TC}/cegek/{kod}_*")
    return m[0] if m else None


@pytest.mark.skipif(not os.environ.get("HELYESBITO_INTEGRACIO") or not _ceg("T39"),
                    reason="lassú (OCR); HELYESBITO_INTEGRACIO=1 kapcsolja be")
def test_T39_regi_extractorral():
    import json
    from esg.calc import szamol
    from esg.extract import beolvas
    mappa = _ceg("T39")
    b = beolvas(mappa)
    out, fig = rendez(b.tetelek)
    ref = json.load(open(f"{TC}/referencia/T39.json"))
    ref = ref.get("ertekek", ref)
    e01 = szamol(out, b.cegadatok).ertekek["E01"]
    assert e01 == pytest.approx(ref["E01"] if not isinstance(ref["E01"], dict) else ref["E01"]["ertek"])
    assert not any(t.forras.fajl.endswith("2025-04_villamos_energia_szamla (1).pdf") for t in out)
    assert any(t.forras.fajl.endswith("letoltes (1).pdf") for t in out)  # a név nem dönt, a tartalom
    assert not any((t.datum or "2025").startswith(("2024", "2026")) for t in out)


def test_kivonat_oldalankent_szkennelve_es_egyben_is():
    teljes = [kartya("u/03.pdf", f"2025-03-{d:02d}", 40 + d) for d in range(1, 13)]
    oldal1 = [kartya("u/03_SZKENNELT_1.oldal.jpg", f"2025-03-{d:02d}", 40 + d, szkennelt=True) for d in range(1, 7)]
    oldal2 = [kartya("u/03_SZKENNELT_2.oldal.jpg", f"2025-03-{d:02d}", 40 + d, szkennelt=True) for d in range(7, 13)]
    for sorrend in ([*teljes, *oldal1, *oldal2], [*oldal1, *oldal2, *teljes]):
        out, fig = rendez(sorrend)
        assert {t.forras.fajl for t in out} == {"u/03.pdf"} and len(out) == 12
    # két szkennelt példány: egy teljes kép és külön oldalak -> a teljes marad
    k = [kartya("u/k.jpg", f"2025-04-{d:02d}", 40 + d, szkennelt=True, ocr_bizonyossag=0.8) for d in range(1, 13)]
    p1 = [kartya("u/p_1.jpg", f"2025-04-{d:02d}", 40 + d, szkennelt=True, ocr_bizonyossag=0.99) for d in range(1, 7)]
    out, _ = rendez(p1 + k)
    assert {t.forras.fajl for t in out} == {"u/k.jpg"}


def test_tobb_tetelesbol_csak_az_azonos_alfajta_esik_ki():
    ts = [havi("n/9.pdf", 9, 5000, "N-9"), havi("n/9.pdf", 9, 800, "N-9", alfajta="napelem_betaplalt"),
          havi("n/9H.pdf", 9, 5300, "N-H9", helyesbitett_szamlaszam="N-9")]
    out, _ = rendez(ts)
    assert sorted((t.alfajta, t.mennyiseg) for t in out) == [("halozat", 5300), ("napelem_betaplalt", 800)]


def test_helyes_mennyiseg_elojel_nelkuli_kulonbozettel_nem_rontja():
    # eredeti 2000, helyes 1000, különbözet előjel nélkül kinyerve (1000): a mennyiség már helyes
    ts = [havi("a/1.pdf", 1, 2000, "Q-1"),
          havi("a/1H.pdf", 1, 1000, "Q-H1", helyesbitett_szamlaszam="Q-1", eredeti_mennyiseg=2000, kulonbozet=1000)]
    out, _ = rendez(ts)
    assert [t.mennyiseg for t in out] == [1000]


def test_ocr_ev_javitas_kisebbseg_es_szomszedos_ev():
    # 2025-03-as kivonat: 9/41 sor "2023"-nak olvasva, egy sor "2024-03" (OCR), egy valódi 2026-01-01-es határsor marad kint
    ts = ([kartya("u/03.jpg", f"2025-03-{d % 28 + 1:02d}", 40 + d) for d in range(30)]
          + [kartya("u/03.jpg", f"2023-03-{d + 1:02d}", 60 + d) for d in range(9)]
          + [kartya("u/03.jpg", "2024-03-05", 33), kartya("u/03.jpg", "2026-01-01", 34)])
    out, fig = rendez(ts)
    assert len(out) == 40 and all(t.datum.startswith("2025-") for t in out)
    assert sum("javítottuk" in f for f in fig) == 1
