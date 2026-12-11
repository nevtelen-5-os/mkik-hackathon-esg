"""Villanyszámla -> Tetel-ek (bármely szolgáltató elrendezése, szöveges PDF vagy OCR).

Jelentés szerint keres: összesítő címke (Elszámolt fogyasztás / Számlázott mennyiség / Mért fogyasztás / Active energy
consumption ...), kéthasábos dobozban a címke alatti érték, több felhasználási hely (POD) -> helyenként 1 tétel,
havi bontású gyűjtőszámla -> havonta 1 tétel, helyesbítő (helyesbített mennyiség / helyesbített tétel), összesítő
címke hiányában az energiadíj-tételsorok összege. Mérőállás-ellenőrzés: (záró − nyitó) × szorzó = mennyiség.
OCR-oldalon, ha a mennyiséget semmi (második előfordulás / mérőállás) nem erősíti meg: ocr_bizonyossag < 0.5 + megjegyzés.
Tetel-mezők ugyanúgy, mint a régi esg/extract/pdf.py szamla_tetel() villamos ágában (alfajta=halozat, MWh -> kWh ×1000).
"""
from __future__ import annotations

import calendar
import re
import unicodedata
from dataclasses import dataclass
from typing import Optional

from ..models import Forras, Tetel
from .alap import Dokumentum

TIP = "villamos_energia"
SP = "[    ]"
NUM = (rf"[-−–]?\d{{1,3}}(?:{SP}\d{{3}})+(?:,\d+)?(?![\d])"
       rf"|[-−–]?\d{{1,3}}(?:\.\d{{3}})+(?:,\d+)?(?![\d.])"
       rf"|[-−–]?\d+(?:,\d+)?")
EGYS = r"(kWh|MWh|kwh|KWh|KWH|kWb|kVVh|MWH)"
MENNY_RE = re.compile(rf"(?<![\d,.])({NUM})\s*{EGYS}(?![/\w])")
HONAP = ["januar", "februar", "marcius", "aprilis", "majus", "junius", "julius", "augusztus", "szeptember",
         "oktober", "november", "december"]


def fold(s: str) -> str:
    s = unicodedata.normalize("NFKD", s)
    return "".join(c for c in s if not unicodedata.combining(c)).lower()


def szam(s: str) -> Optional[float]:
    s = s.strip().replace("−", "-").replace("–", "-")
    s = re.sub(SP, "", s)
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"-?\d{1,3}(?:\.\d{3})+", s):
        s = s.replace(".", "")
    try:
        return float(s)
    except ValueError:
        return None


def _kwh(v: float, e: str) -> tuple[float, Optional[str]]:
    if e.lower().startswith("m"):
        return round(v * 1000, 6), f"a dokumentumon {v:g} MWh -> kWh"
    return v, None


@dataclass
class _Sor:
    szoveg: str
    f: str          # ékezet nélküli kisbetűs
    oldal: int
    conf: float     # 0..1
    ocr: bool
    szavak: list


def _sorok(dok: Dokumentum) -> list[_Sor]:
    out = []
    for o in dok.oldalak:
        for s in o.sorok():
            t = s.szoveg.strip()
            if not t:
                continue
            c = sum(w.conf for w in s.szavak) / len(s.szavak) / 100.0
            out.append(_Sor(t, fold(t), o.oldal, c, o.forras == "ocr", s.szavak))
    return out


# ---------------------------------------------------------------- dátum / időszak
def _datumok(s: str) -> list[str]:
    f = fold(s)
    talal = []
    for m in re.finditer(r"(20\d\d)\s*\.\s*(\d{1,2})\s*\.\s*(\d{1,2})", f):
        talal.append((m.start(), int(m.group(1)), int(m.group(2)), int(m.group(3))))
    for m in re.finditer(r"(20\d\d)\s*\.?\s*(" + "|".join(HONAP) + r")\w*\s+(\d{1,2})", f):
        talal.append((m.start(), int(m.group(1)), HONAP.index(m.group(2)) + 1, int(m.group(3))))
    for m in re.finditer(r"(?<![\d.])(\d{1,2})\s*[./]\s*(\d{1,2})\s*[./]\s*(20\d\d)", f):
        talal.append((m.start(), int(m.group(3)), int(m.group(2)), int(m.group(1))))
    out = []
    for _, y, mo, d in sorted(talal):
        if 1 <= mo <= 12 and 1 <= d <= 31:
            out.append(f"{y}-{mo:02d}-{d:02d}")
    return out


