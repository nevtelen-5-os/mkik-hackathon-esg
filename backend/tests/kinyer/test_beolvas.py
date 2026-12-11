"""beolvas.py: orkesztráció helyi stand-in modulokkal (a valódi kinyerők nélkül is determinisztikus)."""
from __future__ import annotations

import importlib
import json
import types
from pathlib import Path

import pytest

from esg import pipeline
from esg.kinyer.alap import Dokumentum, Oldal, Szo
from esg.models import Forras, Tetel

B = importlib.import_module("esg.kinyer.beolvas")  # a csomag a `beolvas` nevet a függvényre köti


def _dok(path, rel):
    utak = [path] if isinstance(path, (str, Path)) else list(path)
    szoveg = " ".join(Path(u).read_text(encoding="utf-8", errors="replace") for u in utak)
    if "OLVASHATATLAN" in szoveg:
        return Dokumentum(rel, [], szkennelt=True, hiba="OCR nem futott: tesseract hiányzik")
    o = Oldal(rel, 1, 100, 100, [Szo(w, 0, 0, 1, 1) for w in szoveg.split()])
    if "HIANYOLDAL" in szoveg:
        o.megjegyzesek.append("HIÁNYZÓ OLDAL: 2. oldal fájlja nincs meg")
    return Dokumentum(rel, [o] * len(utak), szkennelt=rel.endswith(".jpg"))


def _tipus(dok):
    s = dok.szoveg
    for k in ("villamos_energia", "foldgaz", "uzemanyag_kivonat", "egyeb", "ELSZALL"):
        if k in s:
            if k == "ELSZALL":
                return "foldgaz"
            return k
    return "ismeretlen"


def _tetel(dok, tipus, mennyiseg, egyseg, bizt=None):
    return Tetel(tipus=tipus, mennyiseg=mennyiseg, egyseg=egyseg, forras=Forras(fajl=dok.fajl, oldal=1),
                 ocr_bizonyossag=bizt)


def _villany(dok):
    n = len(dok.oldalak)
    return [_tetel(dok, "villamos_energia", 100.0 * n, "kWh", 0.4 if "BIZONYTALAN" in dok.szoveg else None)]


def _gaz(dok):
    if "ELSZALL" in dok.szoveg:
        raise ValueError("rossz elrendezés")
    if "URES" in dok.szoveg:
        return []
    return [_tetel(dok, "foldgaz", 50.0, "kWh")]


def _stand_in(hianyzik=()):
    mod = {
        "bemenet": types.SimpleNamespace(dokumentum=_dok),
        "osztalyoz": types.SimpleNamespace(tipus=_tipus, helyesbito=lambda d: False),
        "helyesbito": types.SimpleNamespace(rendez=lambda t: (list(t), ["helyesbito: kesz"])),
        "szamla_villany": types.SimpleNamespace(tetelek=_villany),
        "szamla_gaz": types.SimpleNamespace(tetelek=_gaz),
        # az egyeb modul API-ja: zaj_ok / hulladek_pdf (nincs tetelek)
        "egyeb": types.SimpleNamespace(zaj_ok=lambda d: "szerződés" if "SZERZODES" in d.szoveg else None,
                                       hulladek_pdf=lambda d: []),
    }
    hiba = {}
    for n in ("kivonat", "szamla_tavho_viz", "szamla_pb", *hianyzik):
        mod.pop(n, None)
        hiba[n] = f"ModuleNotFoundError: No module named 'esg.kinyer.{n}'"
    return mod, hiba


