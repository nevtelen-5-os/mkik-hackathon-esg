"""Évek összevetése és havi/negyedéves bontás a számlákból (determinisztikus).

- Előző év: csak ha ténylegesen van adat (előző évi kimenet-JSON, vagy a tárgyév előtti számlaidőszak).
  Ha nincs, `van_adat: false` – semmit nem becsül.
- Havi bontás: a számlatételek időszaka szerint, napok arányában megosztva (modszertan.md: időarányosítás);
  hiányzó hónapot nem pótol (az a calc dolga), csak jelzi.
"""
from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Optional

from ..katalogus import mezok
from ..models import Kimenet, Tetel
from .javaslatok import mezo_forras, szabalyfajl


def _d(s: Optional[str]) -> Optional[date]:
    try:
        return date.fromisoformat(s[:10]) if s else None
    except ValueError:
        return None


# ------------------------------------------------------------------ előző évi kimenet

def elozo_betolt(adat: Any, nev: str = "elozo.json") -> dict:
    """Előző évi kimenet normalizálása: beadandó (`ertekek`) vagy részletes (`kimenet.ertekek`) JSON.
    Hibás bemenetnél ValueError."""
    if isinstance(adat, (str, bytes)):
        adat = json.loads(adat)
    if isinstance(adat, dict) and isinstance(adat.get("kimenet"), dict):
        adat = adat["kimenet"]
    if not isinstance(adat, dict) or not isinstance(adat.get("ertekek"), dict):
        raise ValueError("Az előző évi fájlban nincs 'ertekek' objektum (MKIK-ESG kimenet-JSON kell)")
    return {"nev": nev, "ceg": adat.get("ceg"), "formatum": adat.get("formatum"),
            "targyev": adat.get("targyev"), "ertekek": adat["ertekek"]}


def elozo_fajlbol(ut: str | Path) -> dict:
    p = Path(ut)
    return elozo_betolt(p.read_text(encoding="utf-8"), p.name)


def evek_osszevetese(k: Kimenet, cegadatok: dict, tetelek: Optional[list[Tetel]] = None,
                     elozo: Optional[dict] = None) -> dict:
    targyev = int(cegadatok.get("targyev") or 2025)
    reszleges = elozo_ev_tetelek(tetelek, targyev)
    if not elozo:
        return {
            "van_adat": False, "targyev": targyev,
            "uzenet": "Nincs előző évi adat. Előző évi kimenet-JSON: CLI --elozo, API POST /api/futtatas/{id}/bonusz/elozo",
            "cegadatok_elozo_ev": _cegadat_elozo(cegadatok, targyev),
            "reszleges_elozo_ev_szamlak": reszleges,
            "sorok": [],
        }
    figy = []
    if elozo.get("ceg") and str(elozo["ceg"]) != str(k.ceg):
        figy.append(f"Az előző évi fájl cégazonosítója ({elozo['ceg']}) eltér ({k.ceg})")
    kat = mezok()
    sorok = []
    for mid in szabalyfajl()["osszevetes_mezok"] + ["UZEMANYAG"]:
        if mid == "UZEMANYAG":
            ids = ["E05", "E06", "E07"]
            megn, me = "Üzemanyagok összesen (E05 + E06 + E07)", "MWh"
            akt = sum(float(k.ertekek.get(i) or 0) for i in ids)
            elo_vals = [elozo["ertekek"].get(i) for i in ids]
            elo = None if all(v is None for v in elo_vals) else sum(float(v or 0) for v in elo_vals)
            forras = {"keplet": "E05 + E06 + E07", "fajlok": []}
        else:
            megn, me = kat.get(mid, {}).get("megnevezes", mid), kat.get(mid, {}).get("mertekegyseg")
            akt = k.ertekek.get(mid)
            elo = elozo["ertekek"].get(mid)
            forras = mezo_forras(k, mid)
        if akt is None or elo is None or isinstance(akt, bool) or isinstance(elo, bool):
            continue
        akt, elo = float(akt), float(elo)
        valt = akt - elo
        sorok.append({
            "mezo": mid, "megnevezes": megn, "mertekegyseg": me,
            "elozo": round(elo, 4), "aktualis": round(akt, 4), "valtozas": round(valt, 4),
            "valtozas_szazalek": round(valt / elo * 100, 1) if elo else None,
            "keplet": "aktuális − előző; (aktuális − előző) / előző × 100",
            "forras_aktualis": forras, "forras_elozo": f"{elozo['nev']}: ertekek.{mid}",
        })
    return {"van_adat": True, "targyev": targyev, "elozo_ev": elozo.get("targyev") or targyev - 1,
            "elozo_fajl": elozo["nev"], "figyelmeztetesek": figy,
            "reszleges_elozo_ev_szamlak": reszleges, "sorok": sorok}


