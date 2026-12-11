"""Szabályalapú fejlesztési javaslatok és támogatás-illesztés (determinisztikus, LLM nélkül).

Szabályok, küszöbök: esg/adatok/javaslatok.json; támogatások: esg/adatok/tamogatasok.json.
Minden javaslatnál: kiváltó adat (mező, érték, küszöb, képlet, forrás) és ahol lehet, becsült hatás
a cég saját számaiból × a csomag emissziós tényezőiből.
"""
from __future__ import annotations

import json
from functools import lru_cache
from typing import Any, Optional

from ..katalogus import ADATOK, mezok, tenyezok
from ..models import Kimenet, Tetel

TENYEZO_FAJL = "emisszios_tenyezok_verseny_konvencio.json"
OPS = {
    "==": lambda a, b: a == b, "<": lambda a, b: a < b, "<=": lambda a, b: a <= b,
    ">": lambda a, b: a > b, ">=": lambda a, b: a >= b,
}


@lru_cache
def szabalyfajl() -> dict:
    return json.loads((ADATOK / "javaslatok.json").read_text(encoding="utf-8"))


@lru_cache
def tamogatasfajl() -> dict:
    return json.loads((ADATOK / "tamogatasok.json").read_text(encoding="utf-8"))


def _kerek(x: Optional[float], n: int = 3) -> Optional[float]:
    return None if x is None else round(float(x), n)


def _szam(x: Any) -> str:
    """Magyar számformátum: 1 234,5."""
    if isinstance(x, bool):
        return "igen" if x else "nem"
    if isinstance(x, float):
        s = f"{x:,.3f}".rstrip("0").rstrip(".")
    else:
        s = f"{x:,}"
    return s.replace(",", " ").replace(".", ",")


def mezo_forras(k: Kimenet, mid: str) -> dict:
    """A kimeneti mező képlete és forrásfájljai (a k.reszletek-ből, a beadandó változatlan)."""
    r = k.reszletek.get(mid)
    if not r:
        return {"keplet": k.forrasok.get(mid, ""), "fajlok": []}
    fajlok = sorted({f.fajl for f in r.forrasok})
    return {"keplet": r.keplet, "fajlok": fajlok}


def szarmaztatott(k: Kimenet) -> dict[str, dict]:
    """A javaslatok.json `szarmaztatott` arányai: {id: {ertek, megnevezes, mertekegyseg, keplet}}."""
    out = {}
    for d in szabalyfajl()["szarmaztatott"]:
        sz = sum(float(k.ertekek.get(m) or 0) for m in d["szamlalo"])
        nv = sum(float(k.ertekek.get(m) or 0) for m in d["nevezo"])
        ertek = sz / nv * d["szorzo"] if nv else None
        keplet = f"({' + '.join(d['szamlalo'])}) / ({' + '.join(d['nevezo'])}) × {d['szorzo']}"
        out[d["id"]] = {"ertek": ertek, "megnevezes": d["megnevezes"], "mertekegyseg": d["mertekegyseg"],
                        "keplet": keplet, "mezok": d["szamlalo"] + d["nevezo"]}
    return out


def _ertek(mid: str, k: Kimenet, szarm: dict) -> tuple[Any, dict]:
    """(érték, leírás) egy kimeneti mezőre vagy származtatott arányra."""
    if mid in szarm:
        s = szarm[mid]
        fajlok = sorted({f for m in s["mezok"] for f in mezo_forras(k, m)["fajlok"]})
        return s["ertek"], {"megnevezes": s["megnevezes"], "mertekegyseg": s["mertekegyseg"],
                            "keplet": s["keplet"], "fajlok": fajlok}
    f = mezok().get(mid, {})
    return k.ertekek.get(mid), {"megnevezes": f.get("megnevezes", mid), "mertekegyseg": f.get("mertekegyseg"),
                                **mezo_forras(k, mid)}


