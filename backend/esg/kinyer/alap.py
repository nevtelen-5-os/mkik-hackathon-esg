"""Közös adatszerkezetek – MINDEN modul ezekkel dolgozik. Ne módosítsd a mezőket (más agentek erre kódolnak);
új mezőt csak a végére, alapértékkel."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Szo:
    szoveg: str
    x0: float            # pontban / pixelben, az oldal bal felső sarkától (oldalon belül egységes)
    y0: float
    x1: float
    y1: float
    conf: float = 100.0  # OCR-bizonyosság 0–100; szövegrétegnél 100
    alternativak: list[str] = field(default_factory=list)  # OCR-alternatívák (ha van)


@dataclass
class Sor:
    szavak: list[Szo]
    y0: float
    y1: float

    @property
    def szoveg(self) -> str:
        return " ".join(s.szoveg for s in self.szavak)


@dataclass
class Oldal:
    fajl: str                  # cégmappához relatív út (pl. szamlak/viz/2025-Q1.pdf)
    oldal: int                 # 1-től, a dokumentumon belül
    szelesseg: float
    magassag: float
    szavak: list[Szo]
    forras: str = "szoveg"     # "szoveg" (PDF szövegréteg) | "ocr"
    kep: Optional[object] = None  # PIL.Image, ha OCR-ral készült (újraolvasáshoz, cellákhoz)
    dpi: Optional[float] = None
    megjegyzesek: list[str] = field(default_factory=list)

    def sorok(self, tures: float | None = None) -> list[Sor]:
        """Szavak sorokba (y-átfedés alapján), soron belül x szerint."""
        if not self.szavak:
            return []
        szavak = sorted(self.szavak, key=lambda s: ((s.y0 + s.y1) / 2, s.x0))
        sorok: list[Sor] = []
        for sz in szavak:
            k = (sz.y0 + sz.y1) / 2
            h = max(sz.y1 - sz.y0, 1.0)
            t = tures if tures is not None else h * 0.5
            if sorok and abs(k - (sorok[-1].y0 + sorok[-1].y1) / 2) <= t:
                s = sorok[-1]
                s.szavak.append(sz)
                s.y0, s.y1 = min(s.y0, sz.y0), max(s.y1, sz.y1)
            else:
                sorok.append(Sor([sz], sz.y0, sz.y1))
        for s in sorok:
            s.szavak.sort(key=lambda w: w.x0)
        return sorok

    @property
    def szoveg(self) -> str:
        return "\n".join(s.szoveg for s in self.sorok())


@dataclass
class Dokumentum:
    fajl: str
    oldalak: list[Oldal]
    szkennelt: bool = False
    hiba: Optional[str] = None          # ha a fájl nem olvasható: miért (hangos, a beolvas() figyelmeztetésbe teszi)
    tipus: Optional[str] = None         # osztalyoz.tipus() tölti: villamos_energia | foldgaz | tavho | viz | pb_gaz |
                                        # uzemanyag_kivonat | hulladek | egyeb | ismeretlen
    helyesbito: bool = False

    @property
    def szoveg(self) -> str:
        return "\n\n".join(o.szoveg for o in self.oldalak)
