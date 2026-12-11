"""Szkennelt dokumentumok (Tesseract, magyar nyelv: `hun`). B szerep. Helyben fut, adat nem hagyja el a gépet."""
from __future__ import annotations

from pathlib import Path

from ..models import Tetel


def tesseract_elerheto() -> bool:
    try:
        import pytesseract
        pytesseract.get_tesseract_version()
        return True
    except Exception:  # noqa: BLE001
        return False


def kep_szoveg(ut: Path) -> str:
    """Kép -> szöveg (pytesseract, lang='hun+eng')."""
    import pytesseract
    from PIL import Image
    return pytesseract.image_to_string(Image.open(ut), lang="hun+eng")


def kep_tetelek(ut: Path, rel: str) -> list[Tetel]:
    """JPG/PNG -> tételek (szkennelt=True, ocr_bizonyossag kitöltve).

    TODO(B): kep_szoveg() + ugyanaz a felismerés, mint a pdf.py-ban (közös szövegparszer).
    Ferde / rossz minőségű szken: előfeldolgozás (szürkeárnyalat, küszöbölés, forgatás) PIL-lel.
    Több oldalas szken (…_1.oldal.jpg, …_2.oldal.jpg) -> Forras.oldal az oldalszám.
    """
    return []
