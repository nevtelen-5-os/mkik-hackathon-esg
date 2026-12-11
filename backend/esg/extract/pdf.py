"""Szöveges PDF számlák / kivonatok (pdfplumber). B szerep.

A szövegparszer (`szoveg_tetelek`) közös: a szkennelt oldalak OCR-szövege (ocr.py) is ezen megy át.
Szabály: NINCS számolás – minden mennyiség az eredeti egységben, úgy, ahogy a dokumentumon áll.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

from ..models import Forras, Mennyiseg, Tetel

# ---------------------------------------------------------------- számok, dátumok
# magyar szám: "35 313", "45,62", "−850", "1 234 567,5" (ezres tagolás szóközzel / nem törő szóközzel)
SP = "[ \u00a0\u202f\u2009]"  # szóköz, nem törő szóköz, keskeny nem törő szóköz, keskeny szóköz
SZAM = (rf"[-−–]?\d{{1,3}}(?:{SP}\d{{3}})+(?:,\d+)?"          # 10 870 / 1 234,5
        rf"|[-−–]?\d{{1,3}}(?:\.\d{{3}})+(?:,\d+)?(?![\d.])"  # 10.870 / 1.234,5 (ponttal tagolt ezres)
        rf"|[-−–]?\d+(?:,\d+)?")
DATUM = r"\d{4}\.\s?\d{1,2}\.\s?\d{1,2}\.?"
HONAPOK = ["január", "február", "március", "április", "május", "június", "július", "augusztus", "szeptember",
           "október", "november", "december"]
DATUM_SZOVEG = r"\d{4}\.\s?(?:" + "|".join(HONAPOK) + r")\s+\d{1,2}\.?"
ENERGIA_EGYSEG = r"(kWh|MWh|m³|m3|MJ|GJ)"


def hu(s: str) -> float:
    """Magyar számformátum -> float ('1 234,56' -> 1234.56, '−850' -> -850)."""
    s = str(s).strip().replace("−", "-").replace("–", "-")
    s = re.sub(SP, "", s)
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"-?\d{1,3}(?:\.\d{3})+", s):
        s = s.replace(".", "")
    return float(s)


def iso(d: str) -> str:
    for i, h in enumerate(HONAPOK, start=1):  # "2025. július 1." -> 2025-07-01
        if h in d.lower():
            y, n = re.findall(r"\d+", d)[:2]
            return f"{y}-{i:02d}-{int(n):02d}"
    y, m, n = re.findall(r"\d+", d)[:3]
    return f"{y}-{int(m):02d}-{int(n):02d}"


def _keres(minta: str, sz: str, flags=re.I):
    return re.search(minta, sz, flags)


# egységek a dokumentumon -> szerződés szerinti egység
EGYSEG = {"kwh": "kWh", "m³": "m3", "m3": "m3", "mj": "MJ", "gj": "GJ", "kg": "kg", "t": "t", "tonna": "t",
          "db": "db", "darab": "db", "l": "l", "liter": "l", "ltr": "l"}


def egyseg(e: str) -> Optional[str]:
    return EGYSEG.get(e.lower())


# ---------------------------------------------------------------- dokumentumtípus
def doc_tipus(rel: str, sz: str) -> str:
    """kivonat | villamos_energia | foldgaz | tavho | viz | pb_gaz | hulladek | ismeretlen.
    A szöveg az elsődleges, a mappanév a tartalék."""
    t = sz.lower()
    n = rel.lower()
    if re.search(r"üzemanyagkártya|tranzakciós kivonat|tankolás", t) or "uzemanyag" in n:
        return "kivonat"
    if re.search(r"pb-gáz|pb gáz|propán|palackcsere|gázpalack|targoncagáz", t) or "pb_gaz" in n:
        return "pb_gaz"
    if re.search(r"távhő|távfűtés|hőszolgáltat|hődíj|fűtési díj", t) or "tavho" in n:
        return "tavho"
    if re.search(r"hulladék|ewc|hak[- ]kód|átvételi igazolás", t) or "hulladek" in n:
        return "hulladek"
    if re.search(r"vízfogyasztás|ivóvíz|víz- és csatorna|vízközmű|csatornahasználat", t) or "/viz/" in "/" + n:
        return "viz"
    if re.search(r"földgáz|gázszolgáltat|gázmennyiség|hőérték", t) or "foldgaz" in n:
        return "foldgaz"
    if re.search(r"villamos|áramszámla|villamosenergia|\bpod\b", t) or "villamos" in n or "aram" in n:
        return "villamos_energia"
    return "ismeretlen"


# ---------------------------------------------------------------- közös fejadatok
def fejadatok(sz: str) -> dict:
    d: dict = {}
    m = _keres(r"(?:Számla sorszáma|Számlaszám|Számla száma|Bizonylatszám)\s*:?\s*([A-Za-z0-9][\w/\-.]*\d[\w/\-.]*)", sz)
    if m:
        d["szamlaszam"] = m.group(1)
    D = rf"(?:{DATUM}|{DATUM_SZOVEG})"
    m = _keres(rf"(?:(?:Elszámolási|Teljesítési|Számlázási|Fogyasztási)\s+)?időszak[a]?\s*:?\s*({D})\s*[–\-—]\s*({D})", sz)
    if m:
        d["idoszak_tol"], d["idoszak_ig"] = iso(m.group(1)), iso(m.group(2))
    m = _keres(rf"Nettó (?:összesen|érték összesen|végösszeg|összeg|érték)\s*(?:\(Ft\))?\s*:?\s*({SZAM})\s*(?:Ft)?(?:\s|$)", sz)
    if m:
        d["osszeg_ft"] = hu(m.group(1))
    else:
        m = _keres(rf"(?:Fizetendő bruttó|Bruttó összesen|Fizetendő összeg)\s*:?\s*({SZAM})", sz)
        if m:
            d["osszeg_ft"] = hu(m.group(1))
            d["megjegyzes"] = "osszeg_ft bruttó (nettó nincs a dokumentumon)"
    if re.search(r"helyesbítő|sztornó|módosító számla", sz, re.I):
        m = _keres(r"(?:Helyesbített|Eredeti|Módosított|Sztornózott) számla(?: sorszáma| száma)?\s*:?\s*"
                   r"([A-Za-z0-9][\w/\-.]*\d[\w/\-.]*)", sz)
        if m:
            d["helyesbitett_szamlaszam"] = m.group(1)
    if re.search(r"származási garancia|zöldáram|megújuló forrásból származ|zöld ?energia[- ]igazolás|"
                 r"guarantee of origin|100\s?%-?(?:ban|os)? megújuló", sz, re.I):
        d["megujulo_igazolt"] = True
    return d


NEM_FO_SOR = re.compile(r"^\s*(?:Eredeti|Különbözet|Eltérés|Helyesbítés oka|Indok)", re.I)


def _sor(sz: str, minta: str, kizar: Optional[re.Pattern] = None):
    """Az első sor, amelyre a minta illeszkedik: (match, sor-szöveg). `kizar`: ezek a sorok nem jöhetnek szóba."""
    for sor in sz.splitlines():
        if kizar is not None and kizar.search(sor):
            continue
        m = re.search(minta, sor, re.I)
        if m:
            return m, sor.strip()
    return None, None


def _mero(sz: str, egys_re: str) -> dict:
    d = {}
    a = _keres(rf"Nyitó mérőállás\s*:?\s*({SZAM})\s*{egys_re}", sz)
    z = _keres(rf"Záró mérőállás\s*:?\s*({SZAM})\s*{egys_re}", sz)
    if a and z:
        d["meroallas_nyito"], d["meroallas_zaro"] = hu(a.group(1)), hu(z.group(1))
    return d


# ---------------------------------------------------------------- számla -> 1 tétel
FO_CIMKE = {
    "villamos_energia": r"(?:Elszámolt fogyasztás|Hálózatból vételezett(?: energia)?|Vételezett (?:energia|mennyiség)|"
                        r"Fogyasztás összesen|Felhasznált energia|Elszámolt (?:villamos ?)?energia|Elszámolt mennyiség|"
                        r"Fogyasztott (?:mennyiség|energia)|Felhasznált mennyiség)",
    "foldgaz": r"(?:Elszámolt (?:energia|hőmennyiség|energiamennyiség|gázenergia|mennyiség)|Felhasznált energia|"
               r"Fogyasztott (?:energia|mennyiség))",
    "tavho": r"(?:Elszámolt hőmennyiség|Elszámolt hő|Hőfogyasztás|Felhasznált hőmennyiség|Hőmennyiség|"
             r"Elszámolt energia|Elszámolt mennyiség|Fogyasztott (?:hő)?mennyiség|Fogyasztás)",
    "viz": r"(?:Vízfogyasztás|Ivóvíz[- ]fogyasztás|Elfogyasztott víz|Vízmennyiség|Elszámolt vízmennyiség|"
           r"Fogyasztott (?:víz)?mennyiség)",
}
FO_EGYSEG = {"villamos_energia": r"(kWh|MWh)", "foldgaz": r"(kWh|MJ|GJ)", "tavho": r"(GJ|MJ|kWh|MWh)",
             "viz": r"(m³|m3)"}


def _mennyiseg_ertek(szam_s: str, egys_s: str) -> tuple[float, str, Optional[str]]:
    """MWh nincs a szerződés egységei között -> kWh (×1000), megjegyzéssel. Minden más változatlan."""
    v = hu(szam_s)
    if egys_s.lower() == "mwh":
        return v * 1000, "kWh", f"a dokumentumon {szam_s} MWh (a szerződés egységlistájában nincs MWh)"
    return v, egyseg(egys_s), None


def _cimke_ertek(sz: str, cimke: str, egys: str):
    """(szám-szöveg, egység, sor) a címkés sorból: 'Címke 10 870 kWh' vagy 'Címke (kWh): 10 870'."""
    m, sor = _sor(sz, cimke + rf"[^\d\n\-−(]*?:?\s*({SZAM})\s*{egys}(?![/\w])", NEM_FO_SOR)
    if m:
        return m.group(1), m.group(2), sor
    m, sor = _sor(sz, cimke + rf"\s*\(\s*{egys}\s*\)\s*:?\s*({SZAM})(?![\d/])", NEM_FO_SOR)
    if m:
        return m.group(2), m.group(1), sor
    return None


def szamla_tetel(tip: str, sz: str, rel: str, oldal_of) -> list[Tetel]:
    alap = fejadatok(sz)
    megj = [alap.pop("megjegyzes")] if "megjegyzes" in alap else []
    out: list[Tetel] = []

    def kesz(mennyiseg, egys, sor, **extra):
        d = dict(alap)
        m2 = list(megj)
        if extra.get("megjegyzes"):
            m2.append(extra.pop("megjegyzes"))
        extra.pop("megjegyzes", None)
        d.update(extra)
        return Tetel(tipus=tip, mennyiseg=mennyiseg, egyseg=egys,
                     forras=Forras(fajl=rel, oldal=oldal_of(sor), szoveg=sor),
                     megjegyzes="; ".join(m2) or None, **d)

    if tip in FO_CIMKE:
        # helyesbítő: "Helyes mennyiség 3 625 m³ / 34 508 kWh" / "Helyesbített mennyiség 28 082 kWh" – csak címke-sor
        # (sor eleji címke), a fő egység az energia (ha van), különben az első
        m, sor = _sor(sz, r"^\s*Helyes(?:bített)? (?:mennyiség|fogyasztás|elszámolás|elszámolt)\b(?!.*számla)")
        if m:
            parok = re.findall(rf"({SZAM})\s*{ENERGIA_EGYSEG}\b", sor) if m else []
            if parok:
                fo = next((p for p in parok if re.fullmatch(FO_EGYSEG[tip], p[1])), parok[-1])
                v, e, mj = _mennyiseg_ertek(*fo)

                def par_ertek(cimke):
                    mm, s2 = _sor(sz, cimke)
                    if not mm:
                        return None
                    for s, u in re.findall(rf"({SZAM})\s*{ENERGIA_EGYSEG}\b", s2):
                        if u == fo[1]:
                            return _mennyiseg_ertek(s, u)[0]
                    return None
                extra = {"tovabbi_mennyisegek": [Mennyiseg(mennyiseg=hu(s), egyseg=egyseg(u)) for s, u in parok
                                                 if (s, u) != fo and egyseg(u)],
                         "eredeti_mennyiseg": par_ertek(r"^\s*Eredeti(?:leg)? (?:elszámolt|számlázott|mennyiség)"),
                         "kulonbozet": par_ertek(r"^\s*(?:Különbözet|Eltérés)"), "megjegyzes": mj}
                if tip == "villamos_energia":
                    extra["alfajta"] = "halozat"
                out.append(kesz(v, e, sor, **extra))
                return out
        fo_ertek = _cimke_ertek(sz, FO_CIMKE[tip], FO_EGYSEG[tip])
        sor = fo_ertek[2] if fo_ertek else None
        extra: dict = {}
        if tip == "foldgaz":
            m3_cimke = r"(?:Elfogyasztott gázmennyiség|Gázmennyiség|Elszámolt gázmennyiség|Felhasznált gázmennyiség)"
            v3 = _cimke_ertek(sz, m3_cimke, r"(m³|m3)")
            ho = _keres(rf"(?:Elszámolási hőérték|Hőérték|Égéshő|Fűtőérték)\s*(?:\(MJ/N?m[³3]\))?\s*:?\s*({SZAM})\s*(?:MJ/N?m)?", sz)
            if ho:
                extra["hoertek_mj_m3"] = hu(ho.group(1))
            extra.update(_mero(sz, r"(?:m³|m3)"))
            if not fo_ertek and v3:  # csak m³ van (+ hőérték) -> m³ a fő mennyiség
                out.append(kesz(hu(v3[0]), "m3", v3[2], **extra))
                return out
            if v3:
                extra["tovabbi_mennyisegek"] = [Mennyiseg(mennyiseg=hu(v3[0]), egyseg="m3")]
        if not fo_ertek:
            return out
        v, e, mj = _mennyiseg_ertek(fo_ertek[0], fo_ertek[1])
        extra["megjegyzes"] = mj
        if tip == "villamos_energia":
            extra["alfajta"] = "halozat"
            extra.update(_mero(sz, r"kWh"))
        elif tip == "tavho":
            extra.update(_mero(sz, re.escape(fo_ertek[1])))
        elif tip == "viz":
            extra.update(_mero(sz, r"(?:m³|m3)"))
        out.append(kesz(v, e, sor, **extra))
        # villamos: betáplált / termelt napelemes mennyiség külön tételként (ha a számlán szerepel)
        if tip == "villamos_energia":
            for cimke, alf in ((r"(?:Hálózatba betáplált|Betáplált|Visszatáplált)(?: energia| mennyiség)?", "napelem_betaplalt"),
                               (r"(?:Megtermelt|Termelt) (?:energia|mennyiség)", "napelem_termelt")):
                mb, sb = _sor(sz, cimke + rf"[^\d\n]*?({SZAM})\s*(kWh|MWh)\b(?!/)")
                if mb:
                    vb, eb, mjb = _mennyiseg_ertek(mb.group(1), mb.group(2))
                    out.append(kesz(vb, eb, sb, alfajta=alf, megjegyzes=mjb, meroallas_nyito=None, meroallas_zaro=None))
        return out

    if tip == "pb_gaz":
        # "Targoncagáz palack 11,5 kg (töltetcsere) 23 db ..." -> db, palack_kg
        for sor in sz.splitlines():
            if re.search(r"kiszállít|bérleti|letét|szállítási díj|összesen", sor, re.I):
                continue
            if not re.search(r"palack|töltet", sor, re.I):
                continue
            mdb = re.search(rf"(?<![\d,])({SZAM})\s*(?:db|darab)\b", sor, re.I)
            mkg = re.search(rf"(?<![\d,])({SZAM})\s*kg\b", sor, re.I)
            if mdb and mkg and mdb.start() != mkg.start():
                out.append(kesz(hu(mdb.group(1)), "db", sor.strip(), alfajta="palack", palack_kg=hu(mkg.group(1))))
        if not out:
            for sor in sz.splitlines():
                mk = re.search(rf"(?:PB-gáz|PB gáz|propán|LPG|töltet)\D*?({SZAM})\s*(kg|liter|l)\b(?!/)", sor, re.I)
                if mk:
                    e = egyseg(mk.group(2))
                    out.append(kesz(hu(mk.group(1)), e, sor.strip(), alfajta="kg" if e == "kg" else "l"))
                    break
        return out

    if tip == "hulladek":
        # hulladékszámla / átvételi igazolás: soronként hulladékkód (EWC) + mennyiség (t / kg / db / m³)
        for sor in sz.splitlines():
            mk = re.search(r"\b(\d{2} ?\d{2} ?\d{2}\*?)(?!\d)", sor)
            mq = re.search(rf"({SZAM})\s*(tonna|t|kg|db|darab|m³|m3)\b(?!/)", sor)
            if mk and mq and mq.start() > mk.end():
                out.append(kesz(hu(mq.group(1)), egyseg(mq.group(2)), sor.strip(), termek=mk.group(1)))
        if not out:
            m, sor = _sor(sz, rf"(?:Átvett|Elszállított|Mennyiség|Hulladék)[^\d\n]*?({SZAM})\s*(tonna|t|kg|db|m³|m3)\b(?!/)")
            if m:
                out.append(kesz(hu(m.group(1)), egyseg(m.group(2)), sor))
        return out
    return out


# ---------------------------------------------------------------- üzemanyagkártya-kivonat
NUM = rf"\d{{1,3}}(?:{SP}\d{{3}})*(?:,\d+)?"
TRANZ = re.compile(
    rf"^(?P<d>{DATUM})\s+(?P<kut>.+?)\s+(?P<rsz>[A-Z]{{1,4}}(?:[- ][A-Z]{{1,2}})?[- ]?\d{{2,4}})\s+(?P<termek>.+?)\s+"
    rf"(?P<m>[-−]?{NUM})\s*(?P<e>l|L|liter|ltr|db|kg|m³|m3|alk\.?)\s+(?P<ar>{NUM})(?:\s*Ft/\w+)?\s+"
    rf"(?P<ossz>[-−]?{NUM})\s*(?:Ft)?$")

NEM_UZEMANYAG = re.compile(r"adblue|mosó|mosás|ablakmos|folyadék|motorolaj|kenőolaj|kávé|étel|ital|parkol|útdíj|"
                           r"matrica|izzó|ablaktörl|szendvics|fagyálló|hűtőfolyadék|bolt|shop", re.I)


def alfajta(termek: str) -> str:
    t = termek.lower()
    if NEM_UZEMANYAG.search(t):
        return "nem_uzemanyag"
    if re.search(r"gázolaj|gazolaj|diesel|dízel|dizel|gasoil|\bhvo|v-?power\s*d\b|power diesel", t):
        return "gazolaj"
    if re.search(r"benzin|\b9[58]\b|\b100\b|e10|e5\b|super|v-?power", t):
        return "benzin"
    if re.search(r"lpg|autógáz", t):
        return "lpg"
    return "nem_uzemanyag"


def tranz_tetel(m: re.Match, sor: str, rel: str, oldal: int, brutto: bool) -> Tetel:
    e = {"l": "l", "liter": "l", "ltr": "l", "kg": "kg", "m³": "m3", "m3": "m3"}.get(m.group("e").lower(), "db")
    d = iso(m.group("d"))
    return Tetel(tipus="uzemanyag", alfajta=alfajta(m.group("termek")), termek=m.group("termek").strip(),
                 mennyiseg=hu(m.group("m")), egyseg=e, datum=d, idoszak_tol=d, idoszak_ig=d,
                 rendszam=m.group("rsz").replace(" ", "-"), osszeg_ft=hu(m.group("ossz")),
                 megjegyzes="osszeg_ft bruttó (a kivonaton csak bruttó van)" if brutto else None,
                 forras=Forras(fajl=rel, oldal=oldal, szoveg=sor))


def kivonat_brutto(szoveg: str) -> bool:
    return bool(re.search(r"\(br\.?\)|bruttó", szoveg, re.I))


def kivonat_tetelek(oldalak: list[str], rel: str, sorok_x: Optional[list] = None) -> list[Tetel]:
    """Tranzakciónként 1 tétel. `sorok_x` (PDF-ből): oldalanként [(sor, x0)] és a Termék-oszlop x-e – ezzel a két
    sorba tört terméknév ("Autómosó – prémium" + "program") folytatását a termékhez fűzzük."""
    if sorok_x:
        out = []
        brutto = kivonat_brutto("\n".join(oldalak))
        mk = _keres(r"(?:Kivonat száma|Kivonatszám|Számla sorszáma)\s*:?\s*([A-Z0-9][\w/\-.]*)", "\n".join(oldalak))
        for i, (sorok, x_term, x_menny) in enumerate(sorok_x, start=1):
            elozo = None
            for sor, x0 in sorok:
                s_ = sor.strip()
                m = TRANZ.match(s_)
                if m:
                    elozo = tranz_tetel(m, s_, rel, i, brutto)
                    elozo.szamlaszam = mk.group(1) if mk else None
                    out.append(elozo)
                    continue
                if (elozo is not None and x_term is not None and x_term - 3 <= x0 < (x_menny or 1e9) - 3
                        and len(s_) < 40 and not re.search(r"\d{4}\.|FIKTÍV|oldal|végösszeg", s_, re.I)):
                    elozo.termek = f"{elozo.termek} {s_}"
                    elozo.alfajta = alfajta(elozo.termek)
                    elozo.forras.szoveg = f"{elozo.forras.szoveg} {s_}"
                elif x0 < (x_term or 0) - 3 and elozo is not None and len(s_) < 40:
                    continue  # kútnév folytatása – nem tétel-adat
                else:
                    elozo = None
        return out
    brutto = kivonat_brutto("\n".join(oldalak))
    mk = _keres(r"(?:Kivonat száma|Kivonatszám|Számla sorszáma)\s*:?\s*([A-Z0-9][\w/\-.]*)", "\n".join(oldalak))
    out = []
    for i, txt in enumerate(oldalak, start=1):
        for sor in txt.splitlines():
            s = sor.strip()
            m = TRANZ.match(s)
            if m:
                t = tranz_tetel(m, s, rel, i, brutto)
                t.szamlaszam = mk.group(1) if mk else None
                out.append(t)
    return out


# ---------------------------------------------------------------- belépési pontok
def szoveg_tetelek(oldalak: list[str], rel: str, sorok_x: Optional[list] = None) -> tuple[list[Tetel], str]:
    """Oldalankénti szöveg -> (tételek, dokumentumtípus). PDF-szöveg és OCR-szöveg is."""
    sz = "\n".join(oldalak)
    tip = doc_tipus(rel, sz)
    if tip == "kivonat":
        return kivonat_tetelek(oldalak, rel, sorok_x), tip
    if tip == "ismeretlen":
        return [], tip

    def oldal_of(sor: Optional[str]) -> int:
        if sor:
            for i, o in enumerate(oldalak, start=1):
                if sor in o:
                    return i
        return 1
    return szamla_tetel(tip, sz, rel, oldal_of), tip


LABLEC = re.compile(r"FIKTÍV MINTAADAT.*|\d+\.\s*oldal\s*$", re.I)


def _erdemi_szoveg(o: str) -> str:
    """Az oldal szövege a FIKTÍV fej-/lábléc és az oldalszám nélkül (ebből döntjük el, kell-e OCR)."""
    return "\n".join(LABLEC.sub("", sor).strip() for sor in o.splitlines()).strip()


def _sorok_x(pg) -> tuple:
    """[(sor, x0)], a Termék és a Menny. oszlopfejléc x-e (a tört sorok hozzárendeléséhez)."""
    try:
        sorok = [(l["text"], l["x0"]) for l in pg.extract_text_lines()]
        szavak = pg.extract_words()
    except Exception:  # noqa: BLE001
        return [], None, None
    xt = next((w["x0"] for w in szavak if w["text"].lower().startswith("termék")), None)
    xm = next((w["x0"] for w in szavak if w["text"].lower().startswith("menny")), None)
    return sorok, xt, xm


def pdf_tetelek(ut: Path, rel: str) -> tuple[list[Tetel], bool]:
    """PDF -> (tételek, szkennelt?). Oldalanként dönt: ahol nincs érdemi szövegréteg, ott OCR (ocr.py)."""
    import pdfplumber
    with pdfplumber.open(ut) as pdf:
        oldalak = [(pg.extract_text() or "") for pg in pdf.pages]
        ures = [i for i, o in enumerate(oldalak) if len(_erdemi_szoveg(o)) < 30]
        if not ures:
            sorok_x = [_sorok_x(pg) for pg in pdf.pages]
            tetelek, _ = szoveg_tetelek(oldalak, rel, sorok_x if all(x[1] for x in sorok_x) else None)
            return tetelek, False
        kepek = {i: pdf.pages[i].to_image(resolution=300).original for i in ures}
    from . import ocr
    if len(ures) == len(oldalak):  # teljesen szkennelt PDF: a táblázat-felismerő OCR is szóba jöhet
        return ocr.kepek_tetelek([kepek[i] for i in ures], rel), True
    # vegyes PDF: a szöveg nélküli oldalak OCR-szövege a közös parszeren megy át, azok tételei szkennelt jelölést kapnak
    for i in ures:
        oldalak[i] = ocr.kep_szoveg(kepek[i])
    tetelek, _ = szoveg_tetelek(oldalak, rel)
    for t in tetelek:
        if (t.forras.oldal or 1) - 1 in ures:
            t.szkennelt = True
            t.ocr_bizonyossag = 0.6
            t.megjegyzes = "; ".join(x for x in (t.megjegyzes, "OCR-ral olvasott oldal – kézi ellenőrzés javasolt") if x)
    return tetelek, True
