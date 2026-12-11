"""PB-gáz (propán-bután) tételek: palack (db + palack_kg), tartályos kg, tartályos liter.

Tételsor-elv: a mennyiség a tételsorból jön, és ha a sorban van egységár + nettó összeg, a mennyiséget
a `mennyiség × egységár ≈ nettó` egyezés dönti el (így a megnevezésbeli számok – "szállítólevél 4471",
"11,5 kg-os palack", "60/40" – nem kerülhetnek a mennyiség helyére, és a csak fejlécben szereplő egység
("Menny. (db)") is kezelhető). Nem fogyasztás: kiszállítás, letét, tartály-/palackbérlet, összesítők.
Két literérték (mért vs. 15 °C-ra korrigált számlázott) közül az árazott (számlázott) sor nyer.

Más (nem PB-) számlán csak az erős PB-kulcsszavas sorokat veszi (propán, bután, PB-gáz, gázpalack, targoncagáz).
"""
from __future__ import annotations

import re
import unicodedata
from typing import Optional

from esg.kinyer.alap import Dokumentum, Oldal, Sor
from esg.models import Forras, Tetel

# ---------------------------------------------------------------- szöveg / szám segédek

_SP = "[    .]"
SZAM = rf"\d{{1,3}}(?:{_SP}\d{{3}})+(?:[,.]\d{{1,3}})?|\d+(?:[,.]\d{{1,3}})?"


