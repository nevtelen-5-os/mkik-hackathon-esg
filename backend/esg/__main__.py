"""CLI:  python -m esg futtat <ceg_mappa> -o kimenet.json [--csv kimenet.csv] [--valaszok v.json] [--reszletes r.json]"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import kimenet as ki
from .models import Valaszok
from .pipeline import futtat


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m esg")
    sub = p.add_subparsers(dest="parancs", required=True)
    f = sub.add_parser("futtat", help="cégmappa -> beadandó JSON (MKIK-ESG-2026)")
    f.add_argument("ceg_mappa")
    f.add_argument("-o", "--kimenet", default="kimenet.json")
    f.add_argument("--csv", help="CSV kimenet útja is")
    f.add_argument("--valaszok", help="cégvezetői válaszok JSON (Valaszok modell)")
    f.add_argument("--reszletes", help="részletes kimenet (képlet + források + tételek) JSON útja")
    a = p.parse_args(argv)

    mappa = Path(a.ceg_mappa)
    if not mappa.is_dir():
        print(f"Nincs ilyen mappa: {mappa}", file=sys.stderr)
        return 2
    valaszok = Valaszok.model_validate_json(Path(a.valaszok).read_text(encoding="utf-8")) if a.valaszok else None
    b, k = futtat(mappa, valaszok)
    Path(a.kimenet).parent.mkdir(parents=True, exist_ok=True)
    ki.json_iras(k, a.kimenet)
    if a.csv:
        ki.csv_iras(k, a.csv)
    if a.reszletes:
        Path(a.reszletes).write_text(json.dumps({"beolvasas": b.model_dump(), "kimenet": k.model_dump()},
                                                ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(f"ceg={k.ceg} tetelek={len(b.tetelek)} tablazatok={len(b.tablazatok)} "
          f"fajlok={len(b.fajlok)} anomaliak={k.anomaliak} -> {a.kimenet}")
    for w in b.figyelmeztetesek:
        print("FIGYELEM:", w, file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