def _cegadat_elozo(cegadatok: dict, targyev: int) -> list[dict]:
    """A cégadatokban talált, előző évre utaló kulcsok (pl. netto_arbevetel_mft_2024, elozo_ev)."""
    out = []
    for kulcs, v in cegadatok.items():
        if "elozo" in kulcs or str(targyev - 1) in kulcs:
            out.append({"kulcs": kulcs, "ertek": v, "forras": f"00_cegadatok.json: {kulcs}"})
    return out


def elozo_ev_tetelek(tetelek: Optional[list[Tetel]], targyev: int) -> list[dict]:
    """A tárgyév előtti időszakra eső számlarészek (időarányosan). Teljes évi összevetéshez nem elég."""
    out = []
    ev_eleje = date(targyev, 1, 1)
    for t in tetelek or []:
        tol, ig = _d(t.idoszak_tol), _d(t.idoszak_ig)
        if not tol or not ig or tol >= ev_eleje or ig < tol:
            continue
        osszes = (ig - tol).days + 1
        elotte = (min(ig, ev_eleje - timedelta(days=1)) - tol).days + 1
        out.append({
            "tipus": t.tipus, "egyseg": t.egyseg, "idoszak": f"{t.idoszak_tol} – {t.idoszak_ig}",
            "elozo_evre_eso": round(t.mennyiseg * elotte / osszes, 3),
            "keplet": f"{t.mennyiseg:g} × {elotte} / {osszes} nap",
            "forras": t.forras.fajl, "szamlaszam": t.szamlaszam,
        })
    return out


# ------------------------------------------------------------------ havi / negyedéves bontás

BONTAS = [
    ("villamos_energia", "Hálózati villamos energia", "kWh"),
    ("foldgaz", "Földgáz", "kWh"),
    ("viz", "Víz", "m3"),
    ("uzemanyag", "Üzemanyag", "l"),
]


def _mennyiseg(t: Tetel, egyseg: str) -> Optional[float]:
    if t.egyseg == egyseg:
        return t.mennyiseg
    if egyseg == "kWh" and t.egyseg == "MJ":
        return t.mennyiseg / 3.6
    if egyseg == "kWh" and t.egyseg == "GJ":
        return t.mennyiseg * 277.78
    if egyseg == "kWh" and t.egyseg == "m3" and t.hoertek_mj_m3:
        return t.mennyiseg * t.hoertek_mj_m3 / 3.6
    return None


def havi_bontas(tetelek: Optional[list[Tetel]], targyev: int = 2025) -> dict:
    """{tipus: {megnevezes, egyseg, havi{YYYY-MM: x|None}, negyedeves{Qn: x}, osszesen, forrasok{YYYY-MM: [fájl]}}}."""
    if not tetelek:
        return {}
    helyesbitett = {t.helyesbitett_szamlaszam for t in tetelek if t.helyesbitett_szamlaszam}
    honapok = [f"{targyev}-{m:02d}" for m in range(1, 13)]
    out = {}
    for tipus, nev, egyseg in BONTAS:
        havi: dict[str, float] = {}
        forr: dict[str, set] = {}
        for t in tetelek:
            if t.tipus != tipus or (t.szamlaszam and t.szamlaszam in helyesbitett):
                continue
            if tipus == "villamos_energia" and t.alfajta not in (None, "halozat"):
                continue
            if tipus == "uzemanyag" and t.alfajta == "nem_uzemanyag":
                continue
            m = _mennyiseg(t, egyseg)
            if m is None:
                continue
            tol = _d(t.datum) or _d(t.idoszak_tol)
            ig = _d(t.datum) or _d(t.idoszak_ig) or tol
            if not tol or not ig or ig < tol:
                continue
            napok = (ig - tol).days + 1
            nap = tol
            while nap <= ig:  # napi arányos szétosztás hónapokra (csak a tárgyév)
                if nap.year == targyev:
                    kulcs = f"{nap.year}-{nap.month:02d}"
                    havi[kulcs] = havi.get(kulcs, 0.0) + m / napok
                    forr.setdefault(kulcs, set()).add(t.forras.fajl)
                nap += timedelta(days=1)
        if not havi:
            continue
        neg = {}
        for q in range(4):
            vals = [havi.get(h) for h in honapok[q * 3:q * 3 + 3]]
            neg[f"Q{q + 1}"] = round(sum(v for v in vals if v is not None), 3) if any(v is not None for v in vals) else None
        out[tipus] = {
            "megnevezes": nev, "egyseg": egyseg,
            "havi": {h: (round(havi[h], 3) if h in havi else None) for h in honapok},
            "negyedeves": neg,
            "osszesen": round(sum(havi.values()), 3),
            "hianyzo_honapok": [h for h in honapok if h not in havi],
            "forrasok": {h: sorted(forr[h]) for h in honapok if h in forr},
            "keplet": "számlánként: mennyiség × (a hónapra eső napok / időszak napjai); helyesbített eredeti nélkül",
        }
    return out
