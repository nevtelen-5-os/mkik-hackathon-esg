"""Szkennelt dokumentumok (Tesseract, magyar nyelv: `hun`). B szerep. Helyben fut, adat nem hagyja el a gépet.

Tesseract: a pytesseract-et használja, ha telepítve van, különben közvetlenül a `tesseract` binárist (subprocess).

Táblázatos kivonat (üzemanyagkártya) – soronkénti, ellenőrzött olvasás:
1) ferdeség-korrekció (vízszintes vetület szórásának maximuma),
2) a szövegsorok sávjai a szám-oszlopok vetületéből, oszlophatárok a fejlécből (Menny. / Egységár / Összeg),
3) cellánként OCR (nagyítás, számjegy-szűrő), több előfeldolgozással,
4) egy sor akkor ELLENŐRZÖTT, ha mennyiség × egységár = összeg (±1 Ft). Ha nem stimmel: az OCR-ral olvasott
   mennyiség megy át alacsony bizonyossággal + megjegyzés (a beolvas() figyelmeztetést ad) – számot nem találunk ki.
"""
from __future__ import annotations

import csv
import io
import os
import re
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Optional

from ..models import Forras, Tetel
from . import pdf as pdfx

NAGYITAS = 3
BIZTOS = 0.95        # ellenőrzött sor (q × p = összeg), felismert termék
KOZEPES = 0.7        # ellenőrzött szám, bizonytalan termék/dátum
ALACSONY = 0.3       # a soronkénti ellenőrzés nem stimmel
ALACSONY_HATAR = 0.5  # ez alatt figyelmeztetés
_CACHE: dict = {}
VEGOSSZEG: dict[str, float] = {}  # szkennelt kivonat-oldal -> az oldalon olvasott végösszeg (Ft)
TUR = 3.0  # Ft: a kivonaton az összeg a kerekítetlen egységárral számolt (±2 Ft eltérés is előfordul)
AR_MIN, AR_MAX = 100.0, 5000.0  # kivonat egységár (Ft/l, Ft/db) – ez kiszűri a „levágott számjegyű” álmegoldásokat


# ---------------------------------------------------------------- tesseract-réteg
def _pytesseract():
    try:
        import pytesseract
        pytesseract.get_tesseract_version()
        return pytesseract
    except Exception:  # noqa: BLE001
        return None


def tesseract_elerheto() -> bool:
    return _pytesseract() is not None or shutil.which("tesseract") is not None


def _tess(img, args: list[str], kimenet: str = "txt", lang: str = "hun") -> str:
    """Tesseract futtatása egy PIL-képen; 'txt' vagy 'tsv' kimenet szövegként."""
    pt = _pytesseract()
    if pt is not None:
        cfg = " ".join(args)
        if kimenet == "tsv":
            return pt.image_to_data(img, lang=lang, config=cfg)
        return pt.image_to_string(img, lang=lang, config=cfg)
    if not shutil.which("tesseract"):
        raise RuntimeError("Nincs OCR: a tesseract nincs telepítve.")
    fd, p = tempfile.mkstemp(suffix=".png")
    os.close(fd)
    try:
        img.save(p)
        cmd = ["tesseract", p, "stdout", "-l", lang, *args] + (["tsv"] if kimenet == "tsv" else [])
        return subprocess.run(cmd, capture_output=True, text=True, timeout=120).stdout
    finally:
        os.unlink(p)


def _szavak(img, psm: int = 4) -> list[dict]:
    rows = csv.DictReader(io.StringIO(_tess(img, ["--psm", str(psm)], "tsv")), delimiter="\t", quoting=csv.QUOTE_NONE)
    out = []
    for r in rows:
        t = (r.get("text") or "").strip()
        if t:
            out.append({"text": t, "left": int(r["left"]), "top": int(r["top"]), "width": int(r["width"]),
                        "height": int(r["height"]), "conf": float(r.get("conf") or -1)})
    return out


def _cella(img, psm: int = 7, whitelist: Optional[str] = None, lang: str = "hun") -> str:
    args = ["--psm", str(psm)] + (["-c", f"tessedit_char_whitelist={whitelist}"] if whitelist else [])
    return _tess(img, args, lang=lang).strip()


# ---------------------------------------------------------------- képelőkészítés
def _pixelek(im) -> list:
    f = getattr(im, "get_flattened_data", None)
    return list(f() if f else im.getdata())