@pytest.fixture
def ceg(tmp_path, monkeypatch):
    monkeypatch.setattr(B, "_modulok", lambda: _stand_in())
    (tmp_path / "00_cegadatok.json").write_text(json.dumps({"nev": "Teszt Kft"}), encoding="utf-8")
    sz = tmp_path / "szamlak"
    sz.mkdir()
    for nev, tart in {
        "b_villany.pdf": "villamos_energia",
        "a_gaz.pdf": "foldgaz",
        "c_kivonat.pdf": "uzemanyag_kivonat",
        "d_ismeretlen.pdf": "valami",
        "e_scan.jpg": "OLVASHATATLAN",
        "f_bizonytalan.pdf": "villamos_energia BIZONYTALAN",
        "g_elszall.pdf": "ELSZALL",
        "h_ures.pdf": "foldgaz URES",
        "i_szerzodes.pdf": "egyeb SZERZODES",
        "k_furcsa.pdf": "egyeb",
        "lap_1.oldal.jpg": "villamos_energia",
        "lap_2.oldal.jpg": "villamos_energia",
        "~$zarolas.pdf": "villamos_energia",
        "Thumbs.db": "x", ".DS_Store": "x", "desktop.ini": "x",
        "jegyzet.docx": "x",
        "ismeretlen_kiterjesztes.dat": "%PDF-1.4 villamos_energia",
    }.items():
        (sz / nev).write_text(tart, encoding="utf-8")
    (tmp_path / "tulajdonosi_valaszok.md").write_text("titok", encoding="utf-8")
    return tmp_path


def test_teljes_folyam(ceg):
    b = B.beolvas(ceg)
    assert b.cegadatok == {"nev": "Teszt Kft"}
    fajlok = [f.fajl for f in b.fajlok]
    assert fajlok == sorted(fajlok)
    for kihagy in ("~$zarolas.pdf", "Thumbs.db", ".DS_Store", "desktop.ini", "00_cegadatok.json",
                   "tulajdonosi_valaszok.md"):
        assert not any(f.endswith(kihagy) for f in fajlok)
    info = {f.fajl.split("/")[-1]: f for f in b.fajlok}
    # determinisztikus tételsorrend = fájlsorrend
    assert [(t.forras.fajl.split("/")[-1], t.mennyiseg) for t in b.tetelek] == [
        ("a_gaz.pdf", 50.0), ("b_villany.pdf", 100.0), ("f_bizonytalan.pdf", 100.0),
        ("ismeretlen_kiterjesztes.dat", 100.0), ("lap_1.oldal.jpg", 200.0)]
    # oldalképek csoportja: egy dokumentum, mindkét fájl FajlInfo-t kap
    assert info["lap_1.oldal.jpg"].szkennelt and info["lap_2.oldal.jpg"].hiba is None
    assert b.tetelek[-1].szkennelt
    w = "\n".join(b.figyelmeztetesek)
    assert "helyesbito: kesz" in w
    # hangos hibák, érintett mezőkkel
    assert "kivonat" in info["c_kivonat.pdf"].hiba and "E05" in w
    assert info["d_ismeretlen.pdf"].hiba.startswith("ismeretlen") and "ISMERETLEN DOKUMENTUMTÍPUS" in w
    assert info["e_scan.jpg"].hiba and "SZKENNELT DOKUMENTUM NEM OLVASHATÓ (OCR)" in w
    assert "ELSZÁLLT" in w and "rossz elrendezés" in info["g_elszall.pdf"].hiba
    assert info["h_ures.pdf"].hiba == "nem találtunk benne mennyiségi tételt" and "E03" in w
    assert info["i_szerzodes.pdf"].hiba is None and "i_szerzodes.pdf: nem számít bele – szerződés" in w
    assert info["k_furcsa.pdf"].hiba and "k_furcsa.pdf: FEL NEM ISMERT dokumentum" in w
    assert "BIZONYTALAN OCR-olvasat (40%)" in w
    assert info["jegyzet.docx"].feldolgozva is False and "NEM FELDOLGOZOTT fájltípus (.docx)" in w
    assert len(b.figyelmeztetesek) == len(set(b.figyelmeztetesek))
    assert B.beolvas(ceg).model_dump() == b.model_dump()  # determinisztikus


