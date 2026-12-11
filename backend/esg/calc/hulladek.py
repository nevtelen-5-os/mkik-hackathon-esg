"""V01 (víz, m³) és H01–H07 (hulladék, t). C szerep.

- V01: Σ viz tételek m3 (tárgyévre arányosítva)
- hulladék: tablazatok kategoria='hulladek'; kg -> t (/1000); veszélyes = HAK-kód '*'-gal
- H04: R2–R11, H05: R1, H06: D kódok; H07 = H04 / H01 × 100
"""
from __future__ import annotations

from ..models import Tablazat, Tetel
from .gyujto import Gyujto


def szamol(g: Gyujto, tetelek: list[Tetel], tablazatok: list[Tablazat]) -> None:
    """TODO(C): V01, H01–H07."""
    return None
