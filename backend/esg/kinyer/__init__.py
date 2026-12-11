"""Új kinyerő (B, ground-up). Belépési pont: `beolvas(ceg_mappa) -> models.Beolvasas` (beolvas.py).

Folyam: fájl -> bemenet.oldalak() -> Oldal (szavak koordinátával; szövegréteg vagy OCR)
        -> osztalyoz.tipus() -> típus-specifikus kinyerő (szamla_*.py, kivonat_*.py) -> Tetel-ek
        -> ellenorzes / helyesbito / idoszak -> models.Beolvasas.
Az xlsx-ek a régi esg.extract.xlsx-en mennek (az jó).
"""
from .beolvas import beolvas  # noqa: F401
