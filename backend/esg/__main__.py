"""CLI:  python -m esg futtat <ceg_mappa> -o kimenet.json [--csv kimenet.csv] [--valaszok v.json]
                             [--reszletes r.json] [--jelentes <mappa>: PDF + HTML + JSON] [--ceg 04]"""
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
    f.add_argument("--jelentes", metavar="MAPPA",
                   help="VSME + kérdőív ide: jelentes_<ceg>.pdf, .html és .json")
    f.add_argument("--ceg", help="cégazonosító felülírása (pl. 04); alapból a cégadatokból/mappanévből")
    a = p.parse_args(argv)

    mappa = Path(a.ceg_mappa)
    if not mappa.is_dir():
        print(f"Nincs ilyen mappa: {mappa}", file=sys.stderr)
        return 2
    valaszok = None
    if a.valaszok:
        try:
            valaszok = Valaszok.model_validate_json(Path(a.valaszok).read_text(encoding="utf-8"))
        except Exception as e:  # noqa: BLE001 – rossz válaszfájl: figyelmeztetés, válaszok nélkül fut tovább
            print(f"FIGYELEM: válaszfájl nem olvasható ({a.valaszok}): {type(e).__name__}: {e}", file=sys.stderr)
    b, k = futtat(mappa, valaszok)
    if a.ceg:
        k.ceg = a.ceg.zfill(2) if a.ceg.isdigit() else a.ceg
    # 1. a beadandó: ez MINDIG elkészül (a pipeline hibatűrő, a kimenet típusra igazított)
    Path(a.kimenet).parent.mkdir(parents=True, exist_ok=True)
    ki.json_iras(k, a.kimenet)
    if a.csv:
        Path(a.csv).parent.mkdir(parents=True, exist_ok=True)
        ki.csv_iras(k, a.csv)
    # 2. kiegészítők: egyenként védve, egy hibájuk nem rontja el a beadandót
    if a.reszletes:
        _vedett("részletes kimenet", lambda: Path(a.reszletes).write_text(
            json.dumps({"beolvasas": b.model_dump(), "kimenet": k.model_dump()},
                       ensure_ascii=False, indent=2, default=str), encoding="utf-8"))
    if a.jelentes:
        _jelentesek(Path(a.jelentes), b, k)
    print(f"ceg={k.ceg} tetelek={len(b.tetelek)} tablazatok={len(b.tablazatok)} "
          f"fajlok={len(b.fajlok)} anomaliak={k.anomaliak} -> {a.kimenet}")
    for w in b.figyelmeztetesek:
        print("FIGYELEM:", w, file=sys.stderr)
    for q in k.kerdesek:
        print(f"NYITOTT KÉRDÉS [{q.kulcs}]: {q.kerdes}", file=sys.stderr)
    return 0


def _vedett(nev: str, fn) -> bool:
    try:
        fn()
        return True
    except Exception as e:  # noqa: BLE001
        print(f"FIGYELEM: {nev} nem készült el: {type(e).__name__}: {e}", file=sys.stderr)
        return False


def _jelentesek(jm: Path, b, k) -> None:
    jm.mkdir(parents=True, exist_ok=True)

    def html():
        from . import jelentes as je
        (jm / f"jelentes_{k.ceg}.html").write_text(
            je.html_jelentes(k, b.cegadatok, b.fajlok, b.figyelmeztetesek), encoding="utf-8")

    def pdf():
        from . import jelentes_pdf
        (jm / f"jelentes_{k.ceg}.pdf").write_bytes(
            jelentes_pdf.pdf_jelentes(k, b.cegadatok, b.fajlok, b.figyelmeztetesek))

    def js():
        from . import jelentes as je
        (jm / f"jelentes_{k.ceg}.json").write_text(json.dumps(
            {"ceg": k.ceg, "cegnev": b.cegadatok.get("cegnev"), "vsme": je.vsme_jelentes(k, b.cegadatok),
             "kerdoiv": je.kerdoiv_valaszok(k), "anomaliak": k.anomaliak},
            ensure_ascii=False, indent=2, default=str), encoding="utf-8")

    _vedett("HTML-jelentés", html)
    _vedett("PDF-jelentés", pdf)
    _vedett("JSON-jelentés", js)


if __name__ == "__main__":
    sys.exit(main())
