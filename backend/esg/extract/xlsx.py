"""Excel-táblák (openpyxl) nyers beolvasása. B szerep. Számolás nincs – C dolgozik a nyers sorokból."""
from __future__ import annotations

from pathlib import Path

import openpyxl

from ..models import Tablazat, TablazatSor

# mappanév / fájlnév / lapnév kulcsszó -> kategória
KATEGORIAK = [
    ("ledolgozott", "hr_ledolgozott_orak"),
    ("baleset", "munkabaleset"),
    ("hulladek", "hulladek"),
    ("flotta", "flotta"),
    ("napelem", "napelem"),
    ("berszamfejt", "hr_munkavallalok"),
    ("letszam", "hr_munkavallalok"),
    ("munkavallal", "hr_munkavallalok"),
]


def kategoria(rel: str, lap: str) -> str:
    s = (lap + " " + rel).lower().replace("ó", "o").replace("á", "a").replace("é", "e")
    for kulcs, kat in KATEGORIAK:
        if kulcs in s:
            return kat
    return "egyeb"


def _fejlec_sor(sorok: list[tuple]) -> int:
    """Az első sor, amelyben legalább 2 nem üres szöveges cella van."""
    for i, r in enumerate(sorok[:15]):
        if sum(1 for c in r if isinstance(c, str) and c.strip()) >= 2:
            return i
    return 0


def xlsx_tablazatok(ut: Path, rel: str) -> list[Tablazat]:
    """Minden munkalap -> Tablazat (fejléc + adatsorok, Excel-sorszámmal).
    Az üres sorokat és a 'FIKTÍV MINTAADAT' lábjegyzetet kihagyja.
    TODO(B): ellenőrizni minden mintacégen; ha egy lapon több tábla van, szétválasztani."""
    wb = openpyxl.load_workbook(ut, data_only=True, read_only=True)
    out = []
    for ws in wb.worksheets:
        sorok = [tuple(r) for r in ws.iter_rows(values_only=True)]
        if not sorok:
            continue
        h = _fejlec_sor(sorok)
        cim = sorok[0][0] if h > 0 and isinstance(sorok[0][0], str) else None
        fejlec = [str(c).strip() if c is not None else f"oszlop_{j + 1}" for j, c in enumerate(sorok[h])]
        adat = []
        for i, r in enumerate(sorok[h + 1:], start=h + 2):
            nem_ures = [c for c in r if c is not None and str(c).strip()]
            if not nem_ures:
                continue
            if len(nem_ures) == 1 and isinstance(nem_ures[0], str) and "FIKTÍV" in nem_ures[0].upper():
                continue
            adat.append(TablazatSor(sor=i, ertekek={fejlec[j]: c for j, c in enumerate(r) if j < len(fejlec)}))
        out.append(Tablazat(kategoria=kategoria(rel, ws.title), fajl=rel, lap=ws.title, cim=cim,
                            fejlec=fejlec, sorok=adat))
    wb.close()
    return out
