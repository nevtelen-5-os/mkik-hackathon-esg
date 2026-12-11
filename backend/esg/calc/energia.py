"""E01–E11 (energia, MWh) és G01–G04 (ÜHG, tCO2e). C szerep.

Szabályok: modszertan.md „Energia” és „Üvegházhatású gázok”; tényezők: katalogus.tenyezok().
- tárgyévre időarányosítás (napok aránya), helyesbítő számla a helyes mennyiséggel (nem összeadva)
- hiányzó hónap pótlása mérőállásból (szomszédos számlák záró/nyitó állása)
- MJ -> kWh: /3,6 ; GJ -> kWh: ×277,78 ; m³ + hőérték -> m³ × MJ/m³ / 3,6 ; PB-palack: db × 11,5 kg
- uzemanyag alfajta=nem_uzemanyag (AdBlue, mosás, ablakmosó...) kihagyva
- G02 helyalapú (a zöldáram nem csökkenti); G04 = G03 / cegadatok.netto_arbevetel_mft
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Optional

from ..katalogus import tenyezok
from ..models import Forras, Tablazat, Tetel, Valaszok
from .gyujto import Gyujto
from .kozos import (EV_ELEJE, EV_VEGE, TARGYEV, datum, ervenyes_szamlak, norm, osszesito_sor, oszlop, sor_forras,
                    szam, tablak, targyev_arany)

NEM_UZEMANYAG_SZAVAK = ("adblue", "mos", "ablakmos", "folyadek", "olaj", "kave", "uditio", "etel", "matrica",
                        "autopalya", "parkol", "hutofolyadek", "fagyallo")


def _t():
    return tenyezok()["tenyezok"]


def _atv():
    return tenyezok()["atvaltasok"]


# ---------- tétel-osztályozás ----------

def uzemanyag_fajta(t: Tetel) -> str:
    """gazolaj | benzin | lpg | nem_uzemanyag – az alfajta, ennek hiányában a termék neve alapján."""
    a = norm(t.alfajta)
    if a in {"gazolaj", "benzin", "lpg", "nemuzemanyag"}:
        return "nem_uzemanyag" if a == "nemuzemanyag" else a
    n = norm(t.termek or t.megjegyzes or "")
    # előbb a konkrét üzemanyagnevek ("gázolaj" tartalmazza az "olaj" szót!), utána a kizárandók
    if "adblue" in n:
        return "nem_uzemanyag"
    if "gazolaj" in n or "diesel" in n or "dizel" in n:
        return "gazolaj"
    if "benzin" in n:
        return "benzin"
    if "lpg" in n or "autogaz" in n or "pbgaz" in n:
        return "lpg"
    if any(s in n for s in NEM_UZEMANYAG_SZAVAK):
        return "nem_uzemanyag"
    if n in {"95", "98", "100"} or n.startswith(("95", "98", "100")):
        return "benzin"
    return "nem_uzemanyag" if t.egyseg != "l" else "gazolaj"


def villamos_fajta(t: Tetel) -> str:
    a = norm(t.alfajta)
    if a in {"napelemsajat", "napelembetaplalt", "napelemtermelt"}:
        return {"napelemsajat": "napelem_sajat", "napelembetaplalt": "napelem_betaplalt",
                "napelemtermelt": "napelem_termelt"}[a]
    return "halozat"


def kwh(t: Tetel) -> Optional[float]:
    """Energiamennyiség kWh-ban az eredeti egységből (közbenső kerekítés nélkül)."""
    m, e = t.mennyiseg, t.egyseg
    if e == "kWh":
        return m
    if e == "MJ":
        return m / _atv()["MJ_per_kWh"]
    if e == "GJ":
        return m * _atv()["kWh_per_GJ"]
    for tm in t.tovabbi_mennyisegek:
        if tm.egyseg == "kWh":
            return tm.mennyiseg
    for tm in t.tovabbi_mennyisegek:
        if tm.egyseg == "MJ":
            return tm.mennyiseg / _atv()["MJ_per_kWh"]
        if tm.egyseg == "GJ":
            return tm.mennyiseg * _atv()["kWh_per_GJ"]
    if e == "m3" and t.hoertek_mj_m3:
        return m * t.hoertek_mj_m3 / _atv()["MJ_per_kWh"]
    return None


# ---------- számlasorok (villamos, gáz, távhő) ----------

@dataclass
class Sor:
    """Egy tárgyévi mennyiség (kWh) a forrásával."""
    kwh: float
    forras: Forras
    keplet: str


@dataclass
class Sorozat:
    sorok: list[Sor] = field(default_factory=list)
    potolt: list[str] = field(default_factory=list)     # leírás a mérőállásból pótolt időszakokról
    hianyzo: list[str] = field(default_factory=list)    # pótolhatatlan hiányok

    @property
    def osszeg(self) -> float:
        return sum(s.kwh for s in self.sorok)


def _hiany_idoszakok(tetelek: list[Tetel]) -> list[tuple[int, int, date, date]]:
    """Időrendbe tett számlák közötti lyukak: (előző index, következő index, lyuk eleje, lyuk vége).
    A tárgyév eleji / végi lyuk is (előző/következő index -1)."""
    ido = sorted(((datum(t.idoszak_tol), datum(t.idoszak_ig), i) for i, t in enumerate(tetelek)
                  if datum(t.idoszak_tol) and datum(t.idoszak_ig)), key=lambda x: x[0])
    out = []
    if not ido:
        return out
    if ido[0][0] > EV_ELEJE:
        out.append((-1, ido[0][2], EV_ELEJE, ido[0][0] - timedelta(days=1)))
    for (t1, i1, a), (t2, i2, b) in zip(((x[0], x[1], x[2]) for x in ido), ((y[0], y[1], y[2]) for y in ido[1:])):
        if t2 > i1 + timedelta(days=1):
            out.append((a, b, i1 + timedelta(days=1), t2 - timedelta(days=1)))
    if ido[-1][1] < EV_VEGE:
        out.append((ido[-1][2], -1, ido[-1][1] + timedelta(days=1), EV_VEGE))
    return out


def sorozat(tetelek: list[Tetel], nev: str) -> Sorozat:
    """Számlák -> tárgyévi kWh sorok; helyesbítés, időarányosítás, mérőállásos pótlás."""
    s = Sorozat()
    szamlak = ervenyes_szamlak(tetelek)
    for t in szamlak:
        e = kwh(t)
        if e is None:
            s.hianyzo.append(f"{t.forras.fajl}: ismeretlen mértékegység ({t.egyseg})")
            continue
        ar = targyev_arany(datum(t.idoszak_tol), datum(t.idoszak_ig))
        if ar == 0:
            continue
        kep = f"{t.mennyiseg:g} {t.egyseg}"
        if t.egyseg != "kWh":
            kep += " → kWh"
        if ar != 1:
            kep += f" × {ar:.6g} (tárgyévre eső napok aránya)"
        s.sorok.append(Sor(e * ar, t.forras, kep))
    # hiányzó időszak pótlása mérőállásból
    for elo, kov, tol, ig in _hiany_idoszakok(szamlak):
        if tol.year > TARGYEV or ig.year < TARGYEV:
            continue
        leiras = f"{nev}: {tol.isoformat()} – {ig.isoformat()}"
        if elo >= 0 and kov >= 0:
            a, b = szamlak[elo], szamlak[kov]
            if a.meroallas_zaro is not None and b.meroallas_nyito is not None:
                kul = b.meroallas_nyito - a.meroallas_zaro
                # a mérőállás egysége a mennyiségével azonos (szerződés); gáznál m³ is lehet -> hőérték
                if a.egyseg == "kWh" and _mero_kwh(a):
                    e = kul
                    kep = f"pótolva mérőállásból: {b.meroallas_nyito:g} − {a.meroallas_zaro:g} kWh"
                else:
                    ho = [x.hoertek_mj_m3 for x in (a, b) if x.hoertek_mj_m3]
                    if ho:
                        h = sum(ho) / len(ho)
                        e = kul * h / _atv()["MJ_per_kWh"]
                        kep = (f"pótolva mérőállásból: ({b.meroallas_nyito:g} − {a.meroallas_zaro:g}) m³ × "
                               f"{h:g} MJ/m³ / 3,6")
                    else:
                        s.hianyzo.append(leiras)
                        continue
                s.sorok.append(Sor(e, Forras(fajl=b.forras.fajl, oldal=b.forras.oldal,
                                             szoveg=f"nyitó mérőállás {b.meroallas_nyito:g}"), kep))
                s.potolt.append(leiras)
                continue
        s.hianyzo.append(leiras)
    return s


def _mero_kwh(t: Tetel) -> bool:
    """A mérőállás kWh-ban van-e (villamos számlán igen; gázszámlán jellemzően m³)."""
    if t.tipus == "villamos_energia":
        return True
    if t.meroallas_nyito is None or t.meroallas_zaro is None:
        return False
    return abs((t.meroallas_zaro - t.meroallas_nyito) - t.mennyiseg) < 1e-6


# ---------- fő számítás ----------

@dataclass
class EnergiaAdat:
    """A számítás köztes eredménye (anomáliákhoz és jelentéshez is)."""
    halozat: Sorozat = field(default_factory=Sorozat)
    gaz: Sorozat = field(default_factory=Sorozat)
    tavho: Sorozat = field(default_factory=Sorozat)
    napelem_kwh: float = 0.0
    napelem_forras: list[Forras] = field(default_factory=list)
    zold_kwh: float = 0.0
    zold_forras: list[Forras] = field(default_factory=list)
    liter: dict = field(default_factory=lambda: {"gazolaj": 0.0, "benzin": 0.0, "lpg": 0.0})
    lpg_kg: float = 0.0
    uz_forras: dict = field(default_factory=lambda: {"gazolaj": [], "benzin": [], "lpg": []})
    kizart: list[Tetel] = field(default_factory=list)


def elokeszit(tetelek: list[Tetel], tablazatok: list[Tablazat]) -> EnergiaAdat:
    d = EnergiaAdat()
    vill = [t for t in tetelek if t.tipus == "villamos_energia"]
    hal = [t for t in vill if villamos_fajta(t) == "halozat"]
    d.halozat = sorozat(hal, "hálózati villamos energia")
    for t in ervenyes_szamlak(hal):
        if t.megujulo_igazolt:
            d.zold_kwh += (kwh(t) or 0.0) * targyev_arany(datum(t.idoszak_tol), datum(t.idoszak_ig))
            d.zold_forras.append(t.forras)
    d.gaz = sorozat([t for t in tetelek if t.tipus == "foldgaz"], "földgáz")
    d.tavho = sorozat([t for t in tetelek if t.tipus == "tavho"], "távhő")

    # napelem: tétel (napelem_sajat) vagy xlsx „helyben felhasznált” oszlop – nem mindkettő
    sajat = [t for t in vill if villamos_fajta(t) == "napelem_sajat"]
    if sajat:
        for t in sajat:
            d.napelem_kwh += (kwh(t) or 0.0) * targyev_arany(datum(t.idoszak_tol), datum(t.idoszak_ig))
            d.napelem_forras.append(t.forras)
    else:
        for tb in tablak(tablazatok, "napelem"):
            c = oszlop(tb, "helyben felhasznált", "helyben", "sajat felhasznalas", "felhasznált")
            if not c:
                continue
            for s in tb.sorok:
                if osszesito_sor(s.ertekek):
                    continue
                v = szam(s.ertekek.get(c))
                if v is not None:
                    d.napelem_kwh += v
                    d.napelem_forras.append(sor_forras(tb, s.sor, f"helyben felhasznált {v:g} kWh"))

    # üzemanyag (tranzakciók és összesítő számlák), tárgyévre szűrve
    for t in tetelek:
        if t.tipus == "uzemanyag":
            f = uzemanyag_fajta(t)
            if f == "nem_uzemanyag":
                d.kizart.append(t)
                continue
            ar = _tetel_arany(t)
            if ar == 0:
                continue
            liter = t.mennyiseg if t.egyseg == "l" else (t.mennyiseg * 1000 if t.egyseg == "m3" else None)
            if f == "lpg" and t.egyseg == "kg":
                d.lpg_kg += t.mennyiseg * ar
                d.uz_forras["lpg"].append(t.forras)
                continue
            if liter is None:
                d.kizart.append(t)
                continue
            d.liter[f] += liter * ar
            d.uz_forras[f].append(t.forras)
        elif t.tipus == "pb_gaz":
            ar = _tetel_arany(t)
            if t.egyseg == "db":
                kg = t.mennyiseg * (t.palack_kg or _atv().get("kg_per_PB_palack_11_5", 11.5))
                d.lpg_kg += kg * ar
            elif t.egyseg == "kg":
                d.lpg_kg += t.mennyiseg * ar
            elif t.egyseg == "t":
                d.lpg_kg += t.mennyiseg * 1000 * ar
            elif t.egyseg == "l":
                d.liter["lpg"] += t.mennyiseg * ar
            else:
                continue
            d.uz_forras["lpg"].append(t.forras)
    return d


def _tetel_arany(t: Tetel) -> float:
    """Tranzakció: a napja számít; számla: időszak szerinti arány."""
    if t.datum:
        n = datum(t.datum)
        if n is not None:
            return 1.0 if n.year == TARGYEV else 0.0
    return targyev_arany(datum(t.idoszak_tol), datum(t.idoszak_ig))


def szamol(g: Gyujto, tetelek: list[Tetel], tablazatok: list[Tablazat], cegadatok: dict,
           valaszok: Valaszok) -> EnergiaAdat:
    d = elokeszit(tetelek, tablazatok)
    T = _t()
    hal_kwh = d.halozat.osszeg
    gaz_kwh = d.gaz.osszeg
    tavho_kwh = d.tavho.osszeg
    gl, bl, ll = d.liter["gazolaj"], d.liter["benzin"], d.liter["lpg"]
    lkg = d.lpg_kg

    e01 = hal_kwh / 1000
    e02 = d.napelem_kwh / 1000
    e03 = gaz_kwh / 1000
    e04 = tavho_kwh / 1000
    e05 = gl * T["gazolaj"]["kwh"] / 1000
    e06 = bl * T["benzin"]["kwh"] / 1000
    e07 = (lkg * T["lpg_kg"]["kwh"] + ll * T["lpg_l"]["kwh"]) / 1000
    e08 = e01 + e02 + e03 + e04 + e05 + e06 + e07
    e09 = e02 + d.zold_kwh / 1000
    e10 = e08 - e09

    def fs(sor: Sorozat) -> list[Forras]:
        return [s.forras for s in sor.sorok]

    pot = lambda s: ("; pótolva: " + ", ".join(s.potolt)) if s.potolt else ""  # noqa: E731
    g.beallit("E01", e01, "Σ hálózati villamos energia (kWh) a számlák szerint, tárgyévre arányosítva, helyesbítéssel "
              "/ 1000" + pot(d.halozat), fs(d.halozat),
              megjegyzes=("Hiányzó időszak: " + "; ".join(d.halozat.hianyzo)) if d.halozat.hianyzo else None)
    g.beallit("E02", e02, "Σ saját napelemes termelés, helyben felhasznált (kWh) / 1000; a betáplált nem számít",
              d.napelem_forras)
    g.beallit("E03", e03, "Σ földgáz elszámolt energia (kWh; MJ / 3,6; m³ × hőérték / 3,6) / 1000" + pot(d.gaz),
              fs(d.gaz), megjegyzes=("Hiányzó időszak: " + "; ".join(d.gaz.hianyzo)) if d.gaz.hianyzo else None)
    g.beallit("E04", e04, "Σ távhő (GJ × 277,78 kWh) / 1000" + pot(d.tavho), fs(d.tavho))
    g.beallit("E05", e05, f"Σ gázolaj {gl:g} l × {T['gazolaj']['kwh']:g} kWh/l / 1000 (AdBlue, mosás stb. nélkül)",
              d.uz_forras["gazolaj"])
    g.beallit("E06", e06, f"Σ benzin {bl:g} l × {T['benzin']['kwh']:g} kWh/l / 1000", d.uz_forras["benzin"])
    g.beallit("E07", e07, f"(PB-gáz {lkg:g} kg × {T['lpg_kg']['kwh']:g} kWh/kg + LPG {ll:g} l × "
              f"{T['lpg_l']['kwh']:g} kWh/l) / 1000; palack = db × 11,5 kg", d.uz_forras["lpg"])
    g.beallit("E08", e08, "E01 + E02 + E03 + E04 + E05 + E06 + E07")
    g.beallit("E09", e09, "E02 + származási garanciával igazolt megújuló vásárolt villamos energia",
              d.napelem_forras + d.zold_forras)
    g.beallit("E10", e10, "E08 − E09")
    g.beallit("E11", (e09 / e08 * 100) if e08 else 0.0, "E09 / E08 × 100")

    g01 = (gaz_kwh * T["foldgaz"]["kgco2e"] + gl * T["gazolaj"]["kgco2e"] + bl * T["benzin"]["kgco2e"]
           + lkg * T["lpg_kg"]["kgco2e"] + ll * T["lpg_l"]["kgco2e"]) / 1000
    g02 = (hal_kwh * T["villamos_halozat"]["kgco2e"] + tavho_kwh * T["tavho"]["kgco2e"]) / 1000
    g.beallit("G01", g01, f"(földgáz kWh × {T['foldgaz']['kgco2e']:g} + gázolaj l × {T['gazolaj']['kgco2e']:g} + "
              f"benzin l × {T['benzin']['kgco2e']:g} + PB kg × {T['lpg_kg']['kgco2e']:g} + LPG l × "
              f"{T['lpg_l']['kgco2e']:g}) / 1000", fs(d.gaz) + d.uz_forras["gazolaj"][:1] + d.uz_forras["benzin"][:1])
    g.beallit("G02", g02, f"helyalapú: (hálózati kWh × {T['villamos_halozat']['kgco2e']:g} + távhő kWh × "
              f"{T['tavho']['kgco2e']:g}) / 1000 (zöldáram nem csökkenti)", fs(d.halozat) + fs(d.tavho))
    g03 = g01 + g02
    g.beallit("G03", g03, "G01 + G02")
    arbevetel = szam(cegadatok.get("netto_arbevetel_mft"))
    g.beallit("G04", (g03 / arbevetel) if arbevetel else 0.0, "G03 / nettó árbevétel (millió Ft)",
              [Forras(fajl="00_cegadatok.json", szoveg=f"netto_arbevetel_mft = {arbevetel}")])
    return d
