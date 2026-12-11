"""Dokumentumtípus-osztályozás TARTALOM alapján, súlyozott bizonyítékokkal.

API:
  tipus(dok, targyev=2025) -> villamos_energia | foldgaz | tavho | viz | pb_gaz | uzemanyag_kivonat |
                              hulladek | egyeb | ismeretlen
  tipusok(dok) -> list[str]        minden típus, amelyre erős bizonyíték van (pl. rezsi-továbbszámlázás: villany + víz)
  helyesbito(dok) -> bool          helyesbítő / sztornó / módosító számla
  csak_csatorna(dok) -> bool       víz típusú, de csak csatorna/szennyvíz-szolgáltatás (nincs ivóvíz-mennyiség)
  szamlaszam(dok) -> str | None
  helyesbitett_szamlaszam(dok) -> str | None
  targyeven_kivul(dok, targyev) -> bool   az elszámolási időszak / kelte teljesen a tárgyéven kívül esik
  osztalyoz(dok, targyev=2025) -> Dokumentum   kitölti dok.tipus, dok.helyesbito; "csak_csatorna" megjegyzés az 1. oldalon

Elvek:
- A VEVŐ (ügyfél) sorai nem számítanak bizonyítéknak: "Újraélet Hulladékfeldolgozó Kft." villanyszámlája villany.
  Cégformát (Kft., Zrt., Bt., …) tartalmazó sorok kulcsszavai csak kis súllyal számítanak.
- Mértékegységek + kulcsszavak + táblafejlécek súlyozva; a mappa-útvonal csak gyenge tipp (döntetlen-törő).
- OCR-zaj: ékezet-független normalizálás, OCR-tévesztések (0/o, 1/l/i, rn/m) kiegyenlítése, fuzzy szóegyezés.
- Zajfájl (ajánlat, levél, szerződés, prospektus) és tárgyéven kívüli dokumentum -> egyeb.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Optional

from .alap import Dokumentum

TIPUSOK = ("villamos_energia", "foldgaz", "tavho", "viz", "pb_gaz", "uzemanyag_kivonat", "hulladek")


# ---------------------------------------------------------------- normalizálás
def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    s = s.replace("³", "3").replace("²", "2").replace("–", "-").replace("—", "-").replace("õ", "o").replace("û", "u")
    return s


def _ocr_kiegyenlit(tok: str) -> str:
    """Betűs tokenen belül a tipikus OCR-tévesztések egységesítése (csak fuzzy szóegyezéshez)."""
    if not re.search(r"[a-z]", tok):
        return tok
    tok = tok.replace("rn", "m").replace("0", "o").replace("1", "l").replace("|", "l").replace("!", "l")
    tok = tok.replace("5", "s").replace("ii", "u")
    return tok


def _lev(a: str, b: str, maxd: int) -> int:
    if abs(len(a) - len(b)) > maxd:
        return maxd + 1
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        best = cur[0]
        for j, cb in enumerate(b, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb))
            best = min(best, cur[j])
        if best > maxd:
            return maxd + 1
        prev = cur
    return prev[-1]


# ---------------------------------------------------------------- bizonyítékok
# (regex a normalizált sorra, típus, súly). A regexek ékezet nélküliek.
KULCS: list[tuple[str, str, float]] = [
    # villany
    (r"villamos\s*-?\s*energi|villamosenergi|villanyszamla|aramszamla|\barams?zolgaltat", "villamos_energia", 4),
    (r"\bpod\b|pod\s*azonosit|\bhu0{2,}\d", "villamos_energia", 3),
    (r"hatasos\s*energia|meddo\s*energia|kvarh|\bkvar\b|wattos", "villamos_energia", 3),
    (r"electricity|active energy|\bpower\b", "villamos_energia", 2),
    (r"aramvalto|zoldaram|szarmazasi\s*garancia|\bkat\b|napelem", "villamos_energia", 1.5),
    (r"\bvillany", "villamos_energia", 2),
    # földgáz
    (r"foldgaz|gazszolgaltat|gazszamla|gaz\s*energiadij|\bgazmero|natural gas", "foldgaz", 4),
    (r"hoertek|futoertek|\bmj\s*/\s*m3|\bgnm3|korrekcios\s*tenyezo|\bgazev|egyetemes\s*gaz", "foldgaz", 3),
    (r"\bmj\b", "foldgaz", 1.5),
    # távhő
    (r"tavho|tavfutes|hoszolgaltat|hoszolgaltato|futesi\s*dij|\bhmv\b|melegviz|hokozpont|homennyiseg|"
     r"\bhodij|district heating|hofogyaszt|homero", "tavho", 4),
    (r"\bgj\b", "tavho", 1.5),
    # víz
    (r"ivoviz|vizfogyaszt|viziközmu|vizikozmu|vizmu\b|vizmuvek|vizszolgaltat|vizdij|vizmero|viz-\s*es\s*csatorna|"
     r"viz\s*es\s*csatorna|vizhasznal", "viz", 4),
    (r"csatorna|szennyviz|szennyvizelvezet|csatornamu", "viz", 3),
    (r"\bwater\b|sewage", "viz", 2),
    # PB-gáz
    (r"\bpb\s*-?\s*gaz|propan|butan|gazpalack|palackcsere|palackos|targoncagaz|\bpb\b|lpg|autogaz", "pb_gaz", 4),
    (r"palack|tartaly(toltes)?|toltettomeg|toltet", "pb_gaz", 2),
    # üzemanyag-kivonat
    (r"uzemanyag\s*-?\s*kartya|uzemanyagkartya|kartyakivonat|tranzakcios\s*kivonat|fuel\s*card|tankolas|"
     r"toltoallomas|kutnev|kutallomas", "uzemanyag_kivonat", 4),
    (r"rendszam|benzin|gazolaj|diesel|dizel|adblue|\b95\s*-?\s*os\b|\bes95|\btank|\bkut\b", "uzemanyag_kivonat", 2),
    (r"kivonat|tranzakcio|transaction|statement", "uzemanyag_kivonat", 1.5),
    # hulladék
    (r"hulladek|\bewc\b|\bhak\b|hak\s*-?\s*kod|kozszolgaltat.*hulladek|waste|veszelyes\s*hulladek|"
     r"atveteli\s*igazolas|szallitojegy|kommunalis|szelektiv", "hulladek", 4),
]
KULCS_RE = [(re.compile(r), t, w) for r, t, w in KULCS]

# fuzzy (OCR-zajos) kulcsszavak: egyetlen szó, ékezet nélkül
FUZZY: list[tuple[str, str, float]] = [
    ("villamosenergia", "villamos_energia", 3), ("villamos", "villamos_energia", 3), ("kvarh", "villamos_energia", 2),
    ("foldgaz", "foldgaz", 3), ("gazszolgaltato", "foldgaz", 3), ("hoertek", "foldgaz", 2.5), ("futoertek", "foldgaz", 2.5),
    ("tavho", "tavho", 3), ("tavhoszolgaltato", "tavho", 3), ("hoszolgaltato", "tavho", 3), ("tavfutes", "tavho", 3),
    ("ivoviz", "viz", 3), ("vizfogyasztas", "viz", 3), ("csatornahasznalati", "viz", 2.5), ("szennyviz", "viz", 2.5),
    ("propan", "pb_gaz", 3), ("gazpalack", "pb_gaz", 3), ("palackcsere", "pb_gaz", 3),
    ("uzemanyagkartya", "uzemanyag_kivonat", 3), ("tranzakcio", "uzemanyag_kivonat", 1.5),
    ("rendszam", "uzemanyag_kivonat", 2), ("gazolaj", "uzemanyag_kivonat", 2),
    ("hulladek", "hulladek", 3),
]

# mértékegységek a normalizált sorban: (regex, {típus: súly})
EGYSEG = [
    (re.compile(r"(?<![a-z])kwh\b"), {"villamos_energia": 1.0, "foldgaz": 0.4, "tavho": 0.2}),
    (re.compile(r"(?<![a-z])mwh\b"), {"villamos_energia": 1.0, "tavho": 0.8, "foldgaz": 0.3}),
    (re.compile(r"(?<![a-z])gj\b"), {"tavho": 0.8, "foldgaz": 0.5}),
    (re.compile(r"(?<![a-z])mj\b"), {"foldgaz": 1.2}),
    (re.compile(r"(?<![a-z])(m3|m\^3|nm3|gnm3|kbm)\b"), {"viz": 0.8, "foldgaz": 0.8}),
    (re.compile(r"\d\s*(l|liter|ltr)\b|\bliter\b|\(l\)|ft\s*/\s*l\b"), {"uzemanyag_kivonat": 1.0, "pb_gaz": 0.3}),
    (re.compile(r"\d\s*kg\b|\bkg\b"), {"pb_gaz": 0.6, "hulladek": 0.6}),
    (re.compile(r"\d\s+t\b|\btonna\b"), {"hulladek": 0.4}),
    (re.compile(r"\bdb\b"), {"pb_gaz": 0.2}),
]
RENDSZAM = re.compile(r"\b([a-z]{3}\s?-?\s?\d{3}|[a-z]{2}\s?-?\s?[a-z]{2}\s?-?\s?\d{3})\b")

CEGFORMA = re.compile(r"\b(kft|zrt|nyrt|bt|kkt|nonprofit|kht|ev\.|e\.v\.)\b\.?")
VEVO_CIMKE = re.compile(r"^\s*(vevo|ugyfel|felhasznalo|fogyaszto|megrendelo|vasarlo|customer|buyer|bill to|"
                        r"cimzett|szamlazasi\s*cim|ertesitesi\s*cim|partner|kartyabirtokos|ceg\s*neve|elofizeto)\b")

ZAJ_CIM_RE = re.compile(r"^\W*(arajanlat|ajanlat|ajanlatkeres|ajanlatunk|szerzodes(?!\s*(szama|azonosito|sz\b|kod))|"
                        r"keretszerzodes|szerzodesmodositas|prospektus|brosura|termekismerteto|katalogus|hirlevel|"
                        r"tisztelt|kedves|meghivo|felmondas|szandeknyilatkozat|offer|quotation|"
                        r"contract(?!\s*(no|number|id))|brochure|newsletter|dear)\b")
SZAMLA_CIM_RE = re.compile(r"szamla\b(?!\s*(sorszama|szama|kelte))|kivonat|invoice|statement|szallitolevel|"
                           r"atveteli\s*igazolas")
SZAMLA_JEL_RE = re.compile(r"szamla\s*(sorszama|szama)|szamlaszam|invoice\s*(no|number)|fizetendo|"
                           r"kivonat|elszamolt|elszamolasi\s*idoszak|szallitolevel")
UDVOZLES_RE = re.compile(r"^\W*(tisztelt|kedves|dear)\b")


def _sorok(dok: Dokumentum) -> list[str]:
    out: list[str] = []
    for o in dok.oldalak:
        try:
            out.extend(s.szoveg for s in o.sorok())
        except Exception:
            continue
    return out


def _vevo_sorok(nsorok: list[str]) -> set[int]:
    """A vevő/ügyfél blokk sorainak indexei (cimke-sor + a következő 1-2 sor, ha cím/név jellegű)."""
    ki: set[int] = set()
    for i, s in enumerate(nsorok):
        if VEVO_CIMKE.search(s):
            ki.add(i)
            for j in (i + 1, i + 2):
                if j < len(nsorok) and (CEGFORMA.search(nsorok[j]) or re.match(r"^\s*\d{4}\s+\w", nsorok[j])):
                    ki.add(j)
    return ki


def _fuzzy_tokenek(ns: str) -> list[str]:
    return [_ocr_kiegyenlit(t) for t in re.findall(r"[a-z0-9|!]{5,}", ns)]


def pontok(dok: Dokumentum) -> dict[str, float]:
    """Típusonkénti bizonyíték-pontszám (diagnosztikához is)."""
    return _pontok(dok)[0]


def _pontok(dok: Dokumentum) -> tuple[dict[str, float], dict[str, float]]:
    """(összpontszám, ebből kulcsszó/szerkezet-alapú pontszám) típusonként."""
    sorok = _sorok(dok)
    nsorok = [_norm(s) for s in sorok]
    vevo = _vevo_sorok(nsorok)
    p = {t: 0.0 for t in TIPUSOK}
    kulcs = {t: 0.0 for t in TIPUSOK}
    rendszam_sor = 0
    liter_sor = 0
    for i, ns in enumerate(nsorok):
        if i in vevo:
            continue
        suly = 0.25 if CEGFORMA.search(ns) else 1.0
        # dokumentumcím (az első sorok egyike, "számla"/"kivonat" szóval): a legerősebb bizonyíték
        if i < 12 and suly == 1.0 and re.search(r"szamla|kivonat|invoice|statement|igazolas", ns) and len(ns) < 70:
            suly = 2.5
        tranz_sor = bool(RENDSZAM.search(ns) and re.search(r"\d+[,.]\d", ns))
        talalt: set[str] = set()
        for rx, t, w in KULCS_RE:
            if tranz_sor and t == "pb_gaz":   # LPG/autógáz tankolás a kivonaton nem PB-gáz számla
                continue
            n = len(rx.findall(ns))
            if n:
                p[t] += suly * w * min(n, 2)
                kulcs[t] += suly * w * min(n, 2)
                talalt.add(t)
        if not talalt:  # OCR-zajos sor: fuzzy szóegyezés
            for tok in _fuzzy_tokenek(ns):
                for kw, t, w in FUZZY:
                    if t in talalt:
                        continue
                    if tok[:2] != kw[:2]:
                        continue
                    maxd = 1 if len(kw) < 10 else 2
                    cel = tok[:len(kw) + 2] if len(tok) > len(kw) + 2 else tok
                    if abs(len(cel) - len(kw)) <= maxd + 2 and (
                            _lev(cel[:len(kw)], kw, maxd) <= maxd or _lev(cel, kw, maxd) <= maxd):
                        p[t] += suly * w * 0.8
                        kulcs[t] += suly * w * 0.8
                        talalt.add(t)
        for rx, sulyok in EGYSEG:
            n = len(rx.findall(ns))
            if n:
                for t, w in sulyok.items():
                    p[t] += w * min(n, 3) * 0.8
        if tranz_sor:
            rendszam_sor += 1
        if re.search(r"\d\s*(l|liter)\b", ns) or (re.search(r"\b\d{1,3}[,.]\d{1,3}\b", ns) and "ft/l" in ns):
            liter_sor += 1
    # sok rendszám+számos sor = tranzakciós tábla
    if rendszam_sor >= 2:
        p["uzemanyag_kivonat"] += 2.0 * min(rendszam_sor, 10)
        kulcs["uzemanyag_kivonat"] += 2.0 * min(rendszam_sor, 10)
    if liter_sor >= 3:
        p["uzemanyag_kivonat"] += 1.0 * min(liter_sor, 10)
    # m³ + hőérték/MJ együtt = földgáz; m³ csatorna/ivóvíz nélkül inkább gáz
    teljes = " ".join(nsorok)
    if re.search(r"hoertek|futoertek|mj\s*/\s*m3", teljes):
        p["foldgaz"] += 3
        kulcs["foldgaz"] += 3
    # útvonal: gyenge tipp
    for t in _utvonal_tipusok(dok):
            p[t] += 1.5
            kulcs[t] += 1.5
    return p, kulcs


_UT_MINTAK = (("villamos_energia", r"villamos|villany|(^|[/_ \-])aram"),
              ("foldgaz", r"foldgaz|(?<!pb[_\- ])gaz(?!olaj)"), ("tavho", r"tavho|tavfutes"),
              ("viz", r"(^|[/_ ])viz"), ("pb_gaz", r"pb_gaz|pb-gaz|propan"),
              ("uzemanyag_kivonat", r"uzemanyag|kivonat|tankol"), ("hulladek", r"hulladek"))


def _utvonal_tipusok(dok: Dokumentum) -> list[str]:
    ut = _norm(dok.fajl or "")
    return [t for t, minta in _UT_MINTAK if re.search(minta, ut)]


def _zajfajl(dok: Dokumentum) -> bool:
    """Ajánlat / levél / szerződés / prospektus. Csak akkor zaj, ha a CÍM-jellegű fejlécsor zaj-szóval kezdődik
    (és nincs számla/kivonat címsor), vagy a fájlnév zaj-szó és a szövegben semmi számla-jel nincs.
    Egy számla fejlécében álló "Szerződés száma" / "Tisztelt Ügyfelünk" önmagában nem teszi zajjá."""
    sorok = [_norm(s) for s in _sorok(dok)]
    fej = sorok[:12]
    teljes = " ".join(sorok)
    szamla_jel = bool(SZAMLA_JEL_RE.search(teljes))
    cim_zaj = any(ZAJ_CIM_RE.match(s) for s in fej)
    szamla_cim = any(len(s) < 70 and SZAMLA_CIM_RE.search(s) for s in fej)
    if cim_zaj and not szamla_cim:
        # puszta megszólítás ("Tisztelt Ügyfelünk!") egy számla elején is lehet: csak számla-jel nélkül zaj
        csak_udvozles = all(UDVOZLES_RE.match(s) for s in fej if ZAJ_CIM_RE.match(s))
        if not (csak_udvozles and szamla_jel):
            return True
    ut = _norm(dok.fajl or "")
    if re.search(r"ajanlat|(^|[/_ \-])levele?([/_ .\-]|$)|szerzodes|prospekt|brosur|katalog|hirlevel|offer|contract", ut):
        return not szamla_jel
    return False


# ---------------------------------------------------------------- dátum / tárgyév
_DAT = re.compile(r"\b(20\d{2})\s*[.\-/]\s*(\d{1,2})\s*[.\-/]\s*(\d{1,2})\b")


def _idoszak(dok: Dokumentum) -> Optional[tuple[str, str]]:
    for s in _sorok(dok):
        ns = _norm(s)
        if re.search(r"idoszak|period|tol\s*-?\s*ig|fogyasztasi\s*ido|elszamolasi", ns):
            d = _DAT.findall(ns)
            if len(d) >= 2:
                a = "%s-%02d-%02d" % (d[0][0], int(d[0][1]), int(d[0][2]))
                b = "%s-%02d-%02d" % (d[1][0], int(d[1][1]), int(d[1][2]))
                return (a, b)
    return None


def targyeven_kivul(dok: Dokumentum, targyev: int) -> bool:
    """Igaz, ha az elszámolási időszak (vagy annak hiányában a dokumentum összes dátuma) teljesen a tárgyéven kívül van."""
    ids = _idoszak(dok)
    if ids:
        return not (ids[0][:4] <= str(targyev) <= ids[1][:4])
    evek = [int(e) for e, _, _ in _DAT.findall(_norm(dok.szoveg))]
    if not evek:
        return False
    return all(e != targyev for e in evek) and len(evek) >= 2


# ---------------------------------------------------------------- fő API
_MENNY_EGYSEG = {
    "villamos_energia": r"\b(kwh|mwh)\b",
    "foldgaz": r"\b(m3|nm3|gnm3|mj|kwh|gj|mwh)\b",
    "tavho": r"\b(gj|mwh|kwh)\b",
    "viz": r"\bm3\b",
    "pb_gaz": r"\b(kg|l|liter|db)\b",
    "uzemanyag_kivonat": r"\b(l|liter)\b",
    "hulladek": r"\b(kg|t|tonna)\b",
}


def tipusok(dok: Dokumentum) -> list[str]:
    """Minden típus, amelyhez van MENNYISÉGI sor (a típus kulcsszava + szám + illő mértékegység ugyanabban a sorban),
    pontszám szerint csökkenő sorrendben; ha nincs ilyen, [tipus(dok)] (ha az nem ismeretlen/egyeb)."""
    p = pontok(dok)
    nsorok = [_norm(s) for s in _sorok(dok)]
    vevo = _vevo_sorok(nsorok)
    talalt: set[str] = set()
    for i, ns in enumerate(nsorok):
        if i in vevo or not re.search(r"\d", ns):
            continue
        for rx, t, _w in KULCS_RE:
            if t not in talalt and rx.search(ns) and re.search(_MENNY_EGYSEG[t], ns):
                talalt.add(t)
    if talalt:
        return sorted(talalt, key=lambda t: -p[t])
    t = tipus(dok, targyev=None)
    return [t] if t in TIPUSOK else []


def tipus(dok: Dokumentum, targyev: Optional[int] = 2025) -> str:
    if not dok.oldalak or not any(o.szavak for o in dok.oldalak):
        return "ismeretlen"
    if _zajfajl(dok):
        return "egyeb"
    p, kw = _pontok(dok)
    rang = sorted(p.items(), key=lambda kv: -kv[1])
    t, v = rang[0]
    # csak mértékegység-találat (pl. OCR-szemétben "00 t", "kg") nem elég: kell kulcsszó/szerkezet/útvonal-jel is
    if kw[t] < 1.0:
        return "ismeretlen"
    # gyenge tartalmi bizonyíték, ami ellentmond a mappának (tipikusan OCR-szemét): inkább hangosan ismeretlen
    ut_t = _utvonal_tipusok(dok)
    if ut_t and t not in ut_t and v < 10:
        return "ismeretlen"
    masodik = rang[1][1] if len(rang) > 1 else 0.0
    # gyenge bizonyíték (rossz OCR): csak egyértelmű előnnyel döntünk, különben hangosan ismeretlen
    if v < 4 and not (v >= 1.5 and v - masodik >= 1.0):
        return "ismeretlen"
    if targyev and targyeven_kivul(dok, targyev):
        return "egyeb"
    return t


def csak_csatorna(dok: Dokumentum) -> bool:
    """Víz-típusú számla, amelyen csak csatorna/szennyvíz-szolgáltatás van (ivóvíz-mennyiség nincs).
    Konzervatív: bármilyen ivóvíz-jel (ivóvíz, vízdíj, vízfogyasztás, vízszámla, víziközmű, "víz- és csatorna")
    a szennyvíz-kontextuson kívül -> False."""
    van_csatorna = False
    for s in _sorok(dok):
        ns = _norm(s)
        if re.search(r"viz\s*-?\s*es\s*-?\s*csat|ivoviz|vizszamla|vizikozmu|vizmu\b|vizmuvek", ns):
            return False
        if re.search(r"csatorna|csatoma|szennyviz", ns):
            van_csatorna = True
            continue
        if re.search(r"vizdij|vizfogyaszt|vizszolgaltatas|viz\s*hasznalati|vizhasznalati|vizmero|\bviz\b|\bviz-", ns):
            return False
    return van_csatorna


_HELYESB_RE = re.compile(r"(helyesbito|sztorno|storno|modosito|helyesbit[oö]?)\s*-?\s*szamla|helyesbitett\s*szamla|"
                         r"eredeti\s*szamla\s*(sorszama|szama)|credit\s*note|corrective\s*invoice|"
                         r"(helyesbitett|sztornozott|modositott)\s*(szamla)?\s*(sorszama|szama)|"
                         r"^\s*(helyesbito|sztorno|helyesbites)\s*$|szamlahelyesbites")


def helyesbito(dok: Dokumentum) -> bool:
    sorok = _sorok(dok)
    for i, s in enumerate(sorok):
        ns = _norm(s)
        if not _HELYESB_RE.search(ns):
            continue
        # fejléc-zóna vagy rövid címsor: döntő; lejjebb (lábléc: "helyesbítő számlát kérhet…") csak hivatkozás-címke
        # azonosítóval együtt számít
        if i < 25 or len(ns) < 60:
            return True
        m = _HSZ_CIMKE.search(ns)
        if m and re.search(r"[a-z0-9][a-z0-9/\-.]*\d", ns[m.end():]):
            return True
    # OCR-zaj: fuzzy "helyesbítő ... számla" egy rövid, cím-jellegű sorban (nem tranzakciós sor)
    for s in sorok[:20]:
        ns = _norm(s)
        if len(ns) > 60 or RENDSZAM.search(ns):
            continue
        tok = _fuzzy_tokenek(ns)
        h = any(_lev(t[:10], "helyesbito", 2) <= 2 or _lev(t[:8], "sztorno", 1) <= 1 for t in tok)
        sz = any(_lev(t[:6], "szamla", 2) <= 2 for t in tok) or any(_lev(t, "szamla", 2) <= 2 for t in tok)
        if h and sz:
            return True
    return False


_AZON = r"([A-Za-z0-9][A-Za-z0-9/\-.]*\d[A-Za-z0-9/\-.]*)"
_SZSZ_CIMKE = re.compile(r"(szamla\s*sorszama|szamlaszam|szamla\s*szama|bizonylatszam|bizonylat\s*szama|"
                         r"invoice\s*(no|number|nr)|kivonat\s*(sorszama|szama)|sorszam)\s*[:.#]?\s*", re.I)
_HSZ_CIMKE = re.compile(r"\b((helyesbitett|eredeti|modositott|sztornozott|hivatkozott|helyesbitendo)\s+szamla"
                        r"(\s*(sorszama|szama))?|eredetileg\s+kiallitott\s+(szamla|bizonylat)(\s*(sorszama|szama))?|"
                        r"eredeti\s+bizonylat(\s*(sorszama|szama))?|helyesbitessel\s+erintett\s+szamla(\s*(sorszama|szama))?|"
                        r"(original|corrected)\s+invoice(\s*(no|number))?)\s*[:.#]?\s*", re.I)


def _cimke_ertek(dok: Dokumentum, cimke: re.Pattern, kizar: Optional[re.Pattern] = None) -> Optional[str]:
    for s in _sorok(dok):
        ns = _norm(s)
        if kizar is not None and kizar.search(ns):
            continue
        m = cimke.search(ns)
        if not m:
            continue
        # az eredeti (nem normalizált) szövegből vesszük az azonosítót: ugyanannyi karakter előtte
        eredeti = unicodedata.normalize("NFKD", s)
        eredeti = "".join(c for c in eredeti if not unicodedata.combining(c))
        maradek = eredeti[m.end():] if len(eredeti) == len(ns) else s[m.end():]
        for m2 in re.finditer(_AZON, maradek):
            az = m2.group(1).rstrip(".")
            # azonosító: legalább 5 karakter és betű vagy elválasztó is van benne (nem puszta mennyiség)
            if len(az) >= 5 and re.search(r"[A-Za-z/\-]", az) and not re.fullmatch(r"\d{4}[.\-]\d{1,2}[.\-]\d{1,2}", az):
                return az
    return None


def szamlaszam(dok: Dokumentum) -> Optional[str]:
    return _cimke_ertek(dok, _SZSZ_CIMKE,
                        kizar=re.compile(r"\b(helyesbitett|eredeti|eredetileg|modositott|sztornozott|hivatkozott|"
                                         r"original|corrected|erintett)\b"))


def helyesbitett_szamlaszam(dok: Dokumentum) -> Optional[str]:
    if not helyesbito(dok):
        return None
    return _cimke_ertek(dok, _HSZ_CIMKE)


def osztalyoz(dok: Dokumentum, targyev: Optional[int] = 2025) -> Dokumentum:
    dok.tipus = tipus(dok, targyev)
    dok.helyesbito = helyesbito(dok)
    if dok.tipus == "viz" and csak_csatorna(dok) and dok.oldalak:
        if "csak_csatorna" not in dok.oldalak[0].megjegyzesek:
            dok.oldalak[0].megjegyzesek.append("csak_csatorna")
    return dok
