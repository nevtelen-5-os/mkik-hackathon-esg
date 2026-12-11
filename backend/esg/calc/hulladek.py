"""V01 (víz, m³) és H01–H07 (hulladék, t). C szerep.

- V01: Σ viz tételek m3 (tárgyévre napok arányában; helyesbítő számla a helyes mennyiséggel)
- hulladék: tablazatok kategoria='hulladek'; kg -> t (/1000); veszélyes = HAK-kód '*'-gal
- H04: R2–R11, H05: R1, H06: D kódok; H07 = H04 / H01 × 100
"""
from __future__ import annotations

import re

from ..models import Tablazat, Tetel
from .gyujto import Gyujto
from .kozos import (TARGYEV, datum, ervenyes_szamlak, osszesito_sor, oszlop, sor_forras, szam, tablak,
                    targyev_arany, norm)


def viz_m3(t: Tetel) -> float:
    m = t.mennyiseg
    if t.egyseg == "m3":
        return m
    if t.egyseg == "l":
        return m / 1000
    for tm in t.tovabbi_mennyisegek:
        if tm.egyseg == "m3":
            return tm.mennyiseg
    return m


def szamol(g: Gyujto, tetelek: list[Tetel], tablazatok: list[Tablazat], valaszok=None) -> None:
    _viz(g, tetelek, valaszok.egyeb if valaszok else None)
    _hulladek(g, tetelek, tablazatok)


def _viz(g: Gyujto, tetelek: list[Tetel], egyeb: dict | None = None) -> None:
    viz = ervenyes_szamlak([t for t in tetelek if t.tipus == "viz"])
    if not viz:
        return
    from .energia import _hiany_idoszakok, hianyzo_kulcs, meroallas_potlas, valasz_szam
    ossz = 0.0
    forrasok = [t.forras for t in viz]
    for t in viz:
        ossz += viz_m3(t) * targyev_arany(datum(t.idoszak_tol), datum(t.idoszak_ig))
    # hiányzó negyedév: szomszédos számlák mérőállásából, különben a cégvezető számmal adott válaszából
    potolt = []
    for elo, kov, tol, ig in _hiany_idoszakok(viz):
        if tol.year > TARGYEV or ig.year < TARGYEV:
            continue
        p = meroallas_potlas(viz[elo], viz[kov], viz=True) if elo >= 0 and kov >= 0 else None
        m3 = p[0] if p else valasz_szam(egyeb, hianyzo_kulcs("viz", tol), viz=True)
        if m3 is not None:
            ossz += m3 * targyev_arany(tol, ig)
            potolt.append(f"{tol.isoformat()} – {ig.isoformat()}")
    kep = "Σ víziközmű-számlák vízfogyasztása (m³), tárgyévre napok arányában"
    if potolt:
        kep += "; pótolva: " + ", ".join(potolt)
    g.beallit("V01", int(_kerekit(ossz)), kep, forrasok)


def _kerekit(x: float) -> int:
    # egész mezőhöz: fél felfelé (csak a végeredményen)
    return int(x + 0.5) if x >= 0 else -int(-x + 0.5)


KEZELES = re.compile(r"\b([RD])\s*0?(\d{1,2})\b", re.I)


def _kezeles_kod(v) -> tuple[str, int] | None:
    m = KEZELES.search(str(v or ""))
    if not m:
        return None
    return m.group(1).upper(), int(m.group(2))


def _hulladek(g: Gyujto, tetelek: list[Tetel], tablazatok: list[Tablazat]) -> None:
    ossz = veszelyes = ujra = energ = artalm = 0.0
    f_ossz, f_vesz, f_ujra, f_energ, f_art = [], [], [], [], []
    van = False
    for t in tablak(tablazatok, "hulladek"):
        c_menny = oszlop(t, "mennyiség", "mennyiseg", "tömeg")
        c_egys = oszlop(t, "mértékegység", "mertekegyseg", "egység")
        c_kod = oszlop(t, "hulladékkód", "hak", "ewc", "kód", kizar=("kezel",))
        c_vesz = oszlop(t, "veszélyes", "veszelyes")
        c_kez = oszlop(t, "kezelési kód", "kezelesi kod", "r/d", "kezelés kód")
        c_dat = oszlop(t, "dátum", "datum", "átadás")
        if not c_menny:
            continue
        van = True
        for s in t.sorok:
            e = s.ertekek
            if osszesito_sor(e):
                continue
            m = szam(e.get(c_menny))
            if m is None:
                continue
            d = datum(e.get(c_dat)) if c_dat else None
            if d is not None and d.year != TARGYEV:
                continue
            egys = norm(e.get(c_egys)) if c_egys else "kg"
            tonna = m / 1000 if egys in {"kg", "kilogramm", ""} else (m if egys in {"t", "tonna"} else m / 1000)
            kod = str(e.get(c_kod) or "") if c_kod else ""
            vesz = "*" in kod if kod else (norm(e.get(c_vesz)) == "igen" if c_vesz else False)
            f = sor_forras(t, s.sor, f"{kod} {e.get(c_menny)} {e.get(c_egys) or ''}".strip())
            ossz += tonna
            f_ossz.append(f)
            if vesz:
                veszelyes += tonna
                f_vesz.append(f)
            kk = _kezeles_kod(e.get(c_kez)) if c_kez else None
            if kk:
                betu, sz = kk
                if betu == "R" and sz == 1:
                    energ += tonna
                    f_energ.append(f)
                elif betu == "R" and 2 <= sz <= 11:
                    ujra += tonna
                    f_ujra.append(f)
                elif betu == "D":
                    artalm += tonna
                    f_art.append(f)
    if not van:
        return
    g.beallit("H01", ossz, "Σ átadott hulladék (t); kg / 1000", f_ossz)
    g.beallit("H02", veszelyes, "Σ veszélyes hulladék (HAK-kód csillaggal, *)", f_vesz)
    g.beallit("H03", ossz - veszelyes, "H01 − H02", f_ossz)
    g.beallit("H04", ujra, "Σ újrahasznosításra átadott (R2–R11)", f_ujra)
    g.beallit("H05", energ, "Σ energetikai hasznosításra átadott (R1)", f_energ)
    g.beallit("H06", artalm, "Σ ártalmatlanított (D kódok)", f_art)
    g.beallit("H07", (ujra / ossz * 100) if ossz else 0.0, "H04 / H01 × 100", f_ujra)
