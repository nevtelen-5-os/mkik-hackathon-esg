"""A C számítómotor önálló pontszáma a tesztadaton (B kinyerője nélkül).

    cd backend && python tests/fixtures/pont.py [kimenet_mappa]

Bemenet: tests/fixtures/tetelek_0X.json (számlatételek) + a valódi xlsx-táblák + peldak/valaszok.
Kimenet: kimenet_mappa/kimenet_c_0X.json (beadandó formátum), majd pont a tools/osszevet.py-jal
(ugyanaz a szabály, mint a hackx-en) és formátum-ellenőrzés az ellenorzo.py-jal.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ITT = Path(__file__).resolve().parent
BACKEND = ITT.parents[1]
GYOKER = BACKEND.parent
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(GYOKER / "tools"))

from esg import calc, extract  # noqa: E402
from esg.models import Tetel, Valaszok  # noqa: E402
from osszevet import osszevet  # noqa: E402

CSOMAG = GYOKER / "csomag" / "MKIK_ESG_versenyzoi_csomag"
CEGEK = {"01": "01_Kovaszos_Kenyer_Kft", "02": "02_Precizfem_Kft", "03": "03_Tiszaut_Trans_Kft"}


def kimenet(ceg: str) -> dict:
    b = extract.beolvas(CSOMAG / "mintacegek" / CEGEK[ceg])
    tet = [Tetel(**t) for t in json.loads((ITT / f"tetelek_{ceg}.json").read_text(encoding="utf-8"))]
    v = Valaszok(**json.loads((GYOKER / "peldak" / "valaszok" / f"{ceg}.json").read_text(encoding="utf-8")))
    return calc.szamol(tet, b.cegadatok, v, tablazatok=b.tablazatok, ceg=ceg).beadando()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ki = Path(sys.argv[1]) if len(sys.argv) > 1 else GYOKER / "kimenet"
    ki.mkdir(parents=True, exist_ok=True)
    pontok = {}
    for ceg, mappa in CEGEK.items():
        k = kimenet(ceg)
        f = ki / f"kimenet_c_{ceg}.json"
        f.write_text(json.dumps(k, ensure_ascii=False, indent=1), encoding="utf-8")
        ref_f = CSOMAG / "fejlesztesi_referencia" / f"{mappa}_referencia.json"
        e = osszevet(k, json.loads(ref_f.read_text(encoding="utf-8")))
        ell = subprocess.run([sys.executable, "-I", str(CSOMAG / "kimeneti_formatum" / "ellenorzo.py"), str(f), str(ref_f)],
                             capture_output=True, text=True, encoding="utf-8", errors="replace")
        pontok[ceg] = e["pont"]
        print(f"{ceg}: {e['pont']} / 30 pont, {e['egyezik']}/{e['osszes']} mező, "
              f"anomáliák hiányzik={e['anomalia_hianyzik']} felesleges={e.get('anomalia_felesleges')}")
        print("    ellenorzo.py:", (ell.stdout.strip().splitlines() or ["?"])[0])
    print("PONT " + " ".join(f"{c}={p}" for c, p in pontok.items()))
    return 0 if all(p == 30 for p in pontok.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
