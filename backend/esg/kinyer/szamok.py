"""Magyar szám / egység / dátum / időszak értelmezés + OCR-számjelöltek. Minden kinyerő modul erre épít.

API (KONTRAKTUS.md):
    szam(s, angol=None) -> float | None
    szamok_sorban(s, angol=None) -> list[(float, eredeti, start, end)]
    szamok_szavakbol(szavak) -> list[(float, eredeti, x0, x1)]   szóköz-szélesség alapján (oszlop vs ezres)
    sor_szoveg(szavak) -> (szöveg, helyek)        oszlophatáron dupla szóköz
    egyseg(s) -> str | None                      kWh | MWh | m3 | l | MJ | GJ | kg | t | db
    egysegek_sorban(s) -> list[(egyseg, eredeti, start, end)]
    datum(s) -> str | None                       ISO 'YYYY-MM-DD' (az első dátum a szövegben)
    datumok(s) -> list[(iso, start, end)]
    idoszak(s) -> (tol, ig) | None               ISO dátumpár
    jeloltek(s, tizedes=None) -> list[(float, koltseg)]   OCR-olvasat -> értékjelöltek, költség szerint

Elvek: kétértelmű formánál a magyar értelmezés nyer ('1.234' = 1234, '1,234' = 1,234), kivéve ha a
szöveg egyértelműen angol formátumú ('31,957.00') vagy angol=True. Amit nem lehet biztosan számként
olvasni, arra None jön (nem tippelünk csendben).
"""
from __future__ import annotations

import calendar
import datetime as _dt
import re
from typing import Optional

# ----------------------------------------------------------------------------- normalizálás

# minden csere 1 karakter -> 1 karakter, hogy az eredeti szövegbeli pozíciók (span) megmaradjanak
_NORM = str.maketrans({
    " ": " ", " ": " ", " ": " ", " ": " ", " ": " ", " ": " ",
    " ": " ", " ": " ", " ": " ", " ": " ", " ": " ", "\t": " ",
    "−": "-", "–": "-", "—": "-", "‐": "-", "‑": "-", "‒": "-", "﹣": "-",
    "－": "-",
    "٫": ",", "，": ",", "．": ".",
})


def _norm(s: str) -> str:
    return str(s).translate(_NORM)


# ----------------------------------------------------------------------------- számok


# alternatívák prioritási sorrendben (az első illeszkedő nyer az adott pozíción)
_SZAM_TORZS = (
    r"(?P<hu_pont>\d{1,3}(?:\.\d{3})+,\d+)"            # 1.234,56
    r"|(?P<en_vesszo>\d{1,3}(?:,\d{3})+\.\d+)"         # 31,957.00
    r"|(?P<hu_szokoz>\d{1,3}(?: \d{3})+(?:,\d+|\.\d{1,2}(?!\d))?)"  # 1 234 567,89 / 1 234.50
    r"|(?P<pont_ezres>\d{1,3}(?:\.\d{3}){2,})"         # 1.234.567
    r"|(?P<vesszo_ezres>\d{1,3}(?:,\d{3}){2,})"        # 1,234,567 (angol)
    r"|(?P<tort>\d+[.,]\d+)"                           # 12,5 / 1234.56 / kétértelmű 1.234 és 1,234
    r"|(?P<egesz>\d+)"
)
# előtte: nem betű/szám (m3 -> nem 3), és nem "számjegy+elválasztó" (ne kezdjünk szám közepén)
_SZAM_RE = re.compile(
    r"(?<![0-9A-Za-zÀ-ÖØ-öø-ž_])(?<!\d[.,])"
    r"(?P<elojel>-(?=\d)|(?:(?<=^)|(?<=[(=:]\s)|(?<=[(=:]))-\s(?=\d))?(?P<nyit>\()?"
    r"(?:" + _SZAM_TORZS + r")"
    r"(?!\d)(?![.,]\d)"
    r"(?P<zar>\))?(?P<utomin>-(?![\dA-Za-zÀ-ž]))?"
)

# angol formátumra utaló minták egy szövegen belül
_ANGOL_JEL = re.compile(r"(?<!\d)\d{1,3}(?:,\d{3})+\.\d+(?!\d)|(?<![\d.,])\d{1,3}(?:,\d{3}){2,}(?![\d,.])")


def _angol_e(s: str) -> bool:
    return bool(_ANGOL_JEL.search(s))


_TORZS_NEVEK = ("hu_pont", "en_vesszo", "hu_szokoz", "pont_ezres", "vesszo_ezres", "tort", "egesz")


