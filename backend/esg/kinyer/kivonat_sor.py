"""Szkennelt üzemanyagkártya-kivonat: sor-megoldó (B szerep). A zajos OCR-cellajelöltekből ellenőrzött sorok.

Bemenet soronként (`SorJelolt`): cellánként több OCR-olvasat (előfeldolgozás × psm), plusz a nyers sorszöveg.
Kimenet (`SorDontes`): dátum, rendszám, termék, alfajta, mennyiség, egység, egységár, összeg, bizonyosság, indok.

Módszer
1) Számjelöltek (`szam_jeloltek`): minden olvasatból számjegy-szintű változatok költséggel – tipikus OCR-tévesztések
   (0/O/8/6/9, 1/7/l/I, 5/S, 3/8 …), kiesett / megkettőzött számjegy, hiányzó / fölös elválasztó, vessző/pont,
   ezres tagolás, a mennyiség mögötti „l” egységjel „1”-ként. Több olvasat költsége log-átlag (az egyetértés olcsó).
2) A sor (`dont`): a legkisebb összköltségű (q, p, a) hármas, amelyre |q × p − a| ≤ 0,5 + 0,005·|q| Ft (a kivonat
   az összeget a kerekítetlen egységárral számolja – ennél nagyobb eltérés a korpuszban nincs), és a termékhez
   illő tartományban van (Ft/l, l/tranzakció, db egész). Elfogadás csak egyértelmű győztesnél: a második legjobb,
   más mennyiséget/összeget adó olvasat költsége legalább `ELONY`-nyival nagyobb. Ha van nettó/ÁFA/bruttó oszlop:
   nettó + ÁFA = bruttó (és ÁFA ≈ kulcs × nettó) is.
3) A kivonat (`kivonat_dont`): a biztos sorokból ár-klaszterek (listaáras tételek pontos ára, üzemanyag-sáv),
   flotta (rendszámok), dátumsorrend; a nem biztos sorok újra ezzel a kontextussal. Végül végösszeg-egyeztetés
   (`oldal_egyeztet`): ha Σ ≠ végösszeg, a legkisebb költségű, egyértelmű sor-javítás-halmazt keresi.
Szabály: számot nem találunk ki. Ami nem ellenőrizhető, bizonyossag < 0,5 és az indok megmondja, miért.
"""
from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass, field, replace
from datetime import date
from functools import lru_cache
from itertools import combinations
from typing import Iterable, Optional, Sequence, Union

# ---------------------------------------------------------------- paraméterek
# A költségek természetes alapú log-valószínűség-arányok nagyságrendjében: egy tipikus számjegy-tévesztés ~3
# (≈ 5% esély), egy ritka csere ~6; az elválasztó/egységjel igazítása < 1.
MAX_CELLA = 9.5     # egy olvasaton belüli javítások költségkorlátja (≈ két tévesztés)
PLAFON = 10.0       # „ebből az olvasatból nem jön ki” költsége (a log-átlagban)
MAX_SOR = 16.0      # a sor összköltségének felső korlátja
ELONY = 4.0         # ennyivel kell olcsóbbnak lennie a győztesnek a más mennyiséget adó második legjobbnál
ELONY_OSSZEG = 2.0  # ha csak az összeg más (ugyanaz a mennyiség, a kerekítési ablakon belül)
ELONY_AR = 1.5      # ha csak az egységár más (a mennyiség és az összeg azonos)
KOZVETLEN = 1.2     # ez alatti költség: közvetlen olvasat (legfeljebb elválasztó/egységjel-igazítás)
JELOLT_MAX = 300    # cellánként ennyi legolcsóbb érték megy a hármas-keresésbe
ELOJEL = 3.0        # elmaradt / fölös mínuszjel

BIZTOS = 0.95
JAVITOTT = 0.8
VEGOSSZEG_JAVITOTT = 0.65
BIZONYTALAN = 0.4
MEGEROSITENDO = 0.45  # egyértelmű, de csak javítással / ellenőrzés nélkül kijövő olvasat: a végösszeg erősítheti meg
NINCS_MEGOLDAS = 0.2
HATAR = 0.5         # ez alatt a hívó figyelmeztet

AFA_KULCSOK = (0.27, 0.18, 0.05, 0.0)

Szoveg = Union[str, Sequence[str], None]


# ---------------------------------------------------------------- adatszerkezetek
def _lista(x: Szoveg) -> list[str]:
    if x is None:
        return []
    if isinstance(x, str):
        return [x] if x.strip() else []
    return [s for s in x if isinstance(s, str) and s.strip()]


@dataclass
class SorJelolt:
    """Egy kivonat-sor OCR-jelöltjei. Minden cella: olvasatok listája (vagy egyetlen szöveg); hiányzó cella: []."""
    datum: Szoveg = None
    rendszam: Szoveg = None
    termek: Szoveg = None
    mennyiseg: Szoveg = None
    egysegar: Szoveg = None
    osszeg: Szoveg = None
    netto: Szoveg = None
    afa: Szoveg = None
    brutto: Szoveg = None
    nyers: str = ""                      # a teljes sor OCR-szövege (dátum/rendszám/termék tartalék-forrása)
    oldal: Optional[int] = None

    def __post_init__(self):
        for k in ("datum", "rendszam", "termek", "mennyiseg", "egysegar", "osszeg", "netto", "afa", "brutto"):
            setattr(self, k, _lista(getattr(self, k)))
        self.nyers = self.nyers or ""


@dataclass(frozen=True)
class Megoldas:
    """Egy aritmetikailag konzisztens olvasat. q, p: fillérben (×100), a: Ft. p None, ha nincs egységár-oszlop."""
    q: int
    p: Optional[int]
    a: int
    koltseg: float
    olvasat: float = 0.0     # ebből a cellák olvasatának javítási költsége (kerekítési eltérés és ár-prior nélkül)

    @property
    def mennyiseg(self) -> float:
        return self.q / 100

    @property
    def egysegar(self) -> Optional[float]:
        return None if self.p is None else self.p / 100


@dataclass
class SorDontes:
    datum: Optional[str]                 # ISO dátum
    rendszam: Optional[str]
    termek: Optional[str]
    alfajta: Optional[str]               # gazolaj | benzin | lpg | nem_uzemanyag | None (nem ismerhető fel)
    mennyiseg: Optional[float]
    egyseg: Optional[str]                # l | db | kg
    egysegar: Optional[float]
    osszeg: Optional[float]              # a sor összege, ahogy a kivonaton áll (jellemzően bruttó)
    bizonyossag: float
    indok: str
    # --- kiegészítők (a hívónak / a végösszeg-egyeztetésnek) ---
    ellenorzott: bool = False            # q × p = összeg (vagy nettó + ÁFA = bruttó) teljesül
    javitott: bool = False               # az olvasaton javítani kellett
    netto: Optional[float] = None
    afa: Optional[float] = None
    brutto: Optional[float] = None
    kategoria: Optional[str] = None      # finomabb termékosztály (adblue, motorolaj, mosas …)
    koltseg: Optional[float] = None
    alternativak: list[Megoldas] = field(default_factory=list)   # [0] = a választott (ha van)
    oldal: Optional[int] = None
    nyers: str = ""
    megerositendo: bool = False          # aritmetikailag javított olvasat: csak a végösszeg / napi ár erősítheti meg

    def __iter__(self):  # a régi tuple-alakú felhasználáshoz: (datum, …, bizonyossag, indok)
        return iter((self.datum, self.rendszam, self.termek, self.alfajta, self.mennyiseg, self.egyseg,
                     self.egysegar, self.osszeg, self.bizonyossag, self.indok))


# ---------------------------------------------------------------- tévesztési modell
_HASONLO = {3.0: ("08", "06", "09", "68", "89", "38", "17", "56", "35"),
            4.0: ("69", "27", "14", "49", "58", "23", "39", "13", "57", "47", "02", "03", "05", "12", "36")}
_EGYEB_CSERE = 6.0
_BESZURAS = 4.5      # kiesett számjegy
_BESZURAS_DUP = 4.0  # kiesett számjegy egy ugyanolyan mellett ("11" -> "1")
_TORLES = 4.0        # fölös számjegy
_TORLES_DUP = 3.0    # megkettőzött számjegy


def _csere_tabla() -> dict[tuple[str, str], float]:
    t = {}
    for a in "0123456789":
        for b in "0123456789":
            if a != b:
                t[a, b] = _EGYEB_CSERE
    for k, parok in _HASONLO.items():
        for p in parok:
            t[p[0], p[1]] = t[p[1], p[0]] = k
    return t


CSERE = _csere_tabla()
# betű -> számjegy (számcellában betű csak tévesztés lehet)
_BETU = {"O": ("0", 0.3), "o": ("0", 0.3), "D": ("0", 0.6), "Q": ("0", 0.6), "U": ("0", 0.8), "Ö": ("0", 0.6),
         "ö": ("0", 0.6), "Ó": ("0", 0.6), "ó": ("0", 0.6), "l": ("1", 0.3), "I": ("1", 0.3), "i": ("1", 0.4),
         "|": ("1", 0.4), "!": ("1", 0.4), "]": ("1", 0.6), "[": ("1", 0.6), "j": ("1", 0.6), "J": ("1", 0.6),
         "í": ("1", 0.4), "Í": ("1", 0.4), "t": ("1", 0.8), "S": ("5", 0.4), "s": ("5", 0.4), "$": ("5", 0.4),
         "B": ("8", 0.4), "Z": ("2", 0.6), "z": ("2", 0.6), "G": ("6", 0.6), "b": ("6", 0.6), "g": ("9", 0.6),
         "q": ("9", 0.6), "T": ("7", 0.8), "?": ("7", 1.0), "A": ("4", 0.8), "e": ("6", 1.0), "a": ("8", 1.2)}
_KOTOJEL = "-−–—"
_SZOKOZ = "    '`’"


# ---------------------------------------------------------------- számjelöltek
@dataclass(frozen=True)
class _Alap:
    neg: bool
    egesz: str
    tort: str        # q, p: 2 jegy kell; a: ""
    koltseg: float
    egyseg: Optional[str]


_EGYSEG_VEG = re.compile(r"\s*(liter|ltr|lit|db|kg|[lLI|\]!/])\s*\.?\s*$")
_FT_VEG = re.compile(r"\s*(?:Ft|FT|ft|HUF|F[tl1]?)\s*(?:/\s*\w{0,5})?\s*\.?\s*$")


