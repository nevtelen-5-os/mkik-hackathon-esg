"""CLI:  python -m esg.bonusz <ceg_mappa> [--valaszok v.json] [--elozo elozo_kimenet.json] [-o bonusz.json] [--csv j.csv]"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ..models import Valaszok
from ..pipeline import futtat
from . import bonusz, elozo_fajlbol
from .api import csv_szoveg


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m esg.bonusz")
    p.add_argument("ceg_mappa")
    p.add_argument("--valaszok")
    p.add_argument("--elozo", help="előző évi kimenet-JSON (MKIK-ESG beadandó vagy --reszletes kimenet)")
    p.add_argument("-o", "--kimenet", default="bonusz.json")
    p.add_argument("--csv")
    a = p.parse_args(argv)
    v = Valaszok.model_validate_json(Path(a.valaszok).read_text(encoding="utf-8")) if a.valaszok else None
    elozo = elozo_fajlbol(a.elozo) if a.elozo else None
    b, k = futtat(a.ceg_mappa, v)
    e = bonusz(k, b.cegadatok, b.tetelek, elozo)
    Path(a.kimenet).write_text(json.dumps(e, ensure_ascii=False, indent=1), encoding="utf-8")
    if a.csv:
        Path(a.csv).write_text(csv_szoveg(e), encoding="utf-8")
    print(f"ceg={k.ceg} javaslatok={[j['id'] for j in e['javaslatok']]} "
          f"elozo_ev={'igen' if e['evek_osszevetese']['van_adat'] else 'nincs'} -> {a.kimenet}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