def _honap_idoszak(f: str) -> Optional[tuple[str, str]]:
    m = re.search(r"(20\d\d)\s*\.?\s*(" + "|".join(HONAP) + r")", f)
    if not m:
        m2 = re.match(r"\s*(20\d\d)\s*[.-]\s*(\d{1,2})\b(?!\s*\.\s*\d)", f)
        if not m2:
            return None
        y, mo = int(m2.group(1)), int(m2.group(2))
    else:
        y, mo = int(m.group(1)), HONAP.index(m.group(2)) + 1
    if not 1 <= mo <= 12:
        return None
    return f"{y}-{mo:02d}-01", f"{y}-{mo:02d}-{calendar.monthrange(y, mo)[1]:02d}"


def _idoszak(sorok: list[_Sor]) -> Optional[tuple[str, str]]:
    for s in sorok:
        if re.search(r"idoszak|period|fogyasztasi ido", s.f) and not re.search(r"elozo|korabbi", s.f):
            d = _datumok(s.szoveg)
            if len(d) >= 2:
                return d[0], d[1]
    for s in sorok:
        if re.search(r"idoszak|period", s.f):
            d = _datumok(s.szoveg)
            if len(d) == 1:
                hi = _honap_idoszak(fold(d[0][:7].replace("-", ".")))
                if hi:
                    return hi
    return None


# ---------------------------------------------------------------- fejadatok
SZLA_CIMKE = re.compile(r"(?:szamla\s*(?:sor)?szama|szamlaszam|szamla sorszama|bizonylatszam|invoice (?:number|no\.?))"
                        r"(?:\s*/\s*[a-z ]+(?=:))?\s*:?\s*", re.I)


def _azonosito(s: _Sor, m_end: int) -> Optional[str]:
    rest = s.szoveg[m_end:].lstrip(" :/")
    toks = []
    for t in rest.split():
        if re.search(r"[a-záéíóöőúüű]", t) and toks:
            break
        if re.fullmatch(r"[A-Za-z0-9][\w/\-.]*", t) and (re.search(r"\d", t) or t.isupper()):
            toks.append(t)
            if len(toks) >= 5:
                break
        elif toks:
            break
        elif not re.fullmatch(r"[A-Za-z0-9][\w/\-.]*", t):
            break
    if not toks or not any(re.search(r"\d", t) for t in toks):
        return None
    return " ".join(toks).rstrip(".")


def _szamlaszam(sorok: list[_Sor]) -> Optional[str]:
    for s in sorok:
        if re.search(r"eredeti|helyesbitett szamla|elozo", s.f):
            continue
        for m in SZLA_CIMKE.finditer(s.f):
            v = _azonosito(s, m.end())
            if v:
                return v
    return None


def _helyesbitett(sorok: list[_Sor]) -> Optional[str]:
    for s in sorok:
        m = re.search(r"(?:eredeti(?:leg)?(?: kiallitott)?|helyesbitett|modositott|sztornozott)\s+"
                      r"(?:szamla|bizonylat)\w*\s*(?:sor)?(?:szama)?\s*:?\s*", s.f)
        if m:
            v = _azonosito(s, m.end())
            if v:
                return v
    return None


