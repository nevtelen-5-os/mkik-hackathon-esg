"""Folyamatos mérés a kinyer modulokhoz (a modul-tulajdonosok a HIBAK.md-t olvassák).

    python -m esg.kinyer.meres [--modul X] [--e2e] [--teljes] [--ki HIBAK.md] [--jobs N]

Dokumentumonként: bemenet.dokumentum -> osztalyoz.tipus -> a MAPPA (igazság) szerinti típus kinyerője
(így a kinyerő akkor is mérhető, ha az osztályozó téved; az osztályozót külön mérjük).

Igazság:
  (a) 40 tesztcég: szkennelt doksi -> a szken előtti eredeti (orig/…) vagy a stressz-korpusz parser-igazsága;
      szöveges PDF -> a régi esg.extract per-dokumentum kimenete (ISMERTEN hibás: MJ/m³ gáz, ismeretlen
      elrendezés, T33 villany – ott az "eltérés" lehet a régi hibája; a HIBAK.md ezt jelöli "régi?"-vel);
  (b) layoutok/igazsag/Exx.json (szoveg + scan112; --teljes: minden variáns);
  (c) stress/truth.json gyors részhalmaz (scan_112_q70 + rot90; --teljes: minden variáns).
Összevetés: (tipus, alfajta, egyseg) szerinti összegek (energia kWh-ra váltva), 0,5% / 0,51 tűrés.
Kimenet modulonként: ok / hibás (csendben rossz) / jelzett (rossz vagy üres, de hangosan jelezve) / elszállt.
"Jelzett": Dokumentum.hiba, vagy tétel megjegyzés, vagy ocr_bizonyossag < 0,7.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import importlib
import json
import os
import sys
import time
import traceback
from collections import defaultdict
from pathlib import Path

S = Path("/private/tmp/claude-501/-Users-patrik/7045e67b-fc92-44cb-8a4c-e0e8a0982892/scratchpad")
CEGEK = S / "tc/tesztcegek/cegek"
REF = S / "tc/tesztcegek/referencia"
VALASZOK = S / "tc/tesztcegek/valaszok"
ORIG = S / "orig/cegek"
LAYOUT = S / "layoutok"
STRESS = S / "stress"
HIBAK = Path(__file__).with_name("HIBAK.md")
CACHE = S / "meres_regi_cache.json"

MAPPA_TIPUS = {
    "villamos_energia": "villamos_energia", "foldgaz": "foldgaz", "tavho": "tavho", "viz": "viz",
    "pb_gaz": "pb_gaz", "pb_gaz_targonca": "pb_gaz", "uzemanyag": "uzemanyag_kivonat", "egyeb": "egyeb",
}
TIPUS_MODUL = {
    "villamos_energia": "szamla_villany", "foldgaz": "szamla_gaz", "tavho": "szamla_tavho_viz",
    "viz": "szamla_tavho_viz", "pb_gaz": "szamla_pb", "uzemanyag_kivonat": "kivonat",
}
KINYEROK = ["szamla_villany", "szamla_gaz", "szamla_tavho_viz", "szamla_pb", "kivonat"]
MODULOK = ["bemenet", "ocr", "osztalyoz"] + KINYEROK + ["helyesbito", "beolvas"]
KEP = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp", ".heic", ".pdf"}
KWH = {"kWh": 1.0, "MWh": 1000.0, "MJ": 1 / 3.6, "GJ": 1000 / 3.6}


# ---------------------------------------------------------------- igazság + összevetés
def _alf(tipus, alfajta):
    if tipus == "villamos_energia" and not alfajta:
        return "halozat"
    return alfajta or ""


def osszegek(tetelek) -> dict:
    out: dict = defaultdict(float)
    for t in tetelek:
        g = t if isinstance(t, dict) else t.model_dump()
        tip, egy, m = g.get("tipus"), g.get("egyseg"), g.get("mennyiseg")
        if m is None or tip is None:
            continue
        if tip == "uzemanyag" and _alf(tip, g.get("alfajta")) == "nem_uzemanyag":
            continue
        if egy in KWH:
            m, egy = m * KWH[egy], "kWh"
        out[(tip, _alf(tip, g.get("alfajta")), egy)] += float(m)
    return {k: round(v, 2) for k, v in out.items() if abs(v) > 1e-9}


def egyezik(var: dict, kap: dict) -> bool:
    if set(var) != set(kap):
        return False
    return all(abs(var[k] - kap[k]) <= max(0.51, abs(var[k]) * 0.005) for k in var)


def _fmt(o: dict) -> str:
    if not o:
        return "∅"
    return ", ".join(f"{a}{'/' + b if b else ''} {v:g} {c}" for (a, b, c), v in sorted(o.items()))


def regi_tetelek(ut: Path, rel: str) -> list[dict]:
    from esg.extract import pdf as regi
    tet, _ = regi.pdf_tetelek(ut, rel)
    return [t.model_dump() for t in tet]


# ---------------------------------------------------------------- dokumentumlista
def _rel(p: Path, gyoker: Path) -> str:
    return str(p.relative_to(gyoker))


def _stress_igazsag() -> dict:
    """(cégmappa, rel) -> tételek a stressz-korpusz parser-igazságából (orig alapján)."""
    d = json.load(open(STRESS / "truth.json", encoding="utf-8"))
    out = {}
    for _, dok in d["dokumentumok"].items():
        fp = Path(dok["forras_pdf"])
        if str(fp).startswith(str(ORIG)):
            ceg = fp.relative_to(ORIG).parts[0]
            out[(ceg, dok["rel"])] = dok["tetelek"]
    return out


def dok_lista(teljes: bool) -> list[dict]:
    cache = {}
    if CACHE.exists():
        try:
            cache = json.load(open(CACHE, encoding="utf-8"))
        except Exception:
            cache = {}
    stress_ig = _stress_igazsag()
    docs = []
    for ceg in sorted(CEGEK.iterdir()):
        if not ceg.is_dir():
            continue
        for p in sorted((ceg / "szamlak").rglob("*")):
            if not p.is_file() or p.suffix.lower() not in KEP:
                continue
            rel = _rel(p, ceg)
            mappa = p.relative_to(ceg / "szamlak").parts[0]
            tip = MAPPA_TIPUS.get(mappa, "egyeb")
            d = {"halmaz": "tesztceg", "ut": str(p), "rel": rel, "nev": f"{ceg.name[:3]}/{rel}",
                 "tipus": tip, "szken": "SZKENNELT" in p.name, "igazsag": None, "regi": False}
            if d["szken"]:
                ig = stress_ig.get((ceg.name, str(Path(rel).with_suffix(".pdf"))))
                if ig is not None:
                    d["igazsag"] = ig
                else:
                    stem = p.stem
                    kand = sorted((ORIG / ceg.name / Path(rel).parent).glob(stem + "*")) if (ORIG / ceg.name).exists() else []
                    if kand:
                        k = str(kand[0])
                        if k not in cache:
                            try:
                                cache[k] = regi_tetelek(kand[0], rel)
                            except Exception:
                                cache[k] = None
                        d["igazsag"] = cache[k]
            else:
                key = f"{p}|{p.stat().st_mtime}"
                if key not in cache:
                    try:
                        cache[key] = regi_tetelek(p, rel)
                    except Exception:
                        cache[key] = None
                # a régi extract üres kimenete = a RÉGI nem tudta (pl. MJ/m³ gáz, T33) -> nincs igazság
                d["igazsag"], d["regi"] = (cache[key] or None), True
            docs.append(d)
    try:
        json.dump(cache, open(CACHE, "w", encoding="utf-8"))
    except Exception:
        pass
    # (b) layoutok
    variansok = ["szoveg", "scan112"] if not teljes else ["szoveg", "scan112", "scan100", "foto", "kep_pdf"]
    for f in sorted((LAYOUT / "igazsag").glob("*.json")):
        ig = json.load(open(f, encoding="utf-8"))
        tip = MAPPA_TIPUS.get(ig.get("mappa"), ig.get("mappa"))
        for v in variansok:
            utak = [LAYOUT / v / r for r in ig["fajlok"].get(v, [])]
            utak = [u for u in utak if u.exists()]
            if not utak:
                continue
            docs.append({"halmaz": f"layout/{v}", "ut": [str(u) for u in utak], "rel": ig["fajlok"][v][0],
                         "nev": f"{v}/{ig['id']}_{ig.get('nev', '')}", "tipus": tip, "szken": v != "szoveg",
                         "igazsag": ig["tetelek"], "regi": False})
    # (c) stress
    st = json.load(open(STRESS / "truth.json", encoding="utf-8"))
    sv = {"scan_112_q70", "rot90"}
    for e in st["esetek"]:
        if not teljes and e["variant"] not in sv:
            continue
        ig = []
        for dn in e["igazsag"]:
            ig += st["dokumentumok"][dn]["tetelek"]
        kat = st["dokumentumok"][e["igazsag"][0]].get("kategoria", "egyeb")
        rel = e["fajlok"][0]["rel"]
        mappa = Path(rel).parts[1] if len(Path(rel).parts) > 1 else kat
        docs.append({"halmaz": f"stress/{e['variant']}", "ut": [str(STRESS / f["ut"]) for f in e["fajlok"]],
                     "rel": rel, "nev": e["id"], "tipus": MAPPA_TIPUS.get(mappa, MAPPA_TIPUS.get(kat, kat)),
                     "szken": True, "igazsag": ig, "regi": False})
    return docs


# ---------------------------------------------------------------- futtatás (külön processzben)
def _jelzett(dok, tet) -> bool:
    if dok is not None and getattr(dok, "hiba", None):
        return True
    for t in tet or []:
        if t.megjegyzes or (t.ocr_bizonyossag is not None and t.ocr_bizonyossag < 0.7):
            return True
    return False


def futtat_egy(d: dict) -> dict:
    r = {"bemenet": None, "osztalyoz": None, "kinyero": None, "helyesbito": None, "ido": 0.0}
    t0 = time.time()
    utak = d["ut"] if isinstance(d["ut"], list) else [d["ut"]]
    try:
        bem = importlib.import_module("esg.kinyer.bemenet")
        dok = bem.dokumentum(utak if len(utak) > 1 else utak[0], d["rel"])
        nszo = sum(len(o.szavak) for o in dok.oldalak)
        r["bemenet"] = {"st": "jelzett" if dok.hiba else ("hibas" if nszo == 0 else "ok"),
                        "info": f"hiba={dok.hiba!r} szavak={nszo} ocr={any(o.forras == 'ocr' for o in dok.oldalak)}"}
    except Exception as e:  # noqa: BLE001
        r["bemenet"] = {"st": "elszallt", "info": _tb(e)}
        r["ido"] = time.time() - t0
        return r
    try:
        osz = importlib.import_module("esg.kinyer.osztalyoz")
        tip = osz.tipus(dok)
        ok = tip == d["tipus"] or (d["tipus"] == "egyeb" and tip in ("egyeb", "hulladek", "ismeretlen"))
        r["osztalyoz"] = {"st": "ok" if ok else ("jelzett" if tip == "ismeretlen" else "hibas"),
                          "info": f"várt {d['tipus']}, kapott {tip}"}
        try:
            dok.tipus = tip
            dok.helyesbito = bool(osz.helyesbito(dok))
        except Exception:
            pass
    except ModuleNotFoundError:
        r["osztalyoz"] = {"st": "nincs", "info": ""}
        dok.tipus = d["tipus"]
    except Exception as e:  # noqa: BLE001
        r["osztalyoz"] = {"st": "elszallt", "info": _tb(e)}
    modnev = TIPUS_MODUL.get(d["tipus"])
    if modnev:
        try:
            mod = importlib.import_module(f"esg.kinyer.{modnev}")
            tipus_mentes = dok.tipus
            dok.tipus = d["tipus"]
            tet = mod.tetelek(dok)
            dok.tipus = tipus_mentes
            kap = osszegek(tet)
            if d["igazsag"] is None:
                st, info = ("jelzett" if _jelzett(dok, tet) else "nincs_igazsag"), f"kapott {_fmt(kap)}"
            else:
                var = osszegek(d["igazsag"])
                if egyezik(var, kap):
                    st = "ok"
                else:
                    st = "jelzett" if (_jelzett(dok, tet) or (not tet and dok.hiba)) else "hibas"
                info = f"várt {_fmt(var)} | kapott {_fmt(kap)}" + (" (igazság=régi extract, lehet a régi hibás)" if d["regi"] else "")
            r["kinyero"] = {"modul": modnev, "st": st, "info": info}
            if dok.helyesbito or "HELYESBITO" in d["rel"].upper():
                try:
                    hm = importlib.import_module("esg.kinyer.helyesbito")
                    hm.rendez(list(tet))
                    r["helyesbito"] = {"st": "ok", "info": ""}
                except ModuleNotFoundError:
                    pass
                except Exception as e:  # noqa: BLE001
                    r["helyesbito"] = {"st": "elszallt", "info": _tb(e)}
        except ModuleNotFoundError as e:
            if f"esg.kinyer.{modnev}" in str(e) or modnev in str(e):
                r["kinyero"] = {"modul": modnev, "st": "nincs", "info": str(e)}
            else:
                r["kinyero"] = {"modul": modnev, "st": "elszallt", "info": _tb(e)}
        except Exception as e:  # noqa: BLE001
            r["kinyero"] = {"modul": modnev, "st": "elszallt", "info": _tb(e)}
    r["ido"] = time.time() - t0
    return r


def _tb(e: Exception) -> str:
    tb = traceback.extract_tb(e.__traceback__)
    hol = next((f"{Path(f.filename).name}:{f.lineno}" for f in reversed(tb) if "kinyer" in f.filename), "")
    return f"{type(e).__name__}: {str(e)[:160]} @ {hol}"


# ---------------------------------------------------------------- e2e
def e2e_egy(ceg: str) -> dict:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools"))
    from osszevet import osszevet
    from esg import calc
    from esg.katalogus import ceg_azonosito
    from esg.models import Valaszok
    t0 = time.time()
    try:
        b = importlib.import_module("esg.kinyer.beolvas").beolvas(CEGEK / ceg)
        vp = VALASZOK / f"{ceg[:3]}.json"
        v = Valaszok(**json.load(open(vp, encoding="utf-8"))) if vp.exists() else None
        k = calc.szamol(b.tetelek, b.cegadatok, v, tablazatok=b.tablazatok,
                        ceg=ceg_azonosito(b.cegadatok, CEGEK / ceg))
        ref = json.load(open(REF / f"{ceg[:3]}.json", encoding="utf-8"))
        e = osszevet(k.beadando(), ref)
        hib = [x["id"] for x in e["sorok"] if not x["ok"]]
        return {"ceg": ceg, "pont": e["pont"], "egyezik": e["egyezik"], "osszes": e["osszes"], "hibas": hib,
                "ido": time.time() - t0}
    except Exception as ex:  # noqa: BLE001
        return {"ceg": ceg, "pont": 0.0, "hiba": _tb(ex), "ido": time.time() - t0}


# ---------------------------------------------------------------- riport
def riport(docs, eredm, e2e, modul_szuro, ido) -> str:
    stat: dict = defaultdict(lambda: defaultdict(int))
    pelda: dict = defaultdict(lambda: defaultdict(list))
    halmaz_stat: dict = defaultdict(lambda: defaultdict(lambda: defaultdict(int)))

    def add(modul, st, d, info):
        stat[modul][st] += 1
        halmaz_stat[modul][d["halmaz"].split("/")[0]][st] += 1
        if st in ("hibas", "jelzett", "elszallt") and len(pelda[modul][st]) < 3:
            pelda[modul][st].append(f"`{d['nev']}` — {info}")

    for d, r in zip(docs, eredm):
        if r is None:
            continue
        if r.get("timeout"):
            add("bemenet", "elszallt", d, "időtúllépés (>180 s)")
            continue
        add("bemenet", r["bemenet"]["st"], d, r["bemenet"]["info"])
        if d["szken"]:
            add("ocr", r["bemenet"]["st"] if r["bemenet"]["st"] != "ok" else
                (r["kinyero"]["st"] if r.get("kinyero") and r["kinyero"]["st"] not in ("nincs",) else "ok"),
                d, (r.get("kinyero") or r["bemenet"])["info"])
        if r.get("osztalyoz") and r["osztalyoz"]["st"] != "nincs":
            add("osztalyoz", r["osztalyoz"]["st"], d, r["osztalyoz"]["info"])
        if r.get("kinyero"):
            add(r["kinyero"]["modul"], r["kinyero"]["st"], d, r["kinyero"]["info"])
        if r.get("helyesbito"):
            add("helyesbito", r["helyesbito"]["st"], d, r["helyesbito"]["info"])

    L = [f"# HIBAK – kinyer modulok folyamatos mérése",
         "",
         f"Utolsó futás: **{time.strftime('%H:%M:%S')}** ({ido:.0f} s, {len(docs)} dokumentum"
         f"{', szűrő: ' + modul_szuro if modul_szuro else ''}). Újrafuttatás: "
         "`cd backend && $PY -m esg.kinyer.meres [--modul X] [--e2e]`",
         "",
         "Jelmagyarázat: **ok** = egyezik az igazsággal · **hibás** = CSENDBEN rossz (ez a legrosszabb!) · "
         "**jelzett** = rossz/üres, de hangosan jelezve (Dokumentum.hiba / tétel.megjegyzes / ocr_bizonyossag<0,7) · "
         "**elszállt** = kivétel · **nincs_igazság** = szken, amihez nincs eredeti. "
         "Összevetés: (tipus, alfajta, egység) összegek, energia kWh-ra váltva, 0,5% tűrés. "
         "A kinyerőt a MAPPA szerinti típussal hívjuk (az osztályozó hibája nem rontja). "
         "Tesztcég szöveges PDF igazsága = régi `esg.extract` → MJ/m³ gáznál, T33 villanynál és ismeretlen "
         "elrendezésnél az eltérés lehet a RÉGI hibája (jelölve).",
         "",
         "## Összesítő",
         "",
         "| Modul | ok | hibás | jelzett | elszállt | nincs igazság | tesztcég ok/össz | layout ok/össz | stress ok/össz |",
         "|---|---|---|---|---|---|---|---|---|"]
    for m in MODULOK:
        if m == "beolvas":
            continue
        s = stat.get(m)
        if not s:
            L.append(f"| {m} | – | – | – | – | – | | | |")
            continue
        hs = halmaz_stat[m]
        cell = lambda h: f"{hs[h]['ok']}/{sum(hs[h].values())}" if h in hs else "–"  # noqa: E731
        L.append(f"| {m} | {s['ok']} | {s['hibas']} | {s['jelzett']} | {s['elszallt']} | {s['nincs_igazsag']}"
                 f"{' (modul hiányzik: ' + str(s['nincs']) + ')' if s.get('nincs') else ''} | "
                 f"{cell('tesztceg')} | {cell('layout')} | {cell('stress')} |")
    if e2e is not None:
        L += ["", "## E2E (40 tesztcég, kinyer.beolvas -> calc -> osszevet)", ""]
        if e2e:
            atl = sum(x["pont"] for x in e2e) / len(e2e)
            L.append(f"Átlag: **{atl:.2f} / 30** ({len(e2e)} cég, {sum(1 for x in e2e if x.get('hiba'))} elszállt)")
            L += ["", "| Cég | Pont | Mezők | Hibás mezők / hiba | Idő |", "|---|---|---|---|---|"]
            for x in sorted(e2e, key=lambda x: x["pont"]):
                L.append(f"| {x['ceg'][:30]} | {x['pont']} | {x.get('egyezik', '–')}/{x.get('osszes', '–')} | "
                         f"{x.get('hiba') or ', '.join(x.get('hibas', []))} | {x['ido']:.0f} s |")
        else:
            L.append("Még nincs `esg/kinyer/beolvas.py` (beolvas.py tulajdonos: amint `beolvas(ceg_mappa)` megy, "
                     "a `--e2e` automatikusan méri).")
    L += ["", "## Modulonként", ""]
    for m in MODULOK:
        if m == "beolvas":
            continue
        L.append(f"### {m}")
        s = stat.get(m)
        if not s:
            if m in ("szamok", "cimkek", "elofeld", "kivonat_sor"):
                L.append("Közvetetten mérve (a kinyerőkön keresztül).")
            else:
                L.append("Nincs mérhető eredmény (a modul még nincs meg, vagy nem futott rá dokumentum).")
            L.append("")
            continue
        L.append(f"ok {s['ok']} · hibás {s['hibas']} · jelzett {s['jelzett']} · elszállt {s['elszallt']}"
                 + (f" · nincs igazság {s['nincs_igazsag']}" if s['nincs_igazsag'] else "")
                 + (f" · MODUL HIÁNYZIK ({s['nincs']} doksi)" if s.get('nincs') else ""))
        for st, cim in (("elszallt", "Elszállt"), ("hibas", "Csendben hibás"), ("jelzett", "Jelzett")):
            if pelda[m][st]:
                L.append(f"- **{cim}** (első 3):")
                L += [f"  - {p}" for p in pelda[m][st]]
        L.append("")
    L += ["### szamok / cimkek / elofeld / kivonat_sor",
          "Közvetetten mérve: szamok/cimkek a szamla_* kinyerőkön, elofeld az `ocr` soron (szkennelt doksik), "
          "kivonat_sor a `kivonat` soron keresztül.", ""]
    return "\n".join(L) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--modul", help="csak ennek a modulnak a dokumentumai (pl. szamla_gaz, kivonat, osztalyoz)")
    ap.add_argument("--e2e", action="store_true", help="40 cég e2e pontszám is (kinyer.beolvas)")
    ap.add_argument("--csak-e2e", action="store_true")
    ap.add_argument("--teljes", action="store_true", help="minden layout- és stressz-variáns")
    ap.add_argument("--ki", default=str(HIBAK), help="riportfájl (alap: esg/kinyer/HIBAK.md)")
    ap.add_argument("--jobs", type=int, default=max(2, (os.cpu_count() or 4) - 2))
    ap.add_argument("--timeout", type=float, default=180.0)
    a = ap.parse_args(argv)
    t0 = time.time()
    docs = [] if a.csak_e2e else dok_lista(a.teljes)
    if a.modul and a.modul in KINYEROK:
        docs = [d for d in docs if TIPUS_MODUL.get(d["tipus"]) == a.modul]
    elif a.modul in ("ocr", "elofeld"):
        docs = [d for d in docs if d["szken"]]
    eredm: list = [None] * len(docs)
    if docs:
        utolso = time.time()
        # a szöveges doksik előre (gyors visszajelzés), a szkennek utánuk
        sorrend = sorted(range(len(docs)), key=lambda i: docs[i]["szken"])
        with cf.ProcessPoolExecutor(a.jobs) as ex:
            fut = {ex.submit(futtat_egy, docs[i]): i for i in sorrend}
            try:
                for f in cf.as_completed(fut, timeout=a.timeout * max(1, len(docs) / a.jobs) + 60):
                    try:
                        eredm[fut[f]] = f.result()
                    except Exception as e:  # noqa: BLE001
                        eredm[fut[f]] = {"bemenet": {"st": "elszallt", "info": _tb(e)}}
                    if time.time() - utolso > 60:  # részeredmény, hogy a tulajdonosok közben is lássanak
                        utolso = time.time()
                        kesz = sum(x is not None for x in eredm)
                        Path(a.ki).write_text(riport(docs, eredm, None, a.modul, time.time() - t0).replace(
                            "## Összesítő", f"## Összesítő (RÉSZEREDMÉNY: {kesz}/{len(docs)} kész, fut tovább)"),
                            encoding="utf-8")
            except cf.TimeoutError:
                for f, i in fut.items():
                    if eredm[i] is None:
                        eredm[i] = {"timeout": True}
                        f.cancel()
    e2e = None
    if a.e2e or a.csak_e2e:
        try:
            importlib.import_module("esg.kinyer.beolvas")
            cegek = sorted(p.name for p in CEGEK.iterdir() if p.is_dir())
            with cf.ProcessPoolExecutor(a.jobs) as ex:
                e2e = list(ex.map(e2e_egy, cegek))
        except ModuleNotFoundError:
            e2e = []
        except Exception as ex:  # noqa: BLE001
            print("e2e hiba:", _tb(ex), file=sys.stderr)
            e2e = []
    e2e_cache = S / "meres_e2e.json"
    if e2e:
        json.dump(e2e, open(e2e_cache, "w", encoding="utf-8"), ensure_ascii=False)
    elif e2e is None and e2e_cache.exists():  # az utolsó e2e eredmény (lassú, nem minden futásnál)
        e2e = json.load(open(e2e_cache, encoding="utf-8"))
    txt = riport(docs, eredm, e2e, a.modul, time.time() - t0)
    if a.csak_e2e and Path(a.ki).exists():
        # csak az E2E szakaszt cseréljük
        regi = Path(a.ki).read_text(encoding="utf-8")
        uj_e2e = txt[txt.find("## E2E"):txt.find("## Modulonként")]
        if "## E2E" in regi:
            eleje, _, rest = regi.partition("## E2E")
            veg = rest[rest.find("## Modulonként"):]
            txt = eleje + uj_e2e + veg
        else:
            txt = regi.replace("## Modulonként", uj_e2e + "## Modulonként", 1)
    Path(a.ki).write_text(txt, encoding="utf-8")
    print(txt[:txt.find("## Modulonként")] if "## Modulonként" in txt else txt)
    return 0


if __name__ == "__main__":
    sys.exit(main())