def _torzs_ertek(m: re.Match, angol: bool) -> Optional[float]:
    g = next(n for n in _TORZS_NEVEK if m.group(n) is not None)
    t = m.group(g)
    if g == "hu_pont":
        return float(t.replace(".", "").replace(",", "."))
    if g == "en_vesszo":
        return float(t.replace(",", ""))
    if g == "hu_szokoz":
        return float(t.replace(" ", "").replace(",", "."))
    if g in ("pont_ezres", "vesszo_ezres"):
        return float(t.replace(".", "").replace(",", ""))
    if g == "tort":
        ep, sep, tp = re.match(r"(\d+)([.,])(\d+)", t).groups()
        ezres = len(tp) == 3 and 1 <= len(ep) <= 3 and not ep.startswith("0")
        if sep == "." and ezres and not angol:      # HU: 1.234 = ezer kétszázharmincnégy
            return float(ep + tp)
        if sep == "," and ezres and angol:          # EN: 1,234 = 1234
            return float(ep + tp)
        return float(ep + "." + tp)
    return float(t)


_MINUSZ_ELOL = "-\u2212\u2013\ufe63\uff0d"   # vezető mínusz: kötőjel, matematikai mínusz, nagykötőjel
_MINUSZ_UTANA = "-\u2212"                     # záró mínusz ('12,5-'): csak valódi kötőjel/mínusz (OCR-keret '—' nem)


def _talalat_ertek(m: re.Match, angol: bool, eredeti: Optional[str] = None) -> Optional[float]:
    """eredeti: a normalizálás előtti szöveg (azonos indexeléssel) — a mínuszjel fajtájának ellenőrzéséhez."""
    v = _torzs_ertek(m, angol)
    if v is None:
        return None
    eredeti = eredeti if eredeti is not None else m.string
    elol = bool(m.group("elojel")) and eredeti[m.start("elojel")] in _MINUSZ_ELOL
    utana = bool(m.group("utomin")) and eredeti[m.start("utomin")] in _MINUSZ_UTANA
    neg = elol or utana
    if m.group("nyit") and m.group("zar"):
        neg = True
    return -v if neg and v != 0 else v


# dátumok / időpontok, amiket a számkeresés kihagy
_HONAPOK = ["január", "február", "március", "április", "május", "június", "július", "augusztus",
            "szeptember", "október", "november", "december"]
_HONAP_ROVID = {
    "jan": 1, "febr": 2, "feb": 2, "márc": 3, "marc": 3, "mar": 3, "ápr": 4, "apr": 4, "máj": 5, "maj": 5,
    "jún": 6, "jun": 6, "júl": 7, "jul": 7, "aug": 8, "szept": 9, "szep": 9, "sep": 9, "okt": 10, "nov": 11,
    "dec": 12,
}


def _ekezet_nelkul(s: str) -> str:
    return s.translate(str.maketrans("áéíóöőúüűÁÉÍÓÖŐÚÜŰ", "aeiooouuuAEIOOOUUU"))


_HONAP_SZAM: dict[str, int] = {}
for _i, _h in enumerate(_HONAPOK, start=1):
    _HONAP_SZAM[_h] = _i
    _HONAP_SZAM[_ekezet_nelkul(_h)] = _i
for _k, _v in _HONAP_ROVID.items():
    _HONAP_SZAM.setdefault(_k, _v)
    _HONAP_SZAM.setdefault(_ekezet_nelkul(_k), _v)

_HONAP_MINTA = "|".join(sorted({re.escape(k) for k in _HONAP_SZAM}, key=len, reverse=True))

_DATUM_MINTAK = [
    # 2025.01.31.  2025. 01. 31.  2025-01-31  2025/01/31
    ("ymd", re.compile(r"(?<!\d)(\d{4})\s?([./\-])\s?(\d{1,2})\s?\2\s?(\d{1,2})(?!\d)\.?")),
    # 2025. január 31.   2025 jan. 31
    ("ynd", re.compile(r"(?<!\d)(\d{4})\.?\s*(" + _HONAP_MINTA + r")[a-záéíóöőúüű]*\.?\s*(\d{1,2})(?!\d)\.?",
                       re.I)),
    # 31.01.2025  31/01/2025  31-01-2025
    ("dmy", re.compile(r"(?<!\d)(\d{1,2})\s?([./\-])\s?(\d{1,2})\s?\2\s?(\d{4})(?!\d)\.?")),
    # 20250131 (8 számjegy, 20xx)
    ("tomor", re.compile(r"(?<![\d.,])(20\d{2})(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])(?!\d|[.,]\d)")),
]
_IDO_RE = re.compile(r"(?<!\d)\d{1,2}:\d{2}(?::\d{2})?(?!\d)")


def _iso(y: int, m: int, d: int) -> Optional[str]:
    try:
        return _dt.date(y, m, d).isoformat()
    except ValueError:
        return None


_DATUM_OCR = str.maketrans({"O": "0", "o": "0", "D": "0", "l": "1", "I": "1", "|": "1", "S": "5", "B": "8",
                            "Z": "2", "g": "9"})