def _osszeg(sorok: list[_Sor]) -> tuple[Optional[float], Optional[str]]:
    for s in sorok:
        if re.search(r"netto (?:ertek )?(?:osszesen|vegosszeg|osszeg)|net total", s.f):
            n = re.findall(NUM, s.szoveg.split(":")[-1])
            if n:
                return szam(n[-1]), None
    for s in sorok:
        if re.search(r"fizetendo brutto|brutto osszesen|fizetendo osszeg", s.f):
            n = re.findall(NUM, s.szoveg)
            if n:
                return szam(n[-1]), "osszeg_ft bruttó (nettó nincs a dokumentumon)"
    return None, None


MERO_SOR = re.compile(r"meroallas|nyito allas|zaro allas|\bnyito\b|\bzaro\b")
MEGUJULO = re.compile(r"szarmazasi garancia|zoldaram|megujulo forrasbol szarmaz|zold ?energia[- ]igazolas|"
                      r"guarantee of origin|100\s?%-?(?:ban|os)? megujulo")

# ---------------------------------------------------------------- mennyiség
FO_CIMKEK = [
    "elszamolt fogyasztas", "szamlazott mennyiseg", "szamlazott fogyasztas", "elszamolt mennyiseg",
    "mert fogyasztas", "fogyasztas osszesen", "osszes fogyasztas", "halozatbol vetelezett", "vetelezett energia",
    "vetelezett mennyiseg", "felhasznalt energia", "felhasznalt mennyiseg", "elszamolt villamos ?energia",
    "elszamolt energia", "fogyasztott mennyiseg", "fogyasztott energia", "hatasos energia fogyasztas",
    "active energy consumption", "billed consumption", "total consumption", "consumption total",
]
FO_RE = re.compile("(" + "|".join(FO_CIMKEK) + ")")
NEM_FO = re.compile(r"^\s*(?:eredeti|kulonbozet|elteres|helyesbites oka|indok)|elozo|tavalyi|atlag|elozetes|"
                    r"betaplal|termelt|visszatap")
OSSZ_RE = re.compile(r"^\s*(?:negyedev|idoszak|mind)?\s*osszesen|^\s*mindosszesen|^\s*total")
ENERGIA_SOR = re.compile(r"villamos ?energia|energiadij|energia ?dij|hatasos energia|energy charge|zona|csucs|volgy|"
                         r"nappali|ejszakai|egyzonas|ketzonas|aram ?dij|energy\b")
NEM_ENERGIA = re.compile(r"rendszerhaszn|eloszt|atviteli|penzeszk|\bkat\b|metar|szarmazasi|\bsg\b|meddo|kvarh|"
                         r"teljesitmeny|sztorno|osszesen|ebbol|network|jovedeki|afa|kedvezmeny|\bkw\b(?!h)")


def _menny_sorban(s: _Sor, honnan: int = 0) -> Optional[tuple[float, str]]:
    m = MENNY_RE.search(s.szoveg, honnan)
    if not m:
        return None
    v = _szam_egyseggel(m.group(1), m.group(2))
    if v is None:
        return None
    return v, m.group(2)


def _szam_egyseggel(s: str, e: str) -> Optional[float]:
    """MWh-nál a '142.385' tizedespont (OCR a vesszőt pontnak olvassa), nem ezres tagolás."""
    if e.lower().startswith("m") and re.fullmatch(r"[-−–]?\d{1,3}\.\d{3}", s.strip()):
        return szam(s.replace(".", ","))
    return szam(s)


def _alatta(sorok: list[_Sor], i: int, cimke_kezd: int) -> Optional[tuple[float, str, _Sor]]:
    """Kéthasábos doboz: a címke alatti sor(ok)ban, a címke x-pozíciójától jobbra lévő érték."""
    s = sorok[i]
    # a címke első szavának x0-ja
    pos, x0 = 0, None
    for w in s.szavak:
        if pos >= cimke_kezd - 1:
            x0 = w.x0
            break
        pos += len(w.szoveg) + 1
    if x0 is None:
        return None
    for j in (i + 1, i + 2):
        if j >= len(sorok) or sorok[j].oldal != s.oldal:
            break
        if NEM_FO.search(sorok[j].f):
            continue
        szo = " ".join(w.szoveg for w in sorok[j].szavak if w.x1 > x0 - 3)
        m = MENNY_RE.search(szo)
        if m and _szam_egyseggel(m.group(1), m.group(2)) is not None:
            return _szam_egyseggel(m.group(1), m.group(2)), m.group(2), sorok[j]
    return None


