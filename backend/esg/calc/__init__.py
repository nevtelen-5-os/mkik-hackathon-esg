"""Számítás (C szerep): determinisztikus Python, a modszertan.md szerint. LLM itt SOHA nem számol.

Belépési pont: `szamol(tetelek, cegadatok, valaszok, tablazatok=...) -> Kimenet`.
Minden mezőhöz: érték + képlet + források (Gyujto.beallit). Közbenső értéket NEM kerekítünk.
"""
from __future__ import annotations

import math

from typing import Optional

from ..katalogus import ceg_azonosito, mezok
from ..models import Kimenet, Tablazat, Tetel, Valaszok
from . import anomaliak, energia, hulladek, munkaero, valaszmezok
from .gyujto import Gyujto


def szamol(
    tetelek: list[Tetel],
    cegadatok: dict,
    valaszok: Optional[Valaszok] = None,
    tablazatok: Optional[list[Tablazat]] = None,
    ceg: Optional[str] = None,
) -> Kimenet:
    """Az 54 mező + anomáliák + kérdések a cégvezetőnek.

    Sorrend: válasz-/cégadat-mezők (T, P, C) -> energia+ÜHG (E, G) -> víz+hulladék (V, H) -> munkaerő (M, S, J)
    -> anomáliák. Minden almodul a közös Gyujto-ba ír; a hiányzó mező típus szerinti 0/False marad.
    """
    tetelek = [t for t in tetelek if math.isfinite(t.mennyiseg)
               and (t.hoertek_mj_m3 is None or math.isfinite(t.hoertek_mj_m3))]
    valaszok = valaszok or Valaszok()
    tablazatok = tablazatok or []
    g = Gyujto()
    valaszmezok.szamol(g, cegadatok, valaszok)
    energia.szamol(g, tetelek, tablazatok, cegadatok, valaszok)
    hulladek.szamol(g, tetelek, tablazatok, valaszok)
    munkaero.szamol(g, tablazatok)
    anom = anomaliak.felismer(tetelek, tablazatok, valaszok)
    return Kimenet(
        ceg=ceg or ceg_azonosito(cegadatok),
        ertekek={k: g.ertekek.get(k, _alap(f["tipus"])) for k, f in mezok().items()},
        anomaliak=anom,
        forrasok=g.forras_szovegek(),
        reszletek=g.reszletek,
        kerdesek=valaszmezok.nyitott_kerdesek(valaszok) + anomaliak.kerdesek(tetelek, tablazatok, valaszok),
    )


def _alap(tipus: str):
    return False if tipus == "logikai" else (0 if tipus == "egesz" else 0.0)