def datumok(s: str, ocr: bool = True) -> list[tuple[str, int, int]]:
    """Az összes (érvényes) dátum a szövegben: [(iso, start, end)], pozíció szerint, átfedés nélkül.
    ocr=True: ha betű-tévesztéssel ('2O25.0l.31') így több dátum olvasható, azokat is visszaadja."""
    t = _norm(s)
    alap = _datumok(t)
    if not ocr or not re.search(r"[OoDlI|SBZg]", t):
        return alap
    # csak számjegy-szomszédos betűket cserélünk (pozíciótartó)
    lst = list(t)
    for i, ch in enumerate(t):
        if ch in "OoDlI|SBZg":
            bal = t[i - 1] if i else ""
            jobb = t[i + 1] if i + 1 < len(t) else ""
            if bal.isdigit() or jobb.isdigit():
                lst[i] = ch.translate(_DATUM_OCR)
    jav = _datumok("".join(lst))
    return jav if len(jav) > len(alap) else alap


def _datumok(t: str) -> list[tuple[str, int, int]]:
    talalt: list[tuple[str, int, int]] = []
    foglalt: list[tuple[int, int]] = []

    def szabad(a: int, b: int) -> bool:
        return all(b <= x or a >= y for x, y in foglalt)

    for fajta, rx in _DATUM_MINTAK:
        for m in rx.finditer(t):
            if not szabad(m.start(), m.end()):
                continue
            if fajta == "ymd":
                iso = _iso(int(m.group(1)), int(m.group(3)), int(m.group(4)))
            elif fajta == "ynd":
                ho = _HONAP_SZAM.get(m.group(2).lower()) or _HONAP_SZAM.get(_ekezet_nelkul(m.group(2).lower()))
                iso = _iso(int(m.group(1)), ho, int(m.group(3))) if ho else None
            elif fajta == "dmy":
                iso = _iso(int(m.group(4)), int(m.group(3)), int(m.group(1)))
            else:
                iso = _iso(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            if iso and 1900 <= int(iso[:4]) <= 2100:
                talalt.append((iso, m.start(), m.end()))
                foglalt.append((m.start(), m.end()))
    talalt.sort(key=lambda x: x[1])
    return talalt


def datum(s: str) -> Optional[str]:
    """Az első dátum ISO alakban ('2025.01.31.' -> '2025-01-31'), vagy None."""
    d = datumok(s)
    return d[0][0] if d else None


def _maszkol(t: str) -> str:
    """Dátumok és időpontok helyére szóköz (azonos hossz), hogy a számkeresés ne lássa őket."""
    lst = list(t)
    spanok = [(a, b) for _, a, b in datumok(t)] + [(m.start(), m.end()) for m in _IDO_RE.finditer(t)]
    for a, b in spanok:
        for i in range(a, b):
            lst[i] = " "
    # termékazonosító-szám után ne kössünk ezres csoportot: 'Benzin 95 136,37' != 95 136,37
    for rx in (_TERMEKSZAM_RE, _KOD_RE):
        for m in rx.finditer(t):
            lst[m.end(1) - 1] = "\x01"
    return "".join(lst)


# kötőjeles kód (rendszám, cikkszám) utolsó számcsoportja után nem jön ezres csoport: 'RTX-417 285,51'
_KOD_RE = re.compile(r"(?<![\wÀ-ž])[A-Za-zÀ-ž]{1,5}-\d{1,4}( )(?=\d{3}(?!\d))")


_TERMEKSZAM_RE = re.compile(
    r"(?<![\wÀ-ž])(?:(?i:benzin|esz|eurosuper|euro\s?super|super|szuper|bf|ron|oktán|oktan|e5|e10|g1[123]|"
    r"k[öo]r[úu]t|[úu]t|utca|u\.|t[ée]r)|M\d{1,2})[\s-]*\d{1,3}\.?( )(?=\d{3}(?!\d))")


def szamok_sorban(s: str, angol: Optional[bool] = None) -> list[tuple[float, str, int, int]]:
    """Minden szám a szövegben: [(érték, eredeti_részlet, start, end)] — a span az EREDETI szövegben értendő.
    '1 234 567,89' egy szám; '12 345,00 6 789,00' kettő (a tizedesvessző lezárja a számot).
    Dátumok/időpontok kimaradnak. Két szóköz (oszlophatár) sosem köt össze ezres csoportokat."""
    t = _norm(s)
    if angol is None:
        angol = _angol_e(t)
    tm = _maszkol(t)
    out = []
    for m in _SZAM_RE.finditer(tm):
        a, b = m.start(), m.end()
        # a nyitó zárójel csak párban számít; ha nincs párja, ne legyen a részlet része
        if m.group("nyit") and not m.group("zar"):
            a = m.start("nyit") + 1 if not m.group("elojel") else a
        if m.group("zar") and not m.group("nyit"):
            b = m.start("zar")
        if m.group("utomin") and s[m.start("utomin")] not in _MINUSZ_UTANA:
            b = m.start("utomin") if not m.group("zar") else b
        if m.group("elojel") and s[m.start("elojel")] not in _MINUSZ_ELOL:
            a = m.end("elojel")
        v = _talalat_ertek(m, angol, s)
        if v is None:
            continue
        if m.group("hu_szokoz") and m.group("hu_szokoz").count(" ") >= 3:
            out.extend(_lanc_bont(s, m, a, b, v < 0))
            continue
        out.append((v, s[a:b], a, b))
    return out


def _lanc_bont(s: str, m: re.Match, a: int, b: int, neg: bool) -> list[tuple[float, str, int, int]]:
    """4+ ezres csoportos lánc ('239 745 239 745', '104 220 113 340') egy KKV-számlán szinte mindig két
    szomszédos oszlop összeolvadása -> 2 csoportos darabokra bontjuk (páratlan maradék az utolsóhoz)."""
    ta, tb = m.span("hu_szokoz")
    reszek = []
    pos = ta
    for g in m.group("hu_szokoz").split(" "):
        reszek.append((pos, pos + len(g)))
        pos += len(g) + 1
    darabok = [reszek[i:i + 2] for i in range(0, len(reszek), 2)]
    if len(darabok) > 1 and len(darabok[-1]) == 1:
        darabok[-2].extend(darabok.pop())
    out = []
    for i, d in enumerate(darabok):
        da, db = d[0][0], d[-1][1]
        if i == 0:
            da = a
        if i == len(darabok) - 1:
            db = b
        szoveg = _norm(s[d[0][0]:d[-1][1]]).replace(" ", "").replace(",", ".")
        try:
            v = float(szoveg)
        except ValueError:
            continue
        out.append((-v if neg and i == 0 and v else v, s[da:db], da, db))
    return out


def _szo_adat(w) -> tuple[str, float, float]:
    if isinstance(w, dict):
        return str(w.get("szoveg", w.get("text", ""))), float(w["x0"]), float(w["x1"])
    return str(w.szoveg), float(w.x0), float(w.x1)


def sor_szoveg(szavak) -> tuple[str, list[tuple[int, int, int]]]:
    """Egy sor szavaiból (alap.Szo vagy {'text'/'szoveg', x0, x1}) szöveg, amelyben az OSZLOPHATÁR dupla szóköz,
    a szóközzel írt ezres tagolás egyszeres. Vissza: (szöveg, [(szó_index, start, end)]).
    A szamok_sorban() a dupla szóközön sosem köt össze számot -> '3 360 907 4 267' oszlopok szerint bomlik."""
    adat = sorted((_szo_adat(w) + (i,) for i, w in enumerate(szavak)), key=lambda x: x[1])
    reszek: list[str] = []
    helyek: list[tuple[int, int, int]] = []
    pos = 0
    elozo = None
    for txt, x0, x1, i in adat:
        if elozo is not None:
            ptxt, px0, px1 = elozo
            kar = max((px1 - px0) / max(len(ptxt), 1), (x1 - x0) / max(len(txt), 1), 0.1)
            res = x0 - px1
            # ezres csoport: az előző szám vége és a 3 jegyű folytatás között legfeljebb ~egy szóköznyi rés
            szam_folyt = bool(re.search(r"\d$", ptxt)) and bool(re.match(r"\d{3}(?:[,.]\d+)?\b", txt))
            sep = " " if (szam_folyt and res <= 1.1 * kar) or (not szam_folyt and res <= 1.2 * kar) else "  "
            reszek.append(sep)
            pos += len(sep)
        reszek.append(txt)
        helyek.append((i, pos, pos + len(txt)))
        pos += len(txt)
        elozo = (txt, x0, x1)
    return "".join(reszek), helyek


def szamok_szavakbol(szavak, angol: Optional[bool] = None) -> list[tuple[float, str, float, float]]:
    """Számok egy sor szavaiból, a szóközök SZÉLESSÉGE alapján: [(érték, eredeti, x0, x1)].
    Ez a biztos módja az ezres tagolás és az oszlophatár szétválasztásának ('3 360' | '907' | '4 267')."""
    szoveg, helyek = sor_szoveg(szavak)
    adat = [_szo_adat(w) for w in szavak]
    out = []
    for v, o, a, b in szamok_sorban(szoveg, angol):
        erintett = [i for i, sa, sb in helyek if sa < b and sb > a]
        if not erintett:
            continue
        x0 = min(adat[i][1] for i in erintett)
        x1 = max(adat[i][2] for i in erintett)
        out.append((v, o, x0, x1))
    return out


_SZAM_EGESZ_RE = re.compile(r"\s*" + _SZAM_RE.pattern + r"\s*")


def szam(s, angol: Optional[bool] = None) -> Optional[float]:
    """Egy szám értéke. Elfogad körülötte egységet/pénznemet ('12 345 Ft', '1.234,5 kWh'), de ha a
    szövegben nem pontosan egy szám van, None (nem választunk csendben)."""
    if s is None:
        return None
    if isinstance(s, (int, float)):
        return float(s)
    n = _norm(s)
    t = n.strip()
    if not t:
        return None
    elso = len(n) - len(n.lstrip())
    eredeti = str(s)[elso:elso + len(t)]
    if angol is None:
        angol = _angol_e(t)
    m = _SZAM_EGESZ_RE.fullmatch(t)
    if m:
        return _talalat_ertek(m, angol, eredeti)
    talalt = szamok_sorban(t, angol)
    if len(talalt) != 1:
        return None
    v, _, a, b = talalt[0]
    maradek = (t[:a] + " " + t[b:])
    if re.search(r"\d", maradek):      # a maradékban számjegy (pl. dátum, m3 mellett 2 szám) -> nem egyértelmű
        maradek_nelkul = re.sub(r"(?i)m\s?[3³]|m\^3|nm3|co2", "", maradek)
        if re.search(r"\d", maradek_nelkul):
            return None
    return v


# ----------------------------------------------------------------------------- egységek

_EGYSEG_TERKEP = {
    "kwh": "kWh", "kvvh": "kWh", "kw h": "kWh", "k wh": "kWh", "kwó": "kWh", "kwora": "kWh", "kilowattora": "kWh",
    "mwh": "MWh", "mvvh": "MWh", "megawattora": "MWh",
    "m3": "m3", "m³": "m3", "m^3": "m3", "m 3": "m3", "nm3": "m3", "nm³": "m3", "gnm3": "m3", "gnm³": "m3",
    "köbméter": "m3", "kobmeter": "m3", "m3n": "m3", "sm3": "m3",
    "l": "l", "liter": "l", "ltr": "l", "lit": "l", "litre": "l",
    "mj": "MJ", "megajoule": "MJ", "gj": "GJ", "gigajoule": "GJ",
    "kg": "kg", "kilogramm": "kg", "kilogram": "kg",
    "t": "t", "to": "t", "tonna": "t", "tonne": "t",
    "db": "db", "darab": "db", "palack": "db", "pcs": "db",
}


def _egyseg_kulcs(s: str) -> str:
    k = _norm(s).strip().strip(".,:;()[]{}*/\"'").strip()
    k = re.sub(r"\s+", " ", k)
    return k


def egyseg(s) -> Optional[str]:
    """Egységjelölés -> szerződés szerinti egység (kWh | MWh | m3 | l | MJ | GJ | kg | t | db), egyébként None.
    OCR-tűrő: 'kVVh', 'KWH', 'm³', 'm^3', 'Nm3'. Kis/nagybetű: 'MWh' vs 'mWh' -> MWh (milli-Wh nincs számlán)."""
    if s is None:
        return None
    k = _egyseg_kulcs(str(s))
    if not k:
        return None
    if k in _EGYSEG_TERKEP:
        return _EGYSEG_TERKEP[k]
    kl = k.lower()
    # 'L' / 'l' liter; 'I' vagy '|' önmagában NEM (OCR-zaj), azt a hívó dönti el
    if kl in _EGYSEG_TERKEP:
        return _EGYSEG_TERKEP[kl]
    kl2 = kl.replace(" ", "")
    if kl2 in _EGYSEG_TERKEP:
        return _EGYSEG_TERKEP[kl2]
    if "/" in kl2:      # 'kWh/hó' -> kWh; 'Ft/kWh' (egységár) -> None
        return egyseg(kl2.split("/", 1)[0]) if kl2.split("/", 1)[0] else None
    # ragozott alakok: 'kWh-ban', 'm3-t', 'literes', 'palackos', 'tonnát'
    m = re.fullmatch(r"(kwh|mwh|m3|m³|gj|mj|kg|db|l)-[a-záéíóöőúüű]+", kl2)
    if m:
        return _EGYSEG_TERKEP[m.group(1)]
    for tov, e in (("liter", "l"), ("palack", "db"), ("darab", "db"), ("tonn", "t"), ("köbméter", "m3"),
                   ("kobmeter", "m3"), ("kilogramm", "kg")):
        if kl2.startswith(tov):
            return e
    return None


_EGYSEG_KERES_RE = re.compile(
    r"(?<![A-Za-zÀ-ž0-9])("
    r"k\s?[Ww]\s?h|k[Vv][Vv]h|KWH|kWó|MWh|MVVh|mwh|MWH"
    r"|g?[Nn]?m\s?(?:3|³|\^3)|köbméter|kobmeter"
    r"|[Ll]iter|ltr|[lL]"
    r"|MJ|GJ|mj|gj"
    r"|kg|tonna|t"
    r"|db|darab|palack"
    r")(?![A-Za-zÀ-ž0-9])"
)


def egysegek_sorban(s: str) -> list[tuple[str, str, int, int]]:
    """Minden mennyiség-egység a szövegben: [(egyseg, eredeti, start, end)]. Az 'l' és 't' csak szám után számít
    egységnek (különben túl sok hamis találat lenne szavakból); '/' utáni nevező ('Ft/kWh') nem számít."""
    t = _norm(s)
    out = []
    for m in _EGYSEG_KERES_RE.finditer(t):
        nyers = m.group(1)
        e = egyseg(nyers)
        if not e:
            continue
        if t[:m.start()].rstrip().endswith("/"):      # nevező ('Ft/kWh', 'MJ/m3', 'kg/palack'): nem mennyiség-egység
            continue
        if nyers in ("l", "L", "t"):
            elotte = t[:m.start()].rstrip()
            if not elotte or not elotte[-1].isdigit():
                continue
        out.append((e, s[m.start():m.end()], m.start(), m.end()))
    return out


# ----------------------------------------------------------------------------- időszak



def _honap_vege(y: int, m: int) -> str:
    return _dt.date(y, m, calendar.monthrange(y, m)[1]).isoformat()


_HO_NAP_RE = re.compile(r"(?<![\w])(" + _HONAP_MINTA + r")[a-záéíóöőúüű]*\.?\s*(\d{1,2})(?!\d)\.?", re.I)
_EV_HONAP_RE = re.compile(r"(?<!\d)(\d{4})\.?\s*(" + _HONAP_MINTA + r")[a-záéíóöőúüű]*(?![\w])", re.I)
_EV_HO_SZAM_RE = re.compile(r"(?<![\d.,])(\d{4})\s?[./\-]\s?(0?[1-9]|1[0-2])(?!\d)\.?(?!\s?\d)")
_NEGYEDEV_RE = re.compile(r"(?<!\d)(\d{4})\.?\s*(I{1,3}V?|IV|[1-4])\.?\s*(?:negyedév|n\.?\s?év|nedév|negyed)", re.I)
_NEGYEDEV2_RE = re.compile(r"(?<![\w])Q([1-4])\s*[/\-]?\s*(\d{4})(?!\d)|(?<!\d)(\d{4})\s*[/\-]?\s*Q([1-4])(?!\d)", re.I)
_ROMAI = {"I": 1, "II": 2, "III": 3, "IV": 4, "1": 1, "2": 2, "3": 3, "4": 4}


def idoszak(s: str) -> Optional[tuple[str, str]]:
    """Elszámolási időszak (tol, ig) ISO-ban.
    '2025.01.01–2025.01.31', '2025.01.01-tól 2025.01.31-ig', '2025. január 1. – január 31.',
    'Elszámolási időszak: 2025. január' (-> teljes hónap), '2025/01', '2025. I. negyedév', 'Q1 2025'."""
    t = _norm(s)
    ds = datumok(t)
    # két egymást követő dátum, köztük csak elválasztó
    for (d1, a1, b1), (d2, a2, b2) in zip(ds, ds[1:]):
        koz = t[b1:a2]
        koz = re.sub(r"\d{1,2}:\d{2}(?::\d{2})?", " ", koz)
        if len(koz) <= 16 and re.fullmatch(r"\s*(?:-?\s?t[óő]l)?\s*(?:-|~|to|és|\s)?\s*", koz, re.I):
            return (d1, d2) if d1 <= d2 else (d2, d1)
    # teljes dátum + évszám nélküli második ('2025. január 1. – január 31.' / '2025.01.01-01.31')
    if ds:
        d1, a1, b1 = ds[0]
        y = int(d1[:4])
        rest = t[b1:]
        m = re.match(r"\s*(?:-?\s?t[óő]l\s*-?|-|~)\s*", rest)
        r2 = rest[m.end():] if m else None
        m2 = _HO_NAP_RE.match(r2) if r2 is not None else None
        if m2:
            ho = _HONAP_SZAM.get(m2.group(1).lower()) or _HONAP_SZAM.get(_ekezet_nelkul(m2.group(1).lower()))
            d2 = _iso(y, ho, int(m2.group(2))) if ho else None
            if d2 and d2 >= d1:
                return d1, d2
        m2 = re.match(r"(\d{1,2})\s?[./\-]\s?(\d{1,2})(?![\d,])", r2) if r2 is not None else None
        if m2:
            d2 = _iso(y, int(m2.group(1)), int(m2.group(2)))
            if d2 and d2 >= d1:
                return d1, d2
    # több dátum, de nem szomszédosak: az első kettő, ha van 'időszak' kulcsszó
    if len(ds) == 2 and re.search(r"id[őo]szak|t[óő]l|-ig\b|period", t, re.I):
        d1, d2 = ds[0][0], ds[1][0]
        return (d1, d2) if d1 <= d2 else (d2, d1)
    if ds:
        return None
    # negyedév
    m = _NEGYEDEV_RE.search(t)
    if m:
        y, q = int(m.group(1)), _ROMAI.get(m.group(2).upper())
        if q:
            return _iso(y, 3 * q - 2, 1), _honap_vege(y, 3 * q)
    m = _NEGYEDEV2_RE.search(t)
    if m:
        y, q = (int(m.group(2)), int(m.group(1))) if m.group(1) else (int(m.group(3)), int(m.group(4)))
        return _iso(y, 3 * q - 2, 1), _honap_vege(y, 3 * q)
    # egész hónap: '2025. január', '2025 jan', '2025/01', '2025.01.'
    m = _EV_HONAP_RE.search(t)
    if m:
        ho = _HONAP_SZAM.get(m.group(2).lower()) or _HONAP_SZAM.get(_ekezet_nelkul(m.group(2).lower()))
        if ho:
            y = int(m.group(1))
            return _iso(y, ho, 1), _honap_vege(y, ho)
    m = _EV_HO_SZAM_RE.search(t)
    if m:
        y, ho = int(m.group(1)), int(m.group(2))
        if 1900 <= y <= 2100:
            return _iso(y, ho, 1), _honap_vege(y, ho)
    return None


# ----------------------------------------------------------------------------- OCR-jelöltek

# betű -> számjegy (OCR-tévesztés), költséggel
_BETU_SZAM = {
    "O": ("0", 0.2), "o": ("0", 0.2), "D": ("0", 0.4), "Q": ("0", 0.4), "U": ("0", 0.6), "ó": ("0", 0.4),
    "ö": ("0", 0.4), "ő": ("0", 0.4),
    "l": ("1", 0.2), "I": ("1", 0.2), "|": ("1", 0.2), "i": ("1", 0.4), "!": ("1", 0.4), "]": ("1", 0.5),
    "[": ("1", 0.5), "í": ("1", 0.5), "L": ("1", 0.6), "j": ("1", 0.6),
    "S": ("5", 0.3), "s": ("5", 0.3), "$": ("5", 0.4),
    "B": ("8", 0.3),
    "Z": ("2", 0.3), "z": ("2", 0.3),
    "g": ("9", 0.3), "q": ("9", 0.4),
    "G": ("6", 0.4), "b": ("6", 0.5), "é": ("6", 0.6),
    "T": ("7", 0.5), "A": ("4", 0.6), "?": ("7", 0.8),
}
# számjegy <-> számjegy tévesztések (egy jegy cseréje), költség
_SZAM_SZAM = {
    "0": "86", "1": "7", "3": "8", "5": "6", "6": "58", "7": "1", "8": "306", "9": "4",
}
_SZAMJEGY_CSERE_KOLTSEG = 1.2


def _ocr_tisztit(s: str) -> tuple[str, float]:
    """Betű-tévesztések javítása szám-környezetben; visszaad: (javított, költség)."""
    t = _norm(s).strip()
    # vezető/záró keret-zaj és pénznem/egység le
    if re.search(r"\d", t):
        t = re.sub(r"(?i)\s*(ft|huf|eur|€|kwh|m3|m³|db|kg|ltr|liter)\.?\s*$|\s+[lL]\.?\s*$", "", t)
    t = t.strip(" :;_'\"`")
    koltseg = 0.0
    ki = []
    for i, ch in enumerate(t):
        if ch in _BETU_SZAM:
            # csak szám-környezetben (a legközelebbi nem-szóköz szomszéd számjegy / javítható betű / elválasztó)
            bal = t[:i].rstrip()[-1:]
            jobb = t[i + 1:].lstrip()[:1]
            szomszed = bal + jobb
            if any(c.isdigit() or c in _BETU_SZAM or c in ".," for c in szomszed) or len(t) == 1:
                d, c = _BETU_SZAM[ch]
                ki.append(d)
                koltseg += c
                continue
        ki.append(ch)
    return "".join(ki), koltseg


def _strukt_ertekek(t: str, tizedes: Optional[int]) -> list[tuple[float, float]]:
    """Egy (már csak számjegy/elválasztó) olvasat -> [(érték, formai költség)]."""
    out: list[tuple[float, float]] = []
    neg = False
    u = t.strip()
    if u.startswith("(") and u.endswith(")"):
        neg, u = True, u[1:-1].strip()
    if u.startswith("-"):
        neg, u = True, u[1:].strip()
    elif u.endswith("-"):
        neg, u = True, u[:-1].strip()
    u = re.sub(r"^[^\d]+|[^\d]+$", "", u)
    if not u:
        return out
    jegyek = re.sub(r"\D", "", u)
    if not jegyek:
        return out
    szemet = len(re.sub(r"[\d., ]", "", u))   # maradék nem-szám karakter (pl. '~', '*') a számon belül
    alap = 0.6 * szemet
    sgn = -1.0 if neg else 1.0

    def add(v: float, c: float):
        out.append((sgn * v if v else v, c + alap))

    v0 = szam(u) if not szemet else None
    m = re.search(r"[.,](\d+)$", u)
    utana = len(m.group(1)) if m else 0
    if tizedes is None:
        if v0 is not None:
            add(v0, 0.0)
        else:
            add(float(int(jegyek)), 0.8)
        # a (kétértelmű) elválasztó másik olvasata: tizedesjel <-> ezres tagolás
        if v0 is not None and utana:
            add(int(jegyek) / 10 ** utana, 0.5)
            add(float(int(jegyek)), 0.5)
        return out
    # ismert tizedesjegy-szám (pl. a dokumentum formátumából): ennek megfelelő olvasat a legolcsóbb
    if tizedes == 0:
        if utana and utana != 3:     # '1234,5' egész oszlopban: az elválasztó zaj vagy tizedes?
            add(float(int(jegyek[:-utana] or "0")), 0.7)
            add(float(int(jegyek)), 1.0)
        else:
            add(float(int(jegyek)), 0.0)
        return out
    zaj = re.fullmatch(r"(.*\d[.,]\d{%d})\s+\d{1,2}" % tizedes, u)
    if zaj:                                            # '398,27 1': záró egység ('l') zajként olvasva
        vz = szam(zaj.group(1))
        if vz is not None:
            add(vz, 0.3)
    if m and utana == tizedes:
        add(int(jegyek) / 10 ** tizedes, 0.0)
    elif m and utana == tizedes + 1:
        add(int(jegyek[:-1]) / 10 ** tizedes, 0.4)      # záró zaj-jegy ('|' -> '1')
        add(int(jegyek) / 10 ** tizedes, 1.0)
    elif m and utana == 3 and v0 is not None and float(v0).is_integer():
        add(v0, 0.3)                                   # '1.234' ezres pont, tizedes nélkül írva
        add(int(jegyek) / 10 ** tizedes, 0.8)
    elif m:
        add(int(jegyek) / 10 ** tizedes, 0.8)
        if v0 is not None:
            add(v0, 0.6)
    else:
        add(int(jegyek) / 10 ** tizedes, 0.5)        # elveszett tizedesvessző
        add(float(int(jegyek)), 0.6)                 # egész érték, tizedes nélkül írva
        if len(jegyek) > tizedes + 1:
            add(int(jegyek[:-1]) / 10 ** tizedes, 0.9)
    if len(jegyek) > tizedes + 1:
        add(int(jegyek[1:]) / 10 ** tizedes, 1.5)      # vezető zaj-jegy
    return out


def jeloltek(s: str, tizedes: Optional[int] = None, max_db: int = 40) -> list[tuple[float, float]]:
    """OCR-olvasat -> [(érték, költség)] növekvő költség szerint (0 = pontos, formailag hibátlan olvasat).
    Betűtévesztés (O->0, l/I/|->1, S->5, B->8, Z->2, g->9 ...), elveszett/plusz elválasztó, záró/vezető
    zajjegy, egy számjegy cseréje (3<->8, 5<->6, 1<->7, 0<->8 ...). Az aritmetikai megoldók (q×p=összeg)
    a jelöltek közül választanak; a költség összeadható."""
    if s is None:
        return []
    javitott, kb = _ocr_tisztit(str(s))
    legjobb: dict[float, float] = {}

    def gyujt(v: float, c: float):
        v = round(v, 6)
        if v not in legjobb or legjobb[v] > c:
            legjobb[v] = c

    for v, c in _strukt_ertekek(javitott, tizedes):
        gyujt(v, c + kb)
    # egy számjegy cseréje: a legjobb szerkezeti olvasaton
    poz = [i for i, ch in enumerate(javitott) if ch in _SZAM_SZAM]
    if poz and len(poz) <= 12:
        for i in poz:
            for uj in _SZAM_SZAM[javitott[i]]:
                v2 = javitott[:i] + uj + javitott[i + 1:]
                for v, c in _strukt_ertekek(v2, tizedes):
                    gyujt(v, c + kb + _SZAMJEGY_CSERE_KOLTSEG)
    return sorted(legjobb.items(), key=lambda x: (x[1], x[0]))[:max_db]