def _cimke_talalatok(sorok: list[_Sor]) -> list[tuple[float, str, _Sor, str]]:
    out = []
    for i, s in enumerate(sorok):
        if NEM_FO.search(s.f):
            continue
        m = FO_RE.search(s.f)
        if not m:
            continue
        r = _menny_sorban(s, m.end())
        if r:
            out.append((r[0], r[1], s, m.group(1)))
            continue
        # "Címke (kWh): 1 234"
        if re.search(r"[(\[]\s*(?:kwh|mwh)\s*[)\]]", s.f[m.end():m.end() + 12]):
            n = re.findall(NUM, s.szoveg[m.end():].split(")")[-1].split("]")[-1])
            if n and szam(n[0]) is not None:
                e = "MWh" if "mwh" in s.f[m.end():m.end() + 12] else "kWh"
                out.append((szam(n[0]), e, s, m.group(1)))
                continue
        a = _alatta(sorok, i, m.start())
        if a:
            out.append((a[0], a[1], a[2], m.group(1)))
    return out


def _fejlec_egyseg(sorok: list[_Sor]) -> Optional[str]:
    for s in sorok:
        if re.search(r"mennyiseg|quantity", s.f) and re.search(r"[(\[]\s*kwh\s*[)\]]", s.f):
            return "kWh"
        if re.search(r"mennyiseg|quantity", s.f) and re.search(r"[(\[]\s*mwh\s*[)\]]", s.f):
            return "MWh"
    return None


def _tetelsor_osszeg(sorok: list[_Sor]) -> Optional[tuple[float, str, list[_Sor]]]:
    fej = _fejlec_egyseg(sorok)
    ossz, egy, hasznalt = 0.0, None, []
    for s in sorok:
        if not ENERGIA_SOR.search(s.f) or NEM_ENERGIA.search(s.f):
            continue
        r = _menny_sorban(s)
        if r:
            v, e = r
        elif fej:
            # az első szám a megnevezés után (Mennyiség [kWh] oszlop)
            m = re.search(rf"(?<![\w.,])({NUM})(?![\w.,])", re.sub(r"^\D*", "", s.szoveg))
            if not m or szam(m.group(1)) is None:
                continue
            v, e = szam(m.group(1)), fej
        else:
            continue
        v, _ = _kwh(v, e)
        if v <= 0:
            continue
        ossz += v
        egy = "kWh"
        hasznalt.append(s)
    if not hasznalt:
        return None
    return ossz, egy, hasznalt


# ---------------------------------------------------------------- mérőállás
def _mero_ertek(s: _Sor, kulcs: str) -> Optional[float]:
    m = re.search(kulcs, s.f)
    if not m:
        return None
    n = re.search(rf"({NUM})", s.szoveg[m.end():])
    return szam(n.group(1)) if n else None


def _szorzo(sorok: list[_Sor]) -> float:
    for s in sorok:
        m = re.search(r"szorzo\s*:?\s*(\d+(?:,\d+)?)\b", s.f)
        if m:
            v = szam(m.group(1))
            if v and v > 0:
                return v
    return 1.0


