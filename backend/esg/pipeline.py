"""extract -> calc, egy helyen (CLI és API ugyanezt hívja)."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from . import calc, extract
from .katalogus import ceg_azonosito
from .models import Beolvasas, Kimenet, Valaszok


def beolvas(ceg_mappa: str | Path) -> Beolvasas:
    """Kinyerő-választás: alapból az új (esg.kinyer); ESG_KINYERO=regi -> a régi esg.extract."""
    if os.environ.get("ESG_KINYERO", "").strip().lower() == "regi":
        return extract.beolvas(ceg_mappa)
    from .kinyer.beolvas import beolvas as uj_beolvas
    return uj_beolvas(ceg_mappa)


def futtat(ceg_mappa: str | Path, valaszok: Optional[Valaszok] = None) -> tuple[Beolvasas, Kimenet]:
    b = beolvas(ceg_mappa)
    k = calc.szamol(b.tetelek, b.cegadatok, valaszok, tablazatok=b.tablazatok,
                    ceg=ceg_azonosito(b.cegadatok, ceg_mappa))
    return b, k
