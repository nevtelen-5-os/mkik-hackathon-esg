"""M01–M10, S01–S04, J01–J06 (munkaerő). C szerep.

Bemenet: tablazatok kategoria in {'hr_munkavallalok', 'hr_ledolgozott_orak', 'munkabaleset'}.
- létszám: 2025.12.31-én munkaviszonyban (belépés <= 12.31 és (nincs kilépés vagy kilépés >= 12.31))
- nyitó létszám: 2025.01.01-én munkaviszonyban (belépés <= 01.01 és (nincs kilépés vagy kilépés >= 01.01))
- fluktuáció = 2025-ben kilépők / ((nyitó + záró) / 2) × 100
- baleset: munkaképtelenség >= 1 nap ('csak elsősegély' nem); S04 = S01 / S03 × 1 000 000
- J01: alapbér >= 290 800 × heti óra / 40 ; J02 órabér = alapbér / (heti óra × 52 / 12)
- J03: kollektív szerződés hatálya alá tartozók aránya az év végi állományban
- J04–J06: képzési órák átlaga az év végi állományon, nemenként
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Optional

from ..models import Forras, Tablazat
from .gyujto import Gyujto
from .kozos import EV_ELEJE, EV_VEGE, TARGYEV, datum, igen, norm, osszesito_sor, oszlop, sor_forras, szam, tablak

MINIMALBER_2025 = 290_800


@dataclass
class Dolgozo:
    nem: str                    # "ferfi" | "no" | ""
    belepes: Optional[date]
    kilepes: Optional[date]
    hatarozatlan: Optional[bool]
    heti_ora: Optional[float]
    alapber: Optional[float]
    kepzes: Optional[float]
    kollektiv: bool
    forras: Forras
    torzsszam: str = ""

    def aktiv(self, nap: date) -> bool:
        if self.belepes is not None and self.belepes > nap:
            return False
        return self.kilepes is None or self.kilepes >= nap

    @property
    def orabér(self) -> Optional[float]:
        if not self.alapber or not self.heti_ora:
            return None
        return self.alapber / (self.heti_ora * 52 / 12)


@dataclass
class HrAdat:
    dolgozok: list[Dolgozo] = field(default_factory=list)
    forrasok: list[Forras] = field(default_factory=list)


def _nem(v) -> str:
    n = norm(v)
    if n in {"ferfi", "f", "m", "male", "man", "ferfiak", "ffi", "fi", "1"}:
        return "ferfi"
    if n in {"no", "n", "female", "woman", "nok", "noi", "2"}:
        return "no"
    return n


def dolgozok_beolvas(tablazatok: list[Tablazat]) -> HrAdat:
    hr = HrAdat()
    for t in tablak(tablazatok, "hr_munkavallalok"):
        c_nem = oszlop(t, "Nem")
        # a 'Nem' oszlop pontos egyezéssel (a 'Nem' szó más fejlécekben is előfordulhat)
        for h in t.fejlec:
            if norm(h) in {"nem", "neme"}:
                c_nem = h
        c_be = oszlop(t, "belépés", "belepes", "munkaviszony kezdete", "jogviszony kezdete", "munkába lépés", "kezdete",
                      kizar=("oka",))
        c_ki = oszlop(t, "kilépés", "kilepes", "munkaviszony vége", "jogviszony vége", "megszűnés", kizar=("oka", "mod"))
        c_szerz = oszlop(t, "munkaszerződés", "szerződés típusa", "szerzodes", kizar=("kollektív",))
        c_heti = oszlop(t, "heti munkaóra", "heti óra", "heti", "óra/hét", "munkaidő", "munkaido")
        napi = 5.0 if c_heti and "napi" in norm(c_heti) else 1.0        # napi munkaidő -> heti (5 nap)
        c_ber = oszlop(t, "alapbér", "alapber", "bruttó bér", "ber")
        ezer = 1000.0 if c_ber and ("ezer" in norm(c_ber) or "eft" in norm(c_ber)) else 1.0  # "Alapbér (ezer Ft)"
        c_kepz = oszlop(t, "képzés", "kepzes", "tréning")
        c_koll = oszlop(t, "kollektív", "kollektiv")
        c_tsz = oszlop(t, "törzsszám", "azonosító")
        if not (c_nem or c_be):
            continue
        hr.forrasok.append(Forras(fajl=t.fajl, lap=t.lap))
        for s in t.sorok:
            e = s.ertekek
            if osszesito_sor(e):
                continue
            nem = _nem(e.get(c_nem)) if c_nem else ""
            if nem not in {"ferfi", "no"}:
                # ismeretlen nem: a létszámban benne marad, ha valódi dolgozósor (van belépés vagy törzsszám)
                if not ((c_be and datum(e.get(c_be))) or (c_tsz and e.get(c_tsz))):
                    continue
                nem = ""
            szerz = norm(e.get(c_szerz)) if c_szerz else ""
            hr.dolgozok.append(Dolgozo(
                nem=nem,
                belepes=datum(e.get(c_be)) if c_be else None,
                kilepes=datum(e.get(c_ki)) if c_ki else None,
                hatarozatlan=(None if not szerz else szerz.startswith("hatarozatlan")),
                heti_ora=(h * napi if (h := szam(e.get(c_heti)) if c_heti else None) is not None else None),
                alapber=(b * ezer if (b := szam(e.get(c_ber)) if c_ber else None) is not None else None),
                kepzes=szam(e.get(c_kepz)) if c_kepz else None,
                kollektiv=igen(e.get(c_koll)) if c_koll else False,
                forras=sor_forras(t, s.sor),
                torzsszam=str(e.get(c_tsz) or "") if c_tsz else "",
            ))
    return hr


def minimalber_alatt(hr: HrAdat) -> list[Dolgozo]:
    zaro = [d for d in hr.dolgozok if d.aktiv(EV_VEGE)]
    return [d for d in zaro if d.alapber is not None and d.heti_ora
            and d.alapber < MINIMALBER_2025 * d.heti_ora / 40]


def szamol(g: Gyujto, tablazatok: list[Tablazat]) -> None:
    _letszam(g, tablazatok)
    _balesetek(g, tablazatok)


def _letszam(g: Gyujto, tablazatok: list[Tablazat]) -> None:
    hr = dolgozok_beolvas(tablazatok)
    if not hr.dolgozok:
        return
    zaro = [d for d in hr.dolgozok if d.aktiv(EV_VEGE)]
    nyito = [d for d in hr.dolgozok if d.aktiv(EV_ELEJE)]
    kilepok = [d for d in hr.dolgozok if d.kilepes is not None and d.kilepes.year == TARGYEV and d.kilepes < EV_VEGE]
    ferfi = [d for d in zaro if d.nem == "ferfi"]
    no = [d for d in zaro if d.nem == "no"]
    src = hr.forrasok
    zf = [d.forras for d in zaro]

    g.beallit("M01", len(zaro), "létszám 2025.12.31-én (belépés ≤ 12.31, kilépés nincs vagy ≥ 12.31)", zf or src)
    g.beallit("M02", len(ferfi), "év végi állomány, nem = férfi", [d.forras for d in ferfi] or src)
    g.beallit("M03", len(no), "év végi állomány, nem = nő", [d.forras for d in no] or src)
    g.beallit("M04", (len(no) / len(zaro) * 100) if zaro else 0.0, "M03 / M01 × 100", src)
    hat = [d for d in zaro if d.hatarozatlan is True]
    hatt = [d for d in zaro if d.hatarozatlan is False]
    g.beallit("M05", len(hat), "év végi állomány, határozatlan idejű szerződés", [d.forras for d in hat] or src)
    g.beallit("M06", len(hatt), "év végi állomány, határozott idejű szerződés", [d.forras for d in hatt] or src)
    teljes = [d for d in zaro if d.heti_ora is not None and d.heti_ora >= 40]
    resz = [d for d in zaro if d.heti_ora is not None and d.heti_ora < 40]
    g.beallit("M07", len(teljes), "év végi állomány, heti munkaóra ≥ 40", [d.forras for d in teljes] or src)
    g.beallit("M08", len(resz), "év végi állomány, heti munkaóra < 40", [d.forras for d in resz] or src)
    g.beallit("M09", len(kilepok), "2025-ben kilépők (kilépés dátuma 2025-ben)", [d.forras for d in kilepok] or src)
    atlag = (len(nyito) + len(zaro)) / 2
    g.beallit("M10", (len(kilepok) / atlag * 100) if atlag else 0.0,
              f"M09 / ((nyitó {len(nyito)} + záró {len(zaro)}) / 2) × 100", src)

    # J01 minimálbér
    alatt = minimalber_alatt(hr)
    g.beallit("J01", not alatt, f"minden év végi dolgozó alapbére ≥ {MINIMALBER_2025} × heti óra / 40",
              [d.forras for d in alatt] or src,
              megjegyzes=("Minimálbér alatt: " + ", ".join(d.torzsszam or str(d.forras.sor) for d in alatt)) if alatt else None)
    # J02 bérszakadék órabérből
    fo = [d.orabér for d in ferfi if d.orabér is not None]
    no_o = [d.orabér for d in no if d.orabér is not None]
    if fo and no_o and sum(fo) > 0:
        fa, na = sum(fo) / len(fo), sum(no_o) / len(no_o)
        g.beallit("J02", (fa - na) / fa * 100,
                  "(férfi átlagos órabér − női átlagos órabér) / férfi átlagos órabér × 100; órabér = havi alapbér / (heti óra × 52 / 12)",
                  src)
    else:
        g.beallit("J02", 0.0, "nincs mindkét nemből év végi dolgozó", src)
    # J03 kollektív szerződés lefedettsége
    koll = [d for d in zaro if d.kollektiv]
    g.beallit("J03", (len(koll) / len(zaro) * 100) if zaro else 0.0,
              "kollektív szerződés hatálya alá tartozók / M01 × 100", [d.forras for d in koll] or src)
    # J04–J06 képzési órák
    def atl(lst):
        v = [d.kepzes or 0.0 for d in lst]
        return sum(v) / len(v) if v else 0.0
    g.beallit("J04", atl(ferfi), "Σ képzési óra (év végi férfi állomány) / M02", src)
    g.beallit("J05", atl(no), "Σ képzési óra (év végi női állomány) / M03", src)
    g.beallit("J06", atl(zaro), "Σ képzési óra (év végi állomány) / M01", src)


def _balesetek(g: Gyujto, tablazatok: list[Tablazat]) -> None:
    # S03 ledolgozott órák
    orak, ora_forras = 0.0, []
    for t in tablak(tablazatok, "hr_ledolgozott_orak"):
        c = oszlop(t, "ledolgozott", "óra", "ora")
        if not c:
            continue
        for s in t.sorok:
            if osszesito_sor(s.ertekek):
                continue
            v = szam(s.ertekek.get(c))
            if v is not None:
                orak += v
                ora_forras.append(sor_forras(t, s.sor))
    if ora_forras:
        g.beallit("S03", int(round(orak)), "Σ havi ledolgozott órák", ora_forras)

    eset, halalos, bf = 0, 0, []
    vannak = False
    for t in tablak(tablazatok, "munkabaleset"):
        vannak = True
        c_nap = oszlop(t, "munkaképtelenség", "munkakeptelenseg", "keresőképtelen", "kiesett nap", "kieső nap", "nap",
                       kizar=("napja", "datum", "idopont"))
        c_hal = oszlop(t, "halálos", "halalos")
        c_kim = None if c_hal else oszlop(t, "kimenetel", "súlyosság", "sulyossag")
        c_leir = oszlop(t, "leírás", "leiras", "megnevezés")
        c_dat = oszlop(t, "dátum", "datum", "napja", "időpont", "idopont")
        for s in t.sorok:
            e = s.ertekek
            if osszesito_sor(e):
                continue
            d = datum(e.get(c_dat)) if c_dat else None
            if d is not None and d.year != TARGYEV:   # csak a tárgyévi baleset
                continue
            nap = szam(e.get(c_nap)) if c_nap else None
            hal = igen(e.get(c_hal)) if c_hal else ("halal" in norm(e.get(c_kim)) if c_kim else False)
            leiras = norm(e.get(c_leir)) if c_leir else ""
            if hal:
                halalos += 1
            if (nap is not None and nap >= 1) or hal:
                if "csakelsosegely" in leiras and not hal and not (nap and nap >= 1):
                    continue
                eset += 1
                bf.append(sor_forras(t, s.sor, str(e.get(c_leir) or "")))
    if vannak:
        g.beallit("S01", eset, "nyilvántartott esetek, ahol munkaképtelenség ≥ 1 nap (a 'csak elsősegély' esemény nem baleset)", bf)
        g.beallit("S02", halalos, "halálos = igen esetek", bf)
    if ora_forras:
        s01 = g.ertekek.get("S01", 0)
        g.beallit("S04", (s01 / orak * 1_000_000) if orak else 0.0, "S01 / S03 × 1 000 000", bf + ora_forras[:1])