def _merok(sorok: list[_Sor], tol: int, ig: int, szorzo: float) -> list[tuple[float, float, float, _Sor]]:
    """(nyitó, záró, szorzó, sor) jelöltek a [tol, ig) sortartományban."""
    out = []
    nyito = None
    for s in sorok[tol:ig]:
        if re.search(r"helyesbites oka|indok", s.f):
            continue
        if re.search(r"nyito (?:meroallas|allas)", s.f) and re.search(r"zaro (?:meroallas|allas)", s.f):
            # egy sorban mindkettő: "Nyitó mérőállás 88 120 Záró mérőállás 93 552" (fejlécnél nincs szám)
            a = _mero_ertek(s, r"nyito (?:meroallas|allas)\s*:?")
            z = _mero_ertek(s, r"zaro (?:meroallas|allas)\s*:?")
            if a is not None and z is not None and z > a:
                out.append((a, z, szorzo, s))
            continue
        v = _mero_ertek(s, r"nyito (?:meroallas|allas)\s*:?")
        if v is not None:
            nyito = (v, s)
            continue
        v = _mero_ertek(s, r"zaro (?:meroallas|allas)\s*:?")
        if v is not None and nyito:
            out.append((nyito[0], v, szorzo, s))
            nyito = None
    return out


def _nzf(szoveg: str, szorzo: float) -> Optional[tuple[float, float, float]]:
    """'104 220 113 340 9 120' -> (104220, 113340, 9120): az ezres-tagolású számsor felbontása úgy, hogy
    (záró − nyitó) × szorzó = fogyasztás teljesüljön (szóközös ezres tagolás kétértelmű)."""
    tok = re.findall(r"\d+(?:,\d+)?|[^\d\s]+", szoveg)
    tok = [t for t in tok if re.fullmatch(r"\d+(?:,\d+)?", t)][:12]

    def bontas(i):
        if i == len(tok):
            yield []
            return
        for j in range(i + 1, len(tok) + 1):
            grp = tok[i:j]
            if len(grp[0].split(",")[0]) > 3 and len(grp) > 1:
                break
            if any(len(g.split(",")[0]) != 3 for g in grp[1:]) or any("," in g for g in grp[:-1]):
                break
            for rest in bontas(j):
                yield [szam("".join(grp))] + rest

    for nums in bontas(0):
        if len(nums) >= 3 and nums[1] > nums[0] and abs((nums[1] - nums[0]) * szorzo - nums[2]) <= 0.6:
            return nums[0], nums[1], nums[2]
    return None


def _sor_mero(s: _Sor, q: float, szorzo: float) -> Optional[tuple[float, float, float]]:
    """Táblasor: nyitó záró [különbség] [szorzó] ... -> (n, z, sz), ha (z−n)·sz = q."""
    nums = [szam(x) for x in re.findall(NUM, s.szoveg)]
    nums = [x for x in nums if x is not None]
    for i in range(len(nums)):
        for j in range(i + 1, min(i + 3, len(nums))):
            d = nums[j] - nums[i]
            if d <= 0:
                continue
            for sz in {1.0, szorzo}:
                if sz > 0 and abs(d * sz - q) <= max(0.6, q * 0.0005):
                    return nums[i], nums[j], sz
    return None


# ---------------------------------------------------------------- fő függvény
def _forras(dok: Dokumentum, s: _Sor) -> Forras:
    return Forras(fajl=dok.fajl, oldal=s.oldal, szoveg=s.szoveg[:300])