def _egyseg_kod(s: str) -> Optional[str]:
    s = s.lower()
    if s in ("db",):
        return "db"
    if s == "kg":
        return "kg"
    return "l"


def _jelek(s: str) -> tuple[list[tuple[str, str]], float]:
    """Karakterek -> ('d', jegy) | ('s', ',' / '.') | ('w', ' ') tokenek, a betűcsere költségével."""
    out, k = [], 0.0
    for ch in s:
        if ch.isdigit() and ch.isascii():
            out.append(("d", ch))
        elif ch in ",.":
            out.append(("s", ch))
        elif ch in _SZOKOZ:
            out.append(("w", " "))
        elif ch in _BETU:
            out.append(("d", _BETU[ch][0]))
            k += _BETU[ch][1]
        elif ch in ":;":
            out.append(("s", "," if ch == ";" else "."))
            k += 0.6
        else:
            k += 0.8  # szemét (keret, folt) – kihagyjuk
    while out and out[0][0] != "d":
        out.pop(0)
    while out and out[-1][0] != "d":
        out.pop()
    return out, k


def _alapolvasatok(s: str, fajta: str) -> list[_Alap]:
    """Egy olvasat lehetséges értelmezései (elválasztók, egységjel) – számjegy-javítás nélkül.
    fajta: 'q' (mennyiség, 2 tizedes), 'p' (egységár, 2 tizedes), 'a' (összeg, egész Ft)."""
    s = unicodedata.normalize("NFKC", s).strip()
    neg = bool(re.match(rf"^[{_KOTOJEL}]", s))
    s = s.lstrip(_KOTOJEL + " ")
    valtozatok: list[tuple[str, Optional[str], float]] = []
    if fajta == "q":
        m = _EGYSEG_VEG.search(s)
        if m and re.search(r"\d", s[:m.start()]):
            u = m.group(1)
            k = 0.0 if u in ("l", "L", "liter", "ltr", "lit", "db", "kg") else 0.3
            valtozatok.append((s[:m.start()], _egyseg_kod(u if u in ("db", "kg") else "l"), k))
        m1 = re.search(r"(\d[,.]\d{2})\s?1\s*$", s)  # a záró 'l' egységjel '1'-ként
        if m1:
            valtozatok.append((s[:m1.end(1)], "l", 0.5))
        valtozatok.append((s, None, 0.0))
    elif fajta == "p":
        m = _FT_VEG.search(s)
        if m and re.search(r"\d", s[:m.start()]):
            valtozatok.append((s[:m.start()], None, 0.0))
        else:
            valtozatok.append((s, None, 0.0))
    else:
        m = re.search(r"\s*(?:Ft|FT|ft|HUF|,-)\s*\.?\s*$", s)
        valtozatok.append((s[:m.start()] if m and re.search(r"\d", s[:m.start()]) else s, None, 0.0))
    out: list[_Alap] = []
    for v, egys, k0 in valtozatok:
        jel, kb = _jelek(v)
        if not jel:
            continue
        jegyek = "".join(c for t, c in jel if t == "d")
        if fajta in ("q", "p"):
            # (A) kifejezett tizedesjel: az utolsó ',' / '.' utáni jegyek
            utolso = max((i for i, (t, _) in enumerate(jel) if t == "s"), default=None)
            if utolso is not None:
                utana = "".join(c for t, c in jel[utolso + 1:] if t == "d")
                elotte = "".join(c for t, c in jel[:utolso] if t == "d")
                kozte_szokoz = any(t == "w" for t, _ in jel[utolso + 1:])
                if 1 <= len(utana) <= 3 and not kozte_szokoz:
                    k = 0.0 if jel[utolso][1] == "," else 0.2
                    # pont mint tizedesjel, de előtte vessző is van ("1,890.00") -> gyanús
                    out.append(_Alap(neg, elotte, utana, k0 + kb + k, egys))
            # (B) tizedesjel nélkül: az utolsó két jegy a tört rész
            if len(jegyek) >= 3:
                van_jel = utolso is not None
                out.append(_Alap(neg, jegyek[:-2], jegyek[-2:], k0 + kb + (2.5 if van_jel else 0.8), egys))
        else:
            utolso = max((i for i, (t, _) in enumerate(jel) if t == "s"), default=None)
            if utolso is not None:
                utana = "".join(c for t, c in jel[utolso + 1:] if t == "d")
                elotte = "".join(c for t, c in jel[:utolso] if t == "d")
                if len(utana) == 2 and elotte:  # "4 990,00" -> 4990 (fillér nélkül)
                    out.append(_Alap(neg, elotte, "", k0 + kb + (0.0 if utana == "00" else 2.0), egys))
            out.append(_Alap(neg, jegyek, "", k0 + kb, egys))
    return out


@lru_cache(maxsize=200_000)
def _szerk(d: str, mely: int = 2, korlat: float = MAX_CELLA) -> dict[str, float]:
    """A d számjegysor változatai legfeljebb `mely` szerkesztéssel: {változat: legkisebb költség}."""
    best = {d: 0.0}
    front = {d: 0.0}
    for _ in range(mely):
        uj: dict[str, float] = {}
        for s, k in front.items():
            n = len(s)
            for i, c in enumerate(s):  # csere
                for b in "0123456789":
                    if b != c:
                        kk = k + CSERE[c, b]
                        if kk <= korlat:
                            t = s[:i] + b + s[i + 1:]
                            if kk < uj.get(t, 9e9):
                                uj[t] = kk
            for i in range(n + 1):  # beszúrás (kiesett jegy)
                for b in "0123456789":
                    dup = (i > 0 and s[i - 1] == b) or (i < n and s[i] == b)
                    kk = k + (_BESZURAS_DUP if dup else _BESZURAS)
                    if kk <= korlat:
                        t = s[:i] + b + s[i:]
                        if kk < uj.get(t, 9e9):
                            uj[t] = kk
            for i in range(n):  # törlés (fölös / megkettőzött jegy)
                dup = (i > 0 and s[i - 1] == s[i]) or (i + 1 < n and s[i + 1] == s[i])
                kk = k + (_TORLES_DUP if dup else _TORLES)
                if kk <= korlat:
                    t = s[:i] + s[i + 1:]
                    if kk < uj.get(t, 9e9):
                        uj[t] = kk
        front = {}
        for t, kk in uj.items():
            if kk < best.get(t, 9e9):
                best[t] = kk
                front[t] = kk
    return best


def _tort_valtozatok(f: str) -> dict[str, float]:
    """A tört rész pontosan 2 jegyre igazítva (csere / beszúrás / törlés), legfeljebb 1 szerkesztéssel (+cserék)."""
    out: dict[str, float] = {}
    for t, k in _szerk(f, 2 if len(f) == 2 else 1, 7.0).items():
        if len(t) == 2 and k < out.get(t, 9e9):
            out[t] = k
    return out


@lru_cache(maxsize=50_000)
def _olvasat_ertekek(s: str, fajta: str) -> tuple[dict[int, float], Optional[str], bool]:
    """Egy olvasat -> ({érték: költség}, egységjel, negatív?). Érték: q, p fillérben (×100), a forintban."""
    out: dict[int, float] = {}
    egys = None
    neg_any = False
    for al in _alapolvasatok(s, fajta):
        egys = egys or al.egyseg
        neg_any = neg_any or al.neg
        eg = al.egesz
        if fajta == "a":
            for t, k in _szerk(eg).items():
                if not t or (len(t) > 1 and t[0] == "0"):
                    continue
                v = int(t)
                kk = al.koltseg + k
                if kk <= MAX_CELLA and kk < out.get(v, 9e9):
                    out[v] = kk
            continue
        torts = _tort_valtozatok(al.tort)
        egeszek = _szerk(eg) if eg else {"": 0.5, **{b: _BESZURAS for b in "0123456789"}}
        for t, k in egeszek.items():
            if len(t) > 1 and t[0] == "0":
                continue
            for f, kf in torts.items():
                kk = al.koltseg + k + kf
                if kk <= MAX_CELLA:
                    v = int(t or "0") * 100 + int(f)
                    if kk < out.get(v, 9e9):
                        out[v] = kk
    return out, egys, neg_any


@dataclass
class CellaJeloltek:
    """Egy cella összes olvasatából: {érték: kombinált költség}, egység, előjel."""
    ertekek: dict[int, float]
    egyseg: Optional[str]
    negativ: bool
    olvasatok: int

    def koltseg(self, v: int) -> float:
        return self.ertekek.get(v, PLAFON + 0.5)

    def legjobb(self) -> Optional[int]:
        return min(self.ertekek, key=self.ertekek.get) if self.ertekek else None


def szam_jeloltek(olvasatok: Iterable[str], fajta: str) -> CellaJeloltek:
    """Több OCR-olvasat -> értékjelöltek. A költség log-átlag: −ln(átlag(e^−kᵢ)), kᵢ ≤ PLAFON
    (ha egy olvasatból nem jön ki az érték, PLAFON). Az egyetértő olvasatok olcsóvá teszik az értéket."""
    lista = [s for s in olvasatok if re.search(r"[0-9OolISB]", s or "")]
    if not lista:
        return CellaJeloltek({}, None, False, 0)
    szamlalo: dict[str, int] = {}
    for s in lista:
        szamlalo[s] = szamlalo.get(s, 0) + 1
    egyedi = [(s, n, *_olvasat_ertekek(s, fajta)) for s, n in szamlalo.items()]
    n_ossz = sum(n for _, n, *_ in egyedi)
    egyseg = None
    egyseg_szav: dict[str, int] = {}
    neg = False
    osszes: set[int] = set()
    for s, n, ert, egys, ng in egyedi:
        osszes.update(ert)
        if egys:
            egyseg_szav[egys] = egyseg_szav.get(egys, 0) + n
        neg = neg or ng
    if egyseg_szav:
        egyseg = max(egyseg_szav, key=egyseg_szav.get)
    if len(egyedi) == 1:
        kombi = dict(egyedi[0][2])
    else:
        kombi = {}
        e_plafon = math.exp(-PLAFON)
        for v in osszes:
            ossz = 0.0
            for _, n, ert, _, _ in egyedi:
                k = ert.get(v)
                ossz += n * (math.exp(-k) if k is not None and k < PLAFON else e_plafon)
            kombi[v] = -math.log(ossz / n_ossz)
    if len(kombi) > JELOLT_MAX * 4:
        kombi = dict(sorted(kombi.items(), key=lambda t: t[1])[:JELOLT_MAX * 4])
    return CellaJeloltek(kombi, egyseg, neg, n_ossz)


