"""Beolvasás (B szerep): cégmappa -> Beolvasas (tételek + nyers táblák + fájllista).

Belépési pont: `beolvas(ceg_mappa)`. A fájltípus szerinti munka a pdf.py / ocr.py / xlsx.py modulokban.
Szabály: itt NINCS számolás (nincs átváltás, összegzés, időarányosítás) – csak az, ami a dokumentumon áll.
"""
from __future__ import annotations

import json
import re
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


SOROZAT = re.compile(r"^(?P<alap>.+?)[_\- ]?(?P<n>\d+)\.?\s*oldal\.(?P<ext>\w+)$", re.I)


def _sorozatok(fajlok: list[Path]) -> dict[Path, list[Path]]:
    """Oldalanként külön képbe szkennelt dokumentum (…_1.oldal.jpg, …_2.oldal.jpg): az első oldal -> az összes oldal."""
    csop: dict = {}
    for ut in fajlok:
        m = SOROZAT.match(ut.name)
        if m and ut.suffix.lower() in KEPEK:
            csop.setdefault((ut.parent, m.group("alap"), m.group("ext").lower()), []).append((int(m.group("n")), ut))
    out = {}
    for lista in csop.values():
        lista.sort()
        out[lista[0][1]] = [u for _, u in lista]
        for _, u in lista[1:]:
            out[u] = []
    return out


def beolvas(ceg_mappa: str | Path) -> Beolvasas:
    """A cégmappa összes dokumentumát beolvassa.

    - PDF  -> pdf.pdf_tetelek()   (szöveges PDF; ha nincs szövegréteg -> ocr)
    - JPG/PNG/TIFF -> ocr.kep_tetelek() (szkennelt; Tetel.szkennelt=True); a több fájlba szkennelt oldalak együtt
    - XLSX -> xlsx.xlsx_tablazatok() (nyers sorok; a napelem-kimutatásból tételek is jöhetnek)
    Hibás fájl nem állítja meg a futást: FajlInfo.hiba + figyelmeztetesek. A hiányzó OCR hangos hiba (nem csendes 0).
    """
    mappa = Path(ceg_mappa)
    ocr.FIGYELMEZTETES.clear()
    b = Beolvasas(ceg_mappa=str(mappa), cegadatok=cegadatok_beolvas(mappa))
    fajlok = sorted(p for p in mappa.rglob("*") if p.is_file())
    sorozat = _sorozatok(fajlok)
    for ut in fajlok:
        rel = ut.relative_to(mappa).as_posix()
        if ut.name in KIHAGY or ut.name.startswith("."):
            continue
        ext = ut.suffix.lower()
        info = FajlInfo(fajl=rel, formatum=ext.lstrip(".") or "egyeb")
        try:
            tetelek = []
            if ext == ".pdf":
                tetelek, szkennelt = pdf.pdf_tetelek(ut, rel)
                info.szkennelt = szkennelt
            elif ext in KEPEK:
                info.szkennelt = True
                if ut in sorozat:
                    if sorozat[ut]:  # a sorozat első oldala viszi az egész dokumentumot
                        tetelek = ocr.kep_sorozat_tetelek(sorozat[ut], [u.relative_to(mappa).as_posix()
                                                                         for u in sorozat[ut]])
                else:
                    tetelek = ocr.kep_tetelek(ut, rel)
            elif ext in (".xlsx", ".xlsm"):
                b.tablazatok += xlsx.xlsx_tablazatok(ut, rel)
            else:
                info.feldolgozva = False
            b.tetelek += tetelek
            sorozat_tag = ut in sorozat and not sorozat[ut]
            if info.feldolgozva and ext in (".pdf", *KEPEK) and not tetelek and not sorozat_tag:
                info.hiba = "nem találtunk benne mennyiségi tételt (ismeretlen dokumentumtípus vagy címke?)"
                b.figyelmeztetesek.append(f"{rel}: {info.hiba} – kézzel ellenőrizni kell")
        except ocr.OCRHiba as e:
            info.feldolgozva = False
            info.hiba = f"OCR NEM FUTOTT: {e}"
            b.figyelmeztetesek.append(f"{rel}: SZKENNELT DOKUMENTUM NEM OLVASHATÓ – {e} A dokumentum adatai "
                                      f"HIÁNYOZNAK a kimenetből, kézzel kell rögzíteni.")
        except Exception as e:  # noqa: BLE001 – egy rossz fájl ne állítsa meg a futást
            info.feldolgozva = False
            info.hiba = f"{type(e).__name__}: {e}"
            b.figyelmeztetesek.append(f"{rel}: {info.hiba}")
        b.fajlok.append(info)
    for rel, lista in ocr.FIGYELMEZTETES.items():
        for f in lista:
            if f not in b.figyelmeztetesek:
                b.figyelmeztetesek.append(f)
    return b
