"""Címke -> érték keresés az oldal elrendezése (szavak koordinátái) alapján.

API (a számla-kinyerők erre építenek):
    ertek(oldalak, cimkek, egysegek=None) -> list[Talalat]
    tabla(oldal, fejlec_cimkek) -> list[dict]

Címke-illesztés: ékezet- és kisbetű-független, OCR-tűrő (szerkesztési távolság a címke hosszához
skálázva), a címke szavai összetapadhatnak / szétválhatnak ("Villamosenergia" ~ "Villamos energia"),
a zárójeles/szögletes betoldások ("(égéshő alapján)", "(kWh)", "[m³]") az illesztésnél kimaradnak, a
bennük lévő mértékegység viszont egység-tippként él.

Érték keresése egy címke-előforduláshoz, ebben a sorrendben:
  1. ugyanabban a sorban jobbra (legközelebbi szám; egység a szám után, vagy a címke zárójeléből),
  2. közvetlenül alatta, a címke oszlopsávjában (összesítő dobozok: címke fölül, érték alul),
  3. ha a címke sora táblázatfejléc: az oszlop cellái lefelé, az "Összesen" sor külön (mod="osszesen").
Minden találat bizonyossággal jön; a hívó dönt. Nem talált érték -> nincs Talalat (nincs kitalált szám).
"""
from __future__ import annotations

import re
import unicodedata
from functools import lru_cache
from dataclasses import dataclass
from typing import Iterable, Optional

from .alap import Oldal, Sor, Szo

# ---------------------------------------------------------------- szamok.py (más agent) + tartalék
try:  # pragma: no cover - attól függ, kész-e már a szamok.py
    from .szamok import szamok_sorban as _ext_szamok_sorban  # type: ignore
except Exception:  # noqa: BLE001
    _ext_szamok_sorban = None
try:  # pragma: no cover
    from .szamok import egyseg as _ext_egyseg  # type: ignore
except Exception:  # noqa: BLE001
    _ext_egyseg = None


@dataclass
class Talalat:
    ertek: float
    egyseg: Optional[str]
    cimke: str                 # a keresett címke (ahogy a hívó megadta)
    oldal: int
    sor_szoveg: str            # az érték sorának szövege
    bizonyossag: float         # 0..1
    x0: float = 0.0            # az érték helye
    y0: float = 0.0
    mod: str = "jobbra"        # jobbra | alatta | oszlop | osszesen
    cimke_szoveg: str = ""     # a dokumentumban talált címke-szöveg
    fajl: str = ""
    nyers: str = ""            # a szám eredeti szövege


# ---------------------------------------------------------------- normalizálás, fuzzy

def _ekezet_nelkul(s: str) -> str:
    s = unicodedata.normalize("NFKD", s)
    return "".join(c for c in s if not unicodedata.combining(c))


@lru_cache(maxsize=65536)
def norm(s: str) -> str:
    """Ékezet nélküli, kisbetűs, csak [a-z0-9] (szóközök nélkül)."""
    s = _ekezet_nelkul(s).lower().replace("³", "3").replace("²", "2")
    return re.sub(r"[^a-z0-9]", "", s)


@lru_cache(maxsize=65536)
def _tavolsag(a: str, b: str, max_d: int) -> int:
    """Levenshtein-távolság, max_d fölött korán kilép (max_d+1-et ad)."""
    if abs(len(a) - len(b)) > max_d:
        return max_d + 1
    elozo = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        akt = [i] + [0] * len(b)
        legkisebb = i
        for j, cb in enumerate(b, 1):
            akt[j] = min(elozo[j] + 1, akt[j - 1] + 1, elozo[j - 1] + (ca != cb))
            legkisebb = min(legkisebb, akt[j])
        if legkisebb > max_d:
            return max_d + 1
        elozo = akt
    return elozo[-1]


def _megengedett(n: int) -> int:
    if n <= 4:
        return 0
    if n <= 10:
        return 1
    if n <= 20:
        return 2
    return 3


_ZAROJEL = re.compile(r"[\(\[][^\(\)\[\]]*[\)\]]")


def _cimke_kulcs(cimke: str) -> str:
    return norm(_ZAROJEL.sub(" ", cimke))


# ---------------------------------------------------------------- egységek

