"""Anomáliakódok (mezok.json anomalia_kodok) felismerése + magyarázat + kérdések a cégvezetőnek. C szerep.

Csak a katalógusban szereplő kód adható vissza (különben a feltöltést elutasítják).
Az anomália a számot NEM változtatja meg (a módszertan szabálya dönt), csak jelzi a buktatót.
"""
from __future__ import annotations

import statistics
from dataclasses import dataclass, field
from datetime import date

from ..katalogus import anomalia_kodok
from ..models import Forras, Kerdes, Tablazat, Tetel, Valaszok
from .energia import _hiany_idoszakok, kwh, meroallas_potlas, uzemanyag_fajta, valasz_szam, villamos_fajta
from .kozos import (TARGYEV, atnyulik, datum, ervenyes_szamlak, napok, norm, osszesito_sor, oszlop, sor_forras,
                    szam, tablak)
from .munkaero import dolgozok_beolvas, minimalber_alatt

KIUGRO_SZORZO = 2.0
ROVID = {"villamos energia": "villamos", "földgáz": "foldgaz", "távhő": "tavho", "víz": "viz"}   # a medián kétszerese felett / fele alatt


@dataclass
class Talalat:
    kod: str
    leiras: str
    forrasok: list[Forras] = field(default_factory=list)
    kerdes: Kerdes | None = None


def _rendszam(s) -> str:
    return norm(s).upper()


