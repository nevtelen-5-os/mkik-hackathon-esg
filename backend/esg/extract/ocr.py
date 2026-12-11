"""Szkennelt dokumentumok (Tesseract, helyben – adat nem hagyja el a gépet). B szerep.

- Üzemanyagkártya-kivonat (táblázat): tabla.dokumentum() – cellánkénti olvasás, soronkénti q × p = összeg ellenőrzés,
  végösszeg- és tranzakciószám-egyeztetés. Csak ELLENŐRZÖTT sor kerül számként a tételek közé; ami nem dönthető el,
  az oldal + sor + olvasat megjelöléssel figyelmeztetésként megy tovább (FIGYELMEZTETES), számot nem találunk ki.
- Egyéb szken (számla): OCR-szöveg -> a közös szövegparszer (pdf.szoveg_tetelek).
- A tesseract és a nyelvi adat hiánya OCRHiba (motor.py): a beolvas() a fájlhoz hibát és figyelmeztetést ír –
  soha nem csendes 0.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

from ..models import Forras, Tetel
from . import motor
from . import pdf as pdfx
from . import tabla
from .motor import OCRHiba

BIZTOS = 0.97        # aritmetikailag ellenőrzött sor, a kivonat végösszege is stimmel
ELLENORZOTT = 0.9    # aritmetikailag ellenőrzött sor (végösszeg nem olvasható / nem minden sor dőlt el)
VEGOSSZEGBOL = 0.85  # a sor a végösszegből dőlt el (egyetlen nyitott sor)
ALACSONY_HATAR = 0.5  # ez alatt figyelmeztetés (beolvas)
FIGYELMEZTETES: dict[str, list[str]] = {}  # fájl (rel) -> figyelmeztetések (a beolvas() gyűjti be)
_CACHE: dict = {}


def tesseract_elerheto() -> bool:
    return motor.elerheto()[0]


def _figyelmeztet(rel: str, uzenet: str) -> None:
    FIGYELMEZTETES.setdefault(rel, []).append(uzenet)


def _ellenoriz_elerhetoseg() -> None:
    ok, ok_szoveg = motor.elerheto()
    if not ok:
        raise OCRHiba(ok_szoveg)


# ---------------------------------------------------------------- kivonat -> tételek
def _szam(v: float, tiz: int) -> str:
    s = f"{v:,.{tiz}f}".replace(",", " ").replace(".", ",")
    return s


def kivonat_tetelek(ki: tabla.Kivonat, relek: list[str], oldalszamok: list[int]) -> list[Tetel]:
    """tabla.Kivonat -> tételek; a nem ellenőrizhető sorok figyelmeztetésként (relek[i] az i. oldal fájlja)."""
    brutto = True
    out: list[Tetel] = []
    for i, s in enumerate(ki.sorok, start=1):
        rel = relek[s.oldal - 1]
        oldal = oldalszamok[s.oldal - 1]
        olvasat = (f"dátum '{s.cella['datum']['olv'][0]}'" if "datum" in s.cella else "dátum ?") + \
            f", termék '{(s.cella['term']['olv'][0] if 'term' in s.cella else '?')}'" + \
            "".join(f", {n} '{s.cella[r]['olv'][0] if r in s.cella else '?'}'"
                    for r, n in (("menny", "menny."), ("ar", "egységár"), ("ossz", "összeg")))
        if not s.ok:
            jelolt = (f"; legjobb (nem egyértelmű) jelölt: {_szam(s.q, 2)} × {_szam(s.p, 2)} = {_szam(s.a, 0)} Ft"
                      if s.q is not None else "")
            _figyelmeztet(rel, f"{rel} ({oldal}. oldal, {i}. tranzakciósor): a sor számai NEM ellenőrizhetők "
                               f"(mennyiség × egységár ≠ összeg egyik olvasatban sem) – a sor KIMARADT a számításból, "
                               f"kézzel kell rögzíteni. OCR-olvasat: {olvasat}{jelolt}")
            continue
        if not s.alfajta:
            _figyelmeztet(rel, f"{rel} ({oldal}. oldal, {i}. tranzakciósor): a számok ellenőrzöttek "
                               f"({_szam(s.q, 2)} {s.egyseg} × {_szam(s.p, 2)} = {_szam(s.a, 0)} Ft), de a TERMÉK nem "
                               f"olvasható (üzemanyag-fajta?) – a sor KIMARADT a számításból, kézzel kell besorolni. "
                               f"OCR-olvasat: {olvasat}")
            continue
        bizt = VEGOSSZEGBOL if s.mod == "vegosszeg" else BIZTOS if ki.egyezik else ELLENORZOTT
        megj = [f"OCR, ellenőrzött sor: {_szam(s.q, 2)} × {_szam(s.p, 2)} = {_szam(s.a, 0)} Ft"]
        if s.mod == "vegosszeg":
            megj = [f"OCR: a sor a kivonat végösszegéből dőlt el ({_szam(s.q, 2)} × {_szam(s.p, 2)} = "
                    f"{_szam(s.a, 0)} Ft) – érdemes ránézni"]
        if ki.egyezik:
            megj.append("a kivonat végösszege egyezik")
        if s.termek_mod and s.termek_mod != "ocr":
            megj.append(f"termék: {s.termek_mod}")
            bizt = min(bizt, VEGOSSZEGBOL)
        if s.datum_mod and s.datum_mod != "ocr":
            megj.append(f"dátum: {s.datum_mod}")
        if brutto:
            megj.append("osszeg_ft bruttó (a kivonaton csak bruttó van)")
        szoveg = (f"{(s.datum or '?').replace('-', '.')}. {s.rendszam or ''} {s.termek or ''} "
                  f"{_szam(s.q, 2)} {s.egyseg} × {_szam(s.p, 2)} = {_szam(s.a, 0)} Ft").replace("  ", " ")
        out.append(Tetel(
            tipus="uzemanyag", alfajta=s.alfajta, termek=s.termek, mennyiseg=s.q, egyseg=s.egyseg,
            datum=s.datum, idoszak_tol=s.datum, idoszak_ig=s.datum, rendszam=s.rendszam, osszeg_ft=s.a,
            szamlaszam=ki.kivonatszam, szkennelt=True, ocr_bizonyossag=bizt, megjegyzes="; ".join(megj),
            forras=Forras(fajl=rel, oldal=oldal, szoveg=szoveg)))
    for f in ki.figyelmeztetesek:
        _figyelmeztet(relek[-1], f"{relek[-1] if len(set(relek)) == 1 else relek[0] + ' …'}: {f}")
    return out


# ---------------------------------------------------------------- nem táblázatos szken (számla)
def _elokeszit(im):
    from PIL import Image
    g = im.convert("L")
    a = tabla.ferdeseg(g)
    if abs(a) > 0.05:
        g = g.rotate(a, resample=Image.BICUBIC, fillcolor=255)
    return g


def kep_szoveg(im) -> str:
    """Kép (út vagy PIL-kép) -> szöveg (ferdeség-korrekció, nagyítás ~300 dpi-re, háttér-normalizálás)."""
    from PIL import Image
    _ellenoriz_elerhetoseg()
    im = Image.open(im) if isinstance(im, (str, Path)) else im
    g = tabla.hatter_norm(_elokeszit(im))
    k = max(1.0, min(3.0, 2480 / max(1, g.width)))  # A4 szélesség ~300 dpi-n
    if k > 1.05:
        g = g.resize((round(g.width * k), round(g.height * k)), Image.LANCZOS)
    return motor.szoveg(g, 4, "hun")


def ocr_szoveg_tisztit(szoveg: str) -> str:
    """OCR-zaj a címke és a szám között ('Záró mérőállás ! 487 094'), széttört/összefolyt ezres tagolás
    ('1114 610', '471840') -> a szövegparszer által várt alak (tagolás nélküli egész szám)."""
    sorok = []
    for sor in szoveg.splitlines():
        sor = re.sub(r"\s[!|\[\]{}]+(?=\s)", " ", sor)
        sor = re.sub(r"(?<=\d) (?=\d{3}(?![\d,.]))", "", sor)
        sorok.append(sor)
    return "\n".join(sorok)


def _altalanos(im, rel: str, oldal: int) -> list[Tetel]:
    szoveg = ocr_szoveg_tisztit(kep_szoveg(im))
    tetelek, _ = pdfx.szoveg_tetelek([szoveg], rel)
    for t in tetelek:
        t.szkennelt = True
        t.ocr_bizonyossag = 0.6
        t.forras.oldal = oldal
        t.megjegyzes = "; ".join(x for x in (t.megjegyzes, "OCR-ral olvasott számla – kézi ellenőrzés javasolt") if x)
    return tetelek


# ---------------------------------------------------------------- belépési pontok
def _oldalszam(rel: str) -> int:
    m = re.search(r"(\d+)\.?\s*oldal", rel, re.I) or re.search(r"[_\-]p(?:age)?(\d+)\b", rel, re.I)
    return int(m.group(1)) if m else 1


def oldalak_tetelek(kepek: list, relek: list[str], oldalszamok: list[int]) -> list[Tetel]:
    """Egy dokumentum oldalképei (akár több fájlból) -> tételek. A kivonat-táblázatos oldalak együtt (végösszeg,
    tranzakciószám), a többi oldal szövegként a közös parszeren."""
    _ellenoriz_elerhetoseg()
    ki = tabla.dokumentum(kepek)
    out: list[Tetel] = []
    if any(ki.oldalak_tabla):
        out += kivonat_tetelek(ki, relek, oldalszamok)
    for i, van in enumerate(ki.oldalak_tabla):
        if not van:
            out += _altalanos(kepek[i], relek[i], oldalszamok[i])
    return out


def kep_oldal_tetelek(im, rel: str, oldal: int) -> list[Tetel]:
    return oldalak_tetelek([im], [rel], [oldal])


def kep_tetelek(ut: Path, rel: str) -> list[Tetel]:
    """JPG/PNG/TIFF -> tételek (szkennelt=True, ocr_bizonyossag kitöltve)."""
    return kep_sorozat_tetelek([Path(ut)], [rel])


def kep_sorozat_tetelek(utak: list[Path], relek: list[str]) -> list[Tetel]:
    """Oldalanként külön képfájlba szkennelt dokumentum (…_1.oldal.jpg, …_2.oldal.jpg) együtt."""
    from PIL import Image, ImageOps
    kulcs = tuple((str(Path(u).resolve()), Path(u).stat().st_size, Path(u).stat().st_mtime_ns, r)
                  for u, r in zip(utak, relek))
    if kulcs not in _CACHE:
        kepek = []
        for u in utak:
            with Image.open(u) as im:
                im.load()
                kepek.append(ImageOps.exif_transpose(im).copy())
        elotte = {r: list(v) for r, v in FIGYELMEZTETES.items()}
        tetelek = oldalak_tetelek(kepek, list(relek), [_oldalszam(r) for r in relek])
        uj = {r: v[len(elotte.get(r, [])):] for r, v in FIGYELMEZTETES.items()}
        _CACHE[kulcs] = (tetelek, uj)
    tetelek, figy = _CACHE[kulcs]
    for r, v in figy.items():
        for f in v:
            if f not in FIGYELMEZTETES.get(r, []):
                _figyelmeztet(r, f)
    return [t.model_copy(deep=True) for t in tetelek]


def kepek_tetelek(kepek: list, rel: str) -> list[Tetel]:
    """Szövegréteg nélküli PDF oldalképei -> tételek."""
    return oldalak_tetelek(kepek, [rel] * len(kepek), list(range(1, len(kepek) + 1)))