_EGYSEG = [
    (r"kvarh", "kvarh"), (r"gwh", "GWh"), (r"mwh", "MWh"), (r"kwh", "kWh"), (r"wh", "Wh"),
    (r"(g?n|s)?m3|kobm(eter)?|m\^?3", "m3"), (r"liter|litre|ltr|l", "l"),
    (r"gj", "GJ"), (r"mj", "MJ"), (r"kg", "kg"), (r"t|tonna", "t"), (r"db|pcs|darab", "db"),
    (r"ft|huf", "Ft"), (r"eur", "EUR"),
]


@lru_cache(maxsize=8192)
def egyseg_norm(s: str | None) -> Optional[str]:
    """Egység-szöveg -> kanonikus ('kWh', 'm3', 'MJ', ...). Arány ('Ft/kWh', 'MJ/nm³') -> 'Ft/kWh' alakban
    marad, hogy véletlenül se legyen mennyiségi egység. Ismeretlen -> None."""
    if not s:
        return None
    s = s.strip().strip(".,;:()[]|!")
    if not s:
        return None
    if re.fullmatch(r"(g?n|s)?m[?3³²°*\"'Ãi]?", s, flags=re.I):   # OCR: 'm?', 'm²', 'm°', 'mi', 'm' -> m³
        return "m3"
    if "/" in s:
        reszek = [egyseg_norm(r) for r in s.split("/", 1)]
        if all(reszek):
            return f"{reszek[0]}/{reszek[1]}"
        return None
    n = norm(s)
    if not n:
        return None
    for minta, kanon in _EGYSEG:
        if re.fullmatch(minta, n):
            return kanon
    for kulcs, kanon in (("kwh", "kWh"), ("mwh", "MWh"), ("gwh", "GWh"), ("kvarh", "kvarh"), ("liter", "l")):
        if len(n) >= 3 and _tavolsag(n, kulcs, 1) <= 1:      # OCR: 'kwn', 'kVVh' -> kWh
            return kanon
    if _ext_egyseg is not None:
        try:
            e = _ext_egyseg(s)
        except Exception:  # noqa: BLE001
            e = None
        if e:
            return e
    return None


def _egyseg_tipp(szoveg: str) -> Optional[str]:
    """Zárójeles/szögletes betoldásból egység: '(kWh)', '[m³]', '(Ft/kWh)'."""
    for m in _ZAROJEL.finditer(szoveg):
        e = egyseg_norm(m.group(0)[1:-1])
        if e:
            return e
    return None


# ---------------------------------------------------------------- számok egy sor szavaiból

_SZAM_RE = re.compile(r"[-−–+]?\d{1,3}(?:[  .]\d{3})+(?:,\d+)?(?![\d])|[-−–+]?\d+(?:[.,]\d+)?")


def _tartalek_szamok_sorban(s: str):
    ki = []
    for m in _SZAM_RE.finditer(s):
        raw = m.group(0)
        t = raw.replace(" ", " ").replace("−", "-").replace("–", "-")
        if re.fullmatch(r"[-+]?\d{1,3}(?:[ .]\d{3})+(?:,\d+)?", t):
            t = t.replace(" ", "").replace(".", "").replace(",", ".")
        else:
            t = t.replace(",", ".")
        try:
            ki.append((float(t), raw, m.start(), m.end()))
        except ValueError:
            continue
    return ki


def _szamok_sorban(s: str):
    if _ext_szamok_sorban is not None:
        try:
            return list(_ext_szamok_sorban(s))
        except Exception:  # noqa: BLE001
            pass
    return _tartalek_szamok_sorban(s)


@dataclass
class _Szam:
    ertek: float
    nyers: str
    i0: int          # első szó indexe (a sor szavai közt)
    i1: int          # utolsó szó indexe
    x0: float
    x1: float
    egyseg: Optional[str]
    ar: bool         # Ft/kWh-szerű egységár vagy pénzösszeg


_DATUM_SZO = re.compile(r"\d{4}[.\-/]\d{1,2}[.\-/]\d{1,2}|\d{1,2}[.\-/]\d{1,2}[.\-/]\d{2,4}|\d{4}\.\d{2}\.?$")
_AZONOSITO_SZO = re.compile(r"[A-Za-zÁÉÍÓÖŐÚÜŰáéíóöőúüű]+[-/]?\d|\d+-\d+-\d+|\d+[-/]\d+[-/]")


