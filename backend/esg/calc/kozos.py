"""Közös segédek a számításhoz: dátum, szám, fejléc-keresés, tárgyévre arányosítás, számlák kiválasztása.

Közbenső értéket itt sem kerekítünk.
"""
from __future__ import annotations

import math
import re
import unicodedata
from datetime import date, datetime, timedelta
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
        try:
            x = float(v)
        except OverflowError:
            return None
        return x if math.isfinite(x) else None
    s = str(v).strip()
    if len(s) > 64:  # számcella ennél sosem hosszabb; a hosszú szöveg a regexet lassítaná
        return None
    # mértékegység-utótag a cellában: "375 500 Ft", "40 óra", "6 nap", "1 175 kg" -> csak a szám
    s = re.sub(r"(ft|huf|óra|ora|nap|kg|tonna|t|db|fő|fo|kwh|m3|m³|liter|l|%)\.?$", "", s, flags=re.I).rstrip()
    s = re.sub(r"[\s\u00a0\u202f]", "", s)
    if not s:
        return None
    if re.fullmatch(r"-?\d{1,3}(\.\d{3})+", s):  # magyar ezres pont: "375.500" = 375 500
        s = s.replace(".", "")
    elif "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".")
    else:
        s = s.replace(",", ".")
    try:
        x = float(s)
    except ValueError:
        return None
    return x if math.isfinite(x) else None  # "nan", "inf", "1e999" nem szám (különben a kimenet 500-at adna)


def datum(v: Any) -> Optional[date]:
    """'2025-01-31', '2025.01.31.', datetime -> date."""
    if v is None or v == "":
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        # Excel dátum-sorszám (pl. 45654 = 2024-12-28); csak hihető tartományban
        if 20000 <= v <= 80000:
            return date(1899, 12, 30) + timedelta(days=int(v))
        return None
    s = str(v)
    m = re.search(r"(\d{4})[.\-/ ]\s*(\d{1,2})[.\-/ ]\s*(\d{1,2})", s)
    if m:
        e, h, n = int(m.group(1)), int(m.group(2)), int(m.group(3))
    else:
        m = re.search(r"(\d{1,2})[.\-/]\s*(\d{1,2})[.\-/]\s*(\d{4})", s)  # NN.HH.ÉÉÉÉ (magyar/európai sorrend)
        if not m:
            return None
        n, h, e = int(m.group(1)), int(m.group(2)), int(m.group(3))
    try:
        return date(e, h, n)
    except ValueError:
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
    return any(isinstance(v, str) and (norm(v).startswith(("osszesen", "osszes", "total", "mindosszesen", "evesossz"))
                                       or norm(v) == "ossz" or norm(v).endswith("osszesen") or v.strip() in ("Σ", "∑"))
               for v in ertekek.values())


# ---------- időszakok ----------

def napok(tol: date, ig: date) -> int:
    """Napok száma a zárt [tol, ig] időszakban; fordított időszaknál is legalább 1 (nincs nullával osztás)."""
    return abs((ig - tol).days) + 1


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

    Helyesbítő lánc (A <- H1 <- H2): minden olyan számla kiesik, amelyre egy másik hivatkozik, így csak a lánc
    utolsó tagja számít. A számlaszámokat írásmód-függetlenül (szóköz, kis- és nagybetű) vetjük össze.
    Ugyanaz a számla kétszer (azonos számlaszám és típus) csak egyszer számít.
    """
    tetelek = egyedi(tetelek)
    helyesbitett = {szamlaszam_kulcs(t.helyesbitett_szamlaszam) for t in tetelek
                    if t.helyesbitett_szamlaszam
                    and szamlaszam_kulcs(t.helyesbitett_szamlaszam) != szamlaszam_kulcs(t.szamlaszam)}
    out, latott = [], set()
    for t in tetelek:
        k = szamlaszam_kulcs(t.szamlaszam)
        if k and k in helyesbitett:
            continue
        if k:  # ugyanaz a számla kétszer: azonos szám, időszak és mennyiség (a gyűjtőszámla tételei megmaradnak)
            kulcs = (t.tipus, k, t.idoszak_tol, t.idoszak_ig, t.mennyiseg, t.egyseg)
            if kulcs in latott:
                continue
            latott.add(kulcs)
        out.append(t)
    return out


def szamlaszam_kulcs(s: Optional[str]) -> str:
    return re.sub(r"\s+", "", str(s or "")).upper()


def egyedi(tetelek: list[Tetel]) -> list[Tetel]:
    """Kétszer kinyert tétel (ugyanaz a fájl, oldal, sor és szöveg, mennyiség) csak egyszer számít."""
    out, latott = [], set()
    for t in tetelek:
        f = t.forras
        if f.szoveg:
            k = (t.tipus, f.fajl, f.oldal, f.lap, f.sor, f.szoveg, t.mennyiseg, t.egyseg)
            if k in latott:
                continue
            latott.add(k)
        out.append(t)
    return out


def forras_szoveg(f: Forras) -> str:
    s = f.fajl
    if f.lap:
        s += f" [{f.lap}]"
    if f.sor:
        s += f" {f.sor}. sor"
    if f.oldal:
        s += f" {f.oldal}. oldal"
    return s