def ferdeseg(g) -> float:
    """Forgatási szög (fok), amelynél a sorok vetülete a legélesebb."""
    from PIL import Image, ImageOps
    kicsi = ImageOps.invert(g).resize((max(1, g.width // 2), max(1, g.height // 2)))

    def pont(a):
        col = _pixelek(kicsi.rotate(a, resample=Image.BILINEAR, fillcolor=0).resize((1, kicsi.height), Image.BOX))
        m = sum(col) / len(col)
        return sum((x - m) ** 2 for x in col)
    best = max((a / 10 for a in range(-40, 41, 2)), key=pont)
    return max((best + d / 100 for d in range(-20, 21, 4)), key=pont)


def elokeszit(im):
    from PIL import Image
    g = im.convert("L")
    return g.rotate(ferdeseg(g), resample=Image.BICUBIC, fillcolor=255)


def _vonal_torles(c, kuszob: int = 170, arany: float = 0.9):
    """Cellakeret (függőleges / vízszintes vonal) kifehérítése – különben az OCR '1'-nek / '|'-nek olvassa."""
    from PIL import Image
    if c.width < 3 or c.height < 3:
        return c
    b = c.point(lambda v: 255 if v < kuszob else 0)
    oszl = _pixelek(b.resize((c.width, 1), Image.BOX))
    sor = _pixelek(b.resize((1, c.height), Image.BOX))
    c = c.copy()
    px = c.load()
    for x, v in enumerate(oszl):
        if v >= 255 * arany:
            for y in range(c.height):
                px[x, y] = 255
    for y, v in enumerate(sor):
        if v >= 255 * arany:
            for x in range(c.width):
                px[x, y] = 255
    return c


def _nagyit(c, k=NAGYITAS, keret=12):
    from PIL import Image, ImageOps
    c = c.resize((max(1, c.width * k), max(1, c.height * k)), Image.LANCZOS)
    return ImageOps.expand(c, border=keret, fill=255)


def _savok(g, x0: int, x1: int, kuszob: int = 140) -> list[tuple[int, int]]:
    """Szövegsor-sávok (y0, y1) a [x0, x1] oszlopsáv sötét-pixel vetületéből."""
    from PIL import Image
    reg = g.crop((x0, 0, x1, g.height)).point(lambda v: 255 if v < kuszob else 0)
    p = _pixelek(reg.resize((1, reg.height), Image.BOX))
    out, on, s = [], False, 0
    for y, v in enumerate(p + [0]):
        if v > 4 and not on:
            s, on = y, True
        elif v <= 4 and on:
            on = False
            if y - s >= 6:
                out.append((s, y))
    return out


# ---------------------------------------------------------------- számjelöltek + soronkénti ellenőrzés
def _szam_jeloltek(s: str, tizedes: int) -> list[float]:
    """Számjelöltek egy zajos OCR-tokenből, valószínűség szerinti sorrendben.
    tizedes=2: mennyiség/egységár (a záró 'l' gyakran '1'-ként jön); 0: összeg (egész Ft)."""
    out: list[float] = []
    if tizedes:
        s2 = s.replace(" ", "")
        for m in re.finditer(r"(\d{1,4})[,.](\d{2})", s2):
            ip = m.group(1)
            for k in range(len(ip)):
                out.append(float(ip[k:] + "." + m.group(2)))
        d = re.sub(r"\D", "", s2)
        n = len(d)
        for i in (0, 1):
            for j in (n, n - 1, n - 2):
                if j - i >= 3:
                    out.append(int(d[i:j]) / 100)
    else:
        csoport = re.findall(r"\d+", s)
        d = "".join(csoport)
        n = len(d)
        for i in (0, 1):
            for j in (n, n - 1):
                if j - i >= 2:
                    out.append(float(int(d[i:j])))
        if len(csoport) >= 2:
            out.append(float(int("".join(csoport[:-1]))))
        if re.match(r"\s*[iIl|!\]\[ÍjJ(/]", s) and d:  # a vezető '1'-et betűnek olvasta
            out.append(float(int("1" + d)))
            if n >= 2:
                out.append(float(int("1" + d[:-1])))
    seen: list[float] = []
    for x in out:
        if x not in seen:
            seen.append(x)
    return seen


def _egy_jegy_elteres(x: float, jeloltek: list[float], tiz: int) -> bool:
    """x egyetlen számjegyben tér el valamelyik jelölttől (azonos hosszú alakban)."""
    f = f"{x:.{tiz}f}"
    for c in jeloltek:
        g = f"{c:.{tiz}f}"
        if len(g) == len(f) and sum(1 for u, v in zip(f, g) if u != v) <= 1:
            return True
    return False


def sor_dontes(menny: list[str], ar: list[str], ossz: list[str], javitas: bool = False):
    """(mennyiség, egységár, összeg, ellenőrzött?) – a legkevesebb javítást igénylő hármas, amelyre q × p = összeg (±1 Ft).
    Több OCR-változat (lista) jelöltjeit együtt nézi."""
    def jel(lista, tiz, lo, hi):
        out = []
        for s in lista:
            for x in _szam_jeloltek(s, tiz):
                if lo <= x <= hi and x not in out:
                    out.append(x)
        return out
    qs, ps, As = jel(menny, 2, 0.01, 100000), jel(ar, 2, AR_MIN, AR_MAX), jel(ossz, 0, 1, 10 ** 9)
    best = None
    for iq, q in enumerate(qs):
        for ip, p in enumerate(ps):
            for ia, a in enumerate(As):
                if abs(q * p - a) <= TUR:
                    # több érvényes hármasnál a több számjegyet felhasználó összeg nyer (a levágott vezető
                    # számjegy ugyanúgy "kijön" q/10 × p = a/10 alakban), azon belül a legkevesebb javítás
                    rang = (-len(str(int(a))), iq + ip + ia)
                    if best is None or rang < best[0]:
                        best = (rang, q, p, a)
    if best:
        # ha egy egyjegyű javítással hosszabb (teljes) összeg is kijön, az a hihetőbb: a rövid "ellenőrzött" hármas
        # ilyenkor jellemzően levágott számjegyekből áll össze (32,48 × 593,96 = 19 294 a 324,85 × … = 192 947 helyett)
        # Csak az egységár változatlanul hagyásával és egy hosszabb, OCR-ral olvasott összeggel; q egy jegyben javítva.
        _, bq, bp, ba = best
        hosszabb = [a for a in As if len(str(int(a))) > len(str(int(ba)))]
        alt = set()
        for a in hosszabb:
            lo, hi = (a - TUR) / bp, (a + TUR) / bp
            for c in range(int(lo * 100), int(hi * 100) + 2):
                q = c / 100
                if lo <= q <= hi and _egy_jegy_elteres(q, qs[:4], 2):
                    alt.add((q, a))
        if len({q for q, _ in alt}) == 1 or (alt and max(q for q, _ in alt) - min(q for q, _ in alt) <= 0.011):
            q, a = sorted(alt)[0]
            return q, bp, a, "javitott"
        return best[1], best[2], best[3], True
    if javitas:
        j = _javitas(qs, ps, As, menny, ar, ossz)
        if j:
            return (*j, "javitott")
    return (qs[0] if qs else None), (ps[0] if ps else None), (As[0] if As else None), False


def _javitas(qs, ps, As, menny, ar, ossz):
    """Két szám pontosan olvasva, a harmadik egyetlen számjegyben tér el az OCR-tól, és a szorzat ezt egyértelműen
    kijelöli -> (q, p, a), különben None. Több megoldás esetén nem döntünk."""
    def szavaz(lista, tiz):
        v: dict = {}
        for st in lista:  # a jelölt súlya a sorrendjétől függ (az első a legvalószínűbb olvasat)
            for i, x in enumerate(_szam_jeloltek(st, tiz)):
                v[x] = v.get(x, 0) + 1 / (1 + i)
        return v
    vq, vp, va = szavaz(menny, 2), szavaz(ar, 2), szavaz(ossz, 0)
    top = lambda lst, v: sorted(lst, key=lambda x: -v.get(x, 0))[:3]  # noqa: E731
    tq, tp, ta = top(qs, vq), top(ps, vp), top(As, va)
    megold = {}
    for q in tq:
        for p in tp:
            for a in (round(q * p) - 1, round(q * p), round(q * p) + 1):
                if abs(q * p - a) <= TUR and _egy_jegy_elteres(a, ta, 0):
                    megold[(q, p, float(a))] = vq[q] + vp[p]
        for a in ta:
            lo, hi = (a - TUR) / q, (a + TUR) / q
            for c in range(int(lo * 100), int(hi * 100) + 2):
                p = c / 100
                if lo <= p <= hi and _egy_jegy_elteres(p, tp, 2):
                    megold[(q, p, a)] = vq[q] + va[a]
    for p in tp:
        for a in ta:
            lo, hi = (a - TUR) / p, (a + TUR) / p
            for c in range(int(lo * 100), int(hi * 100) + 2):
                q = c / 100
                if lo <= q <= hi and _egy_jegy_elteres(q, tq, 2):
                    megold[(q, p, a)] = vp[p] + va[a]
    if megold:
        mx = max(megold.values())
        legjobb = [k for k, v in megold.items() if v == mx]
        if len({k[0] for k in legjobb}) == 1 and mx >= 2:
            q, p, a = sorted(legjobb)[0]
            return q, p, a
    return None


# ---------------------------------------------------------------- termék / sor-szöveg
def termek_nev(t: str) -> tuple[Optional[str], Optional[str]]:
    """(alfajta, kanonikus terméknév) a zajos OCR-szövegből."""
    t = t.lower()
    if re.search(r"ad\s*b|blue|biue|bive|ad8", t):
        return "nem_uzemanyag", "AdBlue"
    if re.search(r"mos[oóá]|folyad|kávé|ablak|olaj(?!.*g[aá]z)", t) and not re.search(r"g[aá]zol", t):
        return "nem_uzemanyag", None
    if re.search(r"benz|enzin", t):
        return "benzin", "Benzin 95" if "95" in t else "Benzin"
    if re.search(r"lpg|autógáz|autogaz", t):
        return "lpg", "LPG"
    if re.search(r"g[aáä]z|zol|olaj|diesel|dízel", t):
        return "gazolaj", "Gázolaj"
    return None, None


DATUM_OCR = re.compile(r"(20\d{2})\s?[.,\-]\s?([01]\d)\s?[.,\-]\s?([0-3]\d)")
RENDSZAM_OCR = re.compile(r"\b([A-Z]{2,4})\s?[-.—–]?\s?([0-9OIlSB]{2,4})\b")


def _rendszam(s: str) -> Optional[str]:
    m = RENDSZAM_OCR.search(s.replace("MNT.", "MNT-"))
    if not m:
        return None
    szam = m.group(2).translate(str.maketrans("OIlSB", "01158"))
    return f"{m.group(1)}-{szam}"


# ---------------------------------------------------------------- táblázatos kivonat
def _oszlopok(g) -> Optional[dict]:
    """A fejléc (Menny. / Egységár / Összeg / Termék) x-pozíciói és y-ja."""
    for k in (1, 2):  # ha 1×-en nem találja a fejlécet, 2× nagyítással újra
        szavak = _szavak(g if k == 1 else _nagyit(g, k, 0), 4)
        if k > 1:
            szavak = [dict(w, left=w["left"] // k, top=w["top"] // k, width=w["width"] // k, height=w["height"] // k)
                      for w in szavak]
        menny = next((w for w in szavak if re.search(r"menny", w["text"], re.I)), None)
        if menny:
            break
    if not menny:
        return None
    my = menny["top"]
    fej = sorted((w["left"], w["text"]) for w in szavak if abs(w["top"] - my) < 15 and len(w["text"]) >= 4)
    mx = menny["left"]

    def keres(minta, alap):
        return next((x for x, t in fej if re.search(minta, t, re.I)), alap)
    x_ar = keres(r"egys|gár", mx + int(g.width * 0.09))
    x_ossz = keres(r"ssz|sze", x_ar + int(g.width * 0.085))
    if x_ossz <= x_ar:
        x_ossz = x_ar + int(g.width * 0.085)
    x_term = keres(r"term", mx - int(g.width * 0.17))
    return {"y": my + menny["height"], "menny": mx, "ar": x_ar, "ossz": x_ossz, "term": x_term}


def kivonat_oldal(im, rel: str, oldal: int, alap_datum: Optional[str] = None) -> list[Tetel]:
    """Egy szkennelt kivonat-oldal tételei (soronként). Üres lista, ha a táblázat nem ismerhető fel."""
    g = elokeszit(im)
    o = _oszlopok(g)
    if not o:
        return []
    W = g.width
    x_vege = min(W, o["ossz"] + int(W * 0.12))
    savok = [(a, b) for a, b in _savok(g, o["menny"] - 6, x_vege) if a > o["y"] + 4]

    def olvas(sav):
        y0, y1 = max(0, sav[0] - 3), min(g.height, sav[1] + 3)
        sor_kep = g.crop((0, y0, W, y1))
        szoveg = _cella(_nagyit(sor_kep, 2), 7)
        cellak = {}
        for nev, (xa, xb, wl) in {"menny": (o["menny"] - 8, o["ar"] - 3, "0123456789,.l "),
                                  "ar": (o["ar"] - 6, o["ossz"] - 3, "0123456789,. "),
                                  "ossz": (o["ossz"] - 6, x_vege, "0123456789 ")}.items():
            c = _vonal_torles(g.crop((max(0, xa), y0, xb, y1)))
            cellak[nev] = [_cella(_nagyit(c, NAGYITAS), 7, wl)]
        termek = _cella(_nagyit(g.crop((max(0, o["term"] - 6), y0, o["menny"] - 8, y1)), NAGYITAS), 7)
        return szoveg, cellak, termek, (y0, y1)

    with ThreadPoolExecutor(max_workers=8) as ex:
        sorok = list(ex.map(olvas, savok))

    out: list[Tetel] = []
    elozo_datum = alap_datum
    for szoveg, cellak, termek_s, (y0, y1) in sorok:
        mv = re.search(r"v[ée]g[öo]sszeg[^\d]*(\d{1,3}(?:[ .]\d{3})+|\d+)", szoveg, re.I)
        if mv:  # "Kivonat végösszege (bruttó): 17 227 328 Ft" – a beolvas() ezzel veti össze a sorok összegét
            VEGOSSZEG[rel] = float(re.sub(r"\D", "", mv.group(1)))
            continue
        dm = DATUM_OCR.search(szoveg)
        if not dm and not re.search(r"\d", "".join(cellak["menny"])):
            continue
        q, p, a, ok = sor_dontes(cellak["menny"], cellak["ar"], cellak["ossz"])
        if not ok:  # további körök: más nagyítás / küszöb
            for k, kusz, lang in ((4, None, "hun"), (3, None, "eng"), (2, 150, "hun"), (5, 170, "eng"),
                                  (3, 120, "hun"), (6, None, "eng")):
                extra = {}
                for nev, (xa, xb, wl) in {"menny": (o["menny"] - 8, o["ar"] - 3, "0123456789,.l "),
                                          "ar": (o["ar"] - 6, o["ossz"] - 3, "0123456789,. "),
                                          "ossz": (o["ossz"] - 6, x_vege, "0123456789 ")}.items():
                    c = _vonal_torles(g.crop((max(0, xa), y0, xb, y1)))
                    if kusz:
                        c = c.point(lambda v, t=kusz: 0 if v < t else 255)
                    extra[nev] = _cella(_nagyit(c, k), 7, wl, lang)
                for nev in cellak:
                    cellak[nev].append(extra[nev])
                q, p, a, ok = sor_dontes(cellak["menny"], cellak["ar"], cellak["ossz"])
                if ok:
                    break
        if not ok:
            q, p, a, ok = sor_dontes(cellak["menny"], cellak["ar"], cellak["ossz"], javitas=True)
        if q is None:
            continue
        if not dm and not ok:
            continue  # nem tranzakciósor (pl. végösszeg-sor)
        alf, nev = termek_nev(termek_s + " " + szoveg)
        datum = f"{dm.group(1)}-{dm.group(2)}-{dm.group(3)}" if dm else elozo_datum
        elozo_datum = datum or elozo_datum
        bizt = BIZTOS if (ok is True and alf and dm) else (KOZEPES if ok else ALACSONY)
        if ok is True:
            megj = [f"OCR, ellenőrzött sor ({q:g} × {p:g} = {a:g} Ft)"]
        elif ok:
            megj = [f"OCR, egy számjegy az aritmetika alapján javítva ({q:g} × {p:g} = {a:g} Ft) – érdemes ránézni"]
        else:
            megj = ["OCR: a soronkénti ellenőrzés (mennyiség × egységár = összeg) nem stimmel – kézi ellenőrzés kell"]
        if not alf:
            megj.append("a termék nem ismerhető fel")
        if not dm:
            megj.append("dátum nem olvasható, az előző sor dátuma")
        out.append(Tetel(
            tipus="uzemanyag", alfajta=alf or "nem_uzemanyag", termek=nev or termek_s.strip() or None,
            mennyiseg=q, egyseg="l", datum=datum, idoszak_tol=datum, idoszak_ig=datum,
            rendszam=_rendszam(szoveg), osszeg_ft=a if ok else None,
            szkennelt=True, ocr_bizonyossag=bizt, megjegyzes="; ".join(megj),
            forras=Forras(fajl=rel, oldal=oldal, szoveg=szoveg)))
    return out


# ---------------------------------------------------------------- belépési pontok
def _oldalszam(rel: str) -> int:
    m = re.search(r"(\d+)\.?\s*oldal", rel, re.I) or re.search(r"[_\-]p(?:age)?(\d+)\b", rel, re.I)
    return int(m.group(1)) if m else 1


def kep_szoveg(ut) -> str:
    """Kép (út vagy PIL-kép) -> szöveg."""
    from PIL import Image
    im = Image.open(ut) if isinstance(ut, (str, Path)) else ut
    return _tess(elokeszit(im), ["--psm", "4"])


def _altalanos(im, rel: str, oldal: int) -> list[Tetel]:
    """Nem táblázatos szken (pl. szkennelt számla): OCR-szöveg -> közös szövegparszer."""
    g = elokeszit(im)
    szavak = _szavak(_nagyit(g, 2, 0), 4)
    confs = [w["conf"] for w in szavak if w["conf"] >= 0]
    bizt = round(min(0.9, (sum(confs) / len(confs) / 100) if confs else 0.0), 2)
    szoveg = _tess(_nagyit(g, 2, 0), ["--psm", "4"])
    tetelek, _ = pdfx.szoveg_tetelek([szoveg], rel)
    for t in tetelek:
        t.szkennelt = True
        t.ocr_bizonyossag = bizt
        t.forras.oldal = oldal
        t.megjegyzes = "; ".join(x for x in (t.megjegyzes, "OCR-ral olvasva – kézi ellenőrzés javasolt") if x)
    return tetelek


def kep_oldal_tetelek(im, rel: str, oldal: int) -> list[Tetel]:
    if not tesseract_elerheto():
        raise RuntimeError("Nincs OCR: a tesseract nincs telepítve – a szkennelt dokumentumot kézzel kell rögzíteni.")
    if "uzemanyag" in rel.lower() or "kivonat" in rel.lower():
        t = kivonat_oldal(im, rel, oldal)
        if t:
            return t
    szoveg = kep_szoveg(im)
    if pdfx.doc_tipus(rel, szoveg) == "kivonat":
        t = kivonat_oldal(im, rel, oldal)
        if t:
            return t
    return _altalanos(im, rel, oldal)


def kep_tetelek(ut: Path, rel: str) -> list[Tetel]:
    """JPG/PNG -> tételek (szkennelt=True, ocr_bizonyossag kitöltve).
    Több oldalas szken (…_1.oldal.jpg, …_2.oldal.jpg) -> Forras.oldal az oldalszám."""
    from PIL import Image
    st = Path(ut).stat()
    kulcs = (str(Path(ut).resolve()), st.st_size, st.st_mtime_ns, rel)
    if kulcs not in _CACHE:  # ugyanaz a fájl ne menjen át kétszer az OCR-on (API újrafuttatás, tesztek)
        with Image.open(ut) as im:
            im.load()
            _CACHE[kulcs] = (kep_oldal_tetelek(im, rel, _oldalszam(rel)), VEGOSSZEG.get(rel))
    tetelek, veg = _CACHE[kulcs]
    if veg is not None:
        VEGOSSZEG[rel] = veg
    return [t.model_copy(deep=True) for t in tetelek]


def kepek_tetelek(kepek: list, rel: str) -> list[Tetel]:
    """Szövegréteg nélküli PDF oldalképei -> tételek."""
    out: list[Tetel] = []
    for i, im in enumerate(kepek, start=1):
        out += kep_oldal_tetelek(im, rel, i)
    return out
