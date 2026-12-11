"""Bónusz: évek összevetése, havi bontás, fejlesztési javaslatok és támogatások (determinisztikus, LLM nélkül).

Az 54 mezős beadandót NEM módosítja: csak a Kimenet/Beolvasas adatait olvassa, külön kulcsba/endpointba ír.
"""
from __future__ import annotations

from typing import Optional

from ..models import Kimenet, Tetel
from .javaslatok import javaslatok
from .osszevetes import elozo_betolt, elozo_fajlbol, evek_osszevetese, havi_bontas

__all__ = ["bonusz", "javaslatok", "elozo_betolt", "elozo_fajlbol"]


def bonusz(k: Kimenet, cegadatok: dict, tetelek: Optional[list[Tetel]] = None,
           elozo: Optional[dict] = None) -> dict:
    targyev = int(cegadatok.get("targyev") or 2025)
    j = javaslatok(k, cegadatok, tetelek)
    return {
        "ceg": k.ceg,
        "cegnev": cegadatok.get("cegnev"),
        "targyev": targyev,
        "cegmeret": j["cegmeret"],
        "evek_osszevetese": evek_osszevetese(k, cegadatok, tetelek, elozo),
        "havi_bontas": havi_bontas(tetelek, targyev),
        "javaslatok": j["javaslatok"],
        "tamogatasok": j["tamogatasok"],
        "forras": {"szabalyok": "esg/adatok/javaslatok.json", "tamogatasok": "esg/adatok/tamogatasok.json",
                   "tenyezok": "esg/adatok/emisszios_tenyezok_verseny_konvencio.json"},
    }
