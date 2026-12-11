"""A C számítómotor parancssorból, böngésző és szerver nélkül.

    python c-ui/szamol.py            (mindhárom mintacég: pont, anomáliák, kérdések)
    python c-ui/szamol.py 02         (egy cég, a hibás mezőkkel együtt)

Ugyanazt számolja, mint a pult (c-ui/szerver.py) és a telefonos fájl (c-ui/statikus.py). Külső hívás nincs.
Saját cégmappára, beadandó-formátumú kimenettel: python -m esg futtat <mappa> -o ki.json (a backend mappából).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ITT = Path(__file__).resolve().parent
sys.path.insert(0, str(ITT))

import szerver  # noqa: E402  (a számoló függvények; szervert nem indít)


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="A C számítómotor a 01-03 mintacégen, parancssorból.")
    ap.add_argument("ceg", nargs="?", choices=sorted(szerver.CEGEK), help="01, 02 vagy 03 (üresen: mind)")
    a = ap.parse_args(argv)
    try:
        for ceg in [a.ceg] if a.ceg else sorted(szerver.CEGEK):
            r = szerver.szamol(ceg)
            o = r["osszevetes"]
            print(f"{ceg} {r['cegnev']}: {o['pont']} / 30 pont, {o['egyezik']}/{o['osszes']} mező egyezik")
            print("   anomáliák: " + (", ".join(x["kod"] for x in r["anomaliak"] if x["allapot"] != "hianyzik") or "nincs"))
            if o["anomalia_hianyzik"]:
                print("   hiányzó anomália: " + ", ".join(o["anomalia_hianyzik"]))
            for q in r["kerdesek"]:
                print(f"   kérdés a cégvezetőnek: {q.get('kerdes') or q}")
            if a.ceg:
                for m, s in o["sorok"].items():
                    if not s["ok"]:
                        print(f"   eltér: {m} várt {s['vart']}, kapott {s['kapott']}")
    except szerver.Hiba as e:
        print(f"Hiba: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