def tetelek(dok: Dokumentum) -> list[Tetel]:
    if dok.tipus and dok.tipus not in (TIP, "ismeretlen"):
        return []  # az osztályozó szerint nem villanyszámla (pl. villany-mappába tett gázszámla)
    sorok = _sorok(dok)
    if not sorok:
        return []
    if not any(re.search(r"villamos|aram|electricity|\bpod\b", s.f) for s in sorok) and \
            any(re.search(r"foldgaz|gazszolgaltat|homennyiseg|tavho|ivoviz", s.f) for s in sorok):
        return []  # tartalma szerint nem villany
    ocr = any(s.ocr for s in sorok) or dok.szkennelt
    alap: dict = {}
    szsz = _szamlaszam(sorok)
    if szsz:
        alap["szamlaszam"] = szsz
    ids = _idoszak(sorok)
    if ids:
        alap["idoszak_tol"], alap["idoszak_ig"] = ids
    osszeg, osszeg_megj = _osszeg(sorok)
    if osszeg is not None:
        alap["osszeg_ft"] = osszeg
    teljes = "\n".join(s.f for s in sorok)
    if MEGUJULO.search(teljes):
        alap["megujulo_igazolt"] = True
    helyesbito = dok.helyesbito or bool(re.search(r"helyesbito|sztorno|modosito szamla|storno", teljes))
    if helyesbito:
        h = _helyesbitett(sorok)
        if h:
            alap["helyesbitett_szamlaszam"] = h
    szorzo = _szorzo(sorok)
    # minden kWh-előfordulás (megerősítéshez)
    elofordul: list[float] = []
    for s in sorok:
        if MERO_SOR.search(s.f):
            continue  # mérőállás-sor nem "második előfordulás"
        for m in MENNY_RE.finditer(s.szoveg):
            v = _szam_egyseggel(m.group(1), m.group(2))
            if v is not None:
                elofordul.append(_kwh(v, m.group(2))[0])

    def kesz(q: float, e: str, s: _Sor, megj: list[str], **extra) -> Tetel:
        gyanus = None
        if s.ocr and e.lower().startswith("m") and q >= 10000 and q == int(q):
            gyanus = f"ELLENŐRIZENDŐ: OCR {q:g} MWh tizedesjel nélkül – valószínűleg elveszett tizedesvessző"
        q, mj = _kwh(q, e)
        if s.ocr and q > 5_000_000:
            gyanus = gyanus or f"ELLENŐRIZENDŐ: OCR-ral olvasott irreálisan nagy mennyiség ({q:g} kWh)"
        blokk = extra.pop("_blokk", None)
        megj = [x for x in ([osszeg_megj, mj, gyanus] + megj) if x]
        if gyanus:
            extra["_gyanus"] = True
        gy = extra.pop("_gyanus", False)
        d = dict(alap)
        d.update(extra)
        d.setdefault("alfajta", "halozat")
        t = Tetel(tipus=TIP, mennyiseg=q, egyseg="kWh", forras=_forras(dok, s), **d)
        if s.ocr or dok.szkennelt:
            t.szkennelt = True
        t = _ellenoriz(t, s, megj, sorok, szorzo, elofordul, blokk)
        if gy:
            t.ocr_bizonyossag = min(t.ocr_bizonyossag if t.ocr_bizonyossag is not None else 1.0, 0.3)
        return t

    out: list[Tetel] = []

    # 1) helyesbítő: helyesbített mennyiség / helyesbített tétel
    if helyesbito:
        for s in sorok:
            if re.match(r"\s*helyes(?:bitett)?\s+(?:mennyiseg|fogyasztas|elszamolas|elszamolt|tetel)", s.f) \
                    and not re.search(r"rendszerhaszn|eloszt|penzeszk|szamla", s.f):
                r = _menny_sorban(s)
                if r and r[0] > 0:
                    extra = {}
                    for kulcs, mezo in ((r"^\s*eredeti(?:leg)?\s+(?:elszamolt|szamlazott|mennyiseg)|^\s*sztorno", "eredeti_mennyiseg"),
                                        (r"^\s*(?:kulonbozet|elteres)", "kulonbozet")):
                        for s2 in sorok:
                            if re.search(kulcs, s2.f) and not re.search(r"rendszerhaszn|eloszt|penzeszk", s2.f):
                                r2 = _menny_sorban(s2)
                                if r2:
                                    extra[mezo] = abs(_kwh(*r2)[0]) if mezo == "eredeti_mennyiseg" else _kwh(*r2)[0]
                                    break
                    out.append(kesz(r[0], r[1], s, [], **extra))
                    return out

    # 2) havi bontás (gyűjtőszámla): hónap + nyitó + záró + fogyasztás
    havi = []
    for s in sorok:
        hi = _honap_idoszak(s.f) if re.match(r"\s*(20\d\d\s*\.?\s*[a-z]+|20\d\d\s*[.-]\s*\d{1,2}\b(?!\s*\.\s*\d))", s.f) else None
        if not hi or re.search(r"idoszak|kelte|hatarido|teljesites", s.f):
            continue
        rest = re.sub(r"^\s*20\d\d\s*[.-]?\s*[^\d\s]*\s*", "", s.szoveg)
        harmas = _nzf(rest, szorzo)
        r = _menny_sorban(s)
        if harmas:
            havi.append((harmas[2], "kWh", s, hi, (harmas[0], harmas[1])))
        elif r:
            havi.append((r[0], r[1], s, hi, None))
    if len(havi) >= 2 and len({h[3] for h in havi}) == len(havi):
        for q, e, s, hi, mero in havi:
            extra = {"idoszak_tol": hi[0], "idoszak_ig": hi[1]}
            if mero:
                extra.update(meroallas_nyito=mero[0], meroallas_zaro=mero[1])
            out.append(kesz(q, e, s, ["havi bontás a gyűjtőszámlán"], **extra))
        return out

    # 3) több felhasználási hely: táblasor POD-dal és kWh-val
    pod_sorok = []
    for s in sorok:
        if re.search(r"hu\w{3}\d{3}f\d{2}", s.f) or re.search(r"\bhu0\d{5}", s.f):
            r = _menny_sorban(s)
            if r:
                pod_sorok.append((r[0], r[1], s))
    if len(pod_sorok) >= 2:
        for q, e, s in pod_sorok:
            d = _datumok(s.szoveg)
            extra = {"idoszak_tol": d[0], "idoszak_ig": d[1]} if len(d) >= 2 else {}
            out.append(kesz(q, e, s, ["felhasználási helyenként"], **extra))
        return out

    # 4) összesítő címke(k)
    tal = _cimke_talalatok(sorok)
    if ocr:
        # OCR-sorösszecsúszás: a "fogyasztás" értéke valójában egy mérőállás -> nem fogadjuk el
        meroertekek = {round(x[k], 3) for x in _merok(sorok, 0, len(sorok), szorzo) for k in (0, 1)}
        for s in sorok:
            if MERO_SOR.search(s.f):
                for m in re.finditer(NUM, s.szoveg):
                    v = szam(m.group(0))
                    if v is not None and v >= 100:
                        meroertekek.add(round(v, 3))
        tal = [t for t in tal if round(_kwh(t[0], t[1])[0], 3) not in meroertekek and not MERO_SOR.search(t[2].f)]
    if tal:
        ertekek = {round(_kwh(v, e)[0], 3) for v, e, _, _ in tal}
        pod_db = len({m for s in sorok for m in re.findall(r"hu\w{3}\d{3}f\d{2}\S*", s.f)})
        if len(tal) >= 2 and len(ertekek) >= 2 and (pod_db >= 2 or
                                                    sum(1 for s in sorok if re.search(r"nyito meroallas", s.f)) >= 2):
            # mérőnként / helyenként 1 tétel; a mérőállás a saját blokkjából
            idx = [sorok.index(t[2]) for t in tal]
            for k, (v, e, s, _) in enumerate(tal):
                tol = idx[k - 1] + 1 if k else 0
                out.append(kesz(v, e, s, ["felhasználási helyenként"], _blokk=(tol, idx[k] + 1)))
            return out
        v, e, s, _ = tal[0]
        out.append(kesz(v, e, s, []))
    else:
        # 5) nincs összesítő: energiadíj-tételsorok összege
        t = _tetelsor_osszeg(sorok)
        if t:
            q, e, hasz = t
            megj = ["összesítő címke nincs: energiadíj-tételsorok összege"] if len(hasz) > 1 else []
            out.append(kesz(q, e, hasz[0], megj))
        else:
            # 6) csak mérőállás van -> számolt mennyiség
            mk = _merok(sorok, 0, len(sorok), szorzo)
            if len(mk) == 1:
                n, z, sz, s = mk[0]
                q = (z - n) * sz
                if q > 0:
                    t2 = kesz(q, "kWh", s, ["mennyiség a mérőállásból számolva: (záró − nyitó) × szorzó"])
                    out.append(t2)

    # napelem: betáplált / termelt külön tétel
    for minta, alf in ((r"(?:halozatba )?(?:betaplalt|visszataplalt)(?: energia| mennyiseg)?", "napelem_betaplalt"),
                       (r"(?:megtermelt|termelt) (?:energia|mennyiseg)", "napelem_termelt"),
                       (r"sajat (?:felhasznalas|fogyasztas)", "napelem_sajat")):
        for s in sorok:
            m = re.search(minta, s.f)
            if m:
                r = _menny_sorban(s, m.end())
                if r:
                    out.append(kesz(r[0], r[1], s, [], alfajta=alf))
                    break
    return out


