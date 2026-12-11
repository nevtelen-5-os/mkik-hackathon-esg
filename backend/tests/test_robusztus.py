"""Robusztusság (21:50-es ismeretlen cég): rossz / hiányzó / furcsa nevű fájlok mellett is
érvényes, 54 mezős kimenet, amit az ellenorzo.py elfogad. Kicsi, tmp_path-ben gyártott cégmappák."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from esg import calc, pipeline
from esg.katalogus import mezok
from esg.kimenet import beadando_dict, tipusra_igazit

GYOKER = Path(__file__).resolve().parents[2]
CSOMAG = GYOKER / "csomag" / "MKIK_ESG_versenyzoi_csomag"
MINTA = CSOMAG / "mintacegek"
ELLENORZO = CSOMAG / "kimeneti_formatum" / "ellenorzo.py"


def _ellenoriz(ut: Path) -> None:
    r = subprocess.run([sys.executable, "-I", str(ELLENORZO), str(ut)], capture_output=True, text=True)
    assert r.returncode == 0 and "Formátum: rendben." in r.stdout, r.stdout + r.stderr


def _ervenyes(k, tmp_path: Path) -> dict:
    d = beadando_dict(k)
    assert set(d["ertekek"]) == set(mezok()) and len(d["ertekek"]) == 54
    ut = tmp_path / "kimenet.json"
    ut.write_text(json.dumps(d, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    k.ceg = "04"
    ut.write_text(json.dumps(beadando_dict(k), ensure_ascii=False, allow_nan=False), encoding="utf-8")
    _ellenoriz(ut)
    return d


def _kis_ceg(cel: Path, minta: str = "01_Kovaszos_Kenyer_Kft", xlsx: bool = True) -> Path:
    """Kicsi cégmappa a mintából: cégadatok + (opcionálisan) az xlsx-ek; PDF/JPG nélkül (gyors)."""
    forras = MINTA / minta
    cel.mkdir(parents=True)
    shutil.copy(forras / "00_cegadatok.json", cel)
    if xlsx:
        for f in forras.rglob("*.xlsx"):
            (cel / f.relative_to(forras)).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(f, cel / f.relative_to(forras))
    return cel


def test_ures_mappa(tmp_path):
    (tmp_path / "ceg").mkdir()
    b, k = pipeline.futtat(tmp_path / "ceg")
    _ervenyes(k, tmp_path)
    assert any("00_cegadatok.json" in w for w in b.figyelmeztetesek)


def test_serult_es_ismeretlen_fajlok(tmp_path):
    c = _kis_ceg(tmp_path / "ceg")
    (c / "szamlak").mkdir()
    (c / "szamlak" / "ures.pdf").write_bytes(b"")
    (c / "szamlak" / "csonka.pdf").write_bytes(b"%PDF-1.7\n1 0 obj <<")
    (c / "szamlak" / "rossz_szken.jpg").write_bytes(b"nem kep")
    (c / "hr" / "serult.xlsx").write_bytes(b"PK nem zip")
    (c / "hulladek" / "ures.xlsx").write_bytes(b"")
    (c / "megjegyzes.docx").write_bytes(b"nem docx")
    (c / "leiras.txt").write_text("szabad szöveg", encoding="utf-8")
    b, k = pipeline.futtat(c)
    _ervenyes(k, tmp_path)
    hibas = {f.fajl for f in b.fajlok if f.hiba}
    assert {"hr/serult.xlsx", "hulladek/ures.xlsx"} <= hibas
    assert any("serult.xlsx" in w for w in b.figyelmeztetesek)
    assert any(t.kategoria == "hr_munkavallalok" for t in b.tablazatok), "a jó xlsx-ek beolvasva maradnak"


def test_hianyzo_hr_flotta_hulladek(tmp_path):
    c = _kis_ceg(tmp_path / "ceg", "02_Precizfem_Kft")
    for m in ("hr", "flotta", "hulladek"):
        shutil.rmtree(c / m)
    _, k = pipeline.futtat(c)
    _ervenyes(k, tmp_path)


def test_ekezetes_szokozos_alkonyvtar(tmp_path):
    c = _kis_ceg(tmp_path / "Betű Nyomda Kft")
    (c / "hr").rename(c / "Munkaügy és HR")
    mely = c / "mélyebb" / "al mappa"
    mely.mkdir(parents=True)
    (c / "flotta" / "flottalista_2025.xlsx").rename(mely / "Gépjármű flottalista 2025.XLSX")
    b, k = pipeline.futtat(c)
    _ervenyes(k, tmp_path)
    fajlok = {f.fajl for f in b.fajlok}
    assert "mélyebb/al mappa/Gépjármű flottalista 2025.XLSX" in fajlok
    assert any(t.kategoria == "flotta" for t in b.tablazatok)


@pytest.mark.parametrize("tartalom", [
    '{"cegnev": "Rossz',                        # sérült JSON
    '[1, 2, 3]',                                 # nem objektum
    '﻿{"cegnev": "BOM Kft."}',             # Windows BOM
    '{"cegnev": "Betű Nyomda Kft.", "telephelyek": "Szeged, Nyomdász u. 4."}',  # rossz típus
    '{"cegnev": 42, "telephelyek": [{"osszterulet_m2": "1 850"}, "x"], "netto_arbevetel_mft": "n/a"}',
])
def test_hibas_cegadatok(tmp_path, tartalom):
    c = _kis_ceg(tmp_path / "ceg")
    (c / "00_cegadatok.json").write_text(tartalom, encoding="utf-8")
    b, k = pipeline.futtat(c)
    _ervenyes(k, tmp_path)
    assert b.tablazatok, "rossz cégadat mellett a többi fájl beolvasva marad"


def test_calc_hiba_eseten_visszalep(tmp_path, monkeypatch):
    eredeti = calc.szamol
    hivasok = []

    def hibas(tetelek, cegadatok, valaszok=None, tablazatok=None, ceg=None):
        hivasok.append(len(tablazatok or []))
        if tablazatok:
            raise RuntimeError("szándékos hiba")
        return eredeti(tetelek, cegadatok, valaszok, tablazatok=tablazatok, ceg=ceg)

    monkeypatch.setattr(calc, "szamol", hibas)
    b, k = pipeline.futtat(_kis_ceg(tmp_path / "ceg"))
    _ervenyes(k, tmp_path)
    assert any("szándékos hiba" in w for w in b.figyelmeztetesek)

    monkeypatch.setattr(calc, "szamol", lambda *a, **kw: 1 / 0)
    b, k = pipeline.futtat(tmp_path / "ceg")
    _ervenyes(k, tmp_path)
    assert any("alapértékekkel" in w for w in b.figyelmeztetesek)


def test_kimenet_tipusigazitas():
    nyers = {"E01": float("nan"), "E02": float("inf"), "E03": "12,5", "M01": None, "P01": "igen", "P02": "nem"}
    out = tipusra_igazit(nyers)
    assert len(out) == 54
    assert json.dumps(out, allow_nan=False)
    for mid, f in mezok().items():
        v = out[mid]
        assert isinstance(v, {"logikai": bool, "egesz": int, "szam": float}[f["tipus"]]), (mid, v)


def test_cli_szokozos_ut_rossz_valaszfajl(tmp_path):
    c = _kis_ceg(tmp_path / "04 Ékezetes Nyomda")
    (c / "hr" / "serult.xlsx").write_bytes(b"PK")
    rossz = tmp_path / "valaszok.json"
    rossz.write_text("{nem json", encoding="utf-8")
    ki = tmp_path / "ki" / "kimenet_04.json"
    r = subprocess.run([sys.executable, "-m", "esg", "futtat", str(c), "--ceg", "4", "-o", str(ki),
                        "--csv", str(ki.with_suffix(".csv")), "--valaszok", str(rossz),
                        "--reszletes", str(tmp_path / "ki" / "reszletes.json"), "--jelentes", str(tmp_path / "ki")],
                       cwd=GYOKER / "backend", capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert "válaszfájl nem olvasható" in r.stderr
    _ellenoriz(ki)
    _ellenoriz(ki.with_suffix(".csv"))
    assert json.loads(ki.read_text(encoding="utf-8"))["ceg"] == "04"


@pytest.mark.skipif(shutil.which("make") is None, reason="nincs make")
def test_make_ceg_szokozos_mappa(tmp_path):
    c = _kis_ceg(tmp_path / "rejtett ceg Ékezet", "03_Tiszaut_Trans_Kft")
    (c / "x.docx").write_bytes(b"?")
    ki = tmp_path / "ki"  # NEM a repó kimenet/ mappája: a valódi kimenet_04.json-t nem írhatja felül
    r = subprocess.run(["make", "-s", "ceg", f"CEG={c}", "AZON=04", f"KI={ki}", f"PY={sys.executable}"],
                       cwd=GYOKER, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "Formátum: rendben." in r.stdout
    assert (ki / "kimenet_04.json").exists() and (ki / "jelentes_04.pdf").exists()