# ------------------------------------------------------------------ cégméret

def cegmeret(k: Kimenet, cegadatok: dict) -> dict:
    """KKV-kategória (2003/361/EK): létszám + (árbevétel VAGY mérlegfőösszeg) a küszöb alatt."""
    cfg = szabalyfajl()["cegmeret"]
    letszam = k.ertekek.get("M01")
    arb = cegadatok.get("netto_arbevetel_mft")
    merleg = cegadatok.get("merlegfoosszeg_mft")
    arb_meur = arb * 1e6 / cfg["eur_huf"] / 1e6 if isinstance(arb, (int, float)) else None
    merleg_meur = merleg * 1e6 / cfg["eur_huf"] / 1e6 if isinstance(merleg, (int, float)) else None
    kat = None
    for c in cfg["kategoriak"]:
        if letszam is None or letszam >= c["letszam_alatt"]:
            continue
        penz = [arb_meur is not None and arb_meur <= c["arbevetel_meur"],
                merleg_meur is not None and merleg_meur <= c["merleg_meur"]]
        if any(penz) or (arb_meur is None and merleg_meur is None):
            kat = c
            break
    return {
        "kategoria": kat["id"] if kat else "nagy",
        "megnevezes": kat["megnevezes"] if kat else "nem KKV",
        "letszam": letszam, "arbevetel_mft": arb, "merlegfoosszeg_mft": merleg,
        "arbevetel_meur": _kerek(arb_meur), "merlegfoosszeg_meur": _kerek(merleg_meur),
        "eur_huf": cfg["eur_huf"], "eur_huf_allapot": cfg["eur_huf_allapot"],
        "forras": f"M01 (létszám); 00_cegadatok.json netto_arbevetel_mft, merlegfoosszeg_mft; {cfg['forras']}",
    }


# ------------------------------------------------------------------ átlagár a számlákból

def atlagar(tetelek: Optional[list[Tetel]], tipus: str, egyseg: str, alfajta: Optional[str] = None) -> Optional[dict]:
    """Σ nettó Ft / Σ mennyiség a számlatételekből (helyesbített eredeti nélkül). None, ha nincs adat."""
    if not tetelek:
        return None
    helyesbitett = {t.helyesbitett_szamlaszam for t in tetelek if t.helyesbitett_szamlaszam}
    ft = menny = 0.0
    fajlok = set()
    for t in tetelek:
        if t.tipus != tipus or t.egyseg != egyseg or t.osszeg_ft is None or t.mennyiseg <= 0:
            continue
        if alfajta and t.alfajta and t.alfajta != alfajta:
            continue
        if tipus == "uzemanyag" and t.alfajta == "nem_uzemanyag":
            continue
        if tipus == "villamos_energia" and t.alfajta not in (None, "halozat"):
            continue
        if t.szamlaszam and t.szamlaszam in helyesbitett:
            continue
        ft += t.osszeg_ft
        menny += t.mennyiseg
        fajlok.add(t.forras.fajl)
    if not menny:
        return None
    return {"ft_per_egyseg": ft / menny, "egyseg": egyseg, "tetelek_ft": ft, "tetelek_mennyiseg": menny,
            "fajlok_szama": len(fajlok), "keplet": f"Σ nettó Ft / Σ {egyseg} ({tipus}{', ' + alfajta if alfajta else ''})"}


# ------------------------------------------------------------------ hatás

