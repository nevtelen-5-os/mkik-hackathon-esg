#!/usr/bin/env python3
"""Kimenet összevetése a referenciával, mezőnként (stdlib only, az ellenorzo.py szabályával).

    python3 tools/osszevet.py kimenet.json referencia.json [--csak-hibas]
Kilépési kód: 0 mindig (pontszám-riport), 2 ha a fájl nem olvasható.
"""
import json
import sys
from pathlib import Path

GYOKER = Path(__file__).resolve().parent.parent
MEZOK = GYOKER / "backend" / "esg" / "adatok" / "mezok.json"


def egyezik(f, got, ref):
    if got is None:
        return False
    if f["tipus"] == "logikai":
        return got is ref
    if isinstance(got, bool):
        return False
    if f["tipus"] == "egesz":
        return int(got) == int(ref)
    return abs(float(got) - float(ref)) <= 0.5 * 10 ** -f["tizedes"] + 1e-9


def osszevet(kimenet: dict, ref: dict) -> dict:
    kat = json.loads(MEZOK.read_text(encoding="utf-8"))
    vals, rv = kimenet.get("ertekek", {}), ref["ertekek"]
    sorok, ok_w, tot_w = [], 0, 0
    for f in kat["mezok"]:
        k = f["id"]
        ok = egyezik(f, vals.get(k), rv[k])
        tot_w += f["suly"]
        ok_w += f["suly"] if ok else 0
        sorok.append({"id": k, "megnevezes": f["megnevezes"], "vart": rv[k], "kapott": vals.get(k), "ok": ok})
    exp, got = set(ref.get("anomaliak", [])), set(kimenet.get("anomaliak", []))
    return {"pont": round(30 * ok_w / tot_w, 1), "egyezik": sum(s["ok"] for s in sorok), "osszes": len(sorok),
            "sorok": sorok, "anomalia_talalt": sorted(exp & got), "anomalia_hianyzik": sorted(exp - got),
            "anomalia_felesleges": sorted(got - exp)}


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    try:
        k = json.loads(Path(argv[0]).read_text(encoding="utf-8"))
        r = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        print("Hiba:", e)
        return 2
    e = osszevet(k, r)
    csak_hibas = "--csak-hibas" in argv
    for s in e["sorok"]:
        if csak_hibas and s["ok"]:
            continue
        print(f"{'OK ' if s['ok'] else 'XX '} {s['id']:4} vart={s['vart']!r:24} kapott={s['kapott']!r:24} {s['megnevezes']}")
    print(f"Pont: {e['pont']} / 30   Egyező mezők: {e['egyezik']}/{e['osszes']}")
    print(f"Anomáliák: talált {e['anomalia_talalt']}  hiányzik {e['anomalia_hianyzik']}  felesleges {e['anomalia_felesleges']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
