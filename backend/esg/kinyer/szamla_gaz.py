"""Földgázszámla -> Tetel-ek (bármilyen elrendezés, szövegréteg vagy OCR).

Fő mennyiség prioritása:
  1. helyesbítőn a helyes mennyiség ("Helyes mennyiség ..."; vagy eredeti + különbözet),
  2. címkés energiasor (kWh / MWh -> kWh / MJ / GJ), pl. "Elszámolt energia 38 590 kWh",
     "Számlázott energia 184.005 MJ", "Felhasznált földgáz 412,6 GJ",
  3. díjtételsor energiaegységgel ("Földgáz molekuladíj 125 430 MJ 6,12 Ft/MJ ..."),
  4. csak m³ (+ hőérték): mennyiseg = elszámolt m³ (gnm³/nm³ is m3), hoertek_mj_m3 kitöltve —
     a calc ebből számol kWh = m³ × hőérték / 3,6.
Ha energia és m³ is van: m³ a tovabbi_mennyisegek-be, hőérték a hoertek_mj_m3-ba (mint a régi pdf.py).
Mérőállás (m³) és m³×hőérték/3,6 ≈ kWh keresztellenőrzés; OCR-nál ellenőrizetlen érték -> alacsony bizonyosság,
hangos megjegyzés. Semmit nem találunk ki: ha nincs fő mennyiség, üres lista.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Optional

from esg.models import Forras, Mennyiseg, Tetel

from .alap import Dokumentum

ALACSONY = "ALACSONY BIZONYOSSÁG"

# ---------------------------------------------------------------- szöveg-normalizálás
_KOTOJEL = str.maketrans({"−": "-", "–": "-", "—": "-", " ": " ", " ": " ", " ": " "})


def _ekezet_nelkul(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn").lower()


def _norm(s: str) -> str:
    s = s.translate(_KOTOJEL)
    # OCR-gyakoriak: "m?" / "m*" / "m 3" a köbméter helyett; "kWwh" stb.
    s = re.sub(r"(?<=\d)\s*(g?n?)m\s?[3³²\?\*\"':](?![\d/])", lambda m: f" {m.group(1)}m³", s)
    s = re.sub(r"/\s*(g?n?)m\s?[3³²\?\*\"':]", lambda m: f"/{m.group(1)}m³", s)
    s = re.sub(r"\b(g?n?)m[3³](?=\s|$|[/)·.,;])", r"\1m³", s)
    s = re.sub(r"\bk\s?[Ww]{1,2}\s?h\b", "kWh", s)
    return s


# ---------------------------------------------------------------- számok
# HU szám: "33 122", "3 169,6", "184.005", "1.093.726", "34,02", "-4 052"; ezres csoport szóközzel vagy ponttal
SZAM = r"-?\s?\d{1,3}(?:(?:[ .])\d{3})+(?:,\d+)?(?!\d)|-?\s?\d+(?:[,.]\d+)?(?!\d)"


def hu(s: str, kis: bool = False) -> Optional[float]:
    """HU számszöveg -> float. Pont: ha minden pont utáni csoport 3 jegyű, ezreselválasztó (184.005 MJ),
    különben tizedes. `kis`=True: a pont mindig tizedes (hőérték, korrekciós tényező)."""
    s = s.replace(" ", "").strip()
    if not s:
        return None
    neg = s.startswith("-")
    s = s.lstrip("-")
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    elif "." in s:
        csop = s.split(".")
        if not kis and all(len(c) == 3 for c in csop[1:]):
            s = "".join(csop)
    try:
        v = float(s)
    except ValueError:
        return None
    return -v if neg else v


ENERGIA = r"(kWh|MWh|MJ|GJ)"
KOB = r"(g?n?m³)"


def _energia(v: float, u: str) -> tuple[float, str, Optional[str]]:
    u2 = u.lower()
    if u2 == "mwh":
        return v * 1000, "kWh", f"a dokumentumon {v:g} MWh -> kWh"
    return v, {"kwh": "kWh", "mj": "MJ", "gj": "GJ"}[u2], None


# ---------------------------------------------------------------- dátum / időszak
HONAP = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "maj": 5, "jun": 6, "jul": 7, "aug": 8, "szep": 9, "okt": 10,
         "nov": 11, "dec": 12}
DATUM = (r"(20\d\d)\s?[.\-/]\s?(\d{1,2})\s?[.\-/]\s?(\d{1,2})\.?"
         r"|(20\d\d)\.?\s+(jan|feb|márc|marc|ápr|apr|máj|maj|jún|jun|júl|jul|aug|szep|okt|nov|dec)[a-záéíóöőúüű]*\.?\s*(\d{1,2})\.?")


def _iso(m: re.Match) -> Optional[str]:
    g = m.groups()
    if g[0]:
        e, h, n = int(g[0]), int(g[1]), int(g[2])
    else:
        nev = _ekezet_nelkul(g[4])
        e, h, n = int(g[3]), HONAP[nev[:4] if nev.startswith("szep") else nev[:3]], int(g[5])
    if not (1 <= h <= 12 and 1 <= n <= 31):
        return None
    return f"{e:04d}-{h:02d}-{n:02d}"


# ---------------------------------------------------------------- sorok
class _Sor:
    __slots__ = ("szoveg", "kis", "oldal", "conf")

    def __init__(self, szoveg: str, oldal: int, conf: float):
        self.szoveg = szoveg
        self.kis = _ekezet_nelkul(szoveg)
        self.oldal = oldal
        self.conf = conf


_ERTEK_SOR = re.compile(r"^[^\w]*[-\d]")


def _sorok(dok: Dokumentum) -> list[_Sor]:
    """Sorok; OCR-nál a címke és az érték gyakran külön sorba esik ("Égéshő" / "37,62 MJ/nm³"): a szám nélküli
    sorhoz hozzáfűzzük a közvetlenül utána következő, számmal kezdődő (csak-érték) sorokat (legfeljebb kettőt)."""
    out = []
    for o in dok.oldalak:
        nyers = [(_norm(s.szoveg), min((w.conf for w in s.szavak if re.search(r"\d", w.szoveg)), default=100.0))
                 for s in o.sorok()]
        for i, (sz, conf) in enumerate(nyers):
            if not re.search(r"\d", sz):
                j = i + 1
                while j < len(nyers) and j <= i + 2 and _ERTEK_SOR.match(nyers[j][0]):
                    sz += " " + nyers[j][0]
                    conf = min(conf, nyers[j][1])
                    j += 1
            out.append(_Sor(sz, o.oldal, conf))
    return out


def _ertek_egyseggel(sor: str, egys: str, utana_kizar: str = r"(?![/\w])") -> list[tuple[float, str, str]]:
    """(érték, egység, számszöveg) minden 'szám egység' párra a sorban."""
    out = []
    for m in re.finditer(rf"({SZAM})\.?\s*{egys}{utana_kizar}", sor, re.I):
        v = hu(m.group(1))
        if v is not None:
            out.append((v, m.group(2), m.group(1).strip()))
    return out


# címkék ékezet nélkül, kisbetűvel
KIZART_ELEJE = re.compile(r"^\s*(eredeti|kulonbozet|elteres|reszszamla|elszamolando|korabban|helyesbites oka|indok|"
                          r"elozo|mar szamlazott|levonva|elolegszamla)")
ENERGIA_CIMKE = re.compile(r"(elszamolt|szamlazott|felhasznalt|fogyasztott|elfogyasztott|osszes|mert)\s*"
                           r"(energia|homennyiseg|energiamennyiseg|gazenergia|foldgaz|gazmennyiseg|mennyiseg|fogyasztas)"
                           r"|energiamennyiseg|gazfogyasztas|foldgaz ?fogyasztas|fogyasztas osszesen|hofogyasztas")
DIJ_CIMKE = re.compile(r"energiadij|molekuladij|foldgaz ?(dij|ara)|gazdij|gaz energiadij|foldgaz -")
M3_ELSZ = re.compile(r"elszamolt|korrigalt|normal|szamlazott|gnm|nm³")
M3_CIMKE = re.compile(r"gazmennyiseg|felhasznalt gaz|fogyasztott gaz|elfogyasztott|mennyiseg|fogyasztas|felhasznalt")
HO_CIMKE = re.compile(r"hoertek|egesho|futoertek")
KORR_CIMKE = re.compile(r"korrekcio|allapot.?tenyezo|atszamitasi tenyezo")
MERO = re.compile(r"meroallas|meroallasok")


def _helyesbito(sorok: list[_Sor], egesz: str) -> bool:
    return bool(re.search(r"helyesbito|sztorno|modosito szamla|helyesbites", egesz))


def _szamlaszam(sorok: list[_Sor]) -> Optional[tuple[str, _Sor]]:
    for s in sorok:
        if re.search(r"helyesbit|erintett|eredeti|modositott|sztornozott|hivatkozott|elozo|kapcsolodo|eloleg|reszszamla", s.kis):
            continue
        m = re.search(r"(?:szamla\s*(?:sor)?szama|szamlaszam|bizonylatszam|szamla sorszam|sorszam)\s*:?\s*"
                      r"([A-Za-z0-9][\w/\-.]*\d[\w/\-.]*)", s.kis)
        if m:
            i0 = m.start(1)
            return s.szoveg[i0:i0 + len(m.group(1))].rstrip("."), s
    return None


def _hivatkozott(sorok: list[_Sor]) -> Optional[str]:
    for s in sorok:
        m = re.search(r"(?:helyesbitett|helyesbitessel erintett|eredeti|modositott|sztornozott|hivatkozott)\s+"
                      r"szamla(?:\s*(?:sor)?szama|szam)?\s*:?\s*([A-Za-z0-9][\w/\-.]*\d[\w/\-.]*)", s.kis)
        if m:
            i0 = m.start(1)
            return s.szoveg[i0:i0 + len(m.group(1))].rstrip(".")
    return None


def _idoszak(sorok: list[_Sor]) -> Optional[tuple[str, str]]:
    jelolt = []
    for s in sorok:
        if "idoszak" not in s.kis and "idoszaka" not in s.kis:
            continue
        ds = [d for d in (_iso(m) for m in re.finditer(DATUM, s.szoveg, re.I)) if d]
        if len(ds) >= 2:
            pri = 0 if re.search(r"elszamolasi|fogyasztasi|teljesitesi|szamlazasi", s.kis) else 1
            jelolt.append((pri, ds[0], ds[1]))
    if jelolt:
        jelolt.sort(key=lambda x: x[0])
        return jelolt[0][1], jelolt[0][2]
    return None


def _netto(sorok: list[_Sor]) -> tuple[Optional[float], Optional[str]]:
    for s in sorok:
        if re.search(r"netto (osszesen|ertek osszesen|vegosszeg|osszeg)", s.kis) and "egysegar" not in s.kis:
            n = re.findall(SZAM, s.szoveg.split(":")[-1])
            if n:
                return hu(n[-1]), None
    for s in sorok:
        if re.search(r"fizetendo brutto|brutto osszesen|fizetendo osszeg", s.kis):
            n = re.findall(SZAM, s.szoveg)
            if n:
                return hu(n[-1]), "osszeg_ft bruttó (nettó nincs a dokumentumon)"
    return None, None


def _ar_sor(s: _Sor) -> bool:
    return bool(re.search(r"ft\s*/|/\s*(kwh|mj|gj|m³|gnm³)|egysegar", s.kis))


def _energia_sor(sorok: list[_Sor]):
    """(érték, egység, sor) a címkés energiasorból; díjtételsor csak ha nincs címkés."""
    for s in sorok:
        if KIZART_ELEJE.search(s.kis) or _ar_sor(s) or "meroallas" in s.kis:
            continue
        if ENERGIA_CIMKE.search(s.kis):
            p = _ertek_egyseggel(s.szoveg, ENERGIA)
            if p:
                return p[0][0], p[0][1], s, False
    for s in sorok:
        if KIZART_ELEJE.search(s.kis) or re.search(r"helyesbites|kapacitas|eves|reszszamla|kulonbozet|elszamolando", s.kis):
            continue
        if DIJ_CIMKE.search(s.kis):
            p = _ertek_egyseggel(s.szoveg, ENERGIA)
            if p:
                return p[0][0], p[0][1], s, True
    return None


def _m3_sor(sorok: list[_Sor]):
    """Elszámolt m³ (gnm³/nm³/korrigált előnyben a mért előtt)."""
    jelolt = []
    for s in sorok:
        if MERO.search(s.kis) or _ar_sor(s) or KIZART_ELEJE.search(s.kis) or "m³/h" in s.szoveg:
            continue
        p = _ertek_egyseggel(s.szoveg, KOB, r"(?![/\w])")
        if not p or not (M3_CIMKE.search(s.kis) or M3_ELSZ.search(s.kis) or "gaz" in s.kis):
            continue
        pri = 0 if M3_ELSZ.search(s.kis.replace("normal allapotban", "")) or p[0][1].lower() != "m³" else \
            (2 if re.search(r"\bmert\b", s.kis) else 1)
        jelolt.append((pri, p[0][0], s))
    if not jelolt:
        # csak díjtételben: "Földgáz díj 2 502 gnm³ 285,40 Ft/gnm³"
        for s in sorok:
            if DIJ_CIMKE.search(s.kis) and "kapacitas" not in s.kis and not KIZART_ELEJE.search(s.kis):
                p = _ertek_egyseggel(s.szoveg, KOB, r"(?![/\w])")
                if p:
                    return p[0][0], s, True
        return None
    jelolt.sort(key=lambda x: x[0])
    mert = next((j for j in jelolt if j[0] == 2), None)
    return jelolt[0][1], jelolt[0][2], False, (mert[1] if mert and mert is not jelolt[0] else None)


def _hoertek(sorok: list[_Sor]) -> Optional[tuple[float, _Sor]]:
    for s in sorok:
        if not HO_CIMKE.search(s.kis) or re.search(r"helyett|indok|helyesbites oka", s.kis):
            continue
        for m in re.finditer(rf"({SZAM})\s*(MJ|kWh)?\s*(?:/\s*(?:g?n?m³|g?n?m3))?", s.szoveg, re.I):
            v = hu(m.group(1), kis=True)
            if v is None:
                continue
            if (m.group(2) or "").lower() == "kwh" and 8 <= v <= 13:
                v = v * 3.6
            if 28 <= v <= 46:
                return v, s
    return None


def _korr(sorok: list[_Sor]) -> Optional[float]:
    for s in sorok:
        if KORR_CIMKE.search(s.kis):
            for t in re.findall(SZAM, s.szoveg):
                v = hu(t, kis=True)
                if v is not None and 0.85 <= v <= 1.15:
                    return v
    return None


def _mero(sorok: list[_Sor]) -> Optional[tuple[float, float]]:
    ny = z = None
    for s in sorok:
        if not MERO.search(s.kis):
            continue
        p = [v for v, _u, _t in _ertek_egyseggel(s.szoveg, KOB, r"(?!\s*/\s*h)")]
        if len(p) >= 2 and (re.search(r"nyito.*zaro|indulo.*zaro|kezdo.*zaro|elozo.*aktualis", s.kis) or len(p) == 2):
            return p[0], p[1]
        if len(p) == 1:
            if re.search(r"nyito|indulo|kezdo|elozo", s.kis):
                ny = p[0]
            elif re.search(r"zaro|aktualis|uj ", s.kis):
                z = p[0]
    if ny is not None and z is not None:
        return ny, z
    return None


def _dijtetelek(sorok: list[_Sor], e: str) -> list[float]:
    """Díjtételsorok mennyiségei, ahol mennyiség × egységár ≈ nettó összeg (önellenőrző sor)."""
    u = {"kWh": "kWh", "MJ": "MJ", "GJ": "GJ", "m3": "g?n?m³"}[e]
    out = []
    for s in sorok:
        m = re.search(rf"({SZAM})\.?\s*{u}\W.*?({SZAM})\s*Ft\s*/\s*{u}\W*\s*({SZAM})\s*(?:Ft)?\s*$",
                      s.szoveg, re.I)
        if not m:
            continue
        q, ar, osz = hu(m.group(1)), hu(m.group(2), kis=True), hu(m.group(3))
        if None not in (q, ar, osz) and q and _kozel(q * ar, osz, 0.005):
            out.append(q)
    return out


def _alternativak(v: float) -> list[float]:
    """OCR-hibás érték lehetséges javításai: vezető '1' (táblavonal) elhagyva, tizedesvessző-eltolás."""
    out = []
    if v == int(v):
        sz = str(int(abs(v)))
        if len(sz) > 1 and sz[0] in "17":
            out.append(float(sz[1:]) * (1 if v >= 0 else -1))
    out += [v / 10, v / 100, v / 1000, v * 10, v * 100]
    return out


def _kozel(a: float, b: float, tures: float) -> bool:
    return abs(a - b) <= tures * max(abs(a), abs(b), 1.0)


def _kwh(v: float, e: str) -> float:
    return {"kWh": v, "MJ": v / 3.6, "GJ": v * 1000 / 3.6}.get(e, v)


# ---------------------------------------------------------------- fő függvény
def tetelek(dok: Dokumentum) -> list[Tetel]:
    """Egy dokumentum -> földgáz-tételek. Ha több különböző számlaszám-fejléc van benne (több számla egy
    fájlban / képen), számlánként külön tétel."""
    sorok = _sorok(dok)
    if not sorok:
        return []
    kezdo: list[int] = []
    latott: set[str] = set()
    for i, s in enumerate(sorok):
        sz = _szamlaszam([s])
        if sz and sz[0] not in latott:
            latott.add(sz[0])
            kezdo.append(i)
    if len(kezdo) < 2:
        return _tetel(dok, sorok)
    out: list[Tetel] = []
    hatarok = [0] + kezdo[1:] + [len(sorok)]
    for a, b in zip(hatarok, hatarok[1:]):
        out += _tetel(dok, sorok[a:b])
    for t in out:
        t.megjegyzes = "; ".join(x for x in (t.megjegyzes, f"egy fájlban {len(kezdo)} számla – számlánként szétválasztva")
                                 if x)
    return out


def _tetel(dok: Dokumentum, sorok: list[_Sor]) -> list[Tetel]:
    egesz = "\n".join(s.kis for s in sorok)
    megj: list[str] = []
    extra: dict = {}

    szsz = _szamlaszam(sorok)
    if szsz:
        extra["szamlaszam"] = szsz[0]
    ido = _idoszak(sorok)
    if ido:
        extra["idoszak_tol"], extra["idoszak_ig"] = ido
    netto, nm = _netto(sorok)
    if netto is not None:
        extra["osszeg_ft"] = netto
    if nm:
        megj.append(nm)

    helyesbito = _helyesbito(sorok, egesz)
    if helyesbito:
        h = _hivatkozott(sorok)
        if h:
            extra["helyesbitett_szamlaszam"] = h

    ho = _hoertek(sorok)
    korr = _korr(sorok)
    mero = _mero(sorok)
    m3 = _m3_sor(sorok)
    m3_ertek = m3[0] if m3 else None
    if ho:
        extra["hoertek_mj_m3"] = ho[0]
    if mero:
        extra["meroallas_nyito"], extra["meroallas_zaro"] = mero

    fo: Optional[tuple[float, str, _Sor]] = None
    dijsor = False

    # 1. helyesbítő
    if helyesbito:
        fo = _helyesbito_fo(sorok, extra, megj)

    # 2–3. energia
    if fo is None:
        en = _energia_sor(sorok)
        if en:
            v, u, s, dijsor = en
            v, e, mj = _energia(v, u)
            if mj:
                megj.append(mj)
            if dijsor:
                megj.append("fő mennyiség a díjtételsorból (nincs külön címkés mennyiségsor)")
            fo = (v, e, s)
            if m3_ertek is not None:
                extra["tovabbi_mennyisegek"] = [Mennyiseg(mennyiseg=m3_ertek, egyseg="m3")]

    # 4. csak m³
    if fo is None and m3:
        fo = (m3_ertek, "m3", m3[1])
        if ho:
            megj.append(f"csak m³ a számlán: kWh = {m3_ertek:g} m³ × {ho[0]:g} MJ/m³ / 3,6 = "
                        f"{m3_ertek * ho[0] / 3.6:.0f} kWh")
        else:
            megj.append(f"{ALACSONY}: csak m³ a számlán, hőérték nem olvasható – kWh nem számolható")

    if fo is None:
        return []
    v, e, s = fo

    # ------------------------------------------------ OCR-javítás: tipikus hibák (táblavonal -> vezető "1",
    # elnyelt tizedesvessző) – csak ha egy független adat (díjtétel, mérőállás, m³×hőérték) pontosan igazolja
    ocr = dok.szkennelt or any(o.forras == "ocr" for o in dok.oldalak)
    if ocr and not helyesbito:
        dij0 = _dijtetelek(sorok, e)

        def igazol(c: float) -> bool:
            if any(_kozel(q, c, 1e-6) for q in dij0):
                return True
            if e == "m3" and mero and abs((mero[1] - mero[0]) - c) <= 1:
                return True
            if e != "m3" and m3_ertek and ho and _kozel(m3_ertek * ho[0] / 3.6, _kwh(c, e), 0.02):
                return True
            return False

        if not igazol(v):
            for c in _alternativak(v):
                if igazol(c):
                    megj.append(f"OCR-érték {v:g} {e} javítva {c:g} {e}-re (független adat igazolja)")
                    if e == "m3":
                        megj[:] = [x for x in megj if not x.startswith("csak m³ a számlán")]
                        if ho:
                            megj.append(f"csak m³ a számlán: kWh = {c:g} m³ × {ho[0]:g} MJ/m³ / 3,6 = "
                                        f"{c * ho[0] / 3.6:.0f} kWh")
                        m3_ertek = c
                    v = c
                    break

    # ------------------------------------------------ keresztellenőrzés
    igazolt = bool(extra.pop("_igazolt", False))
    if mero and m3_ertek is not None and not helyesbito:
        kul = mero[1] - mero[0]
        mert = m3[3] if len(m3) > 3 and m3[3] is not None else None
        celok = [x for x in (m3_ertek, mert) if x is not None]
        if korr:
            celok.append(m3_ertek / korr)
        if any(_kozel(kul, c, 0.005) or abs(kul - c) <= 1 for c in celok):
            if e == "m3":
                igazolt = True
        else:
            megj.append(f"mérőállás-különbözet ({kul:g} m³) ≠ gázmennyiség ({m3_ertek:g} m³)")
    if e in ("kWh", "MJ", "GJ") and m3_ertek is not None and ho and not helyesbito:
        szamolt = m3_ertek * ho[0] / 3.6
        if _kozel(szamolt, _kwh(v, e), 0.02) or (korr and _kozel(szamolt * korr, _kwh(v, e), 0.02)):
            igazolt = True
        else:
            megj.append(f"m³ × hőérték / 3,6 = {szamolt:.0f} kWh ≠ elszámolt {_kwh(v, e):.0f} kWh")
    if e == "MJ" and m3_ertek is not None and not ho:
        hok = v / m3_ertek if m3_ertek else 0
        if 30 <= hok <= 42:
            igazolt = True     # 184 005 MJ / 5 363 m³ = 34,3 MJ/m³ – hihető hőérték
    dij = _dijtetelek(sorok, e) if not helyesbito else []
    if any(_kozel(q, v, 1e-6) for q in dij) and not dijsor:
        igazolt = True     # a címkés mennyiség = a díjtételsor önellenőrző (menny. × ár = összeg) mennyisége
    elif dijsor and dij and _kozel(dij[0], v, 1e-6):
        igazolt = True
    elif dij and (dok.szkennelt or any(o.forras == "ocr" for o in dok.oldalak)):
        # OCR elnyelte a tizedesvesszőt ("412,6" -> "4126"): a díjtétel (menny. × ár = összeg) dönt
        for q in dij:
            if any(_kozel(q * k, v, 1e-6) for k in (10, 100, 1000, 0.1, 0.01, 0.001)):
                megj.append(f"OCR-érték {v:g} {e} javítva {q:g} {e}-re a díjtétel (mennyiség × egységár = összeg) alapján")
                v, igazolt = q, True
                break
    if v <= 0 and not helyesbito:
        megj.append(f"{ALACSONY}: nem pozitív fogyasztás ({v:g} {e})")

    conf = None
    if dok.szkennelt or any(o.forras == "ocr" for o in dok.oldalak):
        extra["szkennelt"] = True
        conf = max(0.0, min(1.0, s.conf / 100.0))
        if igazolt:
            conf = max(conf, 0.95)
        else:
            conf = min(conf, 0.5)
            megj.append(f"{ALACSONY}: OCR-rel olvasott {v:g} {e} – keresztellenőrzés (mérőállás / m³×hőérték) "
                        f"nem igazolta, kézi ellenőrzés kell")
        extra["ocr_bizonyossag"] = conf
    return [Tetel(tipus="foldgaz", mennyiseg=v, egyseg=e,
                  forras=Forras(fajl=dok.fajl, oldal=s.oldal, szoveg=s.szoveg),
                  megjegyzes="; ".join(dict.fromkeys(megj)) or None, **extra)]


def _helyesbito_fo(sorok: list[_Sor], extra: dict, megj: list[str]):
    """Helyesbítő: a helyes (új) teljes mennyiség; eredeti és különbözet külön mezőben."""
    def parok(s: _Sor):
        return [(_energia(v, u)[:2] if u.lower() in ("kwh", "mwh", "mj", "gj") else (v, "m3"))
                for v, u, _t in _ertek_egyseggel(s.szoveg, r"(kWh|MWh|MJ|GJ|g?n?m³)")]

    def cimkes(minta: str):
        for s in sorok:
            if re.search(minta, s.kis) and not _ar_sor(s):
                p = parok(s)
                if p:
                    return p, s
        return None

    helyes = cimkes(r"^\s*(helyes(bitett)?|javitott|uj|modositott) (mennyiseg|fogyasztas|elszamolas|elszamolt|"
                    r"energia|hoszmennyiseg)(?!.*szamla)")
    eredeti = cimkes(r"^\s*eredeti(leg)? (elszamolt|szamlazott|mennyiseg|fogyasztas)")
    kulonb = cimkes(r"^\s*(kulonbozet|elteres|helyesbites merteke|valtozas)")

    def fo_par(p):
        return next((x for x in p if x[1] != "m3"), p[0])

    if helyes:
        p, s = helyes
        v, e = fo_par(p)
        extra["tovabbi_mennyisegek"] = [Mennyiseg(mennyiseg=x[0], egyseg=x[1]) for x in p if x != (v, e)]
        if eredeti:
            extra["eredeti_mennyiseg"] = next((x[0] for x in eredeti[0] if x[1] == e), None)
        if kulonb:
            extra["kulonbozet"] = next((x[0] for x in kulonb[0] if x[1] == e), None)
        if extra.get("eredeti_mennyiseg") is not None and extra.get("kulonbozet") is not None:
            if _kozel(extra["eredeti_mennyiseg"] + extra["kulonbozet"], v, 0.002):
                extra["_igazolt"] = True     # három külön olvasott szám összeadódik
            else:
                megj.append(f"{ALACSONY}: helyesbítő: eredeti + különbözet ≠ helyes mennyiség")
        return v, e, s
    if eredeti and kulonb:
        ve, ee = fo_par(eredeti[0])
        vk = next((x[0] for x in kulonb[0] if x[1] == ee), None)
        if vk is not None:
            extra["eredeti_mennyiseg"], extra["kulonbozet"] = ve, vk
            megj.append(f"helyesbítő: helyes mennyiség = eredeti {ve:g} + különbözet {vk:g} {ee}")
            return ve + vk, ee, kulonb[1]
    return None
