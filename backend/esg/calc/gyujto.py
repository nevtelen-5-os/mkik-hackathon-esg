"""Mezőérték + képlet + forrás gyűjtése."""
from __future__ import annotations

from typing import Any, Iterable

from ..katalogus import mezok
from ..models import Forras, MezoReszlet


class Gyujto:
    def __init__(self) -> None:
        self.ertekek: dict[str, Any] = {}
        self.reszletek: dict[str, MezoReszlet] = {}

    def beallit(self, mezo: str, ertek: Any, keplet: str, forrasok: Iterable[Forras] = (),
                megjegyzes: str | None = None) -> None:
        if mezo not in mezok():
            raise KeyError(f"Ismeretlen mező: {mezo}")
        self.ertekek[mezo] = ertek
        self.reszletek[mezo] = MezoReszlet(
            ertek=ertek, mertekegyseg=mezok()[mezo]["mertekegyseg"], keplet=keplet,
            forrasok=list(forrasok), megjegyzes=megjegyzes)

    def forras_szovegek(self) -> dict[str, str]:
        """A beadandó `forrasok` mezője: '<képlet> | <fájl1>, <fájl2> (+N)'."""
        out = {}
        for k, r in self.reszletek.items():
            fajlok = list(dict.fromkeys(f.fajl for f in r.forrasok))
            s = r.keplet
            if fajlok:
                s += " | " + ", ".join(fajlok[:3]) + (f" (+{len(fajlok) - 3})" if len(fajlok) > 3 else "")
            out[k] = s
        return out
