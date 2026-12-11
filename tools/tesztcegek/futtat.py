#!/usr/bin/env python3
"""A 40 tesztcég végigfuttatása a backenden és pontozása a referenciával (az ellenorzo.py szabályával).

    .venv/bin/python tools/tesztcegek/futtat.py [--csak T01,T07] [--parhuzam 6] [--reszlet T07] [--backend <mappa>]

Cégenként: python -m esg futtat <cég> --valaszok valaszok/Txx.json --ceg 04 -> kimenet/tesztcegek/Txx.json,
majd ellenorzo.py formátum-ellenőrzés és mezőnkénti összevetés.
Összesítő: kimenet/tesztcegek/EREDMENY.md és eredmeny.json – cégenkénti pont, a leggyakrabban elhibázott mezők,
és buktatónként, hogy az adott buktatót tartalmazó cégeken mely mezők csúsznak el.
Kilépési kód: 0, ha minden cég lefutott; 1, ha valamelyik cégnél a backend elszállt vagy a formátum hibás.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

GYOKER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(GYOKER / "tools"))
from osszevet import osszevet  # noqa: E402

TC = GYOKER / "tesztcegek"
KI = GYOKER / "kimenet" / "tesztcegek"
ELLENORZO = GYOKER / "csomag" / "MKIK_ESG_versenyzoi_csomag" / "kimeneti_formatum" / "ellenorzo.py"
PY = os.environ.get("PY") or str(GYOKER / ".venv" / "bin" / "python")
MEZOK = {m["id"]: m for m in json.loads((GYOKER / "backend" / "esg" / "adatok" / "mezok.json").read_text(encoding="utf-8"))["mezok"]}


def egy_ceg(mappa: Path, timeout: int, backend: Path) -> dict:
    cid = mappa.name.split("_")[0]
    ref = json.loads((TC / "referencia" / f"{cid}.json").read_text(encoding="utf-8"))
    ki = KI / f"{cid}.json"
    ki.unlink(missing_ok=True)
    t0 = time.monotonic()
    try:
        p = subprocess.run([PY, "-m", "esg", "futtat", str(mappa), "-o", str(ki), "--ceg", "04",
                            "--valaszok", str(TC / "valaszok" / f"{cid}.json")],
                           cwd=backend, capture_output=True, text=True, timeout=timeout)
        hiba = None if p.returncode == 0 and ki.exists() else (p.stderr.strip().splitlines() or ["ismeretlen hiba"])[-1]
        naplo = p.stderr
    except subprocess.TimeoutExpired:
        hiba, naplo = f"időtúllépés ({timeout} s)", ""
    ido = time.monotonic() - t0
    eredm = {"id": cid, "nev": ref["_tesztceg"]["nev"], "nehezseg": ref["_tesztceg"]["nehezseg"], "esetek": ref["_tesztceg"]["esetek"],
             "ido_s": round(ido, 1), "hiba": hiba, "pont": 0.0, "egyezik": 0, "osszes": len(MEZOK), "hibas_mezok": [],
             "anomalia_talalt": [], "anomalia_hianyzik": sorted(ref["anomaliak"]), "anomalia_felesleges": [], "formatum": "–",
             "kerdesek": [s for s in naplo.splitlines() if s.startswith("NYITOTT KÉRDÉS")]}
    if hiba:
        (KI / f"{cid}.hiba.txt").write_text(naplo, encoding="utf-8")
        return eredm
    f = subprocess.run([sys.executable, "-I", str(ELLENORZO), str(ki)], capture_output=True, text=True)
    eredm["formatum"] = "rendben" if f.returncode == 0 else "HIBÁS: " + " | ".join(
        s.strip() for s in f.stdout.splitlines() if s.strip().startswith("-"))
    e = osszevet(json.loads(ki.read_text(encoding="utf-8")), ref)
    eredm.update(pont=e["pont"], egyezik=e["egyezik"], anomalia_talalt=e["anomalia_talalt"], anomalia_hianyzik=e["anomalia_hianyzik"],
                 anomalia_felesleges=e["anomalia_felesleges"],
                 hibas_mezok=[{"id": s["id"], "vart": s["vart"], "kapott": s["kapott"]} for s in e["sorok"] if not s["ok"]])
    return eredm


def fmt(v, mid):
    if isinstance(v, float):
        d = MEZOK[mid]["tizedes"] or 0
        return f"{v:.{d}f}"
    return str(v)


def riport(eredm: list[dict]) -> str:
    n = len(eredm)
    atl = sum(e["pont"] for e in eredm) / n if n else 0
    teljes = sum(e["egyezik"] == e["osszes"] for e in eredm)
    elszallt = [e for e in eredm if e["hiba"]]
    sor = [f"# Tesztcégek – {n} cég", "",
           f"Átlag: **{atl:.1f} / 30** · hibátlan: **{teljes}/{n}** · elszállt: **{len(elszallt)}** · "
           f"formátumhiba: **{sum(e['formatum'].startswith('HIBÁS') for e in eredm)}** · "
           f"anomália-felismerés: **{sum(len(e['anomalia_talalt']) for e in eredm)}/"
           f"{sum(len(e['anomalia_talalt']) + len(e['anomalia_hianyzik']) for e in eredm)}**", "",
           "## Cégenként", "", "| Cég | Pont | Mezők | Hibás mezők | Anomália hiányzik | Felesleges | Idő |", "|---|---|---|---|---|---|---|"]
    for e in sorted(eredm, key=lambda x: x["pont"]):
        hm = "ELSZÁLLT: " + e["hiba"] if e["hiba"] else ", ".join(m["id"] for m in e["hibas_mezok"]) or "–"
        sor.append(f"| {e['id']} {e['nev']} | {e['pont']} | {e['egyezik']}/{e['osszes']} | {hm} | "
                   f"{', '.join(e['anomalia_hianyzik']) or '–'} | {', '.join(e['anomalia_felesleges']) or '–'} | {e['ido_s']} s |")
    mezo_hiba = Counter(m["id"] for e in eredm for m in e["hibas_mezok"])
    if mezo_hiba:
        sor += ["", "## Leggyakrabban elhibázott mezők", "", "| Mező | Megnevezés | Hány cégnél | Súly |", "|---|---|---|---|"]
        for mid, db in mezo_hiba.most_common():
            sor.append(f"| {mid} | {MEZOK[mid]['megnevezes']} | {db}/{n} | {MEZOK[mid]['suly']} |")
    buktato = defaultdict(list)
    for e in eredm:
        for b in e["esetek"]:
            kulcs = b.split(":")[0].split("(")[0].strip()
            buktato[kulcs].append(e)
    if buktato:
        sor += ["", "## Buktatónként", "", "Az adott buktatót tartalmazó cégek átlagpontja és a náluk leggyakrabban hibás mezők.", "",
                "| Buktató | Cégek | Átlag | Gyakori hibás mezők |", "|---|---|---|---|"]
        for k, es in sorted(buktato.items(), key=lambda kv: sum(x["pont"] for x in kv[1]) / len(kv[1])):
            c = Counter(m["id"] for x in es for m in x["hibas_mezok"])
            sor.append(f"| {k} | {', '.join(x['id'] for x in es)} | {sum(x['pont'] for x in es) / len(es):.1f} | "
                       f"{', '.join(f'{m}×{d}' for m, d in c.most_common(6)) or '–'} |")
    sor += ["", "## Részletek (hibás mezők: várt → kapott)", ""]
    for e in sorted(eredm, key=lambda x: x["id"]):
        if e["hiba"]:
            sor.append(f"- **{e['id']}** elszállt: `{e['hiba']}` (napló: kimenet/tesztcegek/{e['id']}.hiba.txt)")
        elif e["hibas_mezok"]:
            sor.append(f"- **{e['id']}** " + "; ".join(f"{m['id']} {fmt(m['vart'], m['id'])} → {fmt(m['kapott'], m['id']) if m['kapott'] is not None else 'hiányzik'}"
                                                   for m in e["hibas_mezok"]))
    return "\n".join(sor) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--csak", help="pl. T01,T07")
    ap.add_argument("--parhuzam", type=int, default=max(1, (os.cpu_count() or 4) // 2))
    ap.add_argument("--timeout", type=int, default=600)
    ap.add_argument("--reszlet", help="egy cég összes mezője (várt / kapott), pl. T07")
    ap.add_argument("--backend", default=str(GYOKER / "backend"), help="másik backend-mappa (pl. egy másik ág worktree-je)")
    a = ap.parse_args(argv)
    if not (TC / "referencia").is_dir():
        print("Nincsenek tesztcégek. Előbb: make tesztcegek-general", file=sys.stderr)
        return 2
    KI.mkdir(parents=True, exist_ok=True)
    mappak = sorted(p for p in (TC / "cegek").iterdir() if p.is_dir())
    if a.csak or a.reszlet:
        csak = set((a.csak or a.reszlet).split(","))
        mappak = [m for m in mappak if m.name.split("_")[0] in csak]
    t0 = time.monotonic()
    with ThreadPoolExecutor(a.parhuzam) as ex:
        eredm = []
        for e in ex.map(lambda m: egy_ceg(m, a.timeout, Path(a.backend).resolve()), mappak):
            eredm.append(e)
            jel = "ELSZÁLLT" if e["hiba"] else f"{e['pont']:>5} / 30  {e['egyezik']:>2}/{e['osszes']}"
            print(f"{e['id']}  {jel}  {e['nev']}", flush=True)
    md = riport(eredm)
    (KI / "EREDMENY.md").write_text(md, encoding="utf-8")
    (KI / "eredmeny.json").write_text(json.dumps(eredm, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    if a.reszlet:
        ref = json.loads((TC / "referencia" / f"{a.reszlet}.json").read_text(encoding="utf-8"))
        kim = json.loads((KI / f"{a.reszlet}.json").read_text(encoding="utf-8")) if (KI / f"{a.reszlet}.json").exists() else {"ertekek": {}}
        for s in osszevet(kim, ref)["sorok"]:
            print(f"{'OK ' if s['ok'] else 'XX '} {s['id']:4} várt={fmt(s['vart'], s['id']):>14}  kapott={fmt(s['kapott'], s['id']) if s['kapott'] is not None else '–':>14}  {s['megnevezes']}")
        print("Buktatók:", "; ".join(ref["_tesztceg"]["esetek"]) or "–")
    n = len(eredm)
    print(f"\nÁtlag {sum(e['pont'] for e in eredm) / max(1, n):.1f} / 30 · hibátlan {sum(e['egyezik'] == e['osszes'] for e in eredm)}/{n} · "
          f"{time.monotonic() - t0:.0f} s · riport: {KI / 'EREDMENY.md'}")
    return 1 if any(e["hiba"] or e["formatum"].startswith("HIBÁS") for e in eredm) else 0


if __name__ == "__main__":
    sys.exit(main())
