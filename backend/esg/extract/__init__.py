"""Beolvasás (B szerep): cégmappa -> Beolvasas (tételek + nyers táblák + fájllista).

Belépési pont: `beolvas(ceg_mappa)`. A fájltípus szerinti munka a pdf.py / ocr.py / xlsx.py modulokban.
Szabály: itt NINCS számolás (nincs átváltás, összegzés, időarányosítás) – csak az, ami a dokumentumon áll.
"""
from __future__ import annotations

import json
from pathlib import Path

from ..models import Beolvasas, FajlInfo
from . import ocr, pdf, xlsx

KIHAGY = {"00_cegadatok.json", "tulajdonosi_valaszok.md"}  # a válaszokat NEM olvassuk be (README szabály)
KEPEK = {".jpg", ".jpeg", ".png", ".tif", ".tiff"}


def cegadatok_beolvas(ceg_mappa: str | Path) -> dict:
    p = Path(ceg_mappa) / "00_cegadatok.json"
    if not p.exists():
        return {}
    try:  # utf-8-sig: Windows-os BOM is jó; sérült JSON ne állítsa le a futást (pipeline figyelmeztet)
        d = json.loads(p.read_text(encoding="utf-8-sig"))
    except (ValueError, OSError):
        return {}
    return d if isinstance(d, dict) else {}


def beolvas(ceg_mappa: str | Path) -> Beolvasas:
    """A cégmappa összes dokumentumát beolvassa.

    - PDF  -> pdf.pdf_tetelek()   (szöveges PDF; ha nincs szövegréteg -> ocr)
    - JPG/PNG -> ocr.kep_tetelek() (szkennelt; Tetel.szkennelt=True)
    - XLSX -> xlsx.xlsx_tablazatok() (nyers sorok; a napelem-kimutatásból tételek is jöhetnek)
    Hibás fájl nem állítja meg a futást: FajlInfo.hiba + figyelmeztetesek.
    """
    mappa = Path(ceg_mappa)
    b = Beolvasas(ceg_mappa=str(mappa), cegadatok=cegadatok_beolvas(mappa))
    for ut in sorted(p for p in mappa.rglob("*") if p.is_file()):
        rel = ut.relative_to(mappa).as_posix()
        if ut.name in KIHAGY or ut.name.startswith("."):
            continue
        ext = ut.suffix.lower()
        info = FajlInfo(fajl=rel, formatum=ext.lstrip(".") or "egyeb")
        try:
            if ext == ".pdf":
                tetelek, szkennelt = pdf.pdf_tetelek(ut, rel)
                info.szkennelt = szkennelt
                b.tetelek += tetelek
            elif ext in KEPEK:
                info.szkennelt = True
                b.tetelek += ocr.kep_tetelek(ut, rel)
            elif ext == ".xlsx":
                b.tablazatok += xlsx.xlsx_tablazatok(ut, rel)
            else:
                info.feldolgozva = False
        except Exception as e:  # noqa: BLE001 – egy rossz fájl ne állítsa meg a futást
            info.feldolgozva = False
            info.hiba = f"{type(e).__name__}: {e}"
            b.figyelmeztetesek.append(f"{rel}: {info.hiba}")
        b.fajlok.append(info)
    return b