def _hatas(h: Optional[dict], k: Kimenet, tetelek: Optional[list[Tetel]]) -> Optional[dict]:
    if not h:
        return None
    tf = tenyezok()["tenyezok"]
    e = k.ertekek
    tipus = h["tipus"]
    if tipus == "kivaltas":
        alap = sum(float(e.get(m) or 0) for m in h["alap"])
        menny = alap * h["alap_szorzo"] * h["arany"]
        tny = tf[h["tenyezo"]]["kgco2e"]
        t_co2 = menny * tny / 1000
        out = {"mennyiseg": _kerek(menny, 1), "egyseg": h["egyseg"], "tco2e": _kerek(t_co2, 2),
               "keplet": f"{' + '.join(h['alap'])} × {h['alap_szorzo']} × {h['arany']} × {tny} kgCO2e / 1000"
                         f" ({TENYEZO_FAJL}: {h['tenyezo']})",
               "feltetelezes": h["feltetelezes"]}
        ar = atlagar(tetelek, h["ar"]["tipus"], h["ar"]["egyseg"]) if h.get("ar") else None
        if ar:
            out["ft"] = round(menny * ar["ft_per_egyseg"])
            out["ft_keplet"] = (f"{_szam(round(menny, 1))} × {_szam(round(ar['ft_per_egyseg'], 2))} Ft/{ar['egyseg']} "
                                f"({ar['keplet']}, {ar['fajlok_szama']} számla)")
        return out
    if tipus == "uzemanyag":
        liter = co2 = ft = 0.0
        reszek, ft_reszek, van_ar = [], [], False
        for mid, nev in h["uzemanyagok"]:
            mwh = float(e.get(mid) or 0)
            if not mwh:
                continue
            l = mwh * 1000 / tf[nev]["kwh"] * h["arany"]
            liter += l
            co2 += l * tf[nev]["kgco2e"] / 1000
            reszek.append(f"{mid} × 1000 / {tf[nev]['kwh']} kWh/l × {h['arany']} × {tf[nev]['kgco2e']} kgCO2e/l")
            ar = atlagar(tetelek, "uzemanyag", "l", nev)
            if ar:
                van_ar = True
                ft += l * ar["ft_per_egyseg"]
                ft_reszek.append(f"{nev}: {_szam(round(ar['ft_per_egyseg'], 2))} Ft/l ({ar['fajlok_szama']} kivonat)")
        out = {"mennyiseg": _kerek(liter, 1), "egyseg": h["egyseg"], "tco2e": _kerek(co2, 2),
               "keplet": " + ".join(reszek) + f" / 1000 ({TENYEZO_FAJL})", "feltetelezes": h["feltetelezes"]}
        if van_ar:
            out["ft"] = round(ft)
            out["ft_keplet"] = "liter × átlagár a kivonatokból: " + "; ".join(ft_reszek)
        return out
    if tipus == "megujulo_arany":
        e08 = float(e.get("E08") or 0)
        if not e08:
            return None
        uj = (float(e.get("E09") or 0) + float(e.get("E01") or 0)) / e08 * 100
        return {"mennyiseg": _kerek(uj, 1), "egyseg": "% (E11 új)", "tco2e": 0.0,
                "keplet": "(E09 + E01) / E08 × 100", "feltetelezes": h["feltetelezes"]}
    if tipus == "hulladek_cel":
        cel = h["cel_szazalek"] / 100 * float(e.get("H01") or 0) - float(e.get("H04") or 0)
        return {"mennyiseg": _kerek(max(cel, 0.0), 3), "egyseg": "t/év újrahasznosításra (R2–R11)",
                "keplet": f"{h['cel_szazalek']} / 100 × H01 − H04", "feltetelezes": h["feltetelezes"]}
    if tipus == "arany_csokkentes":
        m = sum(float(e.get(x) or 0) for x in h["alap"]) * h["arany"]
        return {"mennyiseg": _kerek(m, 3), "egyseg": h["egyseg"],
                "keplet": f"{' + '.join(h['alap'])} × {h['arany']}", "feltetelezes": h["feltetelezes"]}
    if tipus == "kerdoiv":
        return {"egyseg": "kérdőív", "keplet": f"beszállítói kérdőív {h['kerdes']}: nem → igen",
                "kerdoiv": h["kerdes"]}
    return None


# ------------------------------------------------------------------ fő függvény

