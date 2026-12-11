"""Végponttól végpontig: CLI a 3 mintacégen, formátum + mezőnkénti egyezés a referenciával.

A pontszám-teszt nem bukik el alacsony pontszámnál – kiírja az eredményt (pytest -s).
A MIN_PONT környezeti változóval kötelező minimum állítható (pl. MIN_PONT=25 pytest).
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

GYOKER = Path(__file__).resolve().parents[2]
CSOMAG = GYOKER / "csomag" / "MKIK_ESG_versenyzoi_csomag"
sys.path.insert(0, str(GYOKER / "tools"))
from osszevet import osszevet  # noqa: E402

CEGEK = {
    "01": "01_Kovaszos_Kenyer_Kft",
    "02": "02_Precizfem_Kft",
    "03": "03_Tiszaut_Trans_Kft",
}


def _futtat(ceg: str, tmp: Path) -> Path:
    ki = tmp / f"kimenet_{ceg}.json"
    cmd = [sys.executable, "-m", "esg", "futtat", str(CSOMAG / "mintacegek" / CEGEK[ceg]), "-o", str(ki),
           "--csv", str(tmp / f"kimenet_{ceg}.csv")]
    valasz = GYOKER / "peldak" / "valaszok" / f"{ceg}.json"
    if valasz.exists():
        cmd += ["--valaszok", str(valasz)]
    subprocess.run(cmd, check=True, cwd=GYOKER / "backend")
    return ki


@pytest.mark.parametrize("ceg", sorted(CEGEK))
def test_cli_formatum_es_pont(ceg, tmp_path):
    ki = _futtat(ceg, tmp_path)
    ell = CSOMAG / "kimeneti_formatum" / "ellenorzo.py"
    for f in (ki, ki.with_suffix(".csv")):
        r = subprocess.run([sys.executable, "-I", str(ell), str(f)], capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr
        assert "Formátum: rendben." in r.stdout

    d = json.loads(ki.read_text(encoding="utf-8"))
    assert d["ceg"] == ceg
    assert set(d) <= {"formatum", "ceg", "ertekek", "anomaliak", "forrasok"}
    ref = json.loads(next((CSOMAG / "fejlesztesi_referencia").glob(f"{ceg}_*.json")).read_text(encoding="utf-8"))
    e = osszevet(d, ref)
    hibas = [s["id"] for s in e["sorok"] if not s["ok"]]
    print(f"\n[{ceg}] pont={e['pont']}/30 egyezik={e['egyezik']}/{e['osszes']} hibas={hibas}"
          f" anomalia_hianyzik={e['anomalia_hianyzik']} felesleges={e['anomalia_felesleges']}")
    assert e["pont"] >= float(os.getenv("MIN_PONT", "0"))