# ---------------------------------------------------------------- termék
def ekezet_nelkul(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)).lower()


def _lev(a: str, b: str) -> int:
    if a == b:
        return 0
    if abs(len(a) - len(b)) > 2:
        return 9
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


_SZAM_BETU = str.maketrans({"0": "o", "1": "l", "5": "s", "8": "b", "6": "g", "3": "e", "4": "a", "|": "l", "!": "l"})

# (kulcsszó, kategória). A kategóriák sorrendje a feloldási prioritás.
_KULCS = [
    ("adblue", "adblue"), ("adblu", "adblue"), ("ad blue", "adblue"),
    ("motorolaj", "motorolaj"), ("kenoolaj", "motorolaj"), ("hajtomuolaj", "motorolaj"), ("motoroil", "motorolaj"),
    ("hutofolyadek", "hutofolyadek"), ("fagyallo", "hutofolyadek"), ("antifreeze", "hutofolyadek"),
    ("ablakmoso", "ablakmoso"), ("szelvedomoso", "ablakmoso"), ("ablaktorlo", "egyeb"),
    ("automoso", "mosas"), ("mosas", "mosas"), ("autómosó", "mosas"), ("moso", "mosas"), ("carwash", "mosas"),
    ("kave", "bolt"), ("szendvics", "bolt"), ("pekaru", "bolt"), ("kifli", "bolt"), ("pogacsa", "bolt"),
    ("etel", "bolt"), ("ital", "bolt"), ("uditoital", "bolt"), ("asvanyviz", "bolt"), ("croissant", "bolt"),
    ("shop", "bolt"), ("bolt", "bolt"), ("snack", "bolt"), ("csokolade", "bolt"),
    ("matrica", "matrica"), ("ematrica", "matrica"), ("autopalya", "matrica"), ("utdij", "matrica"),
    ("vignette", "matrica"), ("hugo", "matrica"),
    ("parkolas", "parkolas"), ("parkolo", "parkolas"), ("parking", "parkolas"),
    ("izzo", "egyeb"), ("izzokeszlet", "egyeb"), ("szervizdij", "egyeb"),
    ("gazolaj", "gazolaj"), ("gazolai", "gazolaj"), ("diesel", "gazolaj"), ("dizel", "gazolaj"),
    ("gasoil", "gazolaj"), ("hvo", "gazolaj"), ("hvo100", "gazolaj"), ("biodizel", "gazolaj"),
    ("maxxmotion", None), ("excellium", None), ("evo", None), ("vpower", None),
    ("lpg", "lpg"), ("autogaz", "lpg"), ("propangaz", "lpg"),
    ("benzin", "benzin"), ("eurosuper", "benzin"), ("super", "benzin"), ("superplus", "benzin"),
    ("natura", "benzin"), ("e10", "benzin"), ("e5", "benzin"),
]
KATEGORIA_ALFAJTA = {"gazolaj": "gazolaj", "benzin": "benzin", "lpg": "lpg"}
KANONIKUS = {"adblue": "AdBlue", "motorolaj": "Motorolaj", "hutofolyadek": "Hűtőfolyadék", "ablakmoso": "Ablakmosó folyadék",
             "mosas": "Autómosó", "bolt": "Bolti termék", "matrica": "Autópálya-matrica", "parkolas": "Parkolás",
             "egyeb": None, "gazolaj": "Gázolaj", "benzin": "Benzin", "lpg": "LPG"}
# ismert teljes terméknevek (a kanonikus kiíráshoz; ékezet nélküli kulcs -> név, kategória)
ISMERT_NEVEK = {ekezet_nelkul(n): (n, k) for n, k in [
    ("Gázolaj", "gazolaj"), ("Prémium gázolaj", "gazolaj"), ("Diesel", "gazolaj"), ("Prémium dízel", "gazolaj"),
    ("Evo Diesel", "gazolaj"), ("Evo D", "gazolaj"), ("V-Power Diesel", "gazolaj"), ("Shell V-Power D", "gazolaj"),
    ("FuelSave Diesel", "gazolaj"), ("HVO100", "gazolaj"), ("MaxxMotion Diesel", "gazolaj"),
    ("Benzin 95", "benzin"), ("Benzin 98", "benzin"), ("Benzin 100 Plusz", "benzin"), ("Evo 95", "benzin"),
    ("Evo 100", "benzin"), ("V-Power 95", "benzin"), ("V-Power 100", "benzin"), ("Eurosuper 95", "benzin"),
    ("Benzin 95 E10", "benzin"), ("FuelSave 95", "benzin"), ("MaxxMotion 100", "benzin"),
    ("LPG autógáz", "lpg"), ("Autógáz (LPG)", "lpg"), ("Autógáz", "lpg"), ("LPG", "lpg"),
    ("AdBlue", "adblue"), ("Motorolaj 5W-30", "motorolaj"), ("Motorolaj 5W-40", "motorolaj"),
    ("Motorolaj 10W-40", "motorolaj"), ("Hűtőfolyadék G12", "hutofolyadek"), ("Téli ablakmosó folyadék", "ablakmoso"),
    ("Téli ablakmosó", "ablakmoso"), ("Nyári ablakmosó", "ablakmoso"), ("Autómosó – prémium", "mosas"),
    ("Autómosó – alap", "mosas"), ("Kávé, szendvics", "bolt"), ("Kávé", "bolt"), ("Pékáru", "bolt"),
    ("E-matrica", "matrica"), ("Parkolás", "parkolas")]}


def _tokenek(s: str) -> list[str]:
    t = ekezet_nelkul(s)
    t = re.sub(r"(?<=[a-z])[0158634|!](?=[a-z])", lambda m: m.group(0).translate(_SZAM_BETU), t)
    t = re.sub(r"\b[0o](?=[a-z]{3})", "o", t)
    t = t.replace("-", " ").replace("–", " ")
    return [x for x in re.split(r"[^a-z0-9]+", t) if x]


def _kulcs_talalat(tok: str, kulcs: str) -> bool:
    k = kulcs.replace(" ", "")
    if len(k) <= 3:
        if k in ("lpg",):
            return tok in ("lpg", "ipg", "lpq", "1pg", "lp9", "ipq") or (tok.startswith("lpg") and len(tok) <= 5)
        if k in ("hvo",):
            return tok in ("hvo", "hv0", "hvo100") or tok.startswith("hvo")
        if k in ("evo", "e10", "e5"):
            return tok == k
        return tok == k
    if len(tok) < 3:
        return False
    if tok.startswith(k) and len(tok) <= len(k) + 6:  # pl. "motorolaj5w" / "gazolajd"
        return True
    lim = 1 if len(k) <= 5 else 2
    if len(tok) > len(k) + 4:
        return any(_lev(tok[i:i + len(k)], k) <= lim for i in range(0, len(tok) - len(k) + 1))
    return _lev(tok, k) <= lim


def termek_osztaly(*szovegek: str) -> tuple[Optional[str], Optional[str], Optional[str]]:
    """(alfajta, kategória, kanonikus név) zajos terméknévből (ékezet- és OCR-tűrő).
    Kategória: gazolaj | benzin | lpg | adblue | motorolaj | hutofolyadek | ablakmoso | mosas | bolt | matrica |
    parkolas | egyeb | None. Alfajta: gazolaj | benzin | lpg | nem_uzemanyag | None."""
    tok: list[str] = []
    for s in szovegek:
        if s:
            tok += _tokenek(s)
    if not tok:
        return None, None, None
    # szomszédos tokenek összevonva is ("gaz olaj", "ad blue", "v power")
    jelolt = tok + [a + b for a, b in zip(tok, tok[1:])]
    talalt: dict[str, str] = {}
    for t in jelolt:
        for kulcs, kat in _KULCS:
            if kat and kat not in talalt and _kulcs_talalat(t, kulcs):
                talalt[kat] = t
    marka = any(t in ("evo", "vpower", "power", "maxxmotion", "excellium", "fuelsave", "v") for t in tok)
    d_jel = any(t in ("d", "dizel", "diesel") for t in tok)
    benzin_jel = any(t in ("95", "98", "100", "e10", "e5", "95e10") for t in tok)
    kat = None
    nem_uzemanyag = [k for k in ("adblue", "motorolaj", "hutofolyadek", "ablakmoso", "mosas", "bolt", "matrica",
                                 "parkolas", "egyeb") if k in talalt]
    if "gazolaj" in talalt and "motorolaj" in talalt and _kulcs_talalat(talalt["motorolaj"], "olaj"):
        nem_uzemanyag.remove("motorolaj")  # a "gázolaj" "olaj"-a
    if "mosas" in talalt and "ablakmoso" in talalt:
        nem_uzemanyag.remove("mosas")
    if nem_uzemanyag:
        kat = nem_uzemanyag[0]
    elif "gazolaj" in talalt or (marka and d_jel):
        kat = "gazolaj"
    elif "lpg" in talalt:
        kat = "lpg"
    elif "benzin" in talalt or (marka and benzin_jel) or (benzin_jel and len(tok) <= 3 and any(
            t in ("95", "98", "100") for t in tok) and "benzin" not in talalt and _csak_benzin_jel(tok)):
        kat = "benzin"
    elif marka:
        kat = "benzin" if any(t in ("vpower", "power") for t in tok) else None
    if kat is None:
        return None, None, None
    alf = KATEGORIA_ALFAJTA.get(kat, "nem_uzemanyag")
    return alf, kat, _kanonikus_nev(szovegek, kat)


def _csak_benzin_jel(tok: list[str]) -> bool:
    return all(t in ("95", "98", "100", "e10", "e5", "plusz", "plus", "oktan", "sz", "95e10") for t in tok)


