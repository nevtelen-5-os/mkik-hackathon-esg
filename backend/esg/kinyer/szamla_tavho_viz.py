"""Távhő- és vízszámla -> Tetel-ek.

Távhő: minden hőenergia-sor (GJ / MJ / MWh / kWh) egy tétel (fűtés + HMV külön sorban -> két tétel, a calc összegzi);
  ha van összesítő sor ("Elszámolt hőmennyiség 103,434 GJ") és a tételsorok összege egyezik vele, a tételsorok mennek
  (nincs duplázás), ha nem egyezik, az összesítő megy, megjegyzéssel. Alapdíj (lm³), teljesítménydíj (MW) nem energia.
  MWh -> kWh (×1000, megjegyzéssel), mert a szerződés egységlistájában nincs MWh.
Víz: mérőtábla (Nyitó / Záró / Fogyasztás soronként) -> mérőnként egy tétel mérőállással; különben a vízfogyasztás-
  összesítő vagy az ivóvíz/vízdíj tételsor(ok). Csatorna/szennyvíz mennyiség SOHA nem víz: a csak csatornás számla
  üres listát ad (a vízszámla már tartalmazza a vízkivételt). "m³" OCR-változatai (m3, m?, m", m°, m²) is elfogadva.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Optional

from ..models import Forras, Tetel
from .alap import Dokumentum

try:  # fejadatok (számlaszám, időszak, összeg, helyesbített számla) – a régi, jól bevált regexek
    from ..extract.pdf import fejadatok as _fejadatok
except Exception:  # pragma: no cover
    _fejadatok = None

# ------------------------------------------------------------------ számok
_SP = r"[   ]"
# 2 871 / 21 049 / 1.234,5 / 38,412 / 12.45 / 0
_SZAM = rf"(?<![\d,.])\d{{1,3}}(?:(?:{_SP}|\.)\d{{3}})+(?:,\d+)?(?![\d])|(?<![\d,.])\d+(?:[,.]\d+)?(?![\d])"


def _hu(s: str) -> Optional[float]:
    s = re.sub(_SP, "", s.strip())
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(?:\.\d{3})+", s):
        s = s.replace(".", "")          # 1.234 -> ezres tagolás (HU számlán a pont nem tizedesjel)
    try:
        return float(s)
    except ValueError:
        return None


def _norm(s: str) -> str:
    """kisbetű, ékezet nélkül (OCR-tűrő címkekereséshez)."""
    s = unicodedata.normalize("NFKD", s.lower())
    return "".join(c for c in s if not unicodedata.combining(c))


# ------------------------------------------------------------------ egységek
_HO_EGYS = r"(?<![A-Za-z/])(GJ|Gj|MJ|MWh|Mwh|MWH|kWh|KWh|kwh|KWH)(?![A-Za-z/])"
_M3 = r"(?<![A-Za-z/])m\s?[³3?\"°²'’”]?(?![A-Za-z/\d])"   # m³, m3, m?, m", m° – de NEM lm³, Ft/m³
_M3_SZIGORU = r"(?<![A-Za-z/])m\s?[³3?\"°²'’”](?![A-Za-z/\d])"


def _egyseg(u: str) -> str:
    u = u.lower()
    return {"gj": "GJ", "mj": "MJ", "mwh": "MWh", "kwh": "kWh"}[u]


# ------------------------------------------------------------------ sorok
class _S:
    """egy dokumentumsor: szöveg, oldal, átlagos OCR-bizonyosság."""

    def __init__(self, szoveg: str, oldal: int, conf: float):
        self.szoveg = szoveg
        self.n = _norm(szoveg)
        self.oldal = oldal
        self.conf = conf


def _sorok(dok: Dokumentum) -> list[_S]:
    out = []
    for o in dok.oldalak:
        for s in o.sorok():
            if not s.szavak:
                continue
            conf = sum(w.conf for w in s.szavak) / len(s.szavak)
            out.append(_S(s.szoveg, o.oldal, conf))
    return out


_NEM_FO = re.compile(r"^\s*(eredeti|kulonbozet|elteres|helyesbites oka|indok)")
_MERO_SOR = re.compile(r"meroallas|\bnyito\b|\bzaro\b|leolvas")


def _ertek_egyseg_elott(sor: str, egys_re: str) -> list[tuple[float, str, int]]:
    """(érték, egység-szöveg, pozíció) minden 'szám egység' párra a sorban (az egységhez legközelebbi szám)."""
    out = []
    for m in re.finditer(egys_re, sor):
        elotte = sor[:m.start()].rstrip()
        szamok = list(re.finditer(_SZAM, elotte))
        if not szamok:
            continue
        sz = szamok[-1]
        if sz.end() != len(elotte):      # a szám közvetlenül az egység előtt álljon
            continue
        u = m.group(1) if m.groups() else m.group(0)
        if re.fullmatch(r"0\d+", sz.group(0)):
            continue                     # "0600": elveszett tizedesjel (0,600? 0,000?) – nem találgatunk
        v = _hu(sz.group(0))
        if re.fullmatch(r"\d{1,3}\.\d{3}", sz.group(0)):
            v = _pont_dont(sor[m.end():], sz.group(0), u)
        if v is not None:
            out.append((v, u, sz.start()))
    return out


def _pont_dont(utana: str, nyers: str, u: str) -> float:
    """'12.445' kétértelmű (ezres tagolás vagy tizedespont – OCR a vesszőt is pontnak olvassa). Döntés a soron
    belüli egységár × mennyiség = nettó egyezéssel; ha nincs ár, GJ/MWh-nál tizedes, m³/kWh/MJ-nál ezres."""
    ezres, tizedes = float(nyers.replace(".", "")), float(nyers)
    ar = re.search(rf"({_SZAM})\s*Ft\s*/", utana)
    if ar:
        p = _hu(ar.group(1))
        # a nettó a sor vége: az utolsó 1-3 számcsoport ("274 274", "1 225 693")
        vege = re.findall(r"\d+(?:,\d+)?", utana[ar.end():])
        jeloltek = [_hu("".join(vege[-k:])) for k in (1, 2, 3) if len(vege) >= k]
        for alt in (tizedes, ezres):
            if p and any(j and _kozel(alt * p, j, 0.01) for j in jeloltek):
                return alt
    return tizedes if u.lower() in ("gj", "mwh") else ezres


def _egy_le(v: Optional[float]) -> list[float]:
    """táblázatkeret '|' -> OCR '1' a szám elején ("| 340" -> "1340"): [v, v a vezető 1-es nélkül]."""
    if v is None:
        return []
    out = [v]
    t = f"{v:.6f}".rstrip("0").rstrip(".")
    if t.startswith("1") and len(t.split(".")[0]) > 1:
        out.append(float(t[1:]))
    return out


def _ar_ok(sor: str, v: float, tures: bool = False) -> Optional[bool]:
    """mennyiség × egységár = nettó a tételsorban? None, ha nincs ár a sorban. tures: az ár és a nettó elején
    álló hamis '1'-est (táblázatkeret) is elfogadja."""
    ar = re.search(rf"({_SZAM})\s*Ft\s*/", sor)
    if not ar:
        return None
    p = _hu(ar.group(1))
    vege = re.findall(r"\d+(?:,\d+)?", sor[ar.end():])
    jeloltek = [_hu("".join(vege[-k:])) for k in (1, 2, 3) if len(vege) >= k]
    if not p or not jeloltek:
        return None
    arak = _egy_le(p) if tures else [p]
    jel = [x for j in jeloltek for x in (_egy_le(j) if tures else [j])]
    return any(j is not None and _kozel(v * pp, j, 0.01) for j in jel for pp in arak)


def _javit(s: "_S", v: float, ny: Optional[float], za: Optional[float]):
    """Ha a mennyiség nem konzisztens (ár × menny ≠ nettó, vagy zá − ny ≠ menny), kipróbálja a vezető '1'-es
    (táblázatkeret-OCR) nélküli változatokat. -> (v, ny, za, javitva)."""
    mero_ok = ny is None or za is None or _kozel(za - ny, v, 0.01)
    if mero_ok and _ar_ok(s.szoveg, v) is not False:
        return v, ny, za, False
    for vv in _egy_le(v):
        for nn in (_egy_le(ny) or [None]):
            for zz in (_egy_le(za) or [None]):
                if (vv, nn, zz) == (v, ny, za):
                    continue
                m_ok = nn is None or zz is None or _kozel(zz - nn, vv, 0.001)
                a = _ar_ok(s.szoveg, vv, tures=True)
                if m_ok and a is not False and (nn is not None and zz is not None or a):
                    return vv, nn, zz, True
    return v, ny, za, False


def _ar_helyreallit(sor: str, ar_re: str, kovetkezo: str = "") -> Optional[tuple[float, str]]:
    """OCR-sérült tételsor ('38412 6) 6 120,00 Ft/GJ 235 081', 'Ivóvíz 212 mi] 41200 Ft/m? 87 344'): a mennyiség
    = nettó / egységár, de CSAK ha a mennyiség számjegyei ott vannak az ár előtti szövegben (nem találgatás).
    -> (mennyiség, egység-szöveg az árból) vagy None."""
    m = re.search(rf"({_SZAM})\s*F[tu]\s*/?\s*{ar_re}", sor)
    if not m:
        return None
    p0 = _hu(m.group(1))
    vege = re.findall(r"\d+(?:,\d+)?", sor[m.end():])
    if not vege and re.fullmatch(r"[\d \u00a0]+(Ft)?", kovetkezo.strip()):
        vege = re.findall(r"\d+", kovetkezo)    # a nettó a következő sorba csúszott (OCR-sortördelés)
    elotte = sor[:m.start()]
    jegyek = re.sub(r"\D", "", elotte)
    szamok = {_hu(x) for x in re.findall(_SZAM, elotte)}
    if not p0 or not vege or not jegyek:
        return None
    talalat = []
    for p in {p0, p0 / 100}:                 # "412,00" -> OCR "41200"
        for k in (1, 2, 3):
            if len(vege) < k:
                continue
            netto = _hu("".join(vege[-k:]))
            if not netto:
                continue
            q = netto / p
            for d in range(0, 4):
                qr = round(q, d)
                if qr > 0 and abs(qr * p - netto) <= 1.0:
                    if qr in szamok:
                        talalat.append((0, qr))
                    elif re.sub(r"\D", "", f"{qr:.{d}f}").lstrip("0") in jegyek:
                        talalat.append((1, qr))
                    break
    if not talalat:
        return None
    talalat.sort()
    return talalat[0][1], m.group(len(m.groups()))


def _arsor_hiany(sorok: list[_S], hasznalt: set[int], ar_re: str, kizar: Optional[re.Pattern] = None) -> Optional[str]:
    """egységáras tételsor (pl. 'Ft/GJ'), amelyből nem jött mennyiség -> hiányozhat egy tétel (OCR)."""
    hiany = [s.szoveg for s in sorok if id(s) not in hasznalt and re.search(ar_re, s.n)
             and not (kizar and kizar.search(s.n)) and not re.search(r"alapdij|teljesitmenydij|legkob", s.n)]
    if hiany:
        return "olvashatatlan mennyiségű tételsor, hiányozhat tétel: " + " | ".join(h[:80] for h in hiany[:3])
    return None


# ------------------------------------------------------------------ közös
def _alap(dok: Dokumentum) -> tuple[dict, list[str]]:
    d: dict = {}
    megj: list[str] = []
    if _fejadatok is not None:
        try:
            d = _fejadatok(dok.szoveg)
        except Exception:
            d = {}
    if "megjegyzes" in d:
        megj.append(d.pop("megjegyzes"))
    return d, megj


def _tetel(dok, tip, v, e, s: _S, alap, megj, **extra) -> Tetel:
    d = dict(alap)
    m2 = list(megj)
    if extra.get("megjegyzes"):
        m2.append(extra["megjegyzes"])
    extra.pop("megjegyzes", None)
    d.update(extra)
    ocr = dok.szkennelt or s.conf < 100
    return Tetel(tipus=tip, mennyiseg=v, egyseg=e, forras=Forras(fajl=dok.fajl, oldal=s.oldal, szoveg=s.szoveg),
                 megjegyzes="; ".join(m2) or None, szkennelt=bool(dok.szkennelt),
                 ocr_bizonyossag=round(s.conf / 100, 3) if ocr else None, **d)


def _kozel(a: float, b: float, rel: float = 0.005) -> bool:
    return abs(a - b) <= max(abs(a), abs(b)) * rel + 1e-6


def _mero_cimkes(sorok: list[_S], egys_re: str) -> tuple[Optional[float], Optional[float]]:
    """'Nyitó mérőállás 21 049 m³' / 'Záró mérőállás 21 231 m³' (egység nélkül is)."""
    ny = za = None
    for s in sorok:
        if not re.search(r"(nyito|zaro)\s*(mero)?allas|(nyito|zaro)\s*:", s.n):
            continue
        p = _ertek_egyseg_elott(s.szoveg, egys_re) if egys_re else []
        if not p:
            nums = [m for m in re.finditer(_SZAM, s.szoveg)]
            if not nums:
                continue
            v = _hu(nums[0].group(0))     # a címke utáni első szám ("18837 m8": az '8' az OCR-ezett m³)
        else:
            v = p[-1][0]
        if v is None:
            continue
        if "nyito" in s.n and ny is None:
            ny = v
        elif "zaro" in s.n and za is None:
            za = v
    return ny, za


def _mero_tabla(sorok: list[_S]) -> list[tuple[_S, float, float, float]]:
    """Mérőtábla-sorok: '... Nyitó Záró Fogyasztás' fejléc alatt, a sor végi számokból (ny, zá, fogy), ahol
    zá − ny = fogy. Az ezres tagolás ("2 881 3 061 180") miatt minden csoportosítást kipróbál."""
    out = []
    fejlec = False
    for s in sorok:
        if re.search(r"nyito", s.n) and re.search(r"zaro", s.n) and not _ertek_egyseg_elott(s.szoveg, _M3_SZIGORU):
            fejlec = True
            continue
        if not fejlec:
            continue
        if re.search(r"^\s*(tetel|osszesen|netto)", s.n):
            fejlec = False
            continue
        tok = re.findall(r"\d+(?:,\d+)?|\S+", s.szoveg)
        # a sor végi szám-tokenek
        veg = []
        for t in reversed(tok):
            if re.fullmatch(r"\d+(?:,\d+)?", t):
                veg.insert(0, t)
            elif re.fullmatch(r"m\s?[³3?\"°²]?|\(?m3\)?", t):
                continue
            else:
                break
        talalt = _harmas(veg)
        if talalt:
            out.append((s,) + talalt)
    return out


def _harmas(tok: list[str]):
    """tokenek -> (ny, zá, fogy) ezres-csoportosítással, zá − ny = fogy; a leghosszabb (legtöbb tokent felhasználó)."""
    def szamok(ts):
        # minden mód, ahogy ts számokra bontható (első csoport 1-3 jegy, a többi pontosan 3 jegy, tizedes a végén)
        if not ts:
            yield []
            return
        for k in range(1, len(ts) + 1):
            resz = ts[:k]
            if k > 1:
                if not re.fullmatch(r"\d{1,3}", resz[0]) or "," in "".join(resz[:-1]):
                    break
                if not all(re.fullmatch(r"\d{3}(?:,\d+)?", r) for r in resz[1:]):
                    break
            v = _hu("".join(resz))
            if v is None:
                continue
            for tovabb in szamok(ts[k:]):
                yield [v] + tovabb
    for kezd in range(0, len(tok)):
        for sz in szamok(tok[kezd:]):
            if len(sz) == 3 and sz[1] >= sz[0] and _kozel(sz[1] - sz[0], sz[2], 0.001):
                return sz[0], sz[1], sz[2]
    return None


# ------------------------------------------------------------------ távhő
_HO_OSSZ = re.compile(r"elszamolt\s*(ho|energia|mennyiseg)|hofogyasztas|felhasznalt\s*ho|homennyiseg\s*(osszesen)?\s*[:\d]"
                      r"|osszesen|^\s*helyes")


def _tavho(dok: Dokumentum) -> list[Tetel]:
    sorok = _sorok(dok)
    alap, megj = _alap(dok)
    ossz: list[tuple[_S, float, str]] = []
    tetelek: list[tuple[_S, float, str]] = []
    helyes: list[tuple[_S, float, str]] = []
    helyreallitott: set[int] = set()
    for i, s in enumerate(sorok):
        if _NEM_FO.search(s.n) or _MERO_SOR.search(s.n):
            continue
        if re.search(r"alapdij|teljesitmenydij|legkob", s.n) and not re.search(r"hodij|hoenergia", s.n):
            continue
        parok = _ertek_egyseg_elott(s.szoveg, _HO_EGYS)
        if not parok:
            h = _ar_helyreallit(s.szoveg, r"(GJ|Gj|G|MWh|Mwh|kWh|KWh|MJ)",
                                sorok[i + 1].szoveg if i + 1 < len(sorok) else "")
            if not h:
                continue
            u = {"g": "GJ", "gj": "GJ"}.get(h[1].lower(), h[1])
            helyreallitott.add(id(s))
            parok = [(h[0], u, 0)]
        v, u, _ = parok[0]
        if re.match(r"^\s*helyes", s.n):
            helyes.append((s, v, u))
        elif _HO_OSSZ.search(s.n) and not re.search(r"^\s*(hodij|futes|hasznalati)", s.n):
            ossz.append((s, v, u))
        else:
            tetelek.append((s, v, u))
    valasztott: list[tuple[_S, float, str]]
    jegyzet = None
    if helyes:
        valasztott = helyes[:1]
    elif tetelek and ossz:
        osszeg = sum(_kj(v, u) for _, v, u in tetelek)
        o = _kj(ossz[0][1], ossz[0][2])
        if _kozel(osszeg, o):
            valasztott = tetelek
        elif any(_kozel(_kj(v, u), o) for _, v, u in tetelek):
            valasztott = [next(t for t in tetelek if _kozel(_kj(t[1], t[2]), o))]
        elif any(_kozel(osszeg * 10 ** k, o) for k in (1, 2, 3)):
            valasztott = tetelek     # az összesítőből elveszett a tizedesvessző (OCR: "12,45" -> "1245")
            jegyzet = (f"az összesítő ({ossz[0][1]:g} {ossz[0][2]}) a tételsorok összegének 10-hatványszorosa "
                       "(elveszett tizedesjel) – a tételsorok kerültek be, ellenőrizendő")
        elif all(_ar_ok(t[0].szoveg, t[1]) for t in tetelek):
            valasztott = tetelek
            jegyzet = (f"az összesítő ({ossz[0][1]:g} {ossz[0][2]}) eltér a tételsorok összegétől; a tételsorok "
                       "(mennyiség × egységár = nettó stimmel) kerültek be, ellenőrizendő")
        else:
            valasztott = ossz[:1]
            jegyzet = (f"a hő-tételsorok összege ({osszeg:g} GJ-egyenérték) eltér az összesítőtől ({o:g}) – "
                       "az összesítő került be, ellenőrizendő")
    elif tetelek:
        valasztott = tetelek
    else:
        valasztott = ossz[:1]
    if not valasztott:
        return []
    hiany = _arsor_hiany(sorok, {id(t[0]) for t in ossz + tetelek + helyes}, r"ft\s*/\s*(gj|mwh|kwh|mj|g)")
    mero_ny, mero_za = (None, None)
    if len(valasztott) == 1:
        mero_ny, mero_za = _mero_cimkes(sorok, _HO_EGYS)
    out = []
    for s, v, u in valasztott:
        e = _egyseg(u)
        mj = [x for x in (jegyzet, hiany) if x]
        v, ny2, za2, jav = _javit(s, v, mero_ny, mero_za)
        if jav:
            mero_ny, mero_za = ny2, za2
            mj.append("OCR-javítás: a számok elején álló '1' táblázatkeret volt (mérőállás / ár × mennyiség igazolja)"
                      " – ellenőrizendő")
        if id(s) in helyreallitott:
            mj.append("a mennyiség OCR-sérült sorból, nettó ÷ egységár alapján (a számjegyek egyeznek) – ellenőrizendő")
        elif _ar_ok(s.szoveg, v) is False:
            mj.append("mennyiség × egységár ≠ nettó a tételsorban – OCR-hiba gyanú, ellenőrizendő")
        if e == "MWh":
            mj.append(f"a dokumentumon {v:g} MWh (a szerződés egységlistájában nincs MWh) -> kWh")
            v, e = v * 1000, "kWh"
        extra = {}
        if mero_ny is not None and mero_za is not None:
            extra["meroallas_nyito"], extra["meroallas_zaro"] = mero_ny, mero_za
            if not _kozel(mero_za - mero_ny, v, 0.01):
                mj.append(f"mérőállás-különbség ({mero_za - mero_ny:g}) eltér az elszámolt mennyiségtől ({v:g})")
        out.append(_tetel(dok, "tavho", round(v, 6), e, s, alap, megj, megjegyzes="; ".join(mj) or None, **extra))
    return out


def _kj(v: float, u: str) -> float:
    """összehasonlításhoz közös egység (GJ)."""
    return v * {"gj": 1.0, "mj": 0.001, "mwh": 3.6, "kwh": 0.0036}[u.lower()]


# ------------------------------------------------------------------ víz
_CSATORNA = re.compile(r"csatorna|szennyviz|elvezet|tisztitas|szikkaszt")
_VIZ_OSSZ = re.compile(r"vizfogyasztas|fogyasztas\s*osszesen|elfogyasztott\s*viz|vizmennyiseg|elszamolt\s*(viz)?mennyiseg"
                       r"|^\s*helyes")
_VIZ_TETEL = re.compile(r"ivoviz|vizdij|viz\s*dij|vizszolg|viz\s*\(|^\s*viz\b|vizhasznal|fogyasztas|vizkivetel")


def _viz(dok: Dokumentum) -> list[Tetel]:
    sorok = _sorok(dok)
    alap, megj = _alap(dok)

    # 1) mérőtábla
    tabla = _mero_tabla(sorok)
    tabla = [t for t in tabla if not _CSATORNA.search(t[0].n)]
    # 2) címkés / tételsorok
    ossz: list[tuple[_S, float]] = []
    tetelek: list[tuple[_S, float]] = []
    helyreallitott: set[int] = set()
    for s in sorok:
        if _NEM_FO.search(s.n) or _MERO_SOR.search(s.n):
            continue
        if _CSATORNA.search(s.n) and not re.search(r"viz\s*(es|-|\+)\s*csatorna", s.n):
            continue                      # csatorna-/szennyvízmennyiség NEM vízkivétel
        if re.search(r"alapdij|legkob", s.n):
            continue
        parok = _ertek_egyseg_elott(s.szoveg, _M3)
        if not parok and _VIZ_TETEL.search(s.n):
            h = _ar_helyreallit(s.szoveg, r"(m)")
            if h:
                helyreallitott.add(id(s))
                parok = [(h[0], "m3", 0)]
        if not parok:
            continue
        v = parok[0][0]
        if re.match(r"^\s*helyes", s.n):
            ossz.insert(0, (s, v))
        elif _VIZ_OSSZ.search(s.n):
            ossz.append((s, v))
        elif _VIZ_TETEL.search(s.n):
            tetelek.append((s, v))

    if tabla:
        osszeg = sum(t[3] for t in tabla)
        kontroll = ossz[0][1] if ossz else (sum(v for _, v in tetelek) if tetelek else None)
        out = []
        for s, ny, za, fo in tabla:
            mj = None
            if kontroll is not None and not _kozel(osszeg, kontroll, 0.01):
                mj = f"mérőtábla összege ({osszeg:g} m³) eltér a számlázott vízmennyiségtől ({kontroll:g} m³) – ellenőrizendő"
            out.append(_tetel(dok, "viz", fo, "m3", s, alap, megj, megjegyzes=mj,
                              meroallas_nyito=ny, meroallas_zaro=za))
        return out

    if not ossz and not tetelek:
        return []          # pl. csak csatornaszámla: nincs vízkivétel (a vízszámla már tartalmazza)

    jegyzet = None
    if ossz and tetelek:
        o = ossz[0][1]
        osszeg = sum(v for _, v in tetelek)
        if _kozel(osszeg, o):
            valasztott = tetelek
        elif any(_kozel(v, o) for _, v in tetelek):
            valasztott = [next(t for t in tetelek if _kozel(t[1], o))]
        else:
            valasztott = ossz[:1]
            jegyzet = f"a víz-tételsorok összege ({osszeg:g} m³) eltér a vízfogyasztástól ({o:g} m³) – ellenőrizendő"
    elif tetelek:
        valasztott = tetelek
    else:
        valasztott = ossz[:1]

    hiany = _arsor_hiany(sorok, {id(t[0]) for t in ossz + tetelek}, r"ft\s*/\s*m", _CSATORNA)
    mero_ny = mero_za = None
    if len(valasztott) == 1:
        mero_ny, mero_za = _mero_cimkes(sorok, _M3)
    out = []
    for s, v in valasztott:
        mj = [x for x in (jegyzet, hiany) if x]
        v, ny2, za2, jav = _javit(s, v, mero_ny, mero_za)
        if jav:
            mero_ny, mero_za = ny2, za2
            mj.append("OCR-javítás: a számok elején álló '1' táblázatkeret volt (mérőállás / ár × mennyiség igazolja)"
                      " – ellenőrizendő")
        if id(s) in helyreallitott:
            mj.append("a mennyiség OCR-sérült sorból, nettó ÷ egységár alapján (a számjegyek egyeznek) – ellenőrizendő")
        elif _ar_ok(s.szoveg, v) is False:
            mj.append("mennyiség × egységár ≠ nettó a tételsorban – OCR-hiba gyanú, ellenőrizendő")
        extra = {}
        if mero_ny is not None and mero_za is not None:
            extra["meroallas_nyito"], extra["meroallas_zaro"] = mero_ny, mero_za
            if not _kozel(mero_za - mero_ny, v, 0.01):
                mj.append(f"mérőállás-különbség ({mero_za - mero_ny:g} m³) eltér az elszámolt mennyiségtől ({v:g} m³)")
        out.append(_tetel(dok, "viz", v, "m3", s, alap, megj, megjegyzes="; ".join(mj) or None, **extra))
    return out


# ------------------------------------------------------------------ API
def _tipus(dok: Dokumentum) -> Optional[str]:
    if dok.tipus in ("tavho", "viz"):
        return dok.tipus
    n = _norm(dok.szoveg)
    if re.search(r"tavho|tavfut|hoszolgaltat|hodij|hoenergia", n):
        return "tavho"
    if re.search(r"viz|csatorna|szennyviz", n):
        return "viz"
    return None


def tetelek(dok: Dokumentum) -> list[Tetel]:
    """Távhő- vagy vízszámla tételei (dok.tipus szerint; ha nincs kitöltve, a tartalomból)."""
    if dok.hiba or not dok.oldalak:
        return []
    tip = _tipus(dok)
    out = _tavho(dok) if tip == "tavho" else _viz(dok) if tip == "viz" else []
    if not out and not (tip == "viz" and _csak_csatorna(dok)):
        # hangos jelzés: energia-/vízszámla, de nem található mennyiség (pl. olvashatatlan szkennelés)
        dok.oldalak[0].megjegyzesek.append(
            f"szamla_tavho_viz: {tip or 'ismeretlen típusú'} számlán nem található mennyiség – kézi ellenőrzés kell")
    return out


def _csak_csatorna(dok: Dokumentum) -> bool:
    """csatorna-/szennyvízszámla, vízkivételi tétel nélkül (ilyenkor az üres lista a helyes eredmény)."""
    n = _norm(dok.szoveg)
    return bool(re.search(r"csatorna|szennyviz", n)) and not re.search(r"ivoviz|vizdij|viz\s*dij|vizfogyasztas\s*\d"
                                                                       r"|vizmennyiseg|vizszamla", n)
