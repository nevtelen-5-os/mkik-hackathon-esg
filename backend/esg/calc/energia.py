"""E01–E11 (energia, MWh) és G01–G04 (ÜHG, tCO2e). C szerep.

Szabályok: modszertan.md „Energia” és „Üvegházhatású gázok”; tényezők: katalogus.tenyezok().
- tárgyévre időarányosítás (napok aránya), helyesbítő számla a helyes mennyiséggel (nem összeadva)
- hiányzó hónap pótlása mérőállásból (szomszédos számlák záró/nyitó állása)
- MJ -> kWh: /3,6 ; GJ -> kWh: ×277,78 ; m³ + hőérték -> m³ × MJ/m³ / 3,6 ; PB-palack: db × 11,5 kg
- uzemanyag alfajta=nem_uzemanyag (AdBlue, mosás, ablakmosó...) kihagyva
- G02 helyalapú (a zöldáram nem csökkenti); G04 = G03 / cegadatok.netto_arbevetel_mft
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Optional

from ..katalogus import tenyezok
from ..models import Forras, Tablazat, Tetel, Valaszok
from .gyujto import Gyujto
from .kozos import (EV_ELEJE, egyedi, EV_VEGE, TARGYEV, datum, ervenyes_szamlak, norm, osszesito_sor, oszlop, sor_forras,
                    szam, szamlaszam_kulcs, tablak, targyev_arany)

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
    # márkanevek (EVO 95, V-Power 100, Super 95 E10): csak a kizárandó tételek után, hogy pl. a „levonás” ne legyen benzin
    if re.search(r"(95|98|100|e10|super|vpower|ultimate|excellium|evo)", n):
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
    megujulo: float = 0.0  # származási garanciával igazolt hányad (0..1), csak hálózati villamosnál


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


def megujulo_arany(t: Tetel) -> float:
    """A számla igazoltan megújuló hányada (0..1). Ha a garancia csak a mennyiség egy részére szól, B a mondatot
    a megjegyzésbe teszi ("A vételezett villamos energia 50%-a megújuló..."); különben igazolt = 1, nem igazolt = 0."""
    if not t.megujulo_igazolt:
        return 0.0
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*%-a\s+megújuló", " ".join(x for x in (t.megjegyzes, t.forras.szoveg) if x)[:500])
    return min(max(float(m.group(1).replace(",", ".")) / 100, 0.0), 1.0) if m else 1.0


def sorozat(tetelek: list[Tetel], nev: str, rovid: str = "", egyeb: Optional[dict] = None) -> Sorozat:
    """Számlák -> tárgyévi kWh sorok; helyesbítés, időarányosítás, mérőállásos pótlás."""
    s = Sorozat()
    szamlak = ervenyes_szamlak(tetelek)
    szam_szerint = {szamlaszam_kulcs(t.szamlaszam): t for t in tetelek if t.szamlaszam}

    def zold(t: Tetel) -> float:  # a helyesbítő (garancia-szöveg nélkül) az eredeti számla hányadát örökli
        latott = set()
        while not megujulo_arany(t) and t.helyesbitett_szamlaszam:
            k = szamlaszam_kulcs(t.helyesbitett_szamlaszam)
            if k in latott or k not in szam_szerint:
                break
            latott.add(k)
            t = szam_szerint[k]
        return megujulo_arany(t)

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
        s.sorok.append(Sor(e * ar, t.forras, kep, zold(t)))
    # hiányzó időszak pótlása: 1. mérőállásból (szomszédos számlák), 2. a cégvezető számmal adott válaszából
    for elo, kov, tol, ig in _hiany_idoszakok(szamlak):
        if tol.year > TARGYEV or ig.year < TARGYEV:
            continue
        leiras = f"{nev}: {tol.isoformat()} – {ig.isoformat()}"
        ar = targyev_arany(tol, ig)
        p = meroallas_potlas(szamlak[elo], szamlak[kov]) if elo >= 0 and kov >= 0 else None
        if p is not None:
            e, kep = p
            b = szamlak[kov]
            fr = Forras(fajl=b.forras.fajl, oldal=b.forras.oldal, szoveg=f"nyitó mérőállás {b.meroallas_nyito:g}")
        else:
            v = valasz_szam(egyeb, hianyzo_kulcs(rovid, tol)) if rovid else None
            if v is None:
                s.hianyzo.append(leiras)
                continue
            e, kep = v, f"pótolva a cégvezető válaszából: {v:g} kWh"
            fr = Forras(fajl="cégvezetői válasz", szoveg=f"egyeb.{hianyzo_kulcs(rovid, tol)}")
        if ar != 1:
            kep += f" × {ar:.6g} (tárgyévre eső napok aránya)"
        szomszed = [zold(szamlak[i]) for i in (elo, kov) if i >= 0]
        s.sorok.append(Sor(e * ar, fr, kep, min(szomszed) if szomszed and fr.fajl != "cégvezetői válasz" else 0.0))
        s.potolt.append(leiras)
    return s


def hianyzo_kulcs(rovid: str, tol: date) -> str:
    """A hiányzó számla kérdésének kulcsa (Valaszok.egyeb): pl. hianyzo_villamos_2025_05."""
    return f"hianyzo_{rovid}_{tol.year}_{tol.month:02d}"


def valasz_szam(egyeb: Optional[dict], kulcs: str, viz: bool = False) -> Optional[float]:
    """A cégvezető válasza számként (pl. '6500', '6 500 kWh'); szöveges válasznál None."""
    if not egyeb or kulcs not in egyeb:
        return None
    v = egyeb[kulcs]
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        x = szam(v)
        return x if x is not None and 0 <= x <= 1e12 else None
    if len(str(v)) > 64:  # számválasz ennél sosem hosszabb; a hosszú szöveg a regexet lassítaná
        return None
    m = re.fullmatch(r"\s*([\d\s  .,]+?)\s*(kwh|mwh|mj|gj|m3|m³)?\s*", str(v), re.I)
    x = szam(m.group(1)) if m else None
    if x is None or x < 0 or not math.isfinite(x) or x > 1e12:
        return None
    e = (m.group(2) or "").lower()
    if e in ("m3", "m³"):
        return x if viz else None  # gáznál m³ hőérték nélkül nem váltható kWh-ra: inkább kérdés marad
    return {"mwh": x * 1000, "mj": x / _atv()["MJ_per_kWh"], "gj": x * _atv()["kWh_per_GJ"]}.get(e, x)


def meroallas_potlas(a: Tetel, b: Tetel, viz: bool = False) -> Optional[tuple[float, str]]:
    """Két szomszédos számla közti lyuk mennyisége: b nyitó − a záró mérőállás (kWh, vagy m³ × hőérték / 3,6).

    None, ha nincs mérőállás, ha a különbség nem pozitív (mérőcsere, elírás), vagy ha gáznál m³-es
    mérőálláshoz nincs hőérték. Víznél (viz=True) m³-t ad vissza."""
    if a.meroallas_zaro is None or b.meroallas_nyito is None:
        return None
    kul = b.meroallas_nyito - a.meroallas_zaro
    if kul <= 0:
        return None
    if viz:
        return kul, f"pótolva mérőállásból: {b.meroallas_nyito:g} − {a.meroallas_zaro:g} m³"
    if a.egyseg == "kWh" and _mero_kwh(a):
        return kul, f"pótolva mérőállásból: {b.meroallas_nyito:g} − {a.meroallas_zaro:g} kWh"
    if a.egyseg in ("MJ", "GJ") and _mero_kwh(a):
        # a mérőállás a számla egységében (MJ-os gáz, GJ-os távhő): ugyanúgy váltjuk kWh-ra, mint a mennyiséget
        e = kul / _atv()["MJ_per_kWh"] if a.egyseg == "MJ" else kul * _atv()["kWh_per_GJ"]
        return e, f"pótolva mérőállásból: ({b.meroallas_nyito:g} − {a.meroallas_zaro:g}) {a.egyseg} → kWh"
    ho = [x.hoertek_mj_m3 for x in (a, b) if x.hoertek_mj_m3]
    if ho:
        h = sum(ho) / len(ho)
        return (kul * h / _atv()["MJ_per_kWh"],
                f"pótolva mérőállásból: ({b.meroallas_nyito:g} − {a.meroallas_zaro:g}) m³ × {h:g} MJ/m³ / 3,6")
    return None


def _mero_kwh(t: Tetel) -> bool:
    """A mérőállás kWh-ban van-e (villamos számlán igen; gázszámlán jellemzően m³)."""
    if t.tipus == "villamos_energia":
        return True
    if t.meroallas_nyito is None or t.meroallas_zaro is None:
        return False
    return abs((t.meroallas_zaro - t.meroallas_nyito) - t.mennyiseg) <= 0.5  # egészre kerekített mérőállás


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


def elokeszit(tetelek: list[Tetel], tablazatok: list[Tablazat], egyeb: Optional[dict] = None) -> EnergiaAdat:
    d = EnergiaAdat()
    vill = [t for t in tetelek if t.tipus == "villamos_energia"]
    hal = [t for t in vill if villamos_fajta(t) == "halozat"]
    d.halozat = sorozat(hal, "hálózati villamos energia", "villamos", egyeb)
    for s in d.halozat.sorok:  # számlánként a garanciával igazolt hányad; helyesbítő és pótolt időszak is
        if s.megujulo:
            d.zold_kwh += s.kwh * s.megujulo
            d.zold_forras.append(s.forras)
    d.gaz = sorozat([t for t in tetelek if t.tipus == "foldgaz"], "földgáz", "foldgaz", egyeb)
    d.tavho = sorozat([t for t in tetelek if t.tipus == "tavho"], "távhő", "tavho", egyeb)

    # napelem: tétel (napelem_sajat) vagy xlsx „helyben felhasznált” oszlop – nem mindkettő
    sajat = [t for t in vill if villamos_fajta(t) == "napelem_sajat"]
    if sajat:
        for t in sajat:
            d.napelem_kwh += (kwh(t) or 0.0) * targyev_arany(datum(t.idoszak_tol), datum(t.idoszak_ig))
            d.napelem_forras.append(t.forras)
    else:
        for tb in tablak(tablazatok, "napelem"):
            c = oszlop(tb, "helyben felhasznált", "helyben", "sajat felhasznalas", "felhasznált")
            c_t = None if c else oszlop(tb, "termelt", "termelés", "termeles")
            c_b = None if c else oszlop(tb, "betáplált", "betaplalt", "hálózatba", "halozatba")
            if not (c or (c_t and c_b)):
                continue
            def ertek(sor, h):  # MWh-s fejlécnél × 1000
                v = szam(sor.ertekek.get(h))
                return None if v is None else v * (1000 if "mwh" in norm(h) else 1)
            for s in tb.sorok:
                if osszesito_sor(s.ertekek):
                    continue
                if c:
                    v = ertek(s, c)
                    szoveg = f"helyben felhasznált {v:g} kWh" if v is not None else ""
                else:  # nincs „helyben felhasznált” oszlop: termelt − betáplált
                    te, be = ertek(s, c_t), ertek(s, c_b)
                    v = None if te is None else max(te - (be or 0.0), 0.0)
                    szoveg = f"termelt {te:g} − betáplált {be or 0:g} kWh" if te is not None else ""
                if v is not None:
                    d.napelem_kwh += v
                    d.napelem_forras.append(sor_forras(tb, s.sor, szoveg))
        if not d.napelem_forras:  # tételből: termelt − betáplált, ha nincs napelem_sajat
            ter = [t for t in vill if villamos_fajta(t) == "napelem_termelt"]
            bet = [t for t in vill if villamos_fajta(t) == "napelem_betaplalt"]
            if ter:
                ossz = lambda ls: sum((kwh(t) or 0.0) * targyev_arany(datum(t.idoszak_tol), datum(t.idoszak_ig)) for t in ls)
                d.napelem_kwh = max(ossz(ter) - ossz(bet), 0.0)
                d.napelem_forras += [t.forras for t in ter + bet]

    # üzemanyag (tranzakciók és összesítő számlák), tárgyévre szűrve
    for t in egyedi(tetelek):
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
    d = elokeszit(tetelek, tablazatok, valaszok.egyeb if valaszok else None)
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