def _kanonikus_nev(szovegek: Sequence[str], kat: str) -> Optional[str]:
    """A legközelebbi ismert teljes terméknév, ha elég közel van; különben a kategória neve."""
    legjobb, lt = None, 9.0
    for s in szovegek:
        if not s:
            continue
        k = " ".join(_tokenek(s))
        for kulcs, (nev, kt) in ISMERT_NEVEK.items():
            if kt != kat:
                continue
            kk = " ".join(_tokenek(kulcs))
            d = _lev(k, kk) / max(len(kk), 1)
            if d < lt:
                legjobb, lt = nev, d
    if legjobb and lt <= 0.25:
        return legjobb
    return KANONIKUS.get(kat)


# ---------------------------------------------------------------- tartományok
@dataclass(frozen=True)
class Tartomany:
    ar: tuple[float, float]          # Ft / egység (kemény határ)
    menny: tuple[float, float]       # egység / tranzakció (kemény határ)
    egyseg: str
    egesz_db: bool = False           # db-ban egész mennyiség


TARTOMANY = {
    "gazolaj": Tartomany((300, 1000), (0.5, 1500), "l"),
    "benzin": Tartomany((300, 1000), (0.5, 1500), "l"),
    "lpg": Tartomany((150, 600), (0.5, 400), "l"),
    "adblue": Tartomany((80, 1500), (0.2, 1500), "l"),
    "motorolaj": Tartomany((800, 25000), (0.1, 210), "l"),
    "hutofolyadek": Tartomany((200, 15000), (0.1, 60), "l", True),
    "ablakmoso": Tartomany((200, 15000), (0.1, 60), "db", True),
    "mosas": Tartomany((300, 30000), (1, 30), "db", True),
    "bolt": Tartomany((50, 50000), (0.1, 200), "db", True),
    "matrica": Tartomany((500, 500000), (1, 50), "db", True),
    "parkolas": Tartomany((50, 200000), (0.1, 500), "db"),
    "egyeb": Tartomany((10, 500000), (0.01, 2000), "db"),
    None: Tartomany((10, 500000), (0.01, 2000), "l"),
}
UZEMANYAG_KAT = ("gazolaj", "benzin", "lpg")


# ---------------------------------------------------------------- kontextus (kivonat-szint)
@dataclass
class Kontextus:
    idoszak: Optional[tuple[int, int]] = None                         # (év, hónap)
    lista_ar: dict[str, set[int]] = field(default_factory=dict)        # kategória -> pontos listaárak (fillér)
    ar_sav: dict[str, tuple[int, int]] = field(default_factory=dict)   # kategória -> (min, max) fillér
    flotta: dict[str, int] = field(default_factory=dict)               # rendszám -> előfordulás
    jarmu_kat: dict[str, str] = field(default_factory=dict)            # rendszám -> egyetlen üzemanyag-kategória
    napi_ar: dict[tuple[str, str], set[int]] = field(default_factory=dict)  # (dátum, kategória) -> közvetlenül
                                                                           # olvasott, ellenőrzött egységárak (fillér)


# ---------------------------------------------------------------- dátum, rendszám
_DATUM_BETU = str.maketrans({"O": "0", "o": "0", "D": "0", "Q": "0", "l": "1", "I": "1", "i": "1", "|": "1",
                             "!": "1", "]": "1", "S": "5", "s": "5", "B": "8", "Z": "2", "z": "2", "G": "6",
                             "g": "9", "q": "9", "T": "7", "A": "4", ",": ".", ";": ".", ":": ".", "-": ".",
                             "/": "."})
_DATUM_RE = re.compile(r"(2[0O]\d\d)\s?\.\s?(\d{1,2})\s?\.\s?(\d{1,2})(?!\d)")
_DATUM_SZOROS = re.compile(r"(?<!\d)(20\d\d)(\d\d)(\d\d)(?!\d)")


def _datum_jeloltek(szovegek: Sequence[str]) -> dict[tuple[int, int, int], float]:
    """{(év, hó, nap): költség} – érvénytelen naptári napot számjegy-cserével próbál javítani."""
    out: dict[tuple[int, int, int], float] = {}
    for s in szovegek:
        if not s:
            continue
        t = s.translate(_DATUM_BETU)
        talalat = [(m, 0.0) for m in _DATUM_RE.finditer(t)] + [(m, 0.4) for m in _DATUM_SZOROS.finditer(t)]
        for m, k0 in talalat[:2]:
            y, mo, d = m.group(1), m.group(2).zfill(2), m.group(3).zfill(2)
            for (yy, kk1) in _szerk(y, 1, 1.0).items():
                if len(yy) != 4 or not yy.startswith("20"):
                    continue
                for mm, kk2 in _szerk(mo, 1, 1.0).items():
                    if len(mm) != 2:
                        continue
                    for dd, kk3 in _szerk(d, 1, 1.0).items():
                        if len(dd) != 2:
                            continue
                        try:
                            date(int(yy), int(mm), int(dd))
                        except ValueError:
                            continue
                        k = k0 + kk1 + kk2 + kk3
                        key = (int(yy), int(mm), int(dd))
                        if k < out.get(key, 9e9):
                            out[key] = k
    return out


_RSZ_BETU = str.maketrans({"0": "O", "1": "I", "5": "S", "8": "B", "6": "G", "2": "Z", "4": "A", "7": "T"})
_RSZ_SZAM = str.maketrans({"O": "0", "o": "0", "D": "0", "Q": "0", "I": "1", "l": "1", "i": "1", "|": "1",
                           "S": "5", "s": "5", "B": "8", "Z": "2", "z": "2", "T": "7", "A": "4"})
_RSZ_RE = re.compile(r"(?<![A-Za-z0-9])([A-Z0-9]{2,4})\s?[-–—.:_ ]\s?([A-Z0-9]{1,4})(?![A-Za-z0-9])")


def _rendszam_jeloltek(szovegek: Sequence[str]) -> list[str]:
    out = []
    for s in szovegek:
        if not s:
            continue
        for m in _RSZ_RE.finditer(s.upper()):
            betu, szam = m.group(1), m.group(2)
            if sum(c.isdigit() for c in betu) > 1 or not re.search(r"[0-9OIlSBZ]", szam):
                continue
            if re.fullmatch(r"20\d\d|\d{4}", betu):
                continue
            betu = betu.translate(_RSZ_BETU)
            if not betu.isalpha():
                continue
            # a szám-részben betű lehet valódi is (pl. "KBE-G1"), ezért mindkét alak jelölt
            out.append(f"{betu}-{szam}")
            sz2 = szam.translate(_RSZ_SZAM)
            if sz2 != szam:
                out.append(f"{betu}-{sz2}")
    return out


def _rendszam_dont(szovegek: Sequence[str], kont: Optional[Kontextus]) -> tuple[Optional[str], Optional[str]]:
    """(rendszám, megjegyzés). A flotta (a kivonat többi sora) ismert rendszámaihoz igazít."""
    jel = _rendszam_jeloltek(szovegek)
    if not jel:
        return None, "rendszám nem olvasható"
    flotta = kont.flotta if kont else {}
    if flotta:
        for j in jel:
            if j in flotta:
                return j, None
        tav = sorted(((min(_lev(j, f) for j in jel), -n, f) for f, n in flotta.items()))
        if tav and tav[0][0] == 1 and (len(tav) == 1 or tav[1][0] > 1):
            return tav[0][2], f"rendszám a flotta alapján igazítva ({jel[0]} → {tav[0][2]})"
        if tav and tav[0][0] <= 1:
            return None, f"rendszám bizonytalan ({jel[0]}: több flottajármű is lehet)"
    szav: dict[str, int] = {}
    for j in jel:
        szav[j] = szav.get(j, 0) + 1
    legjobb = max(szav, key=lambda k: (szav[k], re.fullmatch(r"[A-Z]{2,4}-\d{2,4}", k) is not None))
    return legjobb, None


# ---------------------------------------------------------------- a sor-megoldó
def _tures(q: int) -> int:
    """|q·p − a·10⁴| megengedett eltérése (q, p fillérben, a forintban): (0,5 + 0,005·|q|) Ft."""
    return 5000 + abs(q) // 2 + 100


def _elteres_koltseg(q: int, p: int, a: int) -> Optional[float]:
    """A kerekítési eltérés log-valószínűsége: a korpuszban |q·p − a| / tűrés eloszlása közel lineárisan csökken."""
    d = abs(q * p - a * 10000)
    t = _tures(q)
    if d > t:
        return None
    return -math.log(1.0 - 0.95 * d / t)


