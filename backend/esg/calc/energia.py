"""E01–E11 (energia, MWh) és G01–G04 (ÜHG, tCO2e). C szerep.

Szabályok: modszertan.md „Energia” és „Üvegházhatású gázok”; tényezők: katalogus.tenyezok().
- tárgyévre időarányosítás (napok aránya), helyesbítő számla a helyes mennyiséggel (nem összeadva)
- hiányzó hónap pótlása mérőállásból (meroallas_nyito / meroallas_zaro)
- MJ -> kWh: /3,6 ; GJ -> kWh: ×277,78 ; PB-palack: db × 11,5 kg × lpg_kg tényező
- uzemanyag alfajta=nem_uzemanyag kihagyva
- G04 = G03 / cegadatok.netto_arbevetel_mft
"""
from __future__ import annotations

from ..models import Tablazat, Tetel, Valaszok
from .gyujto import Gyujto


def szamol(g: Gyujto, tetelek: list[Tetel], tablazatok: list[Tablazat], cegadatok: dict,
           valaszok: Valaszok) -> None:
    """TODO(C): E01–E11, G01–G04 kitöltése g.beallit(...)-tal (érték, képlet, források)."""
    return None