def elemez(tetelek: list[Tetel], tablazatok: list[Tablazat], valaszok: Valaszok | None = None) -> list[Talalat]:
    out: list[Talalat] = []

    # HELYESBITO_SZAMLA
    for t in tetelek:
        if t.helyesbitett_szamlaszam:
            out.append(Talalat("HELYESBITO_SZAMLA",
                               f"{t.szamlaszam or t.forras.fajl} helyesbíti a(z) {t.helyesbitett_szamlaszam} számlát: "
                               f"a helyes mennyiség ({t.mennyiseg:g} {t.egyseg}) számít, az eredeti nem.", [t.forras]))

    # HIANYZO_SZAMLA – időszakos számlasorok lyukai (villamos hálózati, földgáz, távhő, víz)
    sorok = {
        "villamos energia": [t for t in tetelek if t.tipus == "villamos_energia" and villamos_fajta(t) == "halozat"],
        "földgáz": [t for t in tetelek if t.tipus == "foldgaz"],
        "távhő": [t for t in tetelek if t.tipus == "tavho"],
        "víz": [t for t in tetelek if t.tipus == "viz"],
    }
    if not sorok["villamos energia"] and not any(t.tipus == "villamos_energia" for t in tetelek):
        out.append(Talalat("HIANYZO_SZAMLA", "Nincs egyetlen villamosenergia-számla sem, ezért a villamosenergia-"
                           "fogyasztás (E01) 0. Töltse fel a számlákat, vagy erősítse meg, hogy nincs hálózati áram.", [],
                           Kerdes(kulcs="egyeb.villamos_nincs_szamla", tipus="szoveg",
                                  kerdes="Nem találtunk villamosenergia-számlát. Van a cégnek hálózati árama? "
                                         "Ha igen, töltse fel a számlákat.")))
    for nev, lst in sorok.items():
        szamlak = ervenyes_szamlak(lst)
        for elo, kov, tol, ig in _hiany_idoszakok(szamlak):
            if tol.year > TARGYEV or ig.year < TARGYEV:
                continue
            kulcs = f"hianyzo_{ROVID[nev]}_{tol.year}_{tol.month:02d}"
            # ugyanaz a szabály dönt, mint a számolásban (energia.meroallas_potlas, energia.valasz_szam)
            potolhato = (elo >= 0 and kov >= 0
                         and meroallas_potlas(szamlak[elo], szamlak[kov], viz=(nev == "víz")) is not None)
            valaszolt = valasz_szam(valaszok.egyeb if valaszok else None, kulcs, viz=(nev == "víz")) is not None
            leiras = (f"Hiányzik a(z) {nev} számlája: {tol.isoformat()} – {ig.isoformat()}. "
                      + ("A mennyiséget a szomszédos számlák mérőállásaiból pótoltuk." if potolhato
                         else "A mennyiséget a cégvezető válaszából pótoltuk." if valaszolt
                         else "Mérőállásból nem pótolható: adja meg a mennyiséget (kWh, víznél m³) vagy töltse fel a számlát."))
            fr = [szamlak[i].forras for i in (elo, kov) if i >= 0]
            out.append(Talalat("HIANYZO_SZAMLA", leiras, fr,
                               None if potolhato else Kerdes(kulcs=f"egyeb.{kulcs}", tipus="szoveg",
                                      kerdes=f"Hiányzik a(z) {nev} számlája ({tol.isoformat()} – {ig.isoformat()}). "
                                             "Ha megvan, töltse fel; ha nincs, írja be a mennyiséget "
                                             f"({'m³' if nev == 'víz' else 'kWh'}), például: 6500.")))

    # IDOSZAK_ATNYULIK
    for t in tetelek:
        if t.tipus != "uzemanyag" and atnyulik(t):
            out.append(Talalat("IDOSZAK_ATNYULIK",
                               f"{t.forras.fajl}: az elszámolási időszak ({t.idoszak_tol} – {t.idoszak_ig}) átnyúlik a "
                               f"tárgyéven; csak a {TARGYEV}-re eső napok arányos része számít.", [t.forras]))

    # KIUGRO_ERTEK – napi átlagra vetített havi/negyedéves érték (fűtés miatt a gázt és távhőt nem vizsgáljuk)
    for nev in ("villamos energia", "víz"):
        szamlak = [t for t in ervenyes_szamlak(sorok[nev]) if datum(t.idoszak_tol) and datum(t.idoszak_ig)]
        napi = []
        for t in szamlak:
            e = kwh(t) if nev != "víz" else t.mennyiseg
            if e is not None:
                napi.append((e / napok(datum(t.idoszak_tol), datum(t.idoszak_ig)), t))
        if len(napi) >= 4:
            med = statistics.median(v for v, _ in napi)
            for v, t in napi:
                if med > 0 and (v > KIUGRO_SZORZO * med or v < med / KIUGRO_SZORZO):
                    out.append(Talalat("KIUGRO_ERTEK", f"{t.forras.fajl}: szokatlan {nev}-fogyasztás "
                                       f"({v:.1f}/nap, a medián {med:.1f}/nap).", [t.forras]))
    for tb in tablak(tablazatok, "napelem"):
        c_term = oszlop(tb, "megtermelt", "termelés", "termeles")
        c_bet = oszlop(tb, "betáplált", "betaplalt", "hálózatba")
        if not (c_term and c_bet):
            continue
        aranyok = []
        for s in tb.sorok:
            if osszesito_sor(s.ertekek):
                continue
            tv, bv = szam(s.ertekek.get(c_term)), szam(s.ertekek.get(c_bet))
            if tv and bv is not None:
                aranyok.append((bv / tv, s))
        if len(aranyok) >= 4:
            med = statistics.median(a for a, _ in aranyok)
            for a, s in aranyok:
                if med > 0 and (a > KIUGRO_SZORZO * med or a < med / KIUGRO_SZORZO):
                    out.append(Talalat("KIUGRO_ERTEK",
                                       f"Napelem: a hálózatba betáplált arány {a * 100:.0f}% (szokásos {med * 100:.0f}%) "
                                       f"– {s.ertekek.get(tb.fejlec[0])}.", [sor_forras(tb, s.sor)]))

    # SZKENNELT_DOKUMENTUM
    szk = {}
    for t in tetelek:
        if t.szkennelt:
            szk.setdefault(t.forras.fajl, t.forras)
    for f in szk.values():
        out.append(Talalat("SZKENNELT_DOKUMENTUM", f"{f.fajl}: csak képként érhető el, OCR-ral olvastuk – "
                           "érdemes az értékeket ellenőrizni.", [f]))

    # NEM_UZEMANYAG_TETEL
    nem = [t for t in tetelek if t.tipus == "uzemanyag" and uzemanyag_fajta(t) == "nem_uzemanyag"]
    if nem:
        fajtak = sorted({t.termek or "?" for t in nem})
        out.append(Talalat("NEM_UZEMANYAG_TETEL", f"{len(nem)} nem üzemanyag tétel az üzemanyag-kivonatokon "
                           f"({', '.join(fajtak)}) – nem számít bele az energiafelhasználásba.", [t.forras for t in nem]))

    # FLOTTA_VALTOZAS – tankolt rendszám nincs a flottalistán (év közben eladott / új jármű)
    flotta = set()
    for tb in tablak(tablazatok, "flotta"):
        c = oszlop(tb, "rendszám", "rendszam", "azonosító") or (tb.fejlec[0] if tb.fejlec else None)
        if c is None:
            continue
        for s in tb.sorok:
            v = s.ertekek.get(c)
            if v:
                flotta.add(_rendszam(v))
    if flotta:
        ismeretlen: dict[str, list[Tetel]] = {}
        for t in tetelek:
            if t.tipus == "uzemanyag" and t.rendszam and _rendszam(t.rendszam) not in flotta:
                ismeretlen.setdefault(t.rendszam, []).append(t)
        for rsz, lst in sorted(ismeretlen.items()):
            out.append(Talalat("FLOTTA_VALTOZAS", f"{rsz}: {len(lst)} tankolás, de a jármű nincs az év végi "
                               "flottalistán (év közben eladott vagy új). A tankolások beszámítanak.",
                               [t.forras for t in lst[:5]],
                               Kerdes(kulcs=f"egyeb.flotta_{norm(rsz)}", tipus="szoveg",
                                      kerdes=f"A(z) {rsz} jármű tankolt a cégkártyával, de nincs a flottalistán. "
                                             "Mi történt vele (eladták, új, bérelt)?")))
        # új jármű: rajta van a listán, de csak év közben kezdett tankolni (első tárgyévi tankolása > 60 nappal a cégé után)
        napok_rsz: dict[str, list] = {}
        for t in tetelek:
            d = datum(t.datum or t.idoszak_tol) if t.tipus == "uzemanyag" and t.rendszam else None
            if d is not None and d.year == TARGYEV:
                napok_rsz.setdefault(_rendszam(t.rendszam), []).append((d, t))
        if napok_rsz and not ismeretlen:
            elso_ceg = min(min(d for d, _ in v) for v in napok_rsz.values())
            for rsz, v in sorted(napok_rsz.items()):
                d0, t0 = min(v, key=lambda x: x[0])
                if rsz in flotta and (d0 - elso_ceg).days > 60:
                    out.append(Talalat("FLOTTA_VALTOZAS", f"{t0.rendszam}: az első tankolás {d0.isoformat()}, év közben "
                                       "került a flottába (új jármű). A tankolásai beszámítanak.", [t0.forras]))

    # MERTEKEGYSEG_*
    for t in tetelek:
        if t.tipus == "foldgaz" and t.egyseg == "MJ":
            out.append(Talalat("MERTEKEGYSEG_MJ", f"{t.forras.fajl}: a gáz MJ-ban elszámolva (kWh = MJ / 3,6).", [t.forras]))
        if t.tipus == "tavho" and t.egyseg == "GJ":
            out.append(Talalat("MERTEKEGYSEG_GJ", f"{t.forras.fajl}: a távhő GJ-ban (1 GJ = 277,78 kWh).", [t.forras]))
        if t.tipus == "pb_gaz" and t.egyseg == "db":
            out.append(Talalat("MERTEKEGYSEG_DARAB_KG", f"{t.forras.fajl}: PB-gáz darabszámban "
                               f"({t.mennyiseg:g} palack × {t.palack_kg or 11.5:g} kg).", [t.forras]))
        if t.tipus == "hulladek" and t.egyseg == "t":
            out.append(Talalat("MERTEKEGYSEG_TONNA", f"{t.forras.fajl}: hulladék tonnában.", [t.forras]))
    if tablak(tablazatok, "hulladek"):
        from .hulladek import hulladek_sorok  # ugyanaz a tonna-felismerés, mint a számolásban (oszlop, cella, fejléc)
        ton = [h for h in hulladek_sorok([], tablazatok) if h.tonnaban_adott]
        if ton:
            out.append(Talalat("MERTEKEGYSEG_TONNA", f"{ton[0].forras.fajl}: {len(ton)} hulladéktétel tonnában, a többi "
                               "kg-ban – egységesen tonnára váltva.", [h.forras for h in ton[:5]]))

    # MINIMALBER_ALATT
    alatt = minimalber_alatt(dolgozok_beolvas(tablazatok))
    if alatt:
        out.append(Talalat("MINIMALBER_ALATT", f"{len(alatt)} munkavállaló alapbére a minimálbér (arányos) összege "
                           "alatt.", [d.forras for d in alatt]))

    ervenyes = anomalia_kodok()
    return [a for a in out if a.kod in ervenyes]


def felismer(tetelek: list[Tetel], tablazatok: list[Tablazat], valaszok: Valaszok) -> list[str]:
    """A felismert anomáliakódok (rendezve, ismétlés nélkül)."""
    return sorted({a.kod for a in elemez(tetelek, tablazatok, valaszok)})


def kerdesek(tetelek: list[Tetel], tablazatok: list[Tablazat], valaszok: Valaszok) -> list[Kerdes]:
    """Anomáliákból eredő, még megválaszolatlan kérdések (kulcs: egyeb.<azonosito>)."""
    out, latott = [], set()
    for a in elemez(tetelek, tablazatok, valaszok):
        if a.kerdes and a.kerdes.kulcs not in latott:
            kulcs = a.kerdes.kulcs.split(".", 1)[1]
            if kulcs.startswith("hianyzo_"):
                megvalaszolt = valasz_szam(valaszok.egyeb, kulcs, viz=kulcs.startswith("hianyzo_viz_")) is not None
            else:
                megvalaszolt = kulcs in valaszok.egyeb
            if not megvalaszolt:
                out.append(a.kerdes)
            latott.add(a.kerdes.kulcs)
    return out
