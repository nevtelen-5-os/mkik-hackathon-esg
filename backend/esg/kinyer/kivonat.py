"""Üzemanyagkártya-kivonat -> Tetel-ek (tranzakciónként egy). Szódobozokból (szövegréteg vagy OCR) dolgozik.

Lépések oldalanként
1) Sorok (Oldal.sorok()), fejlécsor felismerése szemantikusan (Dátum, Rendszám/Kártya/Jármű, Termék/Tkód,
   Mennyiség/Menny./Liter/Qty, Egységár/Unit price, Összeg/Nettó/Bruttó/ÁFA) – bármilyen oszlopsorrendben; a fejléc
   szavainak x-e adja az oszlopokat. Ha a fejléc olvashatatlan / nincs (folytatólap), a sorok tartalmából dolgozunk.
2) Tranzakció-blokkok: egy dátumot tartalmazó sor nyit egy blokkot, a következő dátum nélküli sorok (tört kútnév,
   tört terméknév, „Rendszám: …”, „Gázolaj 79,22 liter × 614,82 Ft = 48 706 Ft”) a blokkhoz tartoznak.
   Részösszeg / átvitel / végösszeg / összesen sor zárja a blokkot (és nem tétel). „Jármű: XXX-123” csoportfej
   a blokkon kívül a következő sorok rendszáma.
3) Számok: q × p ≈ összeg hármas a blokkban (előnyben az „l/db” egységgel jelölt mennyiség és a fejléc-oszlop),
   nettó + ÁFA = bruttó felismerése (osszeg_ft = nettó, ha van), EUR-sor (osszeg_ft a HUF-ellenérték), sztornó
   (negatív sor) megmarad negatívként.
4) Termék: Termék-oszlop szövege, vagy termékkód + jelmagyarázat („0201 – Gázolaj · 0101 – Benzin 95”), vagy a
   sor szövegéből felismert terméknév; alfajta: kivonat_sor.termek_osztaly.
OCR-oldal: a számcellákat ocr.cellak() újraolvassa, a sorokat kivonat_sor.kivonat_dont() dönti el (végösszeg-
egyeztetéssel). Csak ellenőrzött sorból lesz mennyiség; a többi mennyiseg=0, ocr_bizonyossag < 0,5 és megjegyzés
(oldal, sor szövege, olvasott érték) – hangosan, soha nem csendben rossz szám.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Optional

from ..models import Forras, Tetel
from .alap import Dokumentum, Oldal, Sor, Szo

try:  # sor-megoldó és termékosztály (másik modul)
    from . import kivonat_sor as _ks
except Exception:  # noqa: BLE001
    _ks = None
try:
    from . import ocr as _ocr
except Exception:  # noqa: BLE001
    _ocr = None


# ---------------------------------------------------------------- szöveg-segédek
def _ekezet(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)).lower()


DATUM = re.compile(r"(?<!\d)(?:(20\d\d)\s?[.\-/]\s?(\d{1,2})\s?[.\-/]\s?(\d{1,2})\.?|(\d{1,2})[./](\d{1,2})[./](20\d\d))(?!\d)")
RENDSZAM = re.compile(r"(?<![A-Z0-9])([A-Z]{2} ?[A-Z]{2}-\d{3}|[A-Z]{3}-\d{3}|[A-Z]{3,4} ?\d{2,3}|[A-Z]{2,4}-\d{2,4})(?![A-Z0-9])")
SZAMTOK = re.compile(r"^[-−–+]?\d[\d.,]*$")
EGYSEG = {"l": "l", "liter": "l", "ltr": "l", "lit": "l", "db": "db", "kg": "kg", "m3": "m3", "m³": "m3", "alk": "db",
          "alk.": "db", "pcs": "db", "pc": "db"}
OSSZEG_SOR = re.compile(r"osszes|vegosszeg|atvitel|athozat|\btotal\b|subtotal|fizetend|reszosszeg|osszesito|"
                        r"carried|brought forward|oldalosszeg")
VEGOSSZEG_SOR = re.compile(r"vegosszeg|fizetend|mindosszesen|grand total|kivonat osszesen|osszesen \(?br|"
                           r"brutto osszesen|total amount|total gross")
CSOPORT = re.compile(r"^\s*(jarmu|gepjarmu|vehicle|rendszam|kartya)\s*:", re.I)
BRUTTO_JEL = re.compile(r"\(br\.?\)|brutt[oó]|gross", re.I)

# fejléc-szerepek (ékezet nélküli, kisbetűs szókezdetek)
SZEREPEK = [
    ("datum", ("datum", "date", "tranzakcio datum", "kelt", "nap")),
    ("rendszam", ("rendszam", "rendsz", "jarmu", "vehicle", "plate", "forgalmi")),
    ("kartya", ("kartya", "card")),
    ("termek", ("termek", "tkod", "product", "megnevezes", "aru")),
    ("menny", ("menny", "liter", "qty", "quantity", "volume")),
    ("me", ("me.", "me", "unit", "egys.")),
    ("ar", ("egysegar", "ar ", "unit price", "price", "ft/l", "egys.ar")),
    ("netto", ("netto", "net")),
    ("afa", ("afa", "vat")),
    ("brutto", ("brutto", "gross")),
    ("osszeg", ("osszeg", "amount", "ertek", "huf")),
    ("penznem", ("penzn", "currency", "deviza")),
]


def _szerep(w: str) -> Optional[str]:
    t = _ekezet(w).strip(".:()")
    if not t:
        return None
    if t in ("me", "me."):
        return "me"
    if t.startswith("egysegar") or t in ("ar", "price"):
        return "ar"
    for nev, kulcsok in SZEREPEK:
        for k in kulcsok:
            k = k.strip()
            if len(k) >= 3 and t.startswith(k):
                return nev
    return None


@dataclass
class Oszlop:
    szerep: str
    x0: float
    x1: float


@dataclass
class Szam:
    ertek: float
    szoveg: str
    x0: float
    x1: float
    y0: float
    y1: float
    egyseg: Optional[str] = None      # a szám mögötti egységjel (l, db, kg)
    eur: bool = False                 # a szám mögött EUR
    szavak: list = field(default_factory=list)


@dataclass
class Blokk:
    oldal: Oldal
    sorok: list[Sor]
    csoport_rsz: Optional[str] = None


# ---------------------------------------------------------------- számok
def _angol(dok: Dokumentum) -> bool:
    """Angol számformátum (1,234.56)? A tizedes elválasztó szerint dönt a dokumentum számaiból."""
    hu = en = 0
    for o in dok.oldalak:
        if o.forras == "ocr":        # az OCR a vesszőt gyakran pontnak olvassa – csak a szövegréteg dönt
            continue
        for w in o.szavak:
            t = w.szoveg
            if re.fullmatch(r"[-−]?\d[\d.]*,\d{2}", t):
                hu += 1
            elif re.fullmatch(r"[-−]?\d[\d,]*\.\d{2}", t):
                en += 1
    return en > hu


def ertek(s: str, angol: bool = False) -> Optional[float]:
    t = s.replace("−", "-").replace("–", "-").replace(" ", "").replace(" ", "").replace(" ", "")
    t = t.rstrip(".,")
    if not re.fullmatch(r"[-+]?\d[\d.,]*", t):
        return None
    neg = t.startswith("-")
    t = t.lstrip("+-")
    if angol:
        t = t.replace(",", "")
        if t.count(".") > 1:
            return None
    else:
        if "," in t:
            if t.count(",") > 1:
                return None
            t = t.replace(".", "").replace(",", ".")
        elif re.fullmatch(r"\d{1,3}(\.\d{3})+", t):
            t = t.replace(".", "")
        elif t.count(".") > 1:
            return None
    try:
        v = float(t)
    except ValueError:
        return None
    return -v if neg else v


def _oszlop_hatar(oszlopok: list[Oszlop], x: float) -> Optional[int]:
    for i, o in enumerate(oszlopok):
        if o.x0 - 2 <= x <= o.x1 + 2:
            return i
    return None


def _szamok(szavak: list[Szo], angol: bool, kizart: set[int]) -> list[Szam]:
    """A sor számai (ezres tagolású, szóközzel tört számok összevonva; dátum/idő/rendszám szavak kihagyva)."""
    out: list[Szam] = []
    i = 0
    n = len(szavak)
    while i < n:
        w = szavak[i]
        t = w.szoveg.strip()
        if i in kizart or not SZAMTOK.match(t) or re.fullmatch(r"\d{1,2}:\d{2}", t):
            i += 1
            continue
        reszek = [w]
        szoveg = t
        h = max(w.y1 - w.y0, 1.0)
        j = i + 1
        # ezres tagolás: "108" "614" / "1" "234,56" – csak egészrész-csoport után, kis térközzel
        while (j < n and j not in kizart and re.fullmatch(r"\d{3}(?:[.,]\d{1,3})?-?", szavak[j].szoveg)
               and re.fullmatch(r"[-−–+]?\d{1,3}(?: \d{3})*", szoveg)
               and szavak[j].x0 - reszek[-1].x1 <= 0.75 * h):
            reszek.append(szavak[j])
            szoveg += " " + szavak[j].szoveg
            j += 1
        v = ertek(szoveg, angol)
        if v is None:
            i = j
            continue
        sz = Szam(v, szoveg, reszek[0].x0, reszek[-1].x1, min(r.y0 for r in reszek), max(r.y1 for r in reszek),
                  szavak=reszek)
        if j < n:
            kov = _ekezet(szavak[j].szoveg).strip(",;")
            if kov in EGYSEG:
                sz.egyseg = EGYSEG[kov]
            elif kov == "eur":
                sz.eur = True
        out.append(sz)
        i = j
    return out


def _tures(q: float) -> float:
    return 0.51 + 0.006 * abs(q)


# ---------------------------------------------------------------- fejléc, jelmagyarázat
def _fejlec(sor: Sor) -> Optional[list[Oszlop]]:
    """Fejlécsor -> oszlopok (x-tartományok), ha legalább 3 szerep és köztük mennyiség vagy összeg."""
    jelolt: list[Oszlop] = []
    for w in sor.szavak:
        sz = _szerep(w.szoveg)
        if sz is None:
            continue
        if jelolt and jelolt[-1].szerep == sz:
            jelolt[-1].x1 = w.x1
            continue
        jelolt.append(Oszlop(sz, w.x0, w.x1))
    szerepek = {o.szerep for o in jelolt}
    if len(szerepek) >= 3 and ({"menny", "osszeg", "brutto", "netto"} & szerepek):
        return jelolt
    return None


def _fejlec_egyseg(sor: Sor) -> Optional[str]:
    t = _ekezet(sor.szoveg)
    m = re.search(r"(?:menny\w*|qty|liter)\s*\(?\s*(l|liter|ltr)\s*\)?", t)
    if m or re.search(r"\bliter\b", t):
        return "l"
    return None


JELMAGY = re.compile(r"(?<![\w-])([A-Z]?\d{2,5}|[A-Z]{1,3}\d{0,3})\s*[–=:-]\s*([A-ZÁÉÍÓÖŐÚÜŰa-záéíóöőúüű][\w .áéíóöőúüűÁÉÍÓÖŐÚÜŰ+-]*?)"
                     r"\s*(?=[·;|,]|$)")


def jelmagyarazat(dok: Dokumentum) -> dict[str, str]:
    """Termékkód -> név a kivonat jelmagyarázatából („Termékkódok: 0201 – Gázolaj · 0101 – Benzin 95”)."""
    kodok: dict[str, str] = {}
    for o in dok.oldalak:
        for s in o.sorok():
            t = s.szoveg
            e = _ekezet(t)
            if not re.search(r"kod|jelmagyar|legend|code", e):
                continue
            if DATUM.search(t):
                continue
            for m in JELMAGY.finditer(t.split(":", 1)[1] if ":" in t else t):
                kodok[m.group(1)] = m.group(2).strip()
    return kodok


# ---------------------------------------------------------------- termék
def alfajta(termek: Optional[str]) -> str:
    if not termek:
        return "nem_uzemanyag"
    if _ks is not None:
        try:
            a = _ks.termek_osztaly(termek)[0]
            if a:
                return a
        except Exception:  # noqa: BLE001
            pass
    t = termek.lower()
    if re.search(r"adblue|mosó|mosás|ablakmos|folyadék|olaj\b(?<!gázolaj)|kávé|parkol|útdíj|matrica|bolt|shop", t) \
            and not re.search(r"gázolaj|gazolaj", t):
        return "nem_uzemanyag"
    if re.search(r"gázolaj|gazolaj|diesel|dízel|dizel|gasoil|\bhvo\b|\bb7\b", t):
        return "gazolaj"
    if re.search(r"benzin|\b9[58]\b|\b100\b|e10|\be5\b|super|petrol|v-?power", t):
        return "benzin"
    if re.search(r"lpg|autógáz|autogaz", t):
        return "lpg"
    return "nem_uzemanyag"


TERMEK_SZO = re.compile(r"gázolaj|gazolaj|diesel|dízel|benzin|adblue|lpg|autógáz|mosás|mosó|super|e10|hvo|"
                        r"ablakmos|motorolaj|olaj|kávé|parkol|matrica|bolt|petrol", re.I)


def _termek_szoveg(sorok: list[Sor], oszlopok: list[Oszlop], kodok: dict[str, str], kizart_x: list[tuple]) -> Optional[str]:
    """A blokk termékneve: Termék-oszlop szavai (a blokk minden sorából), kód -> jelmagyarázat; különben a
    sor szövegéből a termékszó és a mellette álló jelzők (pl. „Benzin 95”, „Gázolaj B7”)."""
    tk = next((o for o in oszlopok if o.szerep == "termek"), None)
    if tk is not None:
        kov = [o for o in oszlopok if o.x0 > tk.x1]
        hatar = min((o.x0 for o in kov), default=1e9)
        elozo = [o for o in oszlopok if o.x1 < tk.x0]
        bal = max((o.x1 for o in elozo), default=-1e9)
        reszek = []
        for s in sorok:
            for w in s.szavak:
                kx = (w.x0 + w.x1) / 2
                if bal < kx < hatar - 1 and w.x0 >= tk.x0 - 0.6 * max(tk.x1 - tk.x0, 20):
                    if any(a <= kx <= b for a, b in kizart_x):
                        continue
                    reszek.append(w.szoveg)
        if reszek:
            nev = " ".join(reszek).strip()
            if nev in kodok:
                return kodok[nev]
            for k in reszek:
                if k in kodok:
                    return kodok[k]
            return nev
    tokenek = [w.szoveg for s in sorok for w in s.szavak]
    for k in tokenek:
        if k in kodok:
            return kodok[k]
    for s in sorok:
        szavak = s.szavak
        for i, w in enumerate(szavak):
            if TERMEK_SZO.search(w.szoveg) or re.fullmatch(r"9[58]|100", w.szoveg) and i + 1 < len(szavak) and \
                    re.fullmatch(r"E\d+", szavak[i + 1].szoveg):
                nev = [w.szoveg]
                k = i + 1
                while k < len(szavak) and (re.fullmatch(r"\d{2,3}|E\d+|B\d|[A-ZÁ-Ű]{1,3}|–|-|prémium|premium|plus|"
                                                       r"program|\+|[A-ZÁ-Űa-zá-ű]+[a-zá-ű]", szavak[k].szoveg)
                                           and not SZAMTOK.match(szavak[k].szoveg.replace(",", "")[:1] + "x")
                                           and not re.fullmatch(r"liter|l|db|ltr|kg|ft|huf|eur|×|x|=",
                                                                szavak[k].szoveg.lower())):
                    if re.fullmatch(r"\d+", szavak[k].szoveg) and not re.fullmatch(r"9[58]|100", szavak[k].szoveg):
                        break
                    nev.append(szavak[k].szoveg)
                    k += 1
                    if len(nev) >= 4:
                        break
                return " ".join(nev)
    return None


# ---------------------------------------------------------------- sor-megoldás (szövegréteg)
@dataclass
class Megold:
    q: Szam
    p: Optional[Szam]
    a: Szam
    pont: float


def _harmas(szamok: list[Szam], oszlopok: list[Oszlop], fej_egyseg: Optional[str]) -> Optional[Megold]:
    """A legjobb q × p ≈ a hármas (q előbb, mint p, p előbb, mint a). Pontozás: egységjel a q mögött, oszlop-egyezés."""
    def oszl(sz: Szam) -> Optional[str]:
        kx = (sz.x0 + sz.x1) / 2
        best = None
        for o in oszlopok:
            if o.x0 - 25 <= kx <= o.x1 + 25:
                d = abs((o.x0 + o.x1) / 2 - kx)
                if best is None or d < best[0]:
                    best = (d, o.szerep)
        return best[1] if best else None

    jo: list[Megold] = []
    n = len(szamok)
    for i in range(n):
        q = szamok[i]
        if q.ertek == 0 or abs(q.ertek) > 20000:
            continue
        for j in range(i + 1, n):
            p = szamok[j]
            if p.ertek <= 0 or p.ertek > 100000:
                continue
            for k in range(j + 1, n):
                a = szamok[k]
                if abs(q.ertek * p.ertek - a.ertek) <= _tures(q.ertek) + (0.006 * abs(a.ertek) if a.eur else 0):
                    pont = 0.0
                    if q.egyseg:
                        pont += 3
                    if oszl(q) == "menny":
                        pont += 2
                    if oszl(p) == "ar":
                        pont += 1
                    if j == i + 1:
                        pont += 0.5
                    if k == j + 1:
                        pont += 0.5
                    jo.append(Megold(q, p, a, pont))
    if jo:
        return max(jo, key=lambda m: m.pont)
    # ár nélkül: egységjeles mennyiség + utána egy összeg (pl. ár-oszlop nélküli kivonat)
    for i, q in enumerate(szamok):
        if q.egyseg and i + 1 < len(szamok):
            return Megold(q, None, szamok[-1], 0.0)
    return None


# ---------------------------------------------------------------- blokkok
def _kizart_szavak(sor: Sor) -> set[int]:
    """Dátum, idő, rendszám, kártyaszám szavai – ezek nem számok a sorban."""
    ki: set[int] = set()
    szavak = sor.szavak
    for i, w in enumerate(szavak):
        t = w.szoveg
        if DATUM.search(t) or re.fullmatch(r"\d{1,2}:\d{2}(:\d{2})?", t) or "*" in t or t.startswith("#"):
            ki.add(i)
            if "*" in t and i + 1 < len(szavak) and re.fullmatch(r"\d{3,6}", szavak[i + 1].szoveg):
                ki.add(i + 1)
        if RENDSZAM.fullmatch(t) or re.fullmatch(r"[A-Z]{3}-?\d{3}", t):
            ki.add(i)
    # két szóra tört dátum („2025. 08. 02.”) és rendszám („AE CD-512”, „ABC 123”)
    for i in range(len(szavak) - 1):
        ket = szavak[i].szoveg + " " + szavak[i + 1].szoveg
        if RENDSZAM.fullmatch(ket) and re.search(r"[A-Z]", szavak[i].szoveg):
            ki.update((i, i + 1))
    for i in range(len(szavak) - 2):
        har = "".join(w.szoveg for w in szavak[i:i + 3])
        if DATUM.fullmatch(har):
            ki.update((i, i + 1, i + 2))
    # a kártya-, tranzakció- és km-szám nem szám-cella
    for i, w in enumerate(szavak):
        e = _ekezet(w.szoveg)
        if re.match(r"km|tranz|kartya|sofor|bizonylat|#", e):
            for k in range(i + 1, min(i + 4, len(szavak))):
                if re.fullmatch(r"[:#]?\d[\d ]*:?", szavak[k].szoveg):
                    ki.add(k)
                else:
                    break
    return ki


def _datum_iso(t: str) -> Optional[str]:
    m = DATUM.search(t.replace(" ", ""))
    if not m:
        return None
    if m.group(1):
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
    else:
        d, mo, y = int(m.group(4)), int(m.group(5)), int(m.group(6))
    if not (1 <= mo <= 12 and 1 <= d <= 31):
        return None
    return f"{y:04d}-{mo:02d}-{d:02d}"


def _datum_sorban(sor: Sor) -> Optional[str]:
    for w in sor.szavak[:6]:
        d = _datum_iso(w.szoveg)
        if d:
            return d
    szoveg = " ".join(w.szoveg for w in sor.szavak[:6])
    return _datum_iso(szoveg)


def _rendszam(szoveg: str) -> Optional[str]:
    for m in RENDSZAM.finditer(szoveg):
        r = m.group(1)
        if re.fullmatch(r"(HUF|EUR|ÁFA|AFA|FT)\s?\d+", r):
            continue
        if re.fullmatch(r"[A-Z]{3,4} ?\d{2,3}", r) and not re.fullmatch(r"[A-Z]{3} ?\d{3}", r):
            continue
        return r.replace(" ", "-") if re.fullmatch(r"[A-Z]{3} \d{3}", r) else r
    return None


def _szamlaszam(dok: Dokumentum) -> Optional[str]:
    m = re.search(r"(?:Kivonat\s*(?:száma|szám|azonosító|azonosítója|sorszáma)|Kivonatszám|Számla\s*sorszáma|"
                  r"Statement\s*(?:no\.?|number))\s*:?\s*([A-Z0-9][\w/\-.]*)", dok.szoveg, re.I)
    return m.group(1).rstrip(".") if m else None


def _vegosszeg(dok: Dokumentum, angol: bool) -> Optional[float]:
    for o in dok.oldalak:
        for s in o.sorok():
            e = _ekezet(s.szoveg)
            if VEGOSSZEG_SOR.search(e):
                sz = _szamok(s.szavak, angol, _kizart_szavak(s))
                if sz:
                    return sz[-1].ertek
    return None


@dataclass
class Nyers:
    """Egy tranzakció a táblából (szöveg- vagy OCR-oldalról) – a Tetel előtti állapot."""
    oldal: Oldal
    sorok: list[Sor]
    datum: Optional[str]
    rendszam: Optional[str]
    termek: Optional[str]
    szamok: list[Szam]
    oszlopok: list[Oszlop]
    fej_egyseg: Optional[str]
    eur: bool

    @property
    def szoveg(self) -> str:
        return " | ".join(s.szoveg for s in self.sorok)


def blokkok(dok: Dokumentum, angol: bool, kodok: dict[str, str]) -> list[Nyers]:
    out: list[Nyers] = []
    oszlopok: list[Oszlop] = []
    fej_egyseg: Optional[str] = None
    for o in dok.oldalak:
        csoport: Optional[str] = None
        akt: list[Sor] = []
        akt_csop: Optional[str] = None

        def zar():
            nonlocal akt
            if akt:
                out.append(_nyers(o, akt, oszlopok, fej_egyseg, akt_csop, angol, kodok))
            akt = []

        for s in o.sorok():
            e = _ekezet(s.szoveg)
            f = _fejlec(s)
            if f is not None and not _datum_sorban(s):
                zar()
                oszlopok, fej_egyseg = f, _fejlec_egyseg(s) or fej_egyseg
                continue
            if OSSZEG_SOR.search(e) and not _datum_sorban(s):
                zar()
                continue
            if CSOPORT.match(s.szoveg) and not akt:
                csoport = _rendszam(s.szoveg) or csoport
                continue
            if re.match(r"\s*(jarmu|gepjarmu|vehicle)\s*:", e):
                zar()
                csoport = _rendszam(s.szoveg) or csoport
                continue
            if _datum_sorban(s):
                zar()
                akt = [s]
                akt_csop = csoport
                continue
            if akt:
                # folytatósor: rövid szöveg vagy „Rendszám: …”/„Gázolaj 79,22 liter × …” sor; lábléc nem
                if re.search(r"fiktiv|oldal\b|page \d|^\d+\s*/\s*\d+$", e):
                    zar()
                    continue
                sorszeru = (len(s.szavak) <= 6 or CSOPORT.match(s.szoveg) or re.search(r"rendsz|km", e)
                            or any(_ekezet(w.szoveg) in EGYSEG for w in s.szavak))
                if len(akt) >= 4 or not sorszeru:
                    zar()
                    continue
                akt.append(s)
        zar()
    return out


def _nyers(o: Oldal, sorok: list[Sor], oszlopok: list[Oszlop], fej_egyseg, csoport, angol, kodok) -> Nyers:
    datum = None
    rsz = None
    szamok: list[Szam] = []
    kizart_x: list[tuple] = []
    for s in sorok:
        datum = datum or _datum_sorban(s)
        ki = _kizart_szavak(s)
        for i in ki:
            kizart_x.append((s.szavak[i].x0, s.szavak[i].x1))
        szamok.append(_szamok(s.szavak, angol, ki))
        if rsz is None:
            rsz = _rendszam(s.szoveg)
    termek = _termek_szoveg(sorok, oszlopok, kodok, [])
    eur = any(_ekezet(w.szoveg) == "eur" for s in sorok for w in s.szavak)
    return Nyers(o, sorok, datum, rsz or csoport, termek, szamok, oszlopok, fej_egyseg, eur)  # type: ignore[arg-type]


# ---------------------------------------------------------------- szövegréteg-sor -> Tetel
def _osszeg_ft(m: Megold, sor_szamok: list[Szam], eur: bool) -> tuple[Optional[float], Optional[str]]:
    """(osszeg_ft, megjegyzés). Nettó, ha a sorban nettó+ÁFA=bruttó van; EUR-sorban a HUF-ellenérték."""
    utana = [s for s in sor_szamok if s.x0 > m.a.x1]
    elotte = [s for s in sor_szamok if s.x1 < m.a.x0 and s is not m.p and s is not m.q]
    if eur and m.a.eur or (eur and utana):
        if utana:
            return utana[-1].ertek, "EUR-tranzakció; osszeg_ft a HUF-ellenérték"
        return None, "EUR-tranzakció, HUF-ellenérték nem olvasható"
    if len(utana) >= 2 and abs(m.a.ertek + utana[0].ertek - utana[1].ertek) <= 2:
        return m.a.ertek, None                       # a = nettó, utána ÁFA, bruttó
    if len(elotte) >= 2 and abs(elotte[-2].ertek + elotte[-1].ertek - m.a.ertek) <= 2:
        return elotte[-2].ertek, None                # a = bruttó, előtte nettó, ÁFA
    if len(utana) == 1 and utana[0].ertek > m.a.ertek and abs(utana[0].ertek / m.a.ertek - 1.27) < 0.01:
        return m.a.ertek, None
    return m.a.ertek, "brutto?"


def _tetel_szoveg(ny: Nyers, rel: str, szamlaszam: Optional[str], brutto_doc: bool) -> Optional[Tetel]:
    m = None
    sor_sz: list[Szam] = []
    for sz in ny.szamok:                    # elsőként a nyitó sor, aztán a folytatósorok
        m = _harmas(sz, ny.oszlopok, ny.fej_egyseg)
        if m is not None:
            sor_sz = sz
            break
    if m is None:
        return None
    osszeg, megj = _osszeg_ft(m, sor_sz, ny.eur)
    if megj == "brutto?":
        megj = "osszeg_ft bruttó (a kivonaton csak bruttó van)" if brutto_doc else None
    egys = m.q.egyseg or ny.fej_egyseg
    alf = alfajta(ny.termek)
    if egys is None:
        egys = "db" if (alf == "nem_uzemanyag" and float(m.q.ertek).is_integer()) else "l"
    return Tetel(tipus="uzemanyag", alfajta=alf, termek=ny.termek, mennyiseg=m.q.ertek, egyseg=egys,
                 datum=ny.datum, idoszak_tol=ny.datum, idoszak_ig=ny.datum, rendszam=ny.rendszam,
                 osszeg_ft=osszeg, szamlaszam=szamlaszam, megjegyzes=megj,
                 forras=Forras(fajl=ny.oldal.fajl, oldal=ny.oldal.oldal, szoveg=ny.szoveg))


# ---------------------------------------------------------------- OCR-sor -> SorJelolt -> Tetel
def _cella_szerep(ny: Nyers, sz: Szam) -> Optional[str]:
    kx = (sz.x0 + sz.x1) / 2
    best = None
    for o in ny.oszlopok:
        if o.x0 - 40 <= kx <= o.x1 + 40:
            d = abs((o.x0 + o.x1) / 2 - kx)
            if best is None or d < best[0]:
                best = (d, o.szerep)
    return best[1] if best else None


def _ocr_cellak(ny: Nyers) -> dict[str, Szam]:
    """Szám-cellák szerepe egy OCR-blokkban: fejléc-oszlop szerint, különben a sor szerkezetéből
    (egységjeles szám = mennyiség, utána ár, utolsó = összeg)."""
    sor = next((s for s in ny.szamok if len(s) >= 2), ny.szamok[0] if ny.szamok else [])
    cel: dict[str, Szam] = {}
    m = _harmas(sor, ny.oszlopok, ny.fej_egyseg)
    if m is not None:
        cel["mennyiseg"], cel["osszeg"] = m.q, m.a
        if m.p is not None:
            cel["egysegar"] = m.p
    if ny.oszlopok:
        for sz in sor:
            r = _cella_szerep(ny, sz)
            k = {"menny": "mennyiseg", "ar": "egysegar", "osszeg": "osszeg", "netto": "netto", "afa": "afa",
                 "brutto": "brutto"}.get(r or "")
            if k and k not in cel and all(sz is not v for v in cel.values()):
                cel[k] = sz
        if "osszeg" not in cel:
            if "netto" in cel:
                cel["osszeg"] = cel["netto"]
            elif "brutto" in cel:
                cel["osszeg"] = cel["brutto"]
    if "mennyiseg" not in cel and sor:
        egyj = [s for s in sor if s.egyseg]
        if egyj:
            q = egyj[0]
            cel["mennyiseg"] = q
            utana = [s for s in sor if s.x0 > q.x1]
            if len(utana) >= 2:
                cel.setdefault("egysegar", utana[0])
                cel.setdefault("osszeg", utana[-1] if not ny.eur else utana[1] if len(utana) > 1 else utana[-1])
        elif len(sor) >= 3:
            cel["mennyiseg"] = sor[-3]
            cel.setdefault("egysegar", sor[-2])
            cel.setdefault("osszeg", sor[-1])
    return cel


def _ujraolvas(ny: Nyers, cellak: dict[str, Szam], angol: bool = False) -> dict[str, list[str]]:
    """Cellánként az olvasatok: az eredeti OCR-szó(k) + alternatívák + ocr.cellak() újraolvasás."""
    olv: dict[str, list[str]] = {}
    kep = ny.oldal.kep
    boxok = []
    kulcsok = []
    for k, sz in cellak.items():
        alap = sz.szoveg
        if re.fullmatch(r"[-−]?\d{1,5}\.\d{2,3}", alap) and not angol:
            alap = alap.replace(".", ",")      # OCR: a tizedesvesszőt pontnak olvasta
        lst = [alap + (" l" if (k == "mennyiseg" and sz.egyseg == "l") else "")]
        for w in sz.szavak:
            for alt in w.alternativak:
                if alt and alt not in lst:
                    lst.append(alt)
        olv[k] = lst
        if kep is not None:
            h = sz.y1 - sz.y0
            boxok.append((sz.x0 - 0.4 * h, sz.y0 - 0.25 * h, sz.x1 + 0.4 * h, sz.y1 + 0.25 * h))
            kulcsok.append(k)
    q, pr, a = cellak.get("mennyiseg"), cellak.get("egysegar"), cellak.get("osszeg")
    kozvetlen = (q is not None and pr is not None and a is not None
                 and abs(q.ertek * pr.ertek - a.ertek) <= _tures(q.ertek))
    if kozvetlen:
        return olv          # a közvetlen olvasat aritmetikailag ellenőrzött – az újraolvasás csak zajt adna
    if kep is not None and _ocr is not None and boxok:
        try:
            res = _ocr.cellak(kep, boxok, szam=True)
            for k, r in zip(kulcsok, res):
                eredeti = len(re.sub(r"\D", "", cellak[k].szoveg))
                for t, _c in r:
                    # csak hihető újraolvasás: a számjegyek száma legfeljebb 1-gyel tér el, nincs betűszemét
                    jegy = len(re.sub(r"\D", "", t))
                    if not t or t in olv[k] or abs(jegy - eredeti) > 1 or re.search(r"[A-Za-z\"]{2,}", t):
                        continue
                    if t.lstrip().startswith(("-", "−")) and cellak[k].ertek >= 0:
                        continue
                    olv[k].append(t)
        except Exception:  # noqa: BLE001
            pass
    return olv


def _ocr_tetelek(nyersek: list[Nyers], rel: str, szamlaszam: Optional[str], vegosszeg: Optional[float],
                 angol: bool = False) -> list[Tetel]:
    if not nyersek:
        return []
    jeloltek = []
    for ny in nyersek:
        cellak = _ocr_cellak(ny)
        olv = _ujraolvas(ny, cellak, angol)
        jeloltek.append(_ks.SorJelolt(
            datum=[ny.sorok[0].szoveg[:40]] + ([ny.datum] if ny.datum else []),
            rendszam=[ny.rendszam] if ny.rendszam else [],
            termek=[ny.termek] if ny.termek else [],
            mennyiseg=olv.get("mennyiseg", []), egysegar=olv.get("egysegar", []), osszeg=olv.get("osszeg", []),
            netto=olv.get("netto", []), afa=olv.get("afa", []), brutto=olv.get("brutto", []),
            nyers=ny.szoveg, oldal=ny.oldal.oldal))
    try:
        dontes = _ks.kivonat_dont(jeloltek, vegosszeg=vegosszeg).sorok
    except Exception as e:  # noqa: BLE001
        dontes = []
        for j in jeloltek:
            try:
                dontes.append(_ks.dont_jelolt(j))
            except Exception:  # noqa: BLE001
                dontes.append(None)
        if not any(dontes):
            raise e
    out = []
    for ny, d in zip(nyersek, dontes):
        if d is None:
            continue
        hely = f"kivonat {ny.oldal.oldal}. oldal, sor: „{ny.szoveg[:160]}”"
        ellen = d.bizonyossag >= _ks.HATAR and d.mennyiseg is not None
        if not ellen and d.mennyiseg is None and not (ny.rendszam or ny.termek):
            continue   # nem tranzakció (pl. időszak-sor), nincs mit jelezni
        t = _ks.tetel(d, rel, ny.oldal.oldal, ny.szoveg)
        t.szamlaszam = szamlaszam
        t.datum = t.datum or ny.datum
        t.idoszak_tol = t.idoszak_ig = t.datum
        t.rendszam = t.rendszam or ny.rendszam
        t.termek = t.termek or ny.termek
        if not ellen:
            olvasott = d.mennyiseg
            t.mennyiseg = 0.0
            t.osszeg_ft = None
            t.ocr_bizonyossag = min(t.ocr_bizonyossag or 0.0, 0.49)
            t.megjegyzes = (f"NEM ELLENŐRIZHETŐ OCR-SOR ({hely}); olvasott mennyiség: {olvasott}; "
                            f"{t.megjegyzes or ''}").strip("; ")
        out.append(t)
    return out


# ---------------------------------------------------------------- belépési pont
def tetelek(dok: Dokumentum) -> list[Tetel]:
    """Üzemanyagkártya-kivonat -> tranzakciónként egy Tetel (tipus=uzemanyag)."""
    if not dok.oldalak:
        return []
    angol = _angol(dok)
    kodok = jelmagyarazat(dok)
    szamlaszam = _szamlaszam(dok)
    brutto_doc = bool(BRUTTO_JEL.search(dok.szoveg)) and not re.search(r"nett[oó]", dok.szoveg, re.I)
    nyersek = blokkok(dok, angol, kodok)
    szoveg_ny = [ny for ny in nyersek if ny.oldal.forras != "ocr"]
    ocr_ny = [ny for ny in nyersek if ny.oldal.forras == "ocr"]
    out: list[Tetel] = []
    for ny in szoveg_ny:
        t = _tetel_szoveg(ny, dok.fajl, szamlaszam, brutto_doc)
        if t is not None:
            out.append(t)
    if not out and not ocr_ny:
        # termék-összesítő (gyűjtőszámla) dátumoszlop nélkül
        for ny in _datum_nelkuli(dok, angol, kodok):
            t = _tetel_szoveg(ny, dok.fajl, szamlaszam, brutto_doc)
            if t is not None:
                out.append(t)
    if ocr_ny:
        if _ks is None:
            for ny in ocr_ny:
                out.append(Tetel(tipus="uzemanyag", mennyiseg=0.0, egyseg="l", datum=ny.datum, rendszam=ny.rendszam,
                                 termek=ny.termek, szkennelt=True, ocr_bizonyossag=0.0,
                                 megjegyzes=f"NEM ELLENŐRIZHETŐ OCR-SOR (kivonat {ny.oldal.oldal}. oldal, sor: "
                                            f"„{ny.szoveg[:160]}”): a sor-megoldó nem elérhető",
                                 forras=Forras(fajl=ny.oldal.fajl, oldal=ny.oldal.oldal, szoveg=ny.szoveg)))
        else:
            out += _ocr_tetelek(ocr_ny, dok.fajl, szamlaszam, _vegosszeg(dok, angol), angol)
    ocr_oldalak = [o for o in dok.oldalak if o.forras == "ocr"]
    if not out and ocr_oldalak:
        # szkennelt kivonat, amiből egy tranzakciósor sem jött ki: hangos jelzés, nem csendes 0
        out.append(Tetel(tipus="uzemanyag", mennyiseg=0.0, egyseg="l", szkennelt=True, ocr_bizonyossag=0.0,
                         szamlaszam=szamlaszam,
                         megjegyzes="NEM OLVASHATÓ KIVONAT: a szkennelt oldal(ak)on nem ismerhető fel tranzakciósor "
                                    f"({len(ocr_oldalak)} OCR-oldal) – kézi feldolgozás kell",
                         forras=Forras(fajl=dok.fajl, oldal=ocr_oldalak[0].oldal,
                                       szoveg=ocr_oldalak[0].szoveg[:300])))
    for t in out:
        t.forras.fajl = t.forras.fajl or dok.fajl
        if dok.szkennelt or any(o.forras == "ocr" and o.oldal == t.forras.oldal for o in dok.oldalak):
            t.szkennelt = True
    return out


def _datum_nelkuli(dok: Dokumentum, angol: bool, kodok: dict[str, str]) -> list[Nyers]:
    """Termék-összesítő (gyűjtőszámla) dátumoszlop nélkül: a fejléc alatti termék-sorok, mindegyik egy tétel."""
    out = []
    for o in dok.oldalak:
        oszlopok: list[Oszlop] = []
        fe = None
        for s in o.sorok():
            f = _fejlec(s)
            if f is not None:
                oszlopok, fe = f, _fejlec_egyseg(s)
                continue
            if not oszlopok or OSSZEG_SOR.search(_ekezet(s.szoveg)) or not TERMEK_SZO.search(s.szoveg):
                continue
            ny = _nyers(o, [s], oszlopok, fe, None, angol, kodok)
            out.append(ny)
    return out
