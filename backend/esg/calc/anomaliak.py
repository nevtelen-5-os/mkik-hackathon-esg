"""Anomáliakódok (mezok.json anomalia_kodok) felismerése. C szerep."""
from __future__ import annotations

from ..models import Tablazat, Tetel, Valaszok


def felismer(tetelek: list[Tetel], tablazatok: list[Tablazat], valaszok: Valaszok) -> list[str]:
    """TODO(C): HIANYZO_SZAMLA, HELYESBITO_SZAMLA, IDOSZAK_ATNYULIK, KIUGRO_ERTEK, SZKENNELT_DOKUMENTUM,
    NEM_UZEMANYAG_TETEL, FLOTTA_VALTOZAS, MERTEKEGYSEG_MJ/GJ/TONNA/DARAB_KG, MINIMALBER_ALATT.
    Csak a katalógusban szereplő kód adható vissza (különben a feltöltést elutasítják)."""
    return []