def _ekezettelen(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")


def _hu(s: str) -> Optional[float]:
    """'1 840' -> 1840; '11,5' -> 11.5; '9 850,00' -> 9850.0; '1.840' -> 1840; '11.5' -> 11.5."""
    s = s.strip().replace(" ", " ").replace(" ", " ").replace(" ", " ")
    s = s.replace(" ", "")
    if not s:
        return None
    if "," in s:
        egesz, _, tized = s.rpartition(",")
        egesz = egesz.replace(".", "")
        s = f"{egesz}.{tized}"
    elif s.count(".") == 1:
        egesz, tized = s.split(".")
        if len(tized) == 3 and len(egesz) <= 3 and egesz != "0":  # 1.840 -> ezres tagolás
            s = egesz + tized
    else:
        s = s.replace(".", "")
    try:
        return float(s)
    except ValueError:
        return None


EGYSEG = {"db": "db", "darab": "db", "db.": "db", "kg": "kg", "l": "l", "liter": "l", "ltr": "l", "lit": "l"}

# mennyiség + egység (nem "Ft/kg", nem "kg-os", nem "kg/palack")
_MENNY_RE = re.compile(rf"(?<![\d,./])({SZAM})\s*(db\.?|darab|kg|liter|ltr|l)(?![\w/-])", re.I)
# palackméret: "11,5 kg-os", "11,5 kg (töltet", "palack 11,5 kg", "11.5kg-os"
_PALACK_KG_RE = re.compile(r"(?<![\d,.])(\d{1,3}(?:[,.]\d{1,2})?)\s*kg(?:\s*-?\s*(?:os|es|ös|-os))?", re.I)

PB_ERŐS = re.compile(r"propan|butan|\bpb[- ]?gaz|\bpb\b|gazpalack|targoncagaz|palackos gaz|tartalyos gaz")
PB_SOR = re.compile(r"propan|butan|\bpb\b|pb[- ]?gaz|lpg|palack|toltet|gaz|tartalyos|lefejtett|szamlazott mennyiseg|"
                    r"kiszallitott mennyiseg|toltott mennyiseg")
NEM_FOGYASZTAS = re.compile(r"kiszallit|szallitasi dij|fuvar|berlet|berleti|letet|kaucio|osszesen|\bafa\b|fizetendo|"
                            r"kerekites|egyenleg|tartaly azonosito|urtartalom|kapacitas|befogadokepesseg|"
                            r"szerviz|felulvizsgalat|kezelesi dij|adminisztr|surgossegi|potdij")
MERT = re.compile(r"kiadott|mert\b|merlegjegy|atfolyas|homerseklet nelkul|korrigalatlan")


def _fejadatok(dok: Dokumentum) -> dict:
    sz = dok.szoveg
    d: dict = {}
    m = re.search(r"(?:Sz\w{2,5}\s*(?:sor)?sz[áa]ma|Számlaszám|Sorszám)\s*:?\s*([A-Z0-9][A-Z0-9/\-_.]*\d[A-Z0-9/\-_.]*)", sz, re.I)
    if m:
        d["szamlaszam"] = m.group(1).rstrip(".")
    dat = r"(\d{4})\s*[.\-/]\s*(\d{1,2})\s*[.\-/]\s*(\d{1,2})\.?"

    def iso(t):
        return f"{int(t[0]):04d}-{int(t[1]):02d}-{int(t[2]):02d}"

    m = re.search(rf"(?:Teljesítési|Elszámolási|Szállítási)?\s*időszak\w*\s*:?\s*{dat}\s*[–\-—]+\s*{dat}", sz, re.I)
    if m:
        g = m.groups()
        d["idoszak_tol"], d["idoszak_ig"] = iso(g[:3]), iso(g[3:])
    else:
        m = re.search(rf"(?:Teljesítés(?:i)?(?:\s*(?:dátuma|napja|ideje))?|Töltés\s*(?:napja|dátuma)|Szállítás\s*(?:napja|dátuma)|"
                      rf"Lefejtés\s*(?:napja|dátuma))\s*:?\s*{dat}", sz, re.I)
        if m:
            d["idoszak_tol"] = d["idoszak_ig"] = iso(m.groups())
    return d


# ---------------------------------------------------------------- sor-feldolgozás

def _csoportositasok(tokenek: list[str], db: int) -> list[list[float]]:
    """A számtokenek (ezres tagolás miatt szétesett szavak) összes érvényes felosztása `db` darab számra."""
    out: list[list[float]] = []

    def ervenyes(resz: list[str]) -> Optional[float]:
        if len(resz) > 1:
            if not re.fullmatch(r"\d{1,3}", resz[0]):
                return None
            for t in resz[1:-1]:
                if not re.fullmatch(r"\d{3}", t):
                    return None
            if not re.fullmatch(r"\d{3}(?:,\d{1,3})?", resz[-1]):
                return None
        return _hu(" ".join(resz))

    def rek(i: int, acc: list[float]):
        if len(acc) == db:
            if i == len(tokenek):
                out.append(list(acc))
            return
        for j in range(i + 1, len(tokenek) + 1):
            v = ervenyes(tokenek[i:j])
            if v is not None:
                rek(j, acc + [v])

    if len(tokenek) <= 12:
        rek(0, [])
    return out


_KERET = "()[]{}|!/;:'\"—–_"


def _tisztit(sor_szoveg: str) -> str:
    """OCR-táblázatkeret szemét (| [ ] j i stb.) le a szavakról; a magányos keret-betűk ki."""
    szavak = []
    for w in sor_szoveg.split():
        w2 = w.strip(_KERET)
        if not w2 or w2 in ("j", "i", "I", "J"):
            continue
        szavak.append(w2)
    return " ".join(szavak)


def _ar_egyseg(sor_szoveg: str) -> Optional[str]:
    """Egységár egysége: 'Ft/kg', 'Ft/l' (OCR: 'Ft/1'), 'Ft/db', 'Ft/palack'."""
    m = re.search(r"Ft\s*/\s*(db|darab|palack|kg|liter|ltr|l|1|I)\b", sor_szoveg, re.I)
    if not m:
        return None
    u = m.group(1).lower()
    return {"1": "l", "i": "l", "palack": "db"}.get(u, EGYSEG.get(u))


def _qpn(sor_szoveg: str) -> Optional[tuple[float, float, float]]:
    """(mennyiség, egységár, nettó) a sor végi számokból: q × p ≈ nettó. A megnevezés számait figyelmen kívül hagyja
    (csak a sor végi, összefüggő szám-szakaszt nézi). OCR-tűrés: az 'l' egység '1'-nek olvasva (kihagyható token),
    és az egységár elveszett tizedesvesszője ('985000' = 9 850,00)."""
    s = re.sub(r"Ft\s*/\s*\w+\.?|Ft\b|HUF|\bdb\b\.?|\bdarab\b|\bkg\b|\bliter\b|\bltr\b|\bl\b|\balkalom\b|\bh[óo]\b|"
               r"\bpalack\b", " ", _tisztit(sor_szoveg), flags=re.I)
    szavak = [w.strip(_KERET) for w in s.split()]
    szavak = [w for w in szavak if w]
    tok: list[str] = []
    for w in reversed(szavak):
        if re.fullmatch(r"\d+(?:[,.]\d+)*", w):
            tok.insert(0, w)
        else:
            break

    def egyezik(q, p, n):
        return q > 0 and p > 0 and n > 0 and abs(q * p - n) <= max(1.0, n * 0.002)

    valtozatok = [tok] + [tok[:i] + tok[i + 1:] for i, t in enumerate(tok) if t == "1" and 0 < i < len(tok) - 1]
    for tl in valtozatok:
        for kezd in range(0, len(tl)):
            for q, p, n in _csoportositasok(tl[kezd:], 3):
                if egyezik(q, p, n):
                    return q, p, n
    for tl in valtozatok:
        for kezd in range(0, len(tl)):
            for q, p, n in _csoportositasok(tl[kezd:], 3):
                if p >= 1000 and p == int(p) and int(p) % 100 == 0 and egyezik(q, p / 100, n):
                    return q, p / 100, n
    return None


def _fejlec_egyseg(sor_e: str) -> Optional[str]:
    if not re.search(r"menny", sor_e):
        return None
    m = re.search(r"menny\w*\.?\s*[\(\[]\s*(db|darab|kg|l|liter|ltr)\s*[\)\]]", sor_e)
    return EGYSEG.get(m.group(1)) if m else None


def _sor_conf(sor: Sor) -> Optional[float]:
    if not sor.szavak:
        return None
    return round(sum(w.conf for w in sor.szavak) / len(sor.szavak) / 100.0, 3)


def _jelolt(sor_szoveg: str, fejlec_egys: Optional[str], csak_eros: bool) -> Optional[dict]:
    e = _ekezettelen(sor_szoveg)
    if NEM_FOGYASZTAS.search(e):
        return None
    if csak_eros and (not PB_ERŐS.search(e) or re.search(r"autogaz|auto-gaz|\blpg\b|tankolas", e)):
        return None  # más dokumentumban: autógáz (LPG üzemanyag) NEM PB-gáz
    if not csak_eros and not PB_SOR.search(e):
        return None
    sor_szoveg = _tisztit(sor_szoveg)
    qpn = _qpn(sor_szoveg)
    explicit = [(m.start(), _hu(m.group(1)), EGYSEG[m.group(2).lower()], m.end()) for m in _MENNY_RE.finditer(sor_szoveg)]
    explicit = [x for x in explicit if x[1] is not None]
    palackos = bool(re.search(r"palack|toltet", e))
    palack_kg: Optional[float] = None
    if palackos:
        for m in _PALACK_KG_RE.finditer(sor_szoveg):
            v = _hu(m.group(1))
            if v and v > 50 and v / 10 in (10.5, 11.5, 12.5):  # OCR: '115 kg-os' = 11,5 kg-os (elveszett vessző)
                v = v / 10
            if v and 1 <= v <= 50:
                van_db = any(x[2] == "db" for x in explicit) or fejlec_egys == "db"
                kgos = bool(re.search(r"-?\s*(os|es|ös)$", m.group(0)))
                if van_db or kgos:
                    palack_kg = v
                    break
    # a palackméret kg-ja nem mennyiség
    if palack_kg is not None:
        explicit = [x for x in explicit if not (x[2] == "kg" and x[1] == palack_kg)]

    mennyiseg: Optional[float] = None
    egys: Optional[str] = None
    osszeg = None
    if qpn:
        q, p, n = qpn
        # egység: a q-hoz tartozó explicit egység, különben fejléc, különben palack -> db
        egyezo = [x for x in explicit if abs(x[1] - q) < 1e-9]
        if egyezo:
            egys = egyezo[-1][2]
        elif fejlec_egys:
            egys = fejlec_egys
        elif _ar_egyseg(sor_szoveg):
            egys = _ar_egyseg(sor_szoveg)
        elif palackos:
            egys = "db"
        if egys:
            mennyiseg, osszeg = q, n
    if mennyiseg is None and explicit:
        _, v, u, _ = explicit[-1]
        mennyiseg, egys = v, u
    if mennyiseg is None or not egys or mennyiseg <= 0:
        return None
    if egys == "db" and palack_kg is None and not palackos:
        return None  # pl. "Tartály 1 db" – nem gázmennyiség
    return {"mennyiseg": mennyiseg, "egyseg": egys, "palack_kg": palack_kg if egys == "db" else None,
            "osszeg_ft": osszeg, "arazott": qpn is not None and osszeg is not None, "mert": bool(MERT.search(e)),
            "palackos": palackos}


def tetelek(dok: Dokumentum) -> list[Tetel]:
    """PB-gáz tételek egy dokumentumból. PB-dokumentumon (dok.tipus == 'pb_gaz' vagy PB-kulcsszó a fejben)
    minden gáz-tételsort néz; más dokumentumon csak az erős PB-kulcsszavas sorokat."""
    if not dok.oldalak:
        return []
    fej = _fejadatok(dok)
    pb_dok = dok.tipus == "pb_gaz" or (dok.tipus in (None, "ismeretlen", "egyeb") and
                                       bool(PB_ERŐS.search(_ekezettelen(dok.szoveg[:3000]))))
    jeloltek: list[tuple[dict, Oldal, Sor]] = []
    for oldal in dok.oldalak:
        fejlec_egys: Optional[str] = None
        for sor in oldal.sorok():
            szov = sor.szoveg
            e = _ekezettelen(szov)
            fe = _fejlec_egyseg(e)
            if fe or (re.search(r"menny", e) and re.search(r"egysegar|ar\b|netto", e)):
                fejlec_egys = fe
                continue
            j = _jelolt(szov, fejlec_egys, csak_eros=not pb_dok)
            if j:
                jeloltek.append((j, oldal, sor))
    if not jeloltek:
        return []
    # árazott tételsor(ok) nyernek a címkés/mért ismétlésekkel szemben (mérlegjegy, kiadott/mért liter)
    arazott = [x for x in jeloltek if x[0]["arazott"]]
    if arazott:
        valasztott = arazott
    else:
        nem_mert = [x for x in jeloltek if not x[0]["mert"]]
        valasztott = nem_mert or jeloltek
        # azonos mennyiség+egység ismétlése (címke + tételsor) csak egyszer
        latott, egyedi = set(), []
        for x in valasztott:
            k = (x[0]["mennyiseg"], x[0]["egyseg"])
            if k not in latott:
                latott.add(k)
                egyedi.append(x)
        valasztott = egyedi
    out: list[Tetel] = []
    for j, oldal, sor in valasztott:
        megj = []
        if j["egyseg"] == "db" and j["palack_kg"] is None:
            megj.append("PB-palack darabszám, de a palackméret (kg/palack) nem olvasható – ellenőrizendő")
        if j["osszeg_ft"] is None:
            megj.append("a mennyiség nem ellenőrizhető egységár × nettó összeggel")
        conf = _sor_conf(sor) if oldal.forras == "ocr" else None
        alf = "palack" if j["egyseg"] == "db" else j["egyseg"]
        out.append(Tetel(
            tipus="pb_gaz", mennyiseg=j["mennyiseg"], egyseg=j["egyseg"], alfajta=alf, palack_kg=j["palack_kg"],
            idoszak_tol=fej.get("idoszak_tol"), idoszak_ig=fej.get("idoszak_ig"), szamlaszam=fej.get("szamlaszam"),
            osszeg_ft=j["osszeg_ft"], termek=sor.szoveg.strip()[:200],
            forras=Forras(fajl=oldal.fajl or dok.fajl, oldal=oldal.oldal, szoveg=sor.szoveg.strip()),
            megjegyzes="; ".join(megj) or None,
            szkennelt=dok.szkennelt or oldal.forras == "ocr", ocr_bizonyossag=conf,
        ))
    return out