def javaslatok(k: Kimenet, cegadatok: dict, tetelek: Optional[list[Tetel]] = None) -> dict:
    """{cegmeret, javaslatok[], tamogatasok[]} – determinisztikus sorrend (a szabályfájl sorrendje)."""
    szarm = szarmaztatott(k)
    meret = cegmeret(k, cegadatok)
    tam = tamogatasfajl()["tamogatasok"]
    out = []
    for sz in szabalyfajl()["szabalyok"]:
        kivalto, teljesul = [], True
        for f in sz["feltetelek"]:
            ertek, leiras = _ertek(f["mezo"], k, szarm)
            if ertek is None:
                teljesul = False
                break
            ok = OPS[f["op"]](ertek, f["kuszob"])
            if not ok:
                teljesul = False
                break
            kivalto.append({"mezo": f["mezo"], **leiras,
                            "ertek": _kerek(ertek, 4) if isinstance(ertek, float) else ertek,
                            "feltetel": f"{f['op']} {_szam(f['kuszob'])}"})
        if not teljesul:
            continue
        illo = [t["id"] for t in tam if set(t["cimkek"]) & set(sz["cimkek"]) and meret["kategoria"] in t["meret"]]
        out.append({
            "id": sz["id"], "cim": sz["cim"], "terulet": sz["terulet"],
            "kivalto_adat": kivalto,
            "kuszob_forras": sz.get("forras", "esg/adatok/javaslatok.json (belső küszöb)"),
            "hatas": _hatas(sz.get("hatas"), k, tetelek),
            "tamogatasok": illo,
        })
    hasznalt = {i for j in out for i in j["tamogatasok"]}
    tamogatasok = [{**t, "javaslatok": [j["id"] for j in out if t["id"] in j["tamogatasok"]]}
                   for t in tam if t["id"] in hasznalt]
    return {"cegmeret": meret, "javaslatok": out, "tamogatasok": tamogatasok}


# ------------------------------------------------------------------ jelentés-sorok (HTML / PDF közös)

def jelentes_sorok(k: Kimenet, cegadatok: dict, tetelek: Optional[list[Tetel]] = None) -> dict:
    """Táblázatsorok a jelentés „Fejlesztési javaslatok és támogatások” szakaszához (szöveg cellák)."""
    j = javaslatok(k, cegadatok, tetelek)
    tam = {t["id"]: t for t in j["tamogatasok"]}
    sorok = []
    for x in j["javaslatok"]:
        kiv = "\n".join(
            f"{a['mezo']} = {_szam(a['ertek'])}{' ' + a['mertekegyseg'] if a.get('mertekegyseg') not in (None, '–') else ''}"
            f" ({a['feltetel']})" for a in x["kivalto_adat"])
        h = x.get("hatas") or {}
        hat = []
        if h.get("mennyiseg") is not None:
            hat.append(f"{_szam(h['mennyiseg'])} {h['egyseg']}")
        if h.get("tco2e"):
            hat.append(f"{_szam(h['tco2e'])} tCO2e/év")
        if h.get("ft"):
            hat.append(f"{_szam(h['ft'])} Ft/év")
        if h.get("keplet"):
            hat.append(h["keplet"])
        if h.get("feltetelezes"):
            hat.append(f"feltételezés: {h['feltetelezes']}")
        sorok.append([x["cim"], kiv, "\n".join(hat), "\n".join(tam[t]["nev"] for t in x["tamogatasok"])])
    tsorok = [[t["nev"], t["kiiro"], t["forras_url"], t["allapot"] + (" · kamarai" if t.get("kamarai") else "")]
              for t in j["tamogatasok"]]
    m = j["cegmeret"]
    meret = f"Cégméret: {m['megnevezes']} (M01 = {m['letszam']} fő; {m['forras'].split(';')[-1].strip()})"
    return {"javaslatok": sorok, "tamogatasok": tsorok, "cegmeret": meret}