def _ar_prior(kat: Optional[str], p: int, kont: Optional[Kontextus]) -> float:
    if kont is None or kat is None:
        return 0.0
    if kat in kont.lista_ar:
        return -1.0 if p in kont.lista_ar[kat] else 1.0
    if kat in kont.ar_sav:
        lo, hi = kont.ar_sav[kat]
        szel = max(2000, (hi - lo) // 4)
        return 0.0 if lo - szel <= p <= hi + szel else 3.0
    return 0.0


def _menny_prior(t: Tartomany, egyseg: Optional[str], q: int) -> float:
    k = 0.0
    if (egyseg or t.egyseg) == "db" and t.egesz_db and q % 100:
        k += 6.0  # db-ban tört mennyiség
    return k


def _szuro(cj: CellaJeloltek, lo: float, hi: float, szorzo: int, neg: bool) -> list[tuple[int, float]]:
    """A cella jelöltjei a [lo, hi] tartományban (abszolút értékre). Ha a sorban előjel is szóba jön (sztornó),
    mindkét előjel: az olvasottal ellentétes 1,0 költség (elmaradt / fölös mínuszjel)."""
    out = []
    for v, k in cj.ertekek.items():
        if lo * szorzo <= v <= hi * szorzo:
            if neg:
                out.append((v, k + (ELOJEL if cj.negativ else 0.0)))
                out.append((-v, k + (0.0 if cj.negativ else ELOJEL)))
            else:
                out.append((v, k))
    out.sort(key=lambda t: t[1])
    return out[:JELOLT_MAX]


def _osszeg_koltseg(A: CellaJeloltek, a: int) -> Optional[float]:
    k = A.ertekek.get(abs(a))
    if k is None:
        return None
    return k + (0.0 if (a < 0) == A.negativ else ELOJEL)


def _megoldasok(Q: CellaJeloltek, P: Optional[CellaJeloltek], A: CellaJeloltek, kat: Optional[str],
                egyseg: Optional[str], kont: Optional[Kontextus], neg: bool) -> list[Megoldas]:
    """Az összes (q, p, a) megoldás MAX_SOR költségig, költség szerint rendezve (a (q, a) párok közül a legjobb p-vel)."""
    t = TARTOMANY.get(kat, TARTOMANY[None])
    qs = _szuro(Q, t.menny[0], t.menny[1], 100, neg)
    if not qs:
        return []
    talalt: dict[tuple[int, Optional[int], int], tuple[float, float]] = {}
    korlat = MAX_SOR
    legjobb = 9e9
    if P is not None and P.ertekek:
        ps = _szuro(P, t.ar[0], t.ar[1], 100, False)
        for q, kq in qs:
            if kq + (ps[0][1] if ps else 0) > min(korlat, legjobb + ELONY + 0.5):
                break
            kq2 = kq + _menny_prior(t, egyseg, q)
            for p, kp in ps:
                alap = kq2 + kp
                if alap > min(korlat, legjobb + ELONY + 0.5):
                    break
                cel = q * p
                tt = _tures(q)
                lo = -((-(cel - tt)) // 10000)
                hi = (cel + tt) // 10000
                for a in range(lo, hi + 1):
                    if a == 0:
                        continue
                    ka = _osszeg_koltseg(A, a)
                    if ka is None:
                        continue
                    ke = _elteres_koltseg(q, p, a)
                    if ke is None:
                        continue
                    k = alap + ka + ke + _ar_prior(kat, p, kont)
                    kulcs = (q, p, a)
                    if k < talalt.get(kulcs, (9e9,))[0]:
                        talalt[kulcs] = (k, kq + kp + ka)
                        legjobb = min(legjobb, k)
    else:
        # nincs egységár-oszlop: (q, a) pár, a származtatott egységárnak a termék-tartományba kell esnie
        as_ = sorted(((a, k) for a, k in A.ertekek.items()), key=lambda x: x[1])[:JELOLT_MAX]
        for q, kq in qs:
            if q == 0:
                continue
            kq2 = kq + _menny_prior(t, egyseg, q)
            for a0, _ in as_:
                a = -a0 if q < 0 else a0
                ka = _osszeg_koltseg(A, a)
                if kq2 + ka > min(korlat, legjobb + ELONY + 0.5):
                    break
                p_impl = a * 100 / (q / 100) / 100  # fillér/egység
                if not (t.ar[0] * 100 <= p_impl <= t.ar[1] * 100):
                    continue
                k = kq2 + ka + _ar_prior(kat, int(round(p_impl)), kont) * 0.5
                kulcs = (q, None, a)
                if k < talalt.get(kulcs, (9e9,))[0]:
                    talalt[kulcs] = (k, kq + ka)
                    legjobb = min(legjobb, k)
    out = [Megoldas(q, p, a, round(k, 4), round(ko, 4)) for (q, p, a), (k, ko) in talalt.items() if k <= MAX_SOR]
    out.sort(key=lambda m: (m.koltseg, -len(str(abs(m.a)))))
    return out


def _nab(netto: list[str], afa: list[str], brutto: list[str]) -> Optional[tuple[int, int, int, float, bool]]:
    """Nettó + ÁFA = bruttó (±1 Ft) és ÁFA = kulcs × nettó (±1 Ft) -> (n, f, b, költség, egyértelmű?)."""
    N, F, B = szam_jeloltek(netto, "a"), szam_jeloltek(afa, "a"), szam_jeloltek(brutto, "a")
    if not N.ertekek or not B.ertekek:
        return None
    sol: dict[tuple[int, int, int], float] = {}
    ns = sorted(N.ertekek.items(), key=lambda t: t[1])[:JELOLT_MAX]
    bs = sorted(B.ertekek.items(), key=lambda t: t[1])[:JELOLT_MAX]
    for n, kn in ns:
        for b, kb in bs:
            if kn + kb > MAX_SOR:
                break
            f = b - n
            for r in AFA_KULCSOK:
                if abs(f - n * r) <= 1.01:
                    kf = F.koltseg(f) if F.ertekek else 2.0
                    k = kn + kb + kf
                    if k < sol.get((n, f, b), 9e9):
                        sol[(n, f, b)] = k
    if not sol:
        return None
    rend = sorted(sol.items(), key=lambda t: t[1])
    (n, f, b), k = rend[0]
    egyert = len(rend) == 1 or rend[1][1] - k >= ELONY
    return n, f, b, k, egyert


def _fmt(v: Optional[float], tiz: int = 2) -> str:
    if v is None:
        return "–"
    s = f"{abs(v):,.{tiz}f}".replace(",", " ").replace(".", ",")
    return ("−" if v < 0 else "") + s


def dont_jelolt(sor: SorJelolt, kont: Optional[Kontextus] = None) -> SorDontes:
    """Egy kivonat-sor döntése a cellajelöltekből (lásd a modul leírását)."""
    indok: list[str] = []
    # --- termék
    alf, kat, nev = termek_osztaly(*sor.termek) if sor.termek else (None, None, None)
    if kat is None and sor.nyers:
        alf, kat, nev = termek_osztaly(sor.nyers)
    # --- számok
    Q = szam_jeloltek(sor.mennyiseg, "q")
    P = szam_jeloltek(sor.egysegar, "p") if sor.egysegar else None
    A = szam_jeloltek(sor.osszeg, "a") if sor.osszeg else CellaJeloltek({}, None, False, 0)
    netto = afa = brutto = None
    nab = _nab(sor.netto, sor.afa, sor.brutto) if (sor.netto and sor.brutto) else None
    if nab:
        n, f, b, kn, egyert = nab
        if egyert:
            netto, afa, brutto = float(n), float(f), float(b)
            if not A.ertekek:  # az összeg-oszlop helyett a nettó/bruttó: amelyikre q × p kijön
                A = CellaJeloltek({b: 0.0, n: 0.0}, None, b < 0, 1)
        else:
            indok.append("nettó + ÁFA = bruttó több olvasattal is kijön")
    elif sor.netto and sor.brutto:
        indok.append("nettó + ÁFA ≠ bruttó egyetlen olvasatra sem")
    if not A.ertekek and sor.brutto:
        A = szam_jeloltek(sor.brutto, "a")
    egyseg = Q.egyseg or TARTOMANY.get(kat, TARTOMANY[None]).egyseg
    if Q.egyseg and kat in TARTOMANY and TARTOMANY[kat].egyseg != Q.egyseg and kat in UZEMANYAG_KAT:
        egyseg = "l"
    neg = Q.negativ or A.negativ
    p_oszlop = P is not None and P.olvasatok > 0

    # termék-tartomány: a termékhez illő megoldás az elsődleges; ha a tartományon kívül (általános tartományban)
    # sokkal olcsóbb megoldás van, a termék-olvasat és a számok ellentmondanak -> bizonytalan
    mo: list[Megoldas] = []
    kat_ellentmond = False
    if Q.ertekek and A.ertekek:
        mo = _megoldasok(Q, P if p_oszlop else None, A, kat, egyseg, kont, neg)
        if kat is not None:
            alt = _megoldasok(Q, P if p_oszlop else None, A, None, egyseg, None, neg)
            if alt and (not mo or alt[0].koltseg + ELONY_AR < mo[0].koltseg):
                kat_ellentmond = True
                mo = alt
    # --- dátum, rendszám
    datum, d_megj = _datum_dont(sor, kont)
    rsz, r_megj = _rendszam_dont(sor.rendszam or [sor.nyers], kont)

    if not mo:
        q0, p0, a0 = Q.legjobb(), (P.legjobb() if P else None), A.legjobb()
        if not Q.ertekek:
            indok.insert(0, "a mennyiség nem olvasható")
        elif not A.ertekek:
            indok.insert(0, "az összeg nem olvasható")
        else:
            indok.insert(0, "a soronkénti ellenőrzés (mennyiség × egységár = összeg) egyetlen olvasatra sem stimmel"
                            if p_oszlop else "a mennyiség és az összeg nem ad hihető egységárat")
        indok.append("kézi ellenőrzés kell")
        return SorDontes(datum=datum, rendszam=rsz, termek=nev or _nyers_termek(sor), alfajta=alf,
                         mennyiseg=None if q0 is None else (-q0 if Q.negativ else q0) / 100, egyseg=egyseg,
                         egysegar=None if p0 is None else p0 / 100,
                         osszeg=None if a0 is None else float(-a0 if A.negativ else a0),
                         bizonyossag=NINCS_MEGOLDAS, indok="; ".join(indok + [x for x in (d_megj, r_megj) if x]),
                         ellenorzott=False, netto=netto, afa=afa, brutto=brutto, kategoria=kat,
                         alternativak=[], oldal=sor.oldal, nyers=sor.nyers)

    best = mo[0]
    elony, mas = 99.0, None
    for m in mo[1:]:
        if m.q != best.q:
            kell = ELONY
        elif m.a != best.a:
            kell = ELONY_OSSZEG
        elif m.p != best.p:
            kell = ELONY_AR
        else:
            continue
        if m.koltseg - best.koltseg - kell < elony:
            elony, mas = m.koltseg - best.koltseg - kell, m
    egyertelmu = elony >= 0
    kozvetlen = best.olvasat <= KOZVETLEN
    megerositendo = False
    q, p, a = best.mennyiseg, best.egysegar, float(best.a)
    if p_oszlop:
        alap = f"{_fmt(q)} × {_fmt(p)} = {_fmt(a, 0)} Ft"
    else:
        alap = f"{_fmt(q)} {egyseg} = {_fmt(a, 0)} Ft (≈ {_fmt(a / q if q else None)} Ft/{egyseg})"
    if not egyertelmu:
        bizt = BIZONYTALAN
        indok.insert(0, f"több olvasat is ellenőrizhető: {alap} vagy {_fmt(mas.mennyiseg)} × "
                        f"{_fmt(mas.egysegar)} = {_fmt(float(mas.a), 0)} Ft – kézi ellenőrzés kell")
    elif not p_oszlop:
        # egységár-oszlop nélkül nincs aritmetikai ellenőrzés: csak az olvasatok egyezése + az ártartomány
        tamogatott = kozvetlen and Q.olvasatok >= 2 and A.olvasatok >= 2
        lista = kont is not None and kat in kont.lista_ar and best.q and any(
            abs(best.a * 10000 - best.q * lp) <= _tures(best.q) for lp in kont.lista_ar[kat])
        if lista:
            bizt = JAVITOTT
            indok.insert(0, f"OCR, listaárral ellenőrzött sor ({alap})")
        elif tamogatott and kat is not None:
            bizt = MEGEROSITENDO
            megerositendo = True
            indok.insert(0, f"OCR, egységár-oszlop nincs: az olvasatok egyeznek, az ár hihető ({alap}) – "
                            f"csak a végösszeg erősítheti meg")
        else:
            bizt = BIZONYTALAN
            indok.insert(0, f"OCR, egységár-oszlop nincs, az olvasat nem ellenőrizhető ({alap}) – kézi ellenőrzés kell")
    elif kozvetlen:
        bizt = BIZTOS
        indok.insert(0, f"OCR, ellenőrzött sor ({alap})")
    else:
        # javított olvasat: önmagában NEM ellenőrzött (a korábbi olvasó hibás-de-ellenőrzött sorai mind ilyenek
        # voltak). Megerősítés: ugyanaznap, ugyanarra a termékre közvetlenül olvasott, azonos egységár (azonos kút),
        # vagy később a végösszeg (egyeztet).
        napi = kont.napi_ar.get((datum, kat)) if (kont is not None and datum and kat) else None
        if napi and best.p in napi and elony >= 2.0 and best.koltseg <= 8.0:
            bizt = JAVITOTT
            indok.insert(0, f"OCR, az aritmetika alapján javított olvasat ({alap}), az egységár egyezik az aznapi "
                            f"közvetlenül olvasott árral")
        else:
            bizt = MEGEROSITENDO
            megerositendo = True
            indok.insert(0, f"OCR, az aritmetika alapján javított olvasat ({alap}; javítási költség "
                            f"{best.koltseg:.1f}) – nem ellenőrzött, a végösszeg erősítheti meg")

    # termék / egység ellenőrzés
    if kat is None:
        jk = kont.jarmu_kat.get(rsz) if (kont and rsz) else None
        tj = TARTOMANY.get(jk) if jk else None
        if jk and tj and p is not None and tj.ar[0] <= p <= tj.ar[1] and egyseg == "l" and \
                (jk not in kont.ar_sav or kont.ar_sav[jk][0] - 3000 <= best.p <= kont.ar_sav[jk][1] + 3000):
            kat, alf, nev = jk, KATEGORIA_ALFAJTA[jk], KANONIKUS[jk]
            indok.append(f"a termék nem olvasható – a jármű ({rsz}) többi tankolása és az egységár alapján {nev}")
            bizt = min(bizt, 0.6)
        else:
            indok.append("a termék nem ismerhető fel")
            bizt = min(bizt, BIZONYTALAN)
    elif kat_ellentmond:
        indok.append(f"az ár/mennyiség nem illik a termékhez ({nev}) – kézi ellenőrzés kell")
        bizt = min(bizt, BIZONYTALAN)
    if d_megj:
        indok.append(d_megj)
        if datum is None:
            bizt = round(bizt - 0.05, 2)
    if r_megj:
        indok.append(r_megj)
    return SorDontes(datum=datum, rendszam=rsz, termek=nev or _nyers_termek(sor), alfajta=alf, mennyiseg=q,
                     egyseg=egyseg, egysegar=p, osszeg=a, bizonyossag=bizt, indok="; ".join(indok),
                     ellenorzott=egyertelmu and p_oszlop or (egyertelmu and bizt >= HATAR),
                     javitott=not kozvetlen, netto=netto, afa=afa, brutto=brutto, kategoria=kat,
                     koltseg=best.koltseg, alternativak=mo[:12], oldal=sor.oldal, nyers=sor.nyers,
                     megerositendo=megerositendo and egyertelmu)


def _nyers_termek(sor: SorJelolt) -> Optional[str]:
    for s in sor.termek:
        s = re.sub(r"\s+", " ", s).strip(" |[]")
        if len(s) >= 2:
            return s
    return None


def _datum_dont(sor: SorJelolt, kont: Optional[Kontextus]) -> tuple[Optional[str], Optional[str]]:
    jel = _datum_jeloltek(sor.datum or [sor.nyers])
    if not jel and sor.datum and sor.nyers:
        jel = _datum_jeloltek([sor.nyers])
    if not jel:
        return None, "dátum nem olvasható"
    if kont and kont.idoszak:
        y, m = kont.idoszak
        jel = {k: v + (0.0 if (k[0], k[1]) == (y, m) else 2.0) for k, v in jel.items()}
    rend = sorted(jel.items(), key=lambda t: t[1])
    (y, m, d), k = rend[0]
    if len(rend) > 1 and rend[1][1] - k < 0.6:
        return None, f"dátum bizonytalan ({y}.{m:02d}.{d:02d}. vagy {'.'.join(f'{x:02d}' for x in rend[1][0])}.)"
    return f"{y:04d}-{m:02d}-{d:02d}", None


# ---------------------------------------------------------------- kivonat-szint
@dataclass
class Egyeztetes:
    """A végösszeg-egyeztetés eredménye."""
    sorok: list[SorDontes]
    osszeg: float                  # a sorok összege (az egyeztetés után)
    vegosszeg: Optional[float]
    elteres: Optional[float]       # vegosszeg − osszeg
    rendben: bool
    javitott_sorok: list[int] = field(default_factory=list)
    indok: str = ""


def _tures_osszeg(n: int) -> float:
    """A sorok kerekítési hibájának összegére: a sorösszegek külön kerekítettek (korpusz: legfeljebb ±4 Ft)."""
    return 1.0 + 0.9 * math.sqrt(max(n, 1))


def oldal_egyeztet(sorok: list[SorDontes], vegosszeg: Optional[float],
                   oldal_osszeg: Optional[dict[int, float]] = None) -> Egyeztetes:
    """Végösszeg- (és ha van, oldalösszeg-) egyeztetés.
    - Σ = végösszeg (a kerekítési tűrésen belül): a több olvasatú sorok közül azok, amelyeknek minden más olvasata
      elrontaná az egyezést, megerősítést kapnak.
    - Σ ≠ végösszeg: a legkisebb költségű, egyértelmű sorhalmaz (≤ 3 sor), amelynek más olvasata helyreállítja;
      egyetlen hiányzó összegű sornál az összeg a végösszegből adódik, ha valamelyik olvasata kiadja.
    - Ha nem javítható: a nem ellenőrzött sorok bizonyossága < 0,5 (indokkal); az ellenőrzött sorok maradnak,
      az eltérést (hiányzó / kétszer olvasott sor gyanúja) az eredmény indoka jelzi."""
    sorok = [replace(s) for s in sorok]
    if oldal_osszeg:
        for o, v in oldal_osszeg.items():
            idx = [i for i, s in enumerate(sorok) if s.oldal == o]
            if idx and v is not None:
                e = oldal_egyeztet([sorok[i] for i in idx], v)
                for i, s in zip(idx, e.sorok):
                    sorok[i] = s
    if vegosszeg is None:
        return Egyeztetes(sorok, sum(s.osszeg or 0 for s in sorok), None, None, False, [], "nincs végösszeg")
    n = len(sorok)
    tol = _tures_osszeg(n)
    hianyzo = [i for i, s in enumerate(sorok) if s.osszeg is None]
    ossz = sum(s.osszeg for s in sorok if s.osszeg is not None)
    elteres = vegosszeg - ossz
    if not hianyzo and abs(elteres) <= tol:
        for i, s in enumerate(sorok):
            if s.bizonyossag < HATAR and s.alternativak and s.mennyiseg is not None and s.kategoria is not None:
                # a mennyiséget kell megerősíteni: minden MÁS mennyiségű olvasat rontsa el az egyezést (ugyanazzal a
                # mennyiséggel a kerekítési tűrésen belül eltérő összeg nem számít más olvasatnak)
                k0 = s.alternativak[0].koltseg
                tobbi = [m for m in s.alternativak if (m.q, m.a) != (round(s.mennyiseg * 100), s.osszeg) and (
                         m.q != round(s.mennyiseg * 100) or m.koltseg - k0 < ELONY_OSSZEG)]
                if all(abs(vegosszeg - (ossz - s.osszeg + m.a)) > tol for m in tobbi) and \
                        s.alternativak[0].a == s.osszeg and (s.megerositendo or _csak_szam_bizonytalan(s)):
                    sorok[i] = replace(s, bizonyossag=VEGOSSZEG_JAVITOTT, ellenorzott=True, megerositendo=False,
                                       indok=f"a végösszeg megerősíti ezt az olvasatot; {s.indok}")
        return Egyeztetes(sorok, ossz, vegosszeg, elteres, True, [], "a sorok összege egyezik a végösszeggel")

    # --- javítási jelöltek soronként: (költség-növekmény, új megoldás)
    def lehetosegek(i: int, s: SorDontes) -> list[tuple[float, Megoldas]]:
        if not s.alternativak:
            return []
        akt = s.alternativak[0].koltseg if s.osszeg is not None else 0.0
        bunt = 3.0 if (s.bizonyossag >= 0.9 and s.ellenorzott) else 0.0
        out = []
        for m in s.alternativak:
            if s.osszeg is not None and m.a == s.osszeg and round(s.mennyiseg * 100) == m.q:
                continue
            out.append((m.koltseg - akt + bunt, m))
        return out

    opciok = {i: lehetosegek(i, s) for i, s in enumerate(sorok)}
    alap = {i: (s.osszeg or 0.0) for i, s in enumerate(sorok)}
    javitasok: list[tuple[float, dict[int, Megoldas]]] = []
    kotelezo = set(hianyzo)
    if len(kotelezo) <= 2:
        jeloltek = [i for i in opciok if opciok[i]]
        for meret in (1, 2, 3):
            for halmaz in combinations(jeloltek, meret):
                if not kotelezo <= set(halmaz):
                    continue
                if meret == 3 and len(jeloltek) > 60:
                    break
                _kombinal(halmaz, opciok, alap, vegosszeg, ossz, tol, javitasok)
            if javitasok:
                break
    if javitasok:
        javitasok.sort(key=lambda t: t[0])
        k0, valt = javitasok[0]
        egyert = len(javitasok) == 1 or javitasok[1][0] - k0 >= 1.0
        if egyert and k0 <= 4.0:
            for i, m in valt.items():
                s = sorok[i]
                ar = f"{_fmt(m.mennyiseg)} × {_fmt(m.egysegar)} = {_fmt(float(m.a), 0)} Ft" if m.p is not None else \
                    f"{_fmt(m.mennyiseg)} = {_fmt(float(m.a), 0)} Ft"
                elfogad = len(valt) == 1 and s.kategoria is not None and not _megerositendo_maradt(sorok, i)
                sorok[i] = replace(s, mennyiseg=m.mennyiseg, egysegar=m.egysegar if m.p is not None else s.egysegar,
                                   osszeg=float(m.a), ellenorzott=elfogad, javitott=True, megerositendo=not elfogad,
                                   bizonyossag=VEGOSSZEG_JAVITOTT if elfogad else BIZONYTALAN,
                                   alternativak=[m] + [x for x in s.alternativak if x != m],
                                   indok=f"a végösszeg alapján javított olvasat ({ar}); korábban: {s.indok}")
            uj = sum(s.osszeg or 0 for s in sorok)
            return Egyeztetes(sorok, uj, vegosszeg, vegosszeg - uj, True, sorted(valt),
                              f"{len(valt)} sor a végösszeg alapján javítva")
    # --- nem javítható: a nem ellenőrzött sorok jelölése
    gyanus = 0
    for i, s in enumerate(sorok):
        if not (s.ellenorzott and s.bizonyossag >= 0.9):
            gyanus += 1
            if s.bizonyossag >= HATAR:
                sorok[i] = replace(s, bizonyossag=BIZONYTALAN,
                                   indok=f"{s.indok}; a végösszeg nem egyezik ({_fmt(elteres, 0)} Ft eltérés) – "
                                         f"ez a sor nem ellenőrzött, lehet hibás")
    if hianyzo:
        msg = f"{len(hianyzo)} sor összege nem olvasható, a végösszegből nem állítható helyre egyértelműen"
    elif gyanus == 0:
        msg = (f"minden sor ellenőrzött, mégis {_fmt(elteres, 0)} Ft eltérés a végösszegtől – "
               f"hiányzó vagy kétszer olvasott sor gyanúja")
    else:
        msg = f"a sorok összege {_fmt(elteres, 0)} Ft-tal eltér a végösszegtől, egyértelmű javítás nincs"
    return Egyeztetes(sorok, ossz, vegosszeg, elteres, False, [], msg)


def _megerositendo_maradt(sorok: Sequence[SorDontes], kiveve: int) -> bool:
    """Van-e a javított soron kívül még meg nem erősített sor? Akkor a végösszeg-egyezés nem bizonyít egyetlen sort
    sem (a hibák kiolthatják egymást)."""
    return any(i != kiveve and (s.megerositendo or s.bizonyossag < HATAR) for i, s in enumerate(sorok))


def _csak_szam_bizonytalan(s: SorDontes) -> bool:
    return s.indok.startswith("több olvasat")


def _kombinal(halmaz, opciok, alap, vegosszeg, ossz, tol, javitasok, limit: int = 4000):
    """A halmaz soraihoz olyan olvasat-kombináció, amellyel Σ = végösszeg (±tol)."""
    if len(halmaz) == 1:
        i = halmaz[0]
        for k, m in opciok[i]:
            if abs(ossz - alap[i] + m.a - vegosszeg) <= tol:
                javitasok.append((k, {i: m}))
        return
    *eleje, utolso = halmaz
    # meet-in-the-middle: az utolsó sor opciói kulcs szerint
    cel_kul = vegosszeg - ossz
    utolso_opc = [(m.a - alap[utolso], k, m) for k, m in opciok[utolso]]
    utolso_opc.sort(key=lambda t: t[0])
    import bisect
    kulcsok = [t[0] for t in utolso_opc]
    db = 0

    def rek(idx, valt, delta, kolts):
        nonlocal db
        if idx == len(eleje):
            lo = bisect.bisect_left(kulcsok, cel_kul - delta - tol)
            hi = bisect.bisect_right(kulcsok, cel_kul - delta + tol)
            for d, k, m in utolso_opc[lo:hi]:
                javitasok.append((kolts + k, {**valt, utolso: m}))
            return
        i = eleje[idx]
        for k, m in opciok[i]:
            db += 1
            if db > limit:
                return
            rek(idx + 1, {**valt, i: m}, delta + m.a - alap[i], kolts + k)
    rek(0, {}, 0.0, 0.0)


def kontextus(dontesek: Sequence[SorDontes], idoszak: Optional[tuple[int, int]] = None) -> Kontextus:
    """A biztos sorokból: listaárak, üzemanyag-ársávok, flotta, járművenkénti üzemanyag, időszak."""
    biztos = [d for d in dontesek if d.bizonyossag >= 0.9 and d.ellenorzott and d.egysegar is not None]
    k = Kontextus(idoszak=idoszak)
    if k.idoszak is None:
        honap: dict[tuple[int, int], int] = {}
        for d in dontesek:
            if d.datum:
                y, m = int(d.datum[:4]), int(d.datum[5:7])
                honap[(y, m)] = honap.get((y, m), 0) + 1
        if honap:
            (y, m), n = max(honap.items(), key=lambda t: t[1])
            if n >= max(2, 0.6 * sum(honap.values())):
                k.idoszak = (y, m)
    arak: dict[str, list[int]] = {}
    for d in biztos:
        if d.kategoria:
            arak.setdefault(d.kategoria, []).append(round(d.egysegar * 100))
    for kat, lst in arak.items():
        if kat in UZEMANYAG_KAT:
            if len(lst) >= 5:
                k.ar_sav[kat] = (min(lst), max(lst))
        else:
            gyak: dict[int, int] = {}
            for p in lst:
                gyak[p] = gyak.get(p, 0) + 1
            p0, n0 = max(gyak.items(), key=lambda t: t[1])
            if n0 >= 2 and n0 >= 0.6 * len(lst):
                k.lista_ar[kat] = {p for p, n in gyak.items() if n >= 2}
    for d in dontesek:
        if d.rendszam and d.bizonyossag >= HATAR:
            k.flotta[d.rendszam] = k.flotta.get(d.rendszam, 0) + 1
    # egyszer előforduló (esetleg félreolvasott) rendszám csak akkor flotta-tag, ha nincs 1 távolságra gyakoribb
    for r in [r for r, n in k.flotta.items() if n == 1]:
        if any(_lev(r, f) == 1 and n > 1 for f, n in k.flotta.items()):
            del k.flotta[r]
    for d in biztos:
        if d.datum and d.kategoria and not d.javitott:
            k.napi_ar.setdefault((d.datum, d.kategoria), set()).add(round(d.egysegar * 100))
    jarmu: dict[str, dict[str, int]] = {}
    for d in biztos:
        if d.rendszam and d.kategoria in UZEMANYAG_KAT:
            jarmu.setdefault(d.rendszam, {}).setdefault(d.kategoria, 0)
            jarmu[d.rendszam][d.kategoria] += 1
    for r, kk in jarmu.items():
        if len(kk) == 1 and sum(kk.values()) >= 3:
            k.jarmu_kat[r] = next(iter(kk))
    return k


def _datum_sorrend(dontesek: list[SorDontes], jeloltek: Sequence[SorJelolt], kont: Kontextus) -> list[SorDontes]:
    """A kivonat időrendes: hiányzó dátum, ha az előző és a következő olvasott dátum azonos -> az; az időrendbe
    nem illő (és több olvasatú) dátum -> a sorrendbe illő jelölt."""
    out = list(dontesek)
    datumok = [d.datum for d in out]
    for i, d in enumerate(out):
        elozo = next((datumok[j] for j in range(i - 1, -1, -1) if datumok[j]), None)
        kov = next((datumok[j] for j in range(i + 1, len(datumok)) if datumok[j]), None)
        if d.datum is None and elozo and elozo == kov:
            out[i] = replace(d, datum=elozo, indok=_indok_csere(d.indok, "dátum nem olvasható",
                                                                "dátum a szomszédos sorokból (azonos napon)"))
        elif d.datum and elozo and kov and elozo <= kov and not (elozo <= d.datum <= kov):
            jel = _datum_jeloltek(jeloltek[i].datum or [jeloltek[i].nyers])
            jo = [(k, v) for k, v in jel.items() if elozo <= f"{k[0]:04d}-{k[1]:02d}-{k[2]:02d}" <= kov]
            if len(jo) == 1 or (jo and elozo == kov):
                (y, m, dd), _ = min(jo, key=lambda t: t[1])
                uj = f"{y:04d}-{m:02d}-{dd:02d}"
                out[i] = replace(d, datum=uj, indok=f"{d.indok}; dátum az időrend alapján javítva ({d.datum} → {uj})")
            else:
                out[i] = replace(d, datum=None, bizonyossag=round(min(d.bizonyossag, 0.9) - 0.05, 2),
                                 indok=f"{d.indok}; a dátum ({d.datum}) nem illik az időrendbe – nem használjuk")
            datumok[i] = out[i].datum
    return out


def _indok_csere(indok: str, regi: str, uj: str) -> str:
    return indok.replace(regi, uj) if regi in indok else f"{indok}; {uj}"


@dataclass
class KivonatDontes:
    sorok: list[SorDontes]
    egyeztetes: Optional[Egyeztetes]
    kontextus: Kontextus


def kivonat_dont(jeloltek: Sequence[SorJelolt], vegosszeg: Optional[float] = None,
                 oldal_osszeg: Optional[dict[int, float]] = None,
                 idoszak: Optional[tuple[int, int]] = None,
                 tranzakcio_db: Optional[int] = None) -> KivonatDontes:
    """Egy teljes kivonat sorai: 1) soronként, 2) a biztos sorokból épített kontextussal a többi újra,
    3) dátum-időrend, 4) végösszeg-egyeztetés."""
    elso = [dont_jelolt(s) for s in jeloltek]
    kont = kontextus(elso, idoszak)
    masodik = [dont_jelolt(s, kont) for s in jeloltek]
    # a kontextus nem ronthat egy már biztos soron: ha az első kör biztos volt és a második más értéket adna,
    # a sor bizonytalan (a kontextus ellentmond az olvasatnak)
    vegso = []
    for e, m in zip(elso, masodik):
        if e.bizonyossag >= 0.9 and (e.mennyiseg, e.osszeg) != (m.mennyiseg, m.osszeg):
            vegso.append(replace(e, bizonyossag=BIZONYTALAN,
                                 indok=f"{e.indok}; a kivonat többi sora ({m.mennyiseg} / {m.osszeg}) mást valószínűsít"))
        else:
            vegso.append(m)
    vegso = _datum_sorrend(vegso, jeloltek, kont)
    if tranzakcio_db is not None and tranzakcio_db != len(vegso):
        return KivonatDontes(egyeztet(vegso, vegosszeg, tranzakcio_db), None, kont)
    egy = oldal_egyeztet(vegso, vegosszeg, oldal_osszeg) if (vegosszeg is not None or oldal_osszeg) else None
    return KivonatDontes(egy.sorok if egy else vegso, egy, kont)


# ---------------------------------------------------------------- kompatibilitás az ocr.py-jal
def sor_dontes(menny: list[str], ar: list[str], ossz: list[str], javitas: bool = False):
    """Az ocr.sor_dontes helyettesítője: (mennyiség, egységár, összeg, ok), ok ∈ {True, "javitott", False}.
    A `javitas` paraméter csak a kompatibilitásért van: a javítás mindig része a keresésnek, de csak egyértelmű
    győztesnél fogadjuk el."""
    d = dont_jelolt(SorJelolt(mennyiseg=menny, egysegar=ar, osszeg=ossz))
    if d.mennyiseg is None:
        return None, d.egysegar, d.osszeg, False
    if d.alternativak and d.bizonyossag >= HATAR - 0.15 and d.indok.startswith("OCR"):
        ok = True if not d.javitott else "javitott"
        return d.mennyiseg, d.egysegar, d.osszeg, ok
    return d.mennyiseg, d.egysegar, d.osszeg, False


def tetel(d: SorDontes, rel: str, oldal: Optional[int] = None, szoveg: Optional[str] = None):
    """SorDontes -> models.Tetel (ahogy az ocr.kivonat_oldal építi). Az osszeg_ft nettó, ha van, különben a sor
    összege (a kivonaton bruttó); nem ellenőrzött sornál None – számot nem találunk ki."""
    from ..models import Forras, Tetel
    megj = [d.indok] if d.indok else []
    osszeg = None
    if d.bizonyossag >= HATAR:
        if d.netto is not None:
            osszeg = d.netto
        else:
            osszeg = d.osszeg
            megj.append("osszeg_ft bruttó (a kivonaton csak bruttó van)")
    return Tetel(tipus="uzemanyag", alfajta=d.alfajta or "nem_uzemanyag", termek=d.termek,
                 mennyiseg=d.mennyiseg if d.mennyiseg is not None else 0.0, egyseg=d.egyseg or "l",
                 datum=d.datum, idoszak_tol=d.datum, idoszak_ig=d.datum, rendszam=d.rendszam, osszeg_ft=osszeg,
                 szkennelt=True, ocr_bizonyossag=round(d.bizonyossag, 2), megjegyzes="; ".join(megj) or None,
                 forras=Forras(fajl=rel, oldal=oldal if oldal is not None else d.oldal, szoveg=szoveg or d.nyers))


# ---------------------------------------------------------------- az új kinyerő (esg.kinyer) API-ja
_CELLA_NEVEK = {
    "datum": ("datum", "dátum", "date", "nap", "tranzakcio_datum"),
    "rendszam": ("rendszam", "rendszám", "rsz", "jarmu", "jármű", "kartya", "kártya"),
    "termek": ("termek", "termék", "megnevezes", "megnevezés", "aru", "áru", "product"),
    "mennyiseg": ("mennyiseg", "mennyiség", "menny", "liter", "qty"),
    "egysegar": ("egysegar", "egységár", "ar", "ár", "unit_price"),
    "osszeg": ("osszeg", "összeg", "ertek", "érték", "amount"),
    "netto": ("netto", "nettó"),
    "afa": ("afa", "áfa", "vat"),
    "brutto": ("brutto", "bruttó"),
}


def _olvasatok(cellak: dict, mezo: str) -> list[str]:
    """A cella OCR-olvasatai: (szöveg, conf) párok vagy sima szövegek. A nagyon gyenge (conf < 15) olvasat csak akkor
    marad, ha nincs más."""
    nyers = []
    for kulcs, ertek in (cellak or {}).items():
        if ekezet_nelkul(str(kulcs)).strip() not in {ekezet_nelkul(n) for n in _CELLA_NEVEK[mezo]}:
            continue
        if isinstance(ertek, (str, tuple)):
            ertek = [ertek]
        for e in ertek or []:
            if isinstance(e, (tuple, list)):
                szov, conf = (e[0], e[1] if len(e) > 1 else 100.0)
            else:
                szov, conf = e, 100.0
            if isinstance(szov, str) and szov.strip():
                nyers.append((szov, float(conf if conf is not None else 100.0)))
    jo = [s for s, c in nyers if c < 0 or c >= 15]
    return jo or [s for s, _ in nyers]


def dont(cellak: dict, sor_szoveg: str = "", kontextus: Optional[Kontextus] = None) -> SorDontes:
    """Egy kivonat-sor döntése.
    cellak: {"datum"|"rendszam"|"termek"|"mennyiseg"|"egysegar"|"osszeg"|"netto"|"afa"|"brutto":
             [(olvasat, conf), ...]} — hiányzó oszlop kihagyható. sor_szoveg: a teljes sor szövege (tartalék
    a dátumhoz/rendszámhoz/termékhez). kontextus: a kivonat többi sorából (`kontextus(dontesek)`), vagy None.
    Szövegrétegű kivonatnál is ugyanez hívható (egy olvasat / cella, conf 100).
    bizonyossag ≥ 0,5 csak ellenőrzött sor: közvetlen olvasat, amelyre q × p = összeg; minden javított olvasat
    0,45 marad, amíg a végösszeg (`egyeztet`) vagy az aznapi azonos ár meg nem erősíti."""
    return dont_jelolt(_sorjelolt(cellak, sor_szoveg), kontextus if isinstance(kontextus, Kontextus) else None)


def _sorjelolt(cellak: dict, sor_szoveg: str) -> SorJelolt:
    return SorJelolt(datum=_olvasatok(cellak, "datum"), rendszam=_olvasatok(cellak, "rendszam"),
                     termek=_olvasatok(cellak, "termek"), mennyiseg=_olvasatok(cellak, "mennyiseg"),
                     egysegar=_olvasatok(cellak, "egysegar"), osszeg=_olvasatok(cellak, "osszeg"),
                     netto=_olvasatok(cellak, "netto"), afa=_olvasatok(cellak, "afa"),
                     brutto=_olvasatok(cellak, "brutto"), nyers=sor_szoveg or "")


def kivonat(sorok: Sequence[tuple[dict, str]], vegosszeg: Optional[float] = None,
            tranzakcio_db: Optional[int] = None, idoszak: Optional[tuple[int, int]] = None) -> list[SorDontes]:
    """Egy teljes kivonat (a kényelmes út): [(cellak, sor_szoveg), …] -> döntések. 1) soronként, 2) a biztos
    sorokból épített kontextussal (ársávok, aznapi árak, flotta) újra – a kontextus biztos sort nem írhat felül,
    3) dátum-időrend, 4) `egyeztet` a végösszeggel és a tranzakciószámmal."""
    jeloltek = [_sorjelolt(c, t) for c, t in sorok]
    k = kivonat_dont(jeloltek, None, None, idoszak)
    return egyeztet(k.sorok, vegosszeg, tranzakcio_db)


def termek(nev: Optional[str]) -> tuple[Optional[str], Optional[str]]:
    """Terméknév -> (alfajta, egység). alfajta: gazolaj | benzin | lpg | nem_uzemanyag | None (ismeretlen);
    egység: a termék szokásos egysége (l üzemanyagnál, motorolajnál, AdBlue-nál; db mosásnál, matricánál …)."""
    if not nev or not str(nev).strip():
        return None, None
    alf, kat, _ = termek_osztaly(str(nev))
    if alf is None:
        return None, None
    return alf, TARTOMANY.get(kat, TARTOMANY[None]).egyseg


def _lefokoz(s: SorDontes, ok: str) -> SorDontes:
    if s.bizonyossag >= HATAR and (s.megerositendo or not (s.ellenorzott and s.bizonyossag >= 0.9)):
        return replace(s, bizonyossag=BIZONYTALAN, ellenorzott=False, indok=f"{s.indok}; {ok}")
    if s.bizonyossag < HATAR and ok not in s.indok:
        return replace(s, indok=f"{s.indok}; {ok}")
    return s


def egyeztet(dontesek: Sequence[SorDontes], vegosszeg: Optional[float],
             tranzakcio_db: Optional[int] = None) -> list[SorDontes]:
    """Kivonat-szintű ellenőrzés a végösszeggel és a tranzakciószámmal.
    - Ha a kivonat szerinti tranzakciószám ≠ az olvasott sorok száma: hiányzó / fölös sor – semmit nem javítunk a
      végösszegből (egy véletlen egyezés hamis javítás lenne), a nem közvetlenül ellenőrzött sorok < 0,5.
    - Különben `oldal_egyeztet`: Σ = végösszeg -> a javított sorok megerősítése (ha minden más olvasatuk elrontaná az
      egyezést); Σ ≠ végösszeg -> legfeljebb egy sor egyértelmű javítása, a többi nem ellenőrzött sor < 0,5.
    - Végösszeg nélkül a javított sorok megerősítetlenek maradnak (< 0,5)."""
    sorok = list(dontesek)
    if not sorok:
        return []
    if tranzakcio_db is not None and tranzakcio_db != len(sorok):
        ok = (f"a kivonat {tranzakcio_db} tranzakciót ír, {len(sorok)} sort olvastunk – hiányzó vagy fölös sor, "
              f"a végösszeg nem használható ellenőrzésre")
        return [_lefokoz(s, ok) for s in sorok]
    if vegosszeg is None:
        return [_lefokoz(s, "nincs végösszeg, a javított olvasat nem erősíthető meg") if s.megerositendo else s
                for s in sorok]
    e = oldal_egyeztet(sorok, vegosszeg)
    if e.rendben:
        return [_lefokoz(s, "a végösszeg nem erősíti meg egyértelműen ezt a javított olvasatot")
                if s.megerositendo else s for s in e.sorok]
    return [_lefokoz(s, e.indok) for s in e.sorok]
