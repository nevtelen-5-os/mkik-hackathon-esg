"""Egyéb dokumentumok: PDF-es hulladékátadási igazolás (EWC-kód + kg/t) és a zaj-dokumentumok kiszűrése.

`zaj(dok) -> bool` / `zaj_ok(dok) -> str|None`: árajánlat, levél/tájékoztató, szerződés, díjbekérő, "nem számla"
nyilatkozatú dokumentum, és a teljes egészében tárgyéven kívüli (pl. 2024. decemberi / 2026. januári) kivonat vagy
számla NEM számít bele – az ok szövegesen visszaadható a figyelmeztetéshez. Az évhatáron átnyúló időszak
(2025.12.01.–2026.01.31.) NEM zaj (arányosítás a calc dolga).
"""
from __future__ import annotations

import re
import unicodedata
from typing import Optional

from esg.kinyer.alap import Dokumentum
from esg.models import Forras, Tetel

TARGYEV = 2025

_SP = "[    ]"
SZAM = rf"\d{{1,3}}(?:{_SP}\d{{3}})+(?:,\d{{1,4}})?|\d+(?:[,.]\d{{1,4}})?"


def _e(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")


def _hu(s: str) -> Optional[float]:
    s = re.sub(r"[\s   ]", "", s).replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


# ---------------------------------------------------------------- hulladék (PDF)

_EWC = re.compile(r"(?<![\d./-])(\d{2})[ .]?(\d{2})[ .]?(\d{2})(\*?)(?![\d,./-])")
_HMENNY = re.compile(rf"(?<![\d,.])({SZAM})\s*(tonna|t|kg)(?![\w/])", re.I)
_DATUM = re.compile(r"(20\d{2})\s*[.\-/]\s*(\d{1,2})\s*[.\-/]\s*(\d{1,2})\.?")
_HULLADEK_DOK = re.compile(r"hulladek|ewc|atveteli igazolas|atadas[- ]atveteli|szallitasi jegy|kuj|ktj|szallito level")


def hulladek_pdf(dok: Dokumentum) -> list[Tetel]:
    """Hulladékátadási/átvételi igazolás PDF-ben: soronként EWC-kód (pl. '15 01 01', '13 02 05*') + mennyiség
    (kg / t / tonna) a kód UTÁN. A tétel tipus='hulladek', termek='<EWC> <megnevezés>'; veszélyes (*) jelölve."""
    if not dok.oldalak or not _HULLADEK_DOK.search(_e(dok.szoveg)):
        return []
    out: list[Tetel] = []
    for oldal in dok.oldalak:
        for sor in oldal.sorok():
            sz = sor.szoveg
            e = _e(sz)
            if re.search(r"osszesen|mindosszesen|\bafa\b|fizetendo|adoszam|cegjegyzek|kuj|ktj|telephely azon", e):
                continue
            mk = _EWC.search(sz)
            if not mk or not (1 <= int(mk.group(1)) <= 20):
                continue
            utana = sz[mk.end():]
            mq = None
            for m in _HMENNY.finditer(utana):
                mq = m
                break
            if not mq:
                continue
            v = _hu(mq.group(1))
            if v is None or v <= 0:
                continue
            u = mq.group(2).lower()
            egys = "t" if u in ("t", "tonna") else "kg"
            kod = f"{mk.group(1)} {mk.group(2)} {mk.group(3)}{mk.group(4)}"
            nev = utana[:mq.start()].strip(" -–:;|")
            dm = _DATUM.search(sz)
            datum = f"{dm.group(1)}-{int(dm.group(2)):02d}-{int(dm.group(3)):02d}" if dm else None
            megj = "veszélyes hulladék (*)" if mk.group(4) else None
            conf = (round(sum(w.conf for w in sor.szavak) / len(sor.szavak) / 100.0, 3)
                    if oldal.forras == "ocr" and sor.szavak else None)
            out.append(Tetel(
                tipus="hulladek", mennyiseg=v, egyseg=egys, termek=(kod + (" " + nev if nev else ""))[:200],
                datum=datum, idoszak_tol=datum, idoszak_ig=datum,
                forras=Forras(fajl=oldal.fajl or dok.fajl, oldal=oldal.oldal, szoveg=sz.strip()),
                megjegyzes=megj, szkennelt=dok.szkennelt or oldal.forras == "ocr", ocr_bizonyossag=conf))
    return out


# ---------------------------------------------------------------- zaj

_SZAMLA_JEL = re.compile(r"szamla\s*(?:sor)?szama|szamlaszam|szamla sorszam|kivonat|elszamolt|fizetendo|"
                         r"teljesitesi idoszak|elszamolasi idoszak|hulladek.{0,20}igazolas|atveteli igazolas")
_DAT2 = r"(20\d{2})\s*[.\-/]\s*(\d{1,2})\s*[.\-/]\s*(\d{1,2})\.?"
_IDOSZAK = re.compile(rf"(?:idoszak\w*|tol\s*-?\s*ig|periodus)\s*:?\s*{_DAT2}\s*[-–—]+\s*{_DAT2}")
_TELJESITES = re.compile(rf"(?:teljesites(?:i)?(?:\s*(?:datuma|napja|ideje))?|toltes napja|szallitas napja|"
                         rf"atadas (?:napja|datuma)|tranzakcio)\s*:?\s*{_DAT2}")


def _cim(dok: Dokumentum) -> str:
    """Az első oldal felső ~12 sora (cím/fejléc), ékezet nélkül."""
    if not dok.oldalak:
        return ""
    return "\n".join(_e(s.szoveg) for s in dok.oldalak[0].sorok()[:12])


def zaj_ok(dok: Dokumentum, targyev: int = TARGYEV) -> Optional[str]:
    """Miért NEM számít bele a dokumentum (None = beleszámít)."""
    if not dok.oldalak:
        return None
    e = _e(dok.szoveg)
    cim = _cim(dok)
    szamlaszeru = bool(_SZAMLA_JEL.search(e))

    kivonat = dok.tipus == "uzemanyag_kivonat" or "kivonat" in cim
    # a kártyakivonat gyakran írja: "a kivonat nem számla" – az mégis a fogyasztás forrása, NEM zaj
    if not kivonat and re.search(r"nem minosul szamlanak|nem helyettesiti a szamlat|szamlanak nem minosul", e):
        return "a dokumentum saját nyilatkozata szerint nem számla"
    if re.search(r"\b(?:dijbekero|proforma|pro forma|elolegbekero)\b", cim):
        return "díjbekérő/proforma – nem teljesítést igazoló számla (a végszámla számít)"
    if re.search(r"\b(?:arajanlat|ajanlat|ajanlatkeres|arkalkulacio|koltsegbecsles)\b", cim) and \
            not re.search(r"szamla\s*(?:sor)?szama|szamlaszam", e):
        return "árajánlat – nem tényleges fogyasztás"
    if re.search(r"szerzodes\b|szerzodes$|altalanos szerzodesi feltetelek|aszf\b|megallapodas\b", cim) and not szamlaszeru:
        return "szerződés/ÁSZF – nem tartalmaz elszámolt fogyasztást"
    if re.search(r"tisztelt\b|tajekoztat|ertesites|felszolitas|fizetesi emlekezteto|hirlevel|udvozlettel", e) and \
            not szamlaszeru:
        return "levél/tájékoztató – nem számla vagy kivonat"

    # tárgyéven kívüli dokumentum: az elszámolt időszak (vagy teljesítési nap) TELJESEN a tárgyéven kívül
    m = _IDOSZAK.search(e)
    if m:
        tol, ig = int(m.group(1)), int(m.group(4))
        if ig < targyev:
            return f"tárgyéven kívüli időszak ({m.group(1)}.{int(m.group(2)):02d} – {m.group(4)}.{int(m.group(5)):02d}): {targyev} előtti"
        if tol > targyev:
            return f"tárgyéven kívüli időszak ({m.group(1)}.{int(m.group(2)):02d} – {m.group(4)}.{int(m.group(5)):02d}): {targyev} utáni"
        return None
    # folyamatos szolgáltatásnál (közmű) a teljesítés napja lehet a következő év elején is a tárgyévi fogyasztásra
    # (ÁFA-szabály) – ott csak az elszámolási időszak dönt
    m = _TELJESITES.search(e) if dok.tipus not in ("villamos_energia", "foldgaz", "tavho", "viz") else None
    if m:
        ev = int(m.group(1))
        if ev != targyev:
            return f"tárgyéven kívüli teljesítés ({m.group(1)}.{int(m.group(2)):02d}.{int(m.group(3)):02d}.)"
        return None
    # kivonat: tranzakciós dátumok – ha MIND a tárgyéven kívül esik
    if kivonat:
        evek = [int(x) for x in re.findall(r"(?<!\d)(20\d{2})\s*[.\-/]\s*\d{1,2}\s*[.\-/]\s*\d{1,2}", dok.szoveg)]
        if len(evek) >= 3 and all(y != targyev for y in evek):
            return f"tárgyéven kívüli kivonat (minden dátum {min(evek)}–{max(evek)})"
    return None


def zaj(dok: Dokumentum, targyev: int = TARGYEV) -> bool:
    """True, ha a dokumentum nem számít bele (ok: zaj_ok())."""
    return zaj_ok(dok, targyev) is not None