def _ellenoriz(t: Tetel, s: _Sor, megj: list[str], sorok: list[_Sor], szorzo: float,
               elofordul: list[float], blokk: Optional[tuple[int, int]] = None) -> Tetel:
    """Mérőállás-kereszt-ellenőrzés + OCR-bizonyosság; `blokk`: a mérő saját sortartománya (több hely esetén)."""
    q = t.mennyiseg
    tol, ig = (0, len(sorok)) if blokk is None else blokk
    megerositve = False
    if t.alfajta == "halozat" and t.meroallas_nyito is None:
        jel = _merok(sorok, tol, ig, szorzo)
        for n, z, sz, ms in jel:
            if abs((z - n) * sz - q) <= max(0.6, q * 0.0005):
                t.meroallas_nyito, t.meroallas_zaro = n, z
                megerositve = True
                break
        else:
            # táblasor (Nyitó / Záró / Különbség / Szorzó / Elszámolt)
            for s2 in sorok[tol:ig]:
                if re.search(r"helyesbites oka", s2.f):
                    continue
                r = _sor_mero(s2, q, szorzo) if len(re.findall(NUM, s2.szoveg)) >= 3 else None
                if r and r[0] != q and r[1] != q:
                    t.meroallas_nyito, t.meroallas_zaro = r[0], r[1]
                    if r[2] != 1:
                        megj.append(f"mérőállás-szorzó: {r[2]:g}")
                    megerositve = True
                    break
            else:
                if len(jel) == 1:
                    n, z, sz, ms = jel[0]
                    szamolt = (z - n) * sz
                    if s.ocr and szamolt > 0:
                        # OCR: ha a mérőállásból számolt érték máshol is szerepel, az a helyes
                        if sum(1 for x in elofordul if abs(x - szamolt) < 0.6) >= 1:
                            megj.append(f"OCR-javítás: {q:g} helyett (záró − nyitó) × szorzó = {szamolt:g}")
                            t.mennyiseg = q = szamolt
                            t.meroallas_nyito, t.meroallas_zaro = n, z
                            megerositve = True
                        else:
                            megj.append(f"ELLENŐRIZENDŐ: mérőállás-különbség {szamolt:g} ≠ mennyiség {q:g}")
                    elif szamolt > 0:
                        megj.append(f"mérőállás-különbség ({szamolt:g}) eltér a mennyiségtől")
    elif t.meroallas_nyito is not None:
        megerositve = True
    if s.ocr:
        if not megerositve and sum(1 for x in elofordul if abs(x - q) < 0.6) >= 2:
            megerositve = True
        conf = round(max(0.0, min(1.0, s.conf)), 3)
        if not megerositve:
            conf = min(conf, 0.45)
            megj.append("ELLENŐRIZENDŐ: OCR-ral olvasott mennyiség, nem megerősíthető (nincs második előfordulás / mérőállás)")
        t.ocr_bizonyossag = conf
    if megj:
        t.megjegyzes = "; ".join(dict.fromkeys(megj))
    return t