def test_hianyzo_modulok_nem_omlasztanak(ceg, monkeypatch):
    monkeypatch.setattr(B, "_modulok", lambda: _stand_in(hianyzik=("helyesbito", "osztalyoz")))
    b = B.beolvas(ceg)
    assert b.tetelek == []
    w = "\n".join(b.figyelmeztetesek)
    assert "dokumentumtípus-felismerő hibás" in w
    monkeypatch.setattr(B, "_modulok", lambda: _stand_in(hianyzik=("helyesbito", "egyeb")))
    b = B.beolvas(ceg)
    w = "\n".join(b.figyelmeztetesek)
    assert "helyesbítő-modul hibás/hiányzik" in w and "egyeb kinyerő modul hibás" in w
    monkeypatch.setattr(B, "_modulok", lambda: _stand_in(hianyzik=("bemenet",)))
    b = B.beolvas(ceg)
    assert all(f.hiba for f in b.fajlok if f.formatum in ("pdf", "jpg"))


def test_oldalmegjegyzes_hangos(ceg):
    (ceg / "szamlak" / "j_hiany.pdf").write_text("villamos_energia HIANYOLDAL", encoding="utf-8")
    w = "\n".join(B.beolvas(ceg).figyelmeztetesek)
    assert "j_hiany.pdf (1. oldal): HIÁNYZÓ OLDAL" in w


def test_csoportosit_sajat():
    p = [Path("/x/a_2.oldal.jpg"), Path("/x/a_1.oldal.jpg"), Path("/x/b.pdf"), Path("/x/a_10.oldal.jpg")]
    assert B._csoportok(p, None) == [[Path("/x/a_1.oldal.jpg"), Path("/x/a_2.oldal.jpg"), Path("/x/a_10.oldal.jpg")],
                                     [Path("/x/b.pdf")]]


def test_rossz_cegadatok_es_nem_letezo_mappa(tmp_path, monkeypatch):
    monkeypatch.setattr(B, "_modulok", lambda: _stand_in())
    (tmp_path / "00_cegadatok.json").write_text("{rossz", encoding="utf-8")
    b = B.beolvas(tmp_path)
    assert b.cegadatok == {} and "00_cegadatok.json: NEM OLVASHATÓ" in b.figyelmeztetesek[0]
    b = B.beolvas(tmp_path / "nincs")
    assert "nem létezik" in b.figyelmeztetesek[-1]


def test_pipeline_kapcsolo(monkeypatch, tmp_path):
    hivas = []
    monkeypatch.setattr(pipeline.extract, "beolvas", lambda m: hivas.append("regi") or "R")
    monkeypatch.setattr(B, "beolvas", lambda m: hivas.append("uj") or "U")
    monkeypatch.delenv("ESG_KINYERO", raising=False)
    assert pipeline.beolvas(tmp_path) == "U"
    monkeypatch.setenv("ESG_KINYERO", "regi")
    assert pipeline.beolvas(tmp_path) == "R"
    assert hivas == ["uj", "regi"]


def test_tobb_tipusu_dokumentum(ceg, monkeypatch):
    """osztalyoz.tipusok(): villany + gáz egy számlán -> mindkét kinyerő fut, azonos tétel nem duplázódik."""
    def stand_in():
        mod, hiba = _stand_in()
        mod["osztalyoz"].tipusok = lambda d: ["villamos_energia", "foldgaz", "pb_gaz"] if "REZSI" in d.szoveg else []
        return mod, hiba
    monkeypatch.setattr(B, "_modulok", stand_in)
    (ceg / "szamlak" / "l_rezsi.pdf").write_text("villamos_energia REZSI", encoding="utf-8")
    b = B.beolvas(ceg)
    rezsi = [(t.tipus, t.mennyiseg) for t in b.tetelek if t.forras.fajl.endswith("l_rezsi.pdf")]
    assert rezsi == [("villamos_energia", 100.0), ("foldgaz", 50.0)]
    assert any("l_rezsi.pdf: a dokumentum pb_gaz részét NEM sikerült kiolvasni" in w for w in b.figyelmeztetesek)
