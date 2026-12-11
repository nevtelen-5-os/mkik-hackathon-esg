"""extract -> calc, egy helyen (CLI és API ugyanezt hívja)."""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from . import calc, extract
from .katalogus import ceg_azonosito
from .models import Beolvasas, Kimenet, Valaszok


def futtat(ceg_mappa: str | Path, valaszok: Optional[Valaszok] = None) -> tuple[Beolvasas, Kimenet]:
    b = extract.beolvas(ceg_mappa)
    k = calc.szamol(b.tetelek, b.cegadatok, valaszok, tablazatok=b.tablazatok,
                    ceg=ceg_azonosito(b.cegadatok, ceg_mappa))
    return b, k
