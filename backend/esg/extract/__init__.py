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
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def beolvas(ceg_mappa: str | Path) -> Beolvasas:
    """A cégmappa összes dokumentumát beolvassa.

    - PDF  -> pdf.pdf_tetelek()   (szöveges PDF; ha nincs szövegréteg -> ocr)
    - JPG/PNG -> ocr.kep_tetelek() (szkennelt; Tetel.szkennelt=True)
    - XLSX -> xlsx.xlsx_tablazatok() (nyers sorok; a napelem-kimutatásból tételek is jöhetnek)
    Hibás fájl nem állítja meg a futást: FajlInfo.hiba + figyelmeztetesek.
    """
    mappa = Path(ceg_mappa)
    ocr.VEGOSSZEG.clear()
    b = Beolvasas(ceg_mappa=str(mappa), cegadatok=cegadatok_beolvas(mappa))
    for ut in sorted(p for p in mappa.rglob("*") if p.is_file()):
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
                tetelek = ocr.kep_tetelek(ut, rel)
            elif ext in (".xlsx", ".xlsm"):
                b.tablazatok += xlsx.xlsx_tablazatok(ut, rel)
            else:
                info.feldolgozva = False
            b.tetelek += tetelek
            if info.feldolgozva and ext in (".pdf", *KEPEK) and not tetelek:
                info.hiba = "nem találtunk benne mennyiségi tételt (ismeretlen dokumentumtípus vagy címke?)"
                b.figyelmeztetesek.append(f"{rel}: {info.hiba} – kézzel ellenőrizni kell")
            for t in tetelek:
                if t.szkennelt and t.ocr_bizonyossag is not None and t.ocr_bizonyossag < ocr.ALACSONY_HATAR:
                    b.figyelmeztetesek.append(f"{rel} ({t.forras.oldal}. oldal): bizonytalan OCR-sor – {t.megjegyzes} "
                                              f"[{t.forras.szoveg}]")
        except Exception as e:  # noqa: BLE001 – egy rossz fájl ne állítsa meg a futást
            info.feldolgozva = False
            info.hiba = f"{type(e).__name__}: {e}"
            b.figyelmeztetesek.append(f"{rel}: {info.hiba}")
        b.fajlok.append(info)
    _vegosszeg_ellenorzes(b)
    return b


def _vegosszeg_ellenorzes(b: Beolvasas) -> None:
    """Szkennelt kivonat: a soronként olvasott összegek Σ-ja vs. a kivonat végösszege (ugyanabban a sorozatban)."""
    import re
    for rel, veg in list(ocr.VEGOSSZEG.items()):
        alap = re.sub(r"[_\-]?\d+\.?\s*oldal\.\w+$", "", rel)
        sorok = [t for t in b.tetelek if t.szkennelt and t.forras.fajl.startswith(alap)]
        if not sorok:
            continue
        ossz = sum(t.osszeg_ft or 0 for t in sorok)
        hianyzik = sum(1 for t in sorok if t.osszeg_ft is None)
        if hianyzik or abs(ossz - veg) > max(5.0, len(sorok) * 1.0):
            b.figyelmeztetesek.append(
                f"{alap}: a szkennelt sorok összege {ossz:,.0f} Ft ({hianyzik} olvasatlan sor), a kivonat végösszege "
                f"{veg:,.0f} Ft – az OCR-tételeket kézzel ellenőrizni kell.".replace(",", " "))