def _rossz_szo(t: str) -> bool:
    """Dátum, adószám, sorszám, betű+szám azonosító – nem mennyiség."""
    t = t.strip("(),;:")
    if _DATUM_SZO.search(t) or _AZONOSITO_SZO.search(t):
        return True
    return False


def _hasadek(szavak: list[Szo]) -> float:
    hs = [s.y1 - s.y0 for s in szavak if s.y1 > s.y0]
    h = sorted(hs)[len(hs) // 2] if hs else 10.0
    return max(h, 1.0)


def _sor_szamai(szavak: list[Szo]) -> list[_Szam]:
    """A sor szavaiból számok (ezres tagolás szavakon át is), helyükkel és a mögöttük álló egységgel.
    Nagy (oszlopnyi) hézagon át nem fűz össze számokat."""
    if not szavak:
        return []
    h = _hasadek(szavak)
    reszek, spanok = [], []
    poz = 0
    for i, sz in enumerate(szavak):
        if i:
            gap = sz.x0 - szavak[i - 1].x1
            sep = "  |  " if gap > 1.0 * h else " "
            reszek.append(sep)
            poz += len(sep)
        spanok.append((poz, poz + len(sz.szoveg)))
        reszek.append(sz.szoveg)
        poz += len(sz.szoveg)
    s = "".join(reszek)
    ki: list[_Szam] = []
    for tal in _szamok_sorban(s):
        ertek, nyers, a, b = tal[0], tal[1], tal[2], tal[3]
        if ertek is None:
            continue
        idx = [i for i, (p, q) in enumerate(spanok) if p < b and q > a]
        if not idx:
            continue
        i0, i1 = idx[0], idx[-1]
        # a számot tartalmazó szavak: dátum / azonosító része -> nem érték
        if any(_rossz_szo(szavak[i].szoveg) for i in range(i0, i1 + 1)):
            continue
        # a szám ne legyen betűs szó belsejében (pl. 'M3', 'E01') – kivéve: a szám után tapadó egység
        p0 = spanok[i0][0]
        if a > p0 and re.search(r"[A-Za-zÀ-ž]", s[p0:a]):
            continue
        utana = s[b:spanok[i1][1]]
        egys = None
        if utana.strip():
            egys = egyseg_norm(utana)
            if egys is None and re.search(r"[A-Za-zÀ-ž]", utana) and not utana.startswith("%"):
                continue
            if utana.strip().startswith("%"):
                egys = "%"
        if egys is None and i1 + 1 < len(szavak) and szavak[i1 + 1].x0 - szavak[i1].x1 <= 1.5 * h:
            kov = szavak[i1 + 1].szoveg
            egys = egyseg_norm(kov)
            if egys is None and kov.strip() == "%":
                egys = "%"
            elif egys is None and re.fullmatch(r"[A-Za-zÀ-ž]{1,4}\.?", kov.strip("()[]|!:;,")):
                # ismeretlen rövid egység közvetlenül a szám után ('3 hó', '2 alk.') – nyersen marad,
                # így egységszűrésnél nem keveredik a kért mennyiségek közé
                egys = kov.strip("()[]|!:;,")
        ar = bool(egys and (egys in ("Ft", "EUR") or egys.startswith("Ft/") or egys.startswith("EUR/")))
        ki.append(_Szam(float(ertek), nyers, i0, i1, szavak[i0].x0, szavak[i1].x1, egys, ar))
    return ki


# ---------------------------------------------------------------- sorok (ferdeség-tűrő)

@lru_cache(maxsize=65536)
def _zaj(t: str) -> bool:
    """OCR-zaj / keretvonal-maradék: üres, vagy egyetlen nem-számjegy karakter ('j', '!', '|', 'Í')."""
    n = norm(t)
    return not n or (len(n) == 1 and not n.isdigit())


def _ferdeseg(szavak: list[Szo]) -> float:
    """Az oldal maradék ferdesége (dy/dx) szomszédos szópárokból, medián; szövegrétegnél ~0."""
    if len(szavak) < 6:
        return 0.0
    rend = sorted(szavak, key=lambda w: w.x0)
    lejtok = []
    for w in szavak:
        h = max(w.y1 - w.y0, 1.0)
        kw = (w.y0 + w.y1) / 2
        legjobb = None
        for v in rend:
            if v.x0 < w.x1 - 1 or v.x0 > w.x1 + 3 * h:
                continue
            dy = (v.y0 + v.y1) / 2 - kw
            if abs(dy) > 0.6 * h or abs((v.y1 - v.y0) - h) > 0.5 * h:
                continue
            if legjobb is None or v.x0 < legjobb.x0:
                legjobb = v
        if legjobb is not None:
            dx = (legjobb.x0 + legjobb.x1) / 2 - (w.x0 + w.x1) / 2
            if dx > h:
                lejtok.append(((legjobb.y0 + legjobb.y1) / 2 - kw) / dx)
    if len(lejtok) < 5:
        return 0.0
    lejtok.sort()
    m = lejtok[len(lejtok) // 2]
    return m if abs(m) <= 0.1 else 0.0


def sorok_ferden(oldal: Oldal) -> list[Sor]:
    """Mint Oldal.sorok(), de az OCR-oldal maradék ferdeségét kiegyenlítve csoportosít (a Sor y0/y1 a
    kiegyenesített koordináta; a szavak eredeti koordinátái változatlanok)."""
    szavak = [w for w in oldal.szavak if w.szoveg and w.szoveg.strip()]
    if not szavak:
        return []
    m = _ferdeseg(szavak) if oldal.forras != "szoveg" else 0.0
    if m == 0.0:
        return oldal.sorok()

    def ky(w: Szo) -> float:
        return (w.y0 + w.y1) / 2 - m * (w.x0 + w.x1) / 2

    hs = sorted(max(w.y1 - w.y0, 1.0) for w in szavak)
    hmed = hs[len(hs) // 2]
    csop: list[list[Szo]] = []
    kozep: list[float] = []
    for w in sorted(szavak, key=ky):
        k = ky(w)
        if csop and abs(k - kozep[-1]) <= 0.5 * hmed:
            csop[-1].append(w)
            kozep[-1] = sum(ky(v) for v in csop[-1]) / len(csop[-1])
        else:
            csop.append([w])
            kozep.append(k)
    ki = []
    for ws, k in zip(csop, kozep):
        ws.sort(key=lambda w: w.x0)
        h = max(w.y1 - w.y0 for w in ws)
        ki.append(Sor(ws, k - h / 2, k + h / 2))
    return ki


# ---------------------------------------------------------------- címke-illesztés egy sorban

@dataclass
class _CimkeHely:
    i0: int
    i1: int          # utolsó illesztett szó (zárójeles betoldások nélkül)
    tav: int
    egyseg_tipp: Optional[str]
    veg: int         # utolsó szó indexe a címke mögötti zárójeles betoldásokkal együtt


def _zarojeles_indexek(szavak: list[Szo]) -> set[int]:
    """Zárójeles / szögletes betoldás szavai. Csoport csak '(' vagy '[' kezdetű szónál nyílik, és csak akkor
    számít, ha legfeljebb 5 szón belül ')' / ']' végű szó zárja (OCR-keretvonalból lett '[' ne nyeljen sort)."""
    bent: set[int] = set()
    i = 0
    while i < len(szavak):
        t = szavak[i].szoveg.strip()
        if t[:1] in "([":
            for j in range(i, min(len(szavak), i + 5)):
                u = szavak[j].szoveg.strip().rstrip(".,:;")
                if u[-1:] in ")]" and (j > i or len(u) > 1):
                    bent.update(range(i, j + 1))
                    i = j
                    break
        i += 1
    return bent


def _illeszt(szavak: list[Szo], kulcs: str) -> list[_CimkeHely]:
    """A címke összes előfordulása a sorban. Először a zárójeles betoldások kihagyásával, aztán (OCR: a
    keretvonalból lett zárójel ne takarja el a címkét) nélküle; átfedő találatok közül az első marad."""
    if not kulcs:
        return []
    zar = _zarojeles_indexek(szavak)
    ki = _illeszt1(szavak, kulcs, zar, zar)
    if zar:
        for h in _illeszt1(szavak, kulcs, set(), zar):
            if not any(h.i0 <= k.i1 and k.i0 <= h.i1 for k in ki):
                ki.append(h)
    ki.sort(key=lambda h: h.i0)
    return ki


def _illeszt1(szavak: list[Szo], kulcs: str, kihagy: set[int], zar: set[int]) -> list[_CimkeHely]:
    # (szó index, normált) a nem-zárójeles, nem-üres szavakra
    elemek = [(i, norm(sz.szoveg)) for i, sz in enumerate(szavak) if i not in kihagy]
    elemek = [(i, n) for i, n in elemek if n and not (_zaj(szavak[i].szoveg) and len(kulcs) > 2)]
    max_d = _megengedett(len(kulcs))
    talalatok: list[_CimkeHely] = []
    k = 0
    while k < len(elemek):
        legjobb = None
        osszefuz = ""
        for m in range(k, len(elemek)):
            osszefuz += elemek[m][1]
            if len(osszefuz) > len(kulcs) + max_d:
                break
            if len(osszefuz) >= len(kulcs) - max_d:
                d = _tavolsag(osszefuz, kulcs, max_d)
                if d <= max_d and (legjobb is None or d < legjobb[1]):
                    legjobb = (m, d)
        if legjobb is None:
            k += 1
            continue
        i0, i1 = elemek[k][0], elemek[legjobb[0]][0]
        # a címke mögötti zárójeles betoldások (egység-tipp) – a címke részének számítanak
        veg = i1
        tipp_szoveg = " ".join(szavak[j].szoveg for j in range(i0, i1 + 1))
        j = i1 + 1
        while j < len(szavak) and (j in zar or _zaj(szavak[j].szoveg)):
            veg = j
            j += 1
        tipp_szoveg += " " + " ".join(szavak[q].szoveg for q in range(i1 + 1, veg + 1))
        talalatok.append(_CimkeHely(i0, i1, legjobb[1], _egyseg_tipp(tipp_szoveg), veg))
        k = elemek.index(next(e for e in elemek if e[0] == i1)) + 1
    return talalatok


# ---------------------------------------------------------------- sor-szegmensek (oszlopnyi hézag)

def _szegmensek(szavak: list[Szo]) -> list[tuple[int, int]]:
    """Oszlopnyi hézaggal elválasztott szócsoportok [(első, utolsó index)]; az OCR-zaj ('!', 'j', '|')
    nem nyit új csoportot és nem számít a hézagba."""
    if not szavak:
        return []
    h = _hasadek(szavak)
    ki = []
    a = 0
    elozo_x1 = szavak[0].x1
    for i in range(1, len(szavak)):
        if _zaj(szavak[i].szoveg):
            continue
        if szavak[i].x0 - elozo_x1 > 1.5 * h:
            ki.append((a, i - 1))
            a = i
        elozo_x1 = szavak[i].x1
    ki.append((a, len(szavak) - 1))
    return ki


def _osszesen_sor(sor: Sor) -> bool:
    n = " ".join(norm(s.szoveg) for s in sor.szavak)
    return bool(re.search(r"\b(osszesen|osszesites|mindosszesen|vegosszeg|total|summa|egyutt)\b", n))


_FEJLEC_SZAVAK = {"megnevezes", "tetel", "termek", "mennyiseg", "menny", "egysegar", "netto", "brutto", "afa",
                  "dijtetel", "egyseg", "me", "ertek", "datum", "honap",
                  "quantity", "amount", "unit", "price", "description", "liter", "rendszam"}


def _fejlec_sor(sor: Sor) -> bool:
    """Táblázatfejléc: mennyiségi szám nélküli sor, legalább 3 oszlopnyi szöveg (hézaggal tagolt csoportok),
    vagy legalább 3 szó, köztük zárójeles egység-tipp ('(kWh)') vagy tipikus fejlécszó ('Egységár')."""
    if _sor_szamai(sor.szavak):
        return False
    szoveges = [s for s in sor.szavak if norm(s.szoveg)]
    if len(szoveges) < 3:
        return False
    if len(_szegmensek(sor.szavak)) >= 3:
        return True
    if _egyseg_tipp(sor.szoveg):
        return True
    return sum(norm(s.szoveg) in _FEJLEC_SZAVAK for s in szoveges) >= 2


def _cimkezett(lent: Sor, sz: _Szam) -> bool:
    """A szám előtt (ugyanabban a szegmensben) szöveges szó áll -> egy másik címke-érték pár, nem cella."""
    szavak = lent.szavak
    for a, b in _szegmensek(szavak):
        if a <= sz.i0 <= b:
            return any(norm(szavak[i].szoveg) and not re.search(r"\d", szavak[i].szoveg)
                       and egyseg_norm(szavak[i].szoveg) is None for i in range(a, sz.i0))
    return False


# ---------------------------------------------------------------- érték-keresés

def _egyseg_ok(szam: _Szam, tipp: Optional[str], egysegek: Optional[list[str]]) -> tuple[bool, float, Optional[str]]:
    """(elfogadható?, bizonyosság-szorzó, végső egység)."""
    e = szam.egyseg or tipp
    if szam.ar and (szam.egyseg or "").startswith(("Ft/", "EUR/")):
        # egységár sosem mennyiség, ha mennyiségi egységet kérnek
        if egysegek and not any(egyseg_norm(x) == szam.egyseg for x in egysegek):
            return False, 0.0, e
    if not egysegek:
        return True, 1.0, e
    kert = {egyseg_norm(x) or x for x in egysegek}
    if e is None:
        return True, 0.75, None
    if e in kert:
        return True, 1.0, e
    return False, 0.0, e


def _conf(szavak: Iterable[Szo]) -> float:
    cs = [s.conf for s in szavak]
    if not cs:
        return 1.0
    return max(0.3, min(1.0, min(cs) / 100.0 + 0.1))


def _jobbra(sor: Sor, hely: _CimkeHely, egysegek) -> Optional[tuple[_Szam, float]]:
    szavak = sor.szavak
    szamok = [s for s in _sor_szamai(szavak) if s.i0 > hely.veg]
    if not szamok:
        return None
    zar = _zarojeles_indexek(szavak)
    segm = _szegmensek(szavak)
    seg_of = {}
    for si, (a, b) in enumerate(segm):
        for i in range(a, b + 1):
            seg_of[i] = si
    cimke_seg = seg_of[hely.i1]
    for sz in szamok:
        if sz.i0 in zar:          # zárójeles szám a címke után (pl. "(11,5 kg)") – nem az érték
            continue
        kozte = [i for i in range(hely.veg + 1, sz.i0) if i not in zar and not _zaj(szavak[i].szoveg)]
        # legfeljebb a következő szegmensig keresünk; egy közbeékelt szöveges szegmens (másik mező) megállít
        if seg_of[sz.i0] - cimke_seg > 1:
            return None
        if seg_of[sz.i0] == cimke_seg + 1 and any(seg_of[i] == cimke_seg + 1 and i < sz.i0 for i in kozte) and len(kozte) > 2:
            return None
        if len(kozte) > 3:
            return None
        ok, szorzo, _ = _egyseg_ok(sz, hely.egyseg_tipp, egysegek)
        if not ok:
            # a sorban jobbra lévő következő szám még lehet a jó (pl. 'kWh … Ft/kWh')
            continue
        return sz, szorzo * (1.0 - 0.07 * len(kozte))
    return None


def _oszlop_sav(sor: Sor, hely: _CimkeHely, szelesseg: float) -> tuple[float, float, float]:
    """(címke x0, jobb határ, bal határ) a címke alatti keresésre."""
    szavak = sor.szavak
    x0 = szavak[hely.i0].x0
    jobb = szelesseg + 1
    for j in range(hely.veg + 1, len(szavak)):
        if norm(szavak[j].szoveg):
            jobb = szavak[j].x0
            break
    bal = szavak[hely.i0 - 1].x1 if hely.i0 > 0 else -1.0
    return x0, jobb, bal


def _savban(sz: _Szam, x0: float, jobb: float, bal: float) -> bool:
    kozep = (sz.x0 + sz.x1) / 2
    return sz.x1 > x0 and sz.x0 < jobb and kozep > bal


def _keres_sorban(oldal: Oldal, sorok: list[Sor], si: int, hely: _CimkeHely, cimke: str,
                  egysegek, cimke_conf: float) -> list[Talalat]:
    sor = sorok[si]
    szavak = sor.szavak
    cimke_szoveg = " ".join(s.szoveg for s in szavak[hely.i0:hely.veg + 1])
    alap = cimke_conf * (1.0 - 0.08 * hely.tav)

    def tal(sz: _Szam, s: Sor, mod: str, biz: float) -> Talalat:
        _, _, e = _egyseg_ok(sz, hely.egyseg_tipp, egysegek)
        return Talalat(ertek=sz.ertek, egyseg=e, cimke=cimke, oldal=oldal.oldal, sor_szoveg=s.szoveg,
                       bizonyossag=round(max(0.0, min(1.0, biz)), 3), x0=sz.x0, y0=s.y0, mod=mod,
                       cimke_szoveg=cimke_szoveg, fajl=oldal.fajl, nyers=sz.nyers)

    # 1. ugyanabban a sorban jobbra
    j = _jobbra(sor, hely, egysegek)
    if j:
        sz, szorzo = j
        return [tal(sz, sor, "jobbra", 0.97 * alap * szorzo * _conf(szavak[sz.i0:sz.i1 + 1]))]
    # ha a címke mögött (a saját szegmensében) már van szám, de nem fogadtuk el, ne keressünk alatta
    x0, jobb, bal = _oszlop_sav(sor, hely, oldal.szelesseg)
    lx0 = szavak[hely.i0].x0
    lx1 = max(w.x1 for w in szavak[hely.i0:hely.veg + 1])
    lh = max(sor.y1 - sor.y0, 1.0)

    def igazitas(s: _Szam) -> float:
        """Mennyire áll a szám a címke alatt (bal-, közép- vagy jobbra zárt oszlop)."""
        return min(abs(s.x0 - lx0), abs(s.x1 - lx1), abs((s.x0 + s.x1) / 2 - (lx0 + lx1) / 2))
    h = max(sor.y1 - sor.y0, 1.0)
    fejlec = _fejlec_sor(sor)

    # 2./3. alatta
    ki: list[Talalat] = []
    elozo_y1 = sor.y1
    for k in range(si + 1, len(sorok)):
        lent = sorok[k]
        if lent.y0 - elozo_y1 > 2.5 * h:          # üres sáv: vége a blokknak
            break
        szamok = [s for s in _sor_szamai(lent.szavak) if _savban(s, x0, jobb, bal)]
        if not fejlec or not _osszesen_sor(lent):
            szamok = [s for s in szamok if not _cimkezett(lent, s)]
        if fejlec:
            if not szamok and _osszesen_sor(lent):
                break
            if not szamok:
                # nincs érték az oszlopban: sima szöveges sor (pl. tétel-folytatás) -> lépünk tovább,
                # de egy újabb fejléc-szerű sor után megállunk
                if _fejlec_sor(lent) and not _osszesen_sor(lent):
                    break
                elozo_y1 = lent.y1
                continue
            # táblázatban a cella a fejléc alatt áll: átfedés a (kicsit kiszélesített) fejléccel
            szamok = [s for s in szamok if s.x1 > lx0 - 2 * lh and s.x0 < lx1 + 2 * lh]
            if not szamok:
                if _osszesen_sor(lent):
                    break
                elozo_y1 = lent.y1
                continue
            sz = min(szamok, key=igazitas)
            ok, szorzo, _ = _egyseg_ok(sz, hely.egyseg_tipp, egysegek)
            if ok:
                if _osszesen_sor(lent):
                    ki.append(tal(sz, lent, "osszesen", 0.9 * alap * szorzo * _conf(lent.szavak)))
                    break
                ki.append(tal(sz, lent, "oszlop", 0.8 * alap * szorzo * _conf(lent.szavak)))
            elozo_y1 = lent.y1
            continue
        # nem fejléc: egyetlen érték közvetlenül alatta (legfeljebb 2 sorral lejjebb)
        if szamok:
            for sz in szamok:
                ok, szorzo, _ = _egyseg_ok(sz, hely.egyseg_tipp, egysegek)
                if ok:
                    return [tal(sz, lent, "alatta", 0.85 * alap * szorzo * _conf(lent.szavak))]
            return []
        if k - si >= 2:
            break
        # ha az alatta lévő sorban a sávban szöveg van (másik címke), az nem érték -> megállunk
        if any(_savban(_Szam(0, "", 0, 0, w.x0, w.x1, None, False), x0, jobb, bal) and norm(w.szoveg)
               for w in lent.szavak):
            break
        elozo_y1 = lent.y1
    return ki


def ertek(oldalak, cimkek: list[str], egysegek: list[str] | None = None) -> list[Talalat]:
    """Minden címke minden előfordulásához a hozzá tartozó érték(ek). Bizonyosság szerint csökkenő sorrend
    (azonos bizonyosságnál dokumentum-sorrend). `oldalak`: Oldal, list[Oldal] vagy Dokumentum."""
    if isinstance(oldalak, Oldal):
        oldalak = [oldalak]
    elif hasattr(oldalak, "oldalak"):
        oldalak = oldalak.oldalak
    if isinstance(cimkek, str):
        cimkek = [cimkek]
    kulcsok = [(c, _cimke_kulcs(c)) for c in cimkek]
    ki: list[Talalat] = []
    lattuk = set()
    for oldal in oldalak:
        sorok = sorok_ferden(oldal)
        for si, sor in enumerate(sorok):
            for cimke, kulcs in kulcsok:
                for hely in _illeszt(sor.szavak, kulcs):
                    cconf = _conf(sor.szavak[hely.i0:hely.i1 + 1])
                    for t in _keres_sorban(oldal, sorok, si, hely, cimke, egysegek, cconf):
                        kulcs_t = (oldal.fajl, t.oldal, round(t.x0, 1), round(t.y0, 1), t.cimke)
                        if kulcs_t in lattuk:
                            continue
                        lattuk.add(kulcs_t)
                        ki.append(t)
    rend = {id(t): i for i, t in enumerate(ki)}
    ki.sort(key=lambda t: (-t.bizonyossag, rend[id(t)]))
    return ki


# ---------------------------------------------------------------- táblázat

def tabla(oldal: Oldal, fejlec_cimkek: list[str]) -> list[dict]:
    """Egyszerű táblázat kiolvasása. A fejlécsor az, amelyikben a legtöbb fejléc-címke megtalálható
    (legalább 2, vagy 1 ha csak egyet kértek). Oszlophatárok a fejlécszavak közti félutaknál.
    Sorok a fejléc alatt az első üres sávig / összesen-sorig.
    Minden sor: {cimke: cella-szöveg ('' ha üres), '_sor_szoveg': str, '_y': float, '_osszesen': bool,
    '_szamok': {cimke: float|None}}. Az összesen-sor (ha van) az utolsó elem, '_osszesen': True."""
    sorok = sorok_ferden(oldal)
    kulcsok = [(c, _cimke_kulcs(c)) for c in fejlec_cimkek]
    min_db = 1 if len(kulcsok) == 1 else 2
    legjobb = None
    for si, sor in enumerate(sorok):
        talalt = {}
        for c, k in kulcsok:
            h = _illeszt(sor.szavak, k)
            if h:
                talalt[c] = (sor.szavak[h[0].i0].x0, sor.szavak[h[0].veg].x1)
        if len(talalt) >= min_db and (legjobb is None or len(talalt) > len(legjobb[1])):
            legjobb = (si, talalt)
    if legjobb is None:
        return []
    si, talalt = legjobb
    oszlopok = sorted(talalt.items(), key=lambda kv: kv[1][0])
    hatarok = []  # (cimke, bal, jobb)
    for i, (c, (a, b)) in enumerate(oszlopok):
        bal = -1e9 if i == 0 else (oszlopok[i - 1][1][1] + a) / 2
        jobb = 1e9 if i == len(oszlopok) - 1 else (b + oszlopok[i + 1][1][0]) / 2
        hatarok.append((c, bal, jobb))
    fej = sorok[si]
    h = max(fej.y1 - fej.y0, 1.0)
    ki: list[dict] = []
    elozo_y1 = fej.y1
    for sor in sorok[si + 1:]:
        if sor.y0 - elozo_y1 > 2.5 * h:
            break
        cellak = {c: [] for c, _, _ in hatarok}
        for w in sor.szavak:
            kozep = (w.x0 + w.x1) / 2
            for c, bal, jobb in hatarok:
                if bal <= kozep < jobb:
                    cellak[c].append(w)
                    break
        d: dict = {c: " ".join(w.szoveg for w in ws) for c, ws in cellak.items()}
        szamok = {}
        for c, ws in cellak.items():
            sz = _sor_szamai(ws)
            szamok[c] = sz[0].ertek if sz else None
        d["_szamok"] = szamok
        d["_sor_szoveg"] = sor.szoveg
        d["_y"] = sor.y0
        d["_osszesen"] = _osszesen_sor(sor)
        ki.append(d)
        elozo_y1 = sor.y1
        if d["_osszesen"]:
            break
    return ki
