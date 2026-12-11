"""M01–M10, S01–S04, J01–J06 (munkaerő). C szerep.

Bemenet: tablazatok kategoria in {'hr_munkavallalok', 'hr_ledolgozott_orak', 'munkabaleset'}.
- létszám: 2025.12.31-én munkaviszonyban (belépés <= 12.31 és (nincs kilépés vagy kilépés > 12.31))
- fluktuáció = kilépők / ((nyitó 01.01. + záró 12.31.) / 2) × 100
- baleset: munkaképtelenség >= 1 nap ('csak elsősegély' nem); S04 = S01 / S03 × 1 000 000
- J01: alapbér >= 290 800 × heti óra / 40 ; J02 órabér = alapbér / (heti óra × 52 / 12)
- J04–J06: képzési órák átlaga az év végi állományon, nemenként
"""
from __future__ import annotations

from ..models import Tablazat
from .gyujto import Gyujto

MINIMALBER_2025 = 290_800


def szamol(g: Gyujto, tablazatok: list[Tablazat]) -> None:
    """TODO(C): M01–M10, S01–S04, J01–J06."""
    return None
