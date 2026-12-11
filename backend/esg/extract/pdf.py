"""Szöveges PDF számlák / kivonatok (pdfplumber). B szerep."""
from __future__ import annotations

from pathlib import Path

from ..models import Tetel


def pdf_tetelek(ut: Path, rel: str) -> tuple[list[Tetel], bool]:
    """PDF -> (tételek, szkennelt?).

    TODO(B): dokumentumtípus felismerése (villamos / földgáz / helyesbítő / víz / távhő / PB-gáz / üzemanyagkártya)
    és a mezők kitöltése az ADATSZERZODES.md szerint. Magyar számformátum: "35 313" , "45,62".
    - Üzemanyagkártya-kivonat: tranzakciónként 1 Tetel (datum, rendszam, termek, alfajta).
    - Helyesbítő: helyesbitett_szamlaszam, eredeti_mennyiseg, kulonbozet; mennyiseg = HELYES mennyiség.
    - Ha egy oldalnak nincs szövegrétege: ocr.pdf_oldal_ocr() és szkennelt=True.
    Forras.oldal és Forras.szoveg (a forrássor) mindig legyen kitöltve.
    """
    return [], False
