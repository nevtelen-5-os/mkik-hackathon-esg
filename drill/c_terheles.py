"""C számítómotor terhelése folyamaton belül: 100 párhuzamos szál x 5 kör calc.szamol a 01-03 tesztadaton.

    cd backend && python ../drill/c_terheles.py

Méri: hibaarány, p50/p95 futásidő, és hogy minden futás eredménye bájtra azonos-e (szálbiztonság, determinizmus).
"""
import json
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

GYOKER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(GYOKER / "backend"))
sys.stdout.reconfigure(encoding="utf-8")

from esg import calc, extract  # noqa: E402
from esg.models import Tetel, Valaszok  # noqa: E402

CS = GYOKER / "csomag" / "MKIK_ESG_versenyzoi_csomag" / "mintacegek"
CEGEK = {"01": "01_Kovaszos_Kenyer_Kft", "02": "02_Precizfem_Kft", "03": "03_Tiszaut_Trans_Kft"}
FIX = GYOKER / "backend" / "tests" / "fixtures"

bem = {}
for c, m in CEGEK.items():
    b = extract.beolvas(CS / m)
    tet = [Tetel(**t) for t in json.loads((FIX / f"tetelek_{c}.json").read_text(encoding="utf-8"))]
    v = Valaszok(**json.loads((GYOKER / "peldak" / "valaszok" / f"{c}.json").read_text(encoding="utf-8")))
    bem[c] = (tet, b.cegadatok, v, b.tablazatok)


def egy(i: int):
    c = list(CEGEK)[i % 3]
    tet, cd, v, tb = bem[c]
    t0 = time.perf_counter()
    k = calc.szamol(tet, cd, v, tablazatok=tb, ceg=c)
    return c, time.perf_counter() - t0, json.dumps(k.beadando(), sort_keys=True)


FELH, KOR = 100, 5
t0 = time.perf_counter()
hibak, idok, kimenetek = 0, [], {}
with ThreadPoolExecutor(max_workers=FELH) as ex:
    for f in [ex.submit(egy, i) for i in range(FELH * KOR)]:
        try:
            c, dt, s = f.result()
            idok.append(dt)
            kimenetek.setdefault(c, set()).add(s)
        except Exception as e:  # noqa: BLE001
            hibak += 1
            print("HIBA:", type(e).__name__, e)
osszes = time.perf_counter() - t0
idok.sort()
print(f"{FELH} szál x {KOR} kör = {FELH * KOR} számolás {osszes:.1f} mp alatt; hiba {hibak}")
print(f"p50 {statistics.median(idok) * 1000:.0f} ms, p95 {idok[int(len(idok) * 0.95)] * 1000:.0f} ms")
print("determinisztikus:", {c: len(s) == 1 for c, s in kimenetek.items()})
sys.exit(1 if hibak or any(len(s) != 1 for s in kimenetek.values()) else 0)
