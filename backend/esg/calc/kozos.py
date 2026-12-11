"""Közös segédek a számításhoz: dátum, szám, fejléc-keresés, tárgyévre arányosítás, számlák kiválasztása.

Közbenső értéket itt sem kerekítünk.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime
from typing import Any, Iterable, Optional

from ..models import Forras, Tablazat, Tetel

TARGYEV = 2025
EV_ELEJE = date(TARGYEV, 1, 1)
EV_VEGE = date(TARGYEV, 12, 31)


# ---------- szöveg, szám, dátum ----------

def norm(s: Any) -> str:
    """Kisbetűs, ékezet nélküli, csak betű/szám."""
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", s.lower())


def szam(v: Any) -> Optional[float]:
    """Nyers cellaérték -> float. Magyar formátum is: '1 175', '3,161'."""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace(" ", "").replace(" ", "")
    if not s:
        return None
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".")
    else:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def datum(v: Any) -> Optional[date]:
    """'2025-01-31', '2025.01.31.', datetime -> date."""
    if v is None or v == "":
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    m = re.search(r"(\d{4})[.\-/ ]\s*(\d{1,2})[.\-/ ]\s*(\d{1,2})", str(v))
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    return None


def igen(v: Any) -> bool:
    return norm(v) in {"igen", "i", "true", "1", "yes", "x"}


# ---------- táblázatok ----------

def tablak(tablazatok: Iterable[Tablazat], kategoria: str) -> list[Tablazat]:
    return [t for t in tablazatok if t.kategoria == kategoria]


def oszlop(t: Tablazat, *kulcsszavak: str, kizar: tuple[str, ...] = ()) -> Optional[str]:
    """Az első fejléc, amelynek normalizált neve tartalmazza bármelyik kulcsszót (és egyik kizárót sem)."""
    for k in kulcsszavak:
        nk = norm(k)
        for h in t.fejlec:
            nh = norm(h)
            if nk in nh and not any(norm(z) in nh for z in kizar):
                return h
    return None


def oszlop_pontos(t: Tablazat, nev: str) -> Optional[str]:
    for h in t.fejlec:
        if norm(h) == norm(nev):
            return h
    return None


def sor_forras(t: Tablazat, sor: int, szoveg: str | None = None) -> Forras:
    return Forras(fajl=t.fajl, lap=t.lap, sor=sor, szoveg=szoveg)


def osszesito_sor(ertekek: dict) -> bool:
    """'Összesen' / 'Total' sor (nem adat)."""
    return any(isinstance(v, str) and norm(v).startswith(("osszesen", "osszes", "total", "mindosszesen"))
               for v in ertekek.values())


# ---------- időszakok ----------

def napok(tol: date, ig: date) -> int:
    return (ig - tol).days + 1


def targyev_arany(tol: Optional[date], ig: Optional[date]) -> float:
    """A [tol, ig] (zárt) időszak hányad része esik a tárgyévre, napok arányában. Ismeretlen időszak = 1."""
    if tol is None or ig is None:
        return 1.0
    if ig < tol:
        tol, ig = ig, tol
    eleje, vege = max(tol, EV_ELEJE), min(ig, EV_VEGE)
    if vege < eleje:
        return 0.0
    return napok(eleje, vege) / napok(tol, ig)


def atnyulik(t: Tetel) -> bool:
    tol, ig = datum(t.idoszak_tol), datum(t.idoszak_ig)
    if tol is None or ig is None:
        return False
    return (tol < EV_ELEJE <= ig) or (tol <= EV_VEGE < ig)


def ervenyes_szamlak(tetelek: list[Tetel]) -> list[Tetel]:
    """Helyesbítő számla esetén az eredeti számla kiesik (a helyesbítő mennyisége a helyes mennyiség).

    Ha a helyesbítő csak különbözetet hordoz (mennyiseg == kulonbozet és van eredeti), az eredeti + különbözet
    számít – ezt B jelzi azzal, hogy a `mennyiseg` a helyes mennyiség; itt a szerződés szerinti esetet kezeljük.
    """
    helyesbitett = {t.helyesbitett_szamlaszam for t in tetelek if t.helyesbitett_szamlaszam}
    return [t for t in tetelek if not (t.szamlaszam and t.szamlaszam in helyesbitett and not t.helyesbitett_szamlaszam)]


def forras_szoveg(f: Forras) -> str:
    s = f.fajl
    if f.lap:
        s += f" [{f.lap}]"
    if f.sor:
        s += f" {f.sor}. sor"
    if f.oldal:
        s += f" {f.oldal}. oldal"
    return s
