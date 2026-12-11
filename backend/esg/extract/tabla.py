"""Szkennelt üzemanyagkártya-kivonat (táblázat) olvasása cellánként, aritmetikai ellenőrzéssel. B szerep.

Folyamat (dokumentumonként, az összes oldal együtt):
1. oldalanként: ferdeség-korrekció, háttér-normalizálás (szürke papír, cellakitöltés, árnyék), kontraszt; a táblázat
   rácsvonalainak maszkja (hosszú vízszintes/függőleges futások) – a vonalak kifehérítve, a függőlegesek x-e megmarad;
2. szövegsávok (sorok) a vízszintes vetületből; minden sáv cellákra bontva a sávot keresztező függőleges vonalak mentén;
3. minden cella egyetlen kötegelt tesseract-futásban (motor.tsv) -> a fejléc (Dátum/Termék/Menny./Egységár/Összeg)
   vagy a tartalom (dátum-, rendszám-, szám-oszlopok) alapján az oszlopok szerepe;
4. a szám-cellák (mennyiség, egységár, összeg) újraolvasása számjegy-szűrővel, karakterenkénti LSTM-alternatívákkal
   (motor.hocr, lstm_choice_mode=2) -> cellánként értékjelöltek költséggel (-ln p + formai költség: a tizedesjel helye,
   a cella tintaszélessége a dokumentumból tanult számjegy-szélességgel);
5. soronként a legkisebb költségű (q, p, a), amelyre q × p = a (± 0,51 Ft + 0,51% q – a kerekítetlen egységár miatt);
   ELLENŐRZÖTT csak akkor, ha a költség alacsony ÉS a második legjobb (eltérő) megoldás egyértelműen rosszabb;
6. a nem ellenőrzött sorok újra: más nagyítás / élesítés / binarizálás / modell (eng, hun), amíg el nem dőlnek;
7. dokumentum-szint: a kivonat végösszege (Σ összeg) és a tranzakciók száma; egyetlen nyitott sor a végösszegből
   eldönthető, ha a jelöltjei között pontosan egy ilyen megoldás van.
Ami ezek után sem ellenőrizhető: NEM kerül számként a tételek közé, hanem oldal + sor-szöveg + olvasat
figyelmeztetésként megy tovább (kézi rögzítés). Számot nem találunk ki.
"""
from __future__ import annotations

import math
import re
import unicodedata
from bisect import bisect_left
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Optional

from PIL import Image, ImageChops, ImageFilter, ImageMath, ImageOps

from . import motor

# ---------------------------------------------------------------- képműveletek (csak Pillow)


def _px(im) -> list:
    f = getattr(im, "get_flattened_data", None)
    return list(f() if f else im.getdata())


def ferdeseg(g, tart: float = 4.0) -> float:
    """Forgatási szög (fok), amelynél a sorok vízszintes vetülete a legélesebb."""
    kicsi = ImageOps.invert(g).resize((max(1, g.width // 2), max(1, g.height // 2)), Image.BOX)

    def pont(a):
        col = _px(kicsi.rotate(a, resample=Image.BILINEAR, fillcolor=0).resize((1, kicsi.height), Image.BOX))
        m = sum(col) / len(col)
        return sum((x - m) ** 2 for x in col)
    n = int(tart * 5)
    best = max((a / 5 for a in range(-n, n + 1)), key=pont)
    return max((best + d / 100 for d in range(-20, 21, 4)), key=pont)


def hatter_norm(g):
    """g / háttér × 255. A háttér a szövegvonásoknál szélesebb maximum-szűrővel (papír, cellakitöltés, árnyék)."""
    f = max(1, g.width // 300)
    sm = g.resize((max(1, g.width // f), max(1, g.height // f)), Image.BOX)
    bg = sm.filter(ImageFilter.MaxFilter(11)).filter(ImageFilter.MinFilter(11)).filter(ImageFilter.GaussianBlur(3))
    bg = bg.resize(g.size, Image.BILINEAR)
    return ImageMath.lambda_eval(lambda a: a["convert"](a["min"](a["g"] * 255 / (a["bg"] + 1), 255), "L"),
                                 g=g.convert("F"), bg=bg.convert("F"))


def kontraszt(g):
    h = g.histogram()
    n = sum(h)

    def pct(p):
        acc = 0
        for i, c in enumerate(h):
            acc += c
            if acc >= n * p:
                return i
        return 255
    lo, hi = pct(0.005), pct(0.5)
    hi = max(hi, lo + 40)
    return g.point(lambda v: 0 if v <= lo else 255 if v >= hi else int((v - lo) * 255 / (hi - lo)))


def _tol(b, dx, dy):
    out = Image.new("L", b.size, 0)
    out.paste(b, (dx, dy))
    return out


def _morf(b, n, vizsz, erozio):
    """Bináris (tinta=255) kép eróziója/dilatációja n hosszú vízszintes/függőleges szerkezeti elemmel (log lépésben)."""
    op = ImageChops.darker if erozio else ImageChops.lighter
    k = 1
    while k < n:
        s = min(k, n - k)
        d = -s if erozio else s
        b = op(b, _tol(b, d if vizsz else 0, 0 if vizsz else d))
        k += s
    return b


def vonal_maszk(g, lh: int, lv: int):
    b = g.point(lambda v: 255 if v < 200 else 0)
    h = _morf(_morf(b, lh, True, True), lh, True, False)
    vastag = _morf(_morf(h, 6, False, True), 6, False, False)  # félkövér szövegből összefolyt folt nem vonal
    h = ImageChops.subtract(h, vastag)
    v = _morf(_morf(b, lv, False, True), lv, False, False)
    return h, v


def savok(tinta, min_h: int = 3):
    p = _px(tinta.resize((1, tinta.height), Image.BOX))
    out, be, s = [], False, 0
    for y, v in enumerate(p + [0]):
        if v > 1 and not be:
            s, be = y, True
        elif v <= 1 and be:
            be = False
            if y - s >= min_h:
                out.append([s, y])
    return out, p


def szetvag(sv, prof):
    """Túl magas sáv (két összeérő sor) kettévágása a vetület minimumainál."""
    if not sv:
        return sv
    hs = sorted(b - a for a, b in sv)
    med = max(4, hs[len(hs) // 2])
    out = []
    for a, b in sv:
        if b - a > 1.7 * med and b - a > 8:
            n = round((b - a) / med)
            vagas = []
            for j in range(1, n):
                c = a + (b - a) * j // n
                lo, hi = max(a + 2, c - med // 2), min(b - 2, c + med // 2)
                if hi > lo:
                    c = min(range(lo, hi), key=lambda y: prof[y])
                vagas.append(c)
            elozo = a
            for c in vagas + [b]:
                if c - elozo >= 3:
                    out.append([elozo, c])
                elozo = c
        else:
            out.append([a, b])
    return out


def oszlop_vonalak(vm, res: int = 40):
    """Függőleges vonalak: [(x0, x1, [(y0, y1), ...])]."""
    p = _px(vm.resize((vm.width, 1), Image.BOX))
    xs, cur = [], []
    for x, v in enumerate(p + [0]):
        if v > 255 * 0.02:
            cur.append(x)
        elif cur:
            xs.append((cur[0], cur[-1]))
            cur = []
    out = []
    for x0, x1 in xs:
        col = _px(vm.crop((x0, 0, x1 + 1, vm.height)).resize((1, vm.height), Image.BOX))
        seg, be, s0, utolso = [], False, 0, 0
        for y, v in enumerate(col):
            if v > 40:
                if not be:
                    if seg and y - seg[-1][1] < res:
                        s0 = seg.pop()[0]
                    else:
                        s0 = y
                    be = True
                utolso = y
            elif be:
                be = False
                seg.append((s0, utolso))
        if be:
            seg.append((s0, utolso))
        seg = [(a, b) for a, b in seg if b - a > 25]
        if seg:
            out.append((x0, x1, seg))
    return out


def cellak(tinta, vonalak, a, b, w, felfele):
    yc = (a + b) / 2
    sep = [(x0, x1) for x0, x1, seg in vonalak if any(s0 - felfele <= yc <= s1 + 4 for s0, s1 in seg)]
    out = []
    hat = [(-1, -1)] + sep + [(w, w)]
    for (_, l1), (r0, _) in zip(hat, hat[1:]):
        c0, c1 = l1 + 2, r0 - 2
        if c1 - c0 < 4:
            continue
        bb = tinta.crop((c0, a, c1, b)).getbbox()
        if bb is None:
            continue
        out.append({"c0": c0, "c1": c1, "i0": c0 + bb[0], "i1": c0 + bb[2]})
    return out, len(sep)


def nagyit(c, k, keret=10):
    c = c.resize((max(1, round(c.width * k)), max(1, round(c.height * k))), Image.LANCZOS)
    return ImageOps.expand(c, border=keret, fill=255)


# ---------------------------------------------------------------- szöveg-segédek


def ekezet_nelkul(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def fejlec_szo(t: str) -> Optional[str]:
    n = ekezet_nelkul(t).lower()
    if re.search(r"menn|^enny|ennyis", n):
        return "menny"
    if re.search(r"egys|gyseg|egyse|^ar$|^ar\(", n):
        return "ar"
    if re.search(r"ossz|sszeg|^oss", n):
        return "ossz"
    if re.search(r"term|ermek", n):
        return "term"
    if re.search(r"datum|atum", n):
        return "datum"
    if re.search(r"rendsz|endsz", n):
        return "rsz"
    if re.fullmatch(r"kut", n):
        return "kut"
    return None


def levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    elozo = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(elozo[j] + 1, cur[j - 1] + 1, elozo[j - 1] + (ca != cb)))
        elozo = cur
    return elozo[-1]


# kanonikus terméknév-szavak -> (alfajta, kanonikus termék)
TERMEK_SZOTAR = [
    ("gazolaj", "gazolaj", "Gázolaj"), ("diesel", "gazolaj", "Diesel"), ("dizel", "gazolaj", "Dízel"),
    ("benzin", "benzin", "Benzin"), ("autogaz", "lpg", "LPG autógáz"), ("lpg", "lpg", "LPG"),
    ("adblue", "nem_uzemanyag", "AdBlue"), ("motorolaj", "nem_uzemanyag", "Motorolaj"),
    ("kave", "nem_uzemanyag", "Kávé"), ("szendvics", "nem_uzemanyag", "Kávé, szendvics"),
    ("automoso", "nem_uzemanyag", "Autómosó"), ("premium", "nem_uzemanyag", "Autómosó – prémium"),
    ("hutofolyadek", "nem_uzemanyag", "Hűtőfolyadék"), ("ablakmoso", "nem_uzemanyag", "Ablakmosó folyadék"),
    ("folyadek", "nem_uzemanyag", "folyadék"), ("teli", "nem_uzemanyag", "Téli ablakmosó"),
    ("kenoolaj", "nem_uzemanyag", "Kenőolaj"), ("parkolas", "nem_uzemanyag", "Parkolás"),
    ("utdij", "nem_uzemanyag", "Útdíj"), ("matrica", "nem_uzemanyag", "Matrica"),
    ("fagyallo", "nem_uzemanyag", "Fagyálló"), ("moso", "nem_uzemanyag", "Mosó"),
]
_OCR_BETU = str.maketrans({"0": "o", "1": "l", "5": "s", "8": "b", "6": "b", "|": "l", "$": "s", "€": "e"})


def termek_osztaly(szoveg: str) -> tuple[Optional[str], Optional[str], int]:
    """(alfajta, kanonikus név, távolság) a zajos OCR-szövegből; (None, None, 99) ha nem ismerhető fel."""
    n = ekezet_nelkul(szoveg).lower()
    tokenek = re.findall(r"[a-z0-9|$€]+", n)
    legjobb = (None, None, 99)
    for t in tokenek:
        if re.fullmatch(r"(95|98|100|e10|e5)", t):
            if legjobb[2] > 1:
                legjobb = ("benzin", "Benzin 95" if t == "95" else "Benzin", 1)
            continue
        tb = t.translate(_OCR_BETU)
        if len(tb) < 3:
            continue
        for kulcs, alf, nev in TERMEK_SZOTAR:
            if len(kulcs) <= 3:
                d = 0 if tb == kulcs else 99
            else:
                d = min(levenshtein(tb, kulcs), levenshtein(tb[:len(kulcs)], kulcs) + 1 if len(tb) > len(kulcs) else 99)
            hat = 0 if len(kulcs) <= 3 else 1 if len(kulcs) <= 5 else 2 if len(kulcs) <= 8 else 3
            if d <= hat and d < legjobb[2]:
                legjobb = (alf, nev, d)
    # nem-üzemanyag kulcsszó erősebb (Motorolaj ≠ Gázolaj): ha bármelyik nem-üzemanyag szó egyértelműen ott van
    return legjobb


DATUM_RE = re.compile(r"(20\d\d)\D{0,2}([01]\d)\D{0,2}([0-3]\d)")
_DATUM_JAV = str.maketrans({"O": "0", "o": "0", "D": "0", "Q": "0", "l": "1", "I": "1", "|": "1", "i": "1", "!": "1",
                            "S": "5", "s": "5", "$": "5", "B": "8", "Z": "2", "z": "2", "G": "6", "T": "7", "g": "9",
                            "q": "9", "A": "4", "ú": "0", "ó": "0", "ö": "0", "é": "6"})


def datum_olvas(s: str) -> Optional[str]:
    t = s.translate(_DATUM_JAV)
    m = DATUM_RE.search(t)
    if m:
        y, mo, d = (int(x) for x in m.groups())
        if 1 <= mo <= 12 and 1 <= d <= 31:
            return f"{y:04d}-{mo:02d}-{d:02d}"
    dg = re.sub(r"\D", "", t)
    if len(dg) == 8 and dg.startswith("20"):
        y, mo, d = int(dg[:4]), int(dg[4:6]), int(dg[6:])
        if 1 <= mo <= 12 and 1 <= d <= 31:
            return f"{y:04d}-{mo:02d}-{d:02d}"
    return None


RSZ_RE = re.compile(r"([A-Z0-9]{2,4})\s?[-.—–_:]?\s?([0-9OIlSBZ]{2,4})\b")


def rendszam_olvas(s: str) -> Optional[str]:
    m = RSZ_RE.search(s.upper().replace(" ", ""))
    if not m:
        return None
    betu = m.group(1).translate(str.maketrans("0158", "OISB"))
    if not re.fullmatch(r"[A-Z]{2,4}", betu):
        return None
    return f"{betu}-{m.group(2).translate(str.maketrans('OILSBZ', '011582'))}"


# ---------------------------------------------------------------- számjelöltek

TIZ = {"menny": 2, "ar": 2, "ossz": 0}
SZURO = {"menny": "0123456789,.ldbkg ", "ar": "0123456789,. ", "ossz": "0123456789 "}


def jeloltek(s: str, tiz: int) -> dict[float, float]:
    """{érték: formai költség} egy cella-olvasatból. tiz: a dokumentum formátuma szerinti tizedesjegyek."""
    s = s.strip()
    out: dict[float, float] = {}

    def add(v, c):
        if v not in out or out[v] > c:
            out[v] = c
    s2 = re.sub(r"\s*(db|d b|kg|l|I|\||!)\s*$", "", s)
    egyseg_le = s2 != s
    if tiz and not egyseg_le:
        s3 = re.sub(r"(\d)\s+[1lI]$", r"\1", s2)  # "398,27 1": a záró egység 'l' -> '1'
        if s3 != s2:
            s2, egyseg_le = s3, True
    s2 = re.sub(r"^\s*[|!\[\]()]\s*", "", s2)
    d = re.sub(r"\D", "", s2)
    if not d:
        return out
    m = re.search(r"[,.](\d*)\D*$", s2)
    if tiz:
        if m and m.group(1):
            utana = len(m.group(1))
            if utana == tiz:
                add(int(d) / 10 ** tiz, 0)
            elif utana == tiz + 1 and not egyseg_le:
                add(int(d[:-1]) / 10 ** tiz, 0.3)
                add(int(d) / 10 ** tiz, 1.2)
            else:
                add(int(d) / 10 ** tiz, 1.2)
        else:
            add(int(d) / 10 ** tiz, 0.5)
            if len(d) > tiz + 1 and not egyseg_le:
                add(int(d[:-1]) / 10 ** tiz, 0.8)
        if len(d) > tiz + 1:
            add(int(d[1:]) / 10 ** tiz, 1.5)
    else:
        csop = re.findall(r"\d+", s2)
        jo = len(csop) == 1 or all(len(g) == 3 for g in csop[1:])
        add(float(int(d)), 0 if jo else 0.5)
        if len(d) > 1:
            add(float(int(d[1:])), 1.5)
            add(float(int(d[:-1])), 1.5)
    return out


def racs_jeloltek(szavak: list[dict], tiz: int, beam: int = 60, maxk: int = 40) -> dict[float, float]:
    """LSTM karakter-alternatívák -> {érték: költség}; költség = Σ -ln p + formai költség."""
    poz = []
    for i, w in enumerate(szavak):
        if i:
            poz.append([(" ", 100.0)])
        gr = w.get("valaszt") or []
        if gr and len(gr) >= len(re.sub(r"\s", "", w["text"])) - 1:
            poz += gr
        else:
            poz += [[(ch, 90.0)] for ch in w["text"]]
    allapot = [("", 0.0)]
    for alt in poz:
        alt = sorted(alt, key=lambda x: -x[1])
        jo = [(c, p) for c, p in alt[:4] if p >= 3] or alt[:1]
        uj = [(s + ch, c - math.log(max(p, 1.0) / 100)) for s, c in allapot for ch, p in jo]
        uj.sort(key=lambda x: x[1])
        allapot = uj[:beam]
    out: dict[float, float] = {}
    for s, c in allapot:
        for v, cs in jeloltek(s, tiz).items():
            t = c + cs
            if v not in out or out[v] > t:
                out[v] = t
    return dict(sorted(out.items(), key=lambda x: x[1])[:maxk])


def egyesit(listak: list[dict]) -> dict[float, float]:
    acc: dict = {}
    for d in listak:
        for v, c in d.items():
            acc.setdefault(v, []).append(c)
    return {v: min(cs) - 0.4 * (len(cs) - 1) for v, cs in acc.items()}


def tures(q: float) -> float:
    """|q × p − a| megengedett eltérése: az összeg a kerekítetlen egységárral számolt (p ± 0,005) + kerekítés."""
    return 0.0051 * abs(q) + 0.51


def harmas(qc, pc, ac):
    """(legjobb, második) – (költség, q, p, a) a q × p ≈ a megoldások közül; None, ha nincs."""
    A = sorted(ac.items())
    ak = [a for a, _ in A]
    sol = []
    for q, cq in qc.items():
        if q <= 0:
            continue
        t = tures(q)
        for p, cp in pc.items():
            if p <= 0:
                continue
            x = q * p
            i = bisect_left(ak, x - t)
            while i < len(ak) and ak[i] <= x + t:
                sol.append((cq + cp + A[i][1], q, p, ak[i]))
                i += 1
    if not sol:
        return None
    sol.sort()
    best = sol[0]
    masik = next((s for s in sol[1:] if abs(s[1] - best[1]) > 1e-9 or abs(s[3] - best[3]) > 1e-9), None)
    return best, masik, sol


# ---------------------------------------------------------------- dokumentum

PAD = 3
KUSZOB = 3.0   # ennél nagyobb összköltségű megoldás nem "ellenőrzött"
MARGO = 2.0    # a második legjobb (eltérő) megoldás legalább ennyivel drágább legyen
VALTOZATOK = ((0, "hun", 7), (1, "eng", 7), (3, "eng", 7), (1, "hun", 7), (2, "eng", 7), (4, "hun", 7),
              (5, "eng", 7), (5, "hun", 7))


@dataclass
class Sor:
    oldal: int                      # 1-től
    szoveg: str
    cella: dict
    sav: tuple
    q: Optional[float] = None
    p: Optional[float] = None
    a: Optional[float] = None
    koltseg: float = 99.0
    margo: float = 0.0
    ok: bool = False
    mod: str = ""                   # "aritmetika" | "vegosszeg"
    folyt: list = field(default_factory=list)
    alfajta: Optional[str] = None
    termek: Optional[str] = None
    termek_mod: str = ""
    egyseg: str = "l"
    datum: Optional[str] = None
    datum_mod: str = ""
    rendszam: Optional[str] = None
    megoldasok: list = field(default_factory=list)


@dataclass
class Kivonat:
    sorok: list
    vegosszeg: Optional[float] = None
    tranz_szam: Optional[int] = None
    kivonatszam: Optional[str] = None
    honap: Optional[str] = None
    figyelmeztetesek: list = field(default_factory=list)
    egyezik: Optional[bool] = None
    oldalak_tabla: list = field(default_factory=list)  # oldalanként: felismert kivonat-táblázat?
    vegosszeg_jeloltek: dict = field(default_factory=dict)  # a végösszeg OCR-jelöltjei {érték: költség}


def oldal_geom(im) -> dict:
    g = im.convert("L")
    szog = ferdeseg(g)
    if abs(szog) > 0.05:
        g = g.rotate(szog, resample=Image.BICUBIC, fillcolor=255)
    hn = hatter_norm(g)
    n = kontraszt(hn)
    w, h = n.size
    hm, vm = vonal_maszk(n, max(30, w // 14), max(20, h // 40))
    maszk = ImageChops.lighter(hm, vm).filter(ImageFilter.MaxFilter(5))
    tiszta = ImageChops.lighter(n, maszk)
    tinta = tiszta.point(lambda v: 255 if v < 140 else 0)
    sv, prof = savok(tinta)
    sv = szetvag(sv, prof)
    hs = sorted(b - a for a, b in sv if b - a >= 4)
    hmed = hs[len(hs) // 2] if hs else 10
    k = max(1.0, min(5.0, 34 / hmed))
    vonalak = oszlop_vonalak(vm)
    sorok = []
    for a, b in sv:
        cs, nsep = cellak(tinta, vonalak, a, b, w, 3.2 * hmed)
        sorok.append({"y0": a, "y1": b, "nsep": nsep, "cellak": cs})
    return {"n": n, "tiszta": tiszta, "W": w, "H": h, "k": k, "hmed": hmed, "sorok": sorok, "szog": szog}


def cella_kep(g, s, c, valt=0, k=None):
    k = k or g["k"]
    box = (max(0, c["i0"] - 4), max(0, s["y0"] - PAD), min(g["W"], c["i1"] + 4), min(g["H"], s["y1"] + PAD))
    if valt == 0:
        return nagyit(g["tiszta"].crop(box), k)
    if valt == 1:
        return nagyit(g["tiszta"].crop(box), k * 1.35).filter(ImageFilter.UnsharpMask(2, 80, 2))
    if valt == 2:
        return nagyit(g["tiszta"].crop(box), k).point(lambda v: 0 if v < 150 else 255)
    if valt == 3:
        return nagyit(g["n"].crop(box), max(1.0, k * 0.8))
    if valt == 4:
        return nagyit(g["tiszta"].crop(box), k * 1.15).point(lambda v: 0 if v < 110 else 255)
    if valt == 5:
        return nagyit(g["tiszta"].crop(box), k).filter(ImageFilter.MaxFilter(3))
    raise ValueError(valt)


def _szoveg(ws) -> str:
    return " ".join(w["text"] for w in ws)


def szerepek(g) -> bool:
    """A cellák szerepe (menny/ar/ossz/term/datum/rsz) a fejlécből, ennek híján a tartalomból. True: kivonat-tábla."""
    fej = None
    for si, s in enumerate(g["sorok"]):
        tip = {}
        for c in s["cellak"]:
            for w in c["olv"][0].split():
                f = fejlec_szo(w)
                if f and f not in tip:
                    tip[f] = (c["c0"], c["c1"])
        if sum(1 for x in ("menny", "ar", "ossz") if x in tip) >= 2 and ("datum" in tip or "rsz" in tip or "term" in tip):
            fej = (si, tip)
            break
    g["fej"] = fej
    oszl = []
    for s in g["sorok"]:
        for c in s["cellak"]:
            for o in oszl:
                if abs(o["c0"] - c["c0"]) <= 6 and abs(o["c1"] - c["c1"]) <= 6:
                    o["n"] += 1
                    c["o"] = o
                    break
            else:
                o = {"c0": c["c0"], "c1": c["c1"], "n": 1, "datum": 0, "szam": 0, "rsz": 0}
                oszl.append(o)
                c["o"] = o
            t = c["olv"][0]
            if datum_olvas(t):
                c["o"]["datum"] += 1
            if re.fullmatch(r"[\d\s,.lI|db!]+", t) and re.search(r"\d", t):
                c["o"]["szam"] += 1
            if re.search(r"[A-Z]{2,4}\W?\d{2,4}", t):
                c["o"]["rsz"] += 1
    fo = [o for o in oszl if o["n"] >= 3]
    szer: dict = {}
    if fej:
        for r, (c0, c1) in fej[1].items():
            m = [o for o in fo if o["c0"] - 8 <= (c0 + c1) / 2 <= o["c1"] + 8]
            if m:
                szer[r] = max(m, key=lambda o: o["n"])
    if not all(r in szer for r in ("menny", "ar", "ossz")):
        szamos = sorted([o for o in fo if o["szam"] >= max(3, 0.5 * o["n"])], key=lambda o: o["c0"])
        if len(szamos) >= 3:
            szer["menny"], szer["ar"], szer["ossz"] = szamos[-3:]
    if "datum" not in szer:
        d = max(fo, key=lambda o: o["datum"], default=None)
        if d and d["datum"] >= 3:
            szer["datum"] = d
    if "rsz" not in szer:
        d = max(fo, key=lambda o: o["rsz"], default=None)
        if d and d["rsz"] >= 3:
            szer["rsz"] = d
    if "term" not in szer and "menny" in szer:
        bal = [o for o in fo if o["c1"] <= szer["menny"]["c0"] + 2 and o not in szer.values()]
        if bal:
            szer["term"] = max(bal, key=lambda o: o["c0"])
    for s in g["sorok"]:
        for c in s["cellak"]:
            for r, o in szer.items():
                if c.get("o") is o:
                    c["szerep"] = r
    tabla = all(r in szer for r in ("menny", "ar", "ossz")) and (fej is not None or "datum" in szer)
    g["tabla"] = tabla
    return tabla


VEG_RE = re.compile(r"v[eé]g[oöő0]?ssz", re.I)


def tranz_sorok(geoms) -> list[Sor]:
    out: list[Sor] = []
    for pi, g in enumerate(geoms):
        if not g.get("tabla"):
            continue
        fej_si = g["fej"][0] if g["fej"] else -1
        utolso = None
        for si, s in enumerate(g["sorok"]):
            if si <= fej_si:
                continue
            c = {cc["szerep"]: cc for cc in s["cellak"] if cc.get("szerep")}
            szoveg = " | ".join(cc["olv"][0] for cc in s["cellak"])
            s["szoveg"] = szoveg
            fejszavak = sum(1 for cc in s["cellak"] if fejlec_szo(cc["olv"][0].split()[0] if cc["olv"][0].split() else ""))
            if VEG_RE.search(ekezet_nelkul(szoveg)) or re.search(r"\bbr\.?\)|\(br", szoveg) or fejszavak >= 2:
                utolso = None
                continue
            if "ossz" in c and ("menny" in c or "ar" in c):
                sor = Sor(oldal=pi + 1, szoveg=szoveg, cella=c, sav=(s["y0"], s["y1"]))
                out.append(sor)
                utolso = sor
            elif utolso is not None and utolso.oldal == pi + 1 and not re.search(r"\d{3}", szoveg):
                folyt = " ".join(cc["olv"][0] for cc in s["cellak"] if cc.get("szerep") == "term")
                if folyt:
                    utolso.folyt.append(folyt)
            else:
                utolso = None
    return out


def _ndig(v: float, tiz: int) -> int:
    return len(str(int(round(abs(v) * 10 ** tiz))))


def tanul(sorok: list[Sor]) -> dict:
    """A biztos sorokból: cella-tintaszélesség ~ számjegyek száma (egységár, összeg), ismétlődő egységárak."""
    biztos = [s for s in sorok if s.ok and s.margo >= 2.0 and s.koltseg < 2.0]
    prior: dict = {"szel": {}, "arak": set()}
    for r, attr, tiz in (("ar", "p", 2), ("ossz", "a", 0)):
        pts = [(_ndig(getattr(s, attr), tiz), s.cella[r]["i1"] - s.cella[r]["i0"]) for s in biztos]
        if len(pts) >= 6 and len({n for n, _ in pts}) >= 2:
            n = len(pts)
            mx = sum(x for x, _ in pts) / n
            my = sum(y for _, y in pts) / n
            sxx = sum((x - mx) ** 2 for x, _ in pts)
            b = sum((x - mx) * (y - my) for x, y in pts) / sxx
            if b > 2:
                prior["szel"][r] = (my - b * mx, b)
    cnt = Counter(round(s.p, 2) for s in biztos)
    prior["arak"] = {p for p, c in cnt.items() if c >= 2}
    return prior


def _bunt(jel: dict, r: str, cella: dict, prior: Optional[dict]) -> dict:
    if not prior:
        return jel
    out = dict(jel)
    sz = prior["szel"].get(r)
    if sz:
        a0, b = sz
        w = cella["i1"] - cella["i0"]
        for v in out:
            elter = abs(w - (a0 + b * _ndig(v, TIZ[r]))) / b
            if elter > 0.6:
                out[v] += 6.0 * (elter - 0.6) + 1.0
    if r == "ar" and prior["arak"]:
        for v in out:
            if round(v, 2) in prior["arak"]:
                out[v] -= 1.0
    return out


def jelolt_terkep(sor: Sor, prior=None) -> dict:
    jel = {}
    for r in ("menny", "ar", "ossz"):
        c = sor.cella[r]
        lat = list(c.get("lat", []))
        lat.append({v: x + 0.7 for v, x in jeloltek(c["olv"][0], TIZ[r]).items()})
        jel[r] = _bunt(egyesit(lat), r, c, prior)
    return jel


def dont(sor: Sor, prior=None) -> None:
    sor.ok = False
    if not all(r in sor.cella for r in ("menny", "ar", "ossz")):
        return
    jel = jelolt_terkep(sor, prior)
    h = harmas(jel["menny"], jel["ar"], jel["ossz"])
    if h is None:
        sor.megoldasok = []
        return
    best, masik, sol = h
    sor.megoldasok = sol[:20]
    sor.koltseg, sor.q, sor.p, sor.a = best
    sor.margo = (masik[0] - best[0]) if masik else 99.0
    if sor.margo >= MARGO and sor.koltseg <= KUSZOB:
        sor.ok = True
        sor.mod = "aritmetika"


def _cimke_szam(geoms, minta: re.Pattern, oldalak) -> list[tuple]:
    """(oldal-index, sáv, cella, szavak) a címkés sorokra (pl. 'Tranzakciók száma', 'végösszege')."""
    out = []
    for pi in oldalak:
        g = geoms[pi]
        for s in g["sorok"]:
            for c in s["cellak"]:
                if minta.search(ekezet_nelkul(c["olv"][0])):
                    out.append((pi, s, c))
    return out


def _szam_ujraolvas(geoms, helyek, tiz=0) -> dict[float, float]:
    """A címke utáni szám (ugyanabban vagy a következő cellában) újraolvasása több változatban -> {érték: költség}."""
    kepek, n = [], 0
    for pi, s, c, x0, x1 in helyek:
        g = geoms[pi]
        box = (max(0, int(x0) - 4), max(0, s["y0"] - PAD), min(g["W"], int(x1) + 4), min(g["H"], s["y1"] + PAD))
        for valt_k, kep in ((1.0, g["tiszta"]), (1.35, g["tiszta"]), (0.8, g["n"])):
            kepek.append(nagyit(kep.crop(box), g["k"] * valt_k))
        n += 1
    if not kepek:
        return {}
    lat = []
    for lang in ("eng", "hun"):
        for ws in motor.hocr(kepek, 7, "0123456789 ", lang):
            lat.append(racs_jeloltek(ws, tiz))
    return egyesit([d for d in lat if d])


def _szamszavak(c, g, tiz):
    """A cella szám-szavainak x-tartománya (oldal-koordinátában): az első számjegyes szótól a sor végéig / 'Ft'-ig."""
    ws = c.get("szavak") or []
    xs = [(w["x0"], w["x1"]) for w in ws if re.search(r"\d", w["text"])]
    if not xs:
        return None
    return min(x for x, _ in xs), max(x for _, x in xs)


def dokumentum(kepek: list) -> Kivonat:
    """Szkennelt kivonat oldalképei -> Kivonat (ellenőrzött sorok + figyelmeztetések)."""
    with ThreadPoolExecutor(min(4, max(1, len(kepek)))) as ex:
        geoms = list(ex.map(oldal_geom, kepek))
    # 1. kör: minden cella, szűrő nélkül (hun)
    kepl, hol = [], []
    for pi, g in enumerate(geoms):
        for s in g["sorok"]:
            for c in s["cellak"]:
                kepl.append(cella_kep(g, s, c))
                hol.append((g, c))
    for (g, c), ws in zip(hol, motor.tsv(kepl, 7, None, "hun")):
        k = g["k"]
        x_eltol = max(0, c["i0"] - 4)
        for w in ws:
            w["x0"] = x_eltol + (w["left"] - 10) / k
            w["x1"] = x_eltol + (w["left"] + w["width"] - 10) / k
        c["szavak"] = ws
        c["olv"] = [_szoveg(ws)]
    for g in geoms:
        szerepek(g)
    ki = Kivonat(sorok=[], oldalak_tabla=[bool(g.get("tabla")) for g in geoms])
    if not any(ki.oldalak_tabla):
        return ki
    sorok = tranz_sorok(geoms)
    # 2. kör: szám-cellák szűrővel, karakter-alternatívákkal (eng)
    _olvas_szamcellak(geoms, sorok, 0, "eng", 7)
    for s in sorok:
        dont(s)
    prior = tanul(sorok)
    for s in sorok:
        dont(s, prior)
    for valt, lang, psm in VALTOZATOK:
        nyitott = [s for s in sorok if not s.ok]
        if not nyitott:
            break
        _olvas_szamcellak(geoms, nyitott, valt, lang, psm)
        for s in nyitott:
            dont(s, prior)
    ki.sorok = sorok
    _szoveg_mezok(geoms, sorok)
    _fejadatok(geoms, ki)
    _egyeztet(ki)
    return ki


def _olvas_szamcellak(geoms, sorok: list[Sor], valt: int, lang: str, psm: int) -> None:
    for r in ("menny", "ar", "ossz"):
        lista = [s for s in sorok if r in s.cella]
        if not lista:
            continue
        kepl = [cella_kep(geoms[s.oldal - 1], {"y0": s.sav[0], "y1": s.sav[1]}, s.cella[r], valt) for s in lista]
        for s, ws in zip(lista, motor.hocr(kepl, psm, SZURO[r], lang)):
            c = s.cella[r]
            c["olv"].append(_szoveg(ws))
            c.setdefault("lat", []).append(racs_jeloltek(ws, TIZ[r]))


def _szoveg_mezok(geoms, sorok: list[Sor]) -> None:
    """Termék (alfajta), egység, dátum, rendszám soronként; a bizonytalan termék-/dátumcellák újraolvasva."""
    def termek_dont(s: Sor):
        tc = s.cella.get("term")
        szovegek = (tc["olv"] if tc else []) + s.folyt
        best = (None, None, 99)
        for t in szovegek:
            r = termek_osztaly(t)
            if r[2] < best[2]:
                best = r
        return best
    ujra = [s for s in sorok if "term" in s.cella and termek_dont(s)[0] is None]
    if ujra:
        for valt, lang in ((1, "hun"), (0, "eng"), (3, "hun"), (5, "hun")):
            nyitott = [s for s in ujra if termek_dont(s)[0] is None]
            if not nyitott:
                break
            kepl = [cella_kep(geoms[s.oldal - 1], {"y0": s.sav[0], "y1": s.sav[1]}, s.cella["term"], valt)
                    for s in nyitott]
            for s, ws in zip(nyitott, motor.tsv(kepl, 7, None, lang)):
                s.cella["term"]["olv"].append(_szoveg(ws))
    for s in sorok:
        alf, nev, _ = termek_dont(s)
        s.alfajta, s.termek = alf, nev
        s.termek_mod = "ocr" if alf else ""
        menny_olv = " ".join(s.cella["menny"]["olv"]) if "menny" in s.cella else ""
        s.egyseg = "db" if re.search(r"\bd\s?b\b|\d\s?db", menny_olv) else "kg" if re.search(r"\bkg\b", menny_olv) else "l"
        if s.egyseg == "db" and s.alfajta in ("gazolaj", "benzin", "lpg"):
            s.alfajta, s.termek_mod = None, ""  # üzemanyagot nem árulnak darabra: ellentmondás
    # termék az egységárból: ha egy egységár a biztos sorokban mindig ugyanahhoz a (nem üzemanyag) termékhez tartozik
    ar_termek: dict = {}
    for s in sorok:
        if s.ok and s.alfajta:
            ar_termek.setdefault(round(s.p, 2), set()).add((s.alfajta, s.termek))
    for s in sorok:
        if s.ok and not s.alfajta:
            t = ar_termek.get(round(s.p, 2))
            if t and len(t) == 1:
                alf, nev = next(iter(t))
                n_ugyanaz = sum(1 for x in sorok if x.ok and x.alfajta == alf and round(x.p, 2) == round(s.p, 2))
                if alf == "nem_uzemanyag" and n_ugyanaz >= 2:
                    s.alfajta, s.termek, s.termek_mod = alf, nev, f"egységár ({s.p:.2f} Ft) alapján"
    # dátum: cella-olvasat; ha nem olvasható, és az előző és a következő sor dátuma azonos (időrendes kivonat): az
    for s in sorok:
        dc = s.cella.get("datum")
        s.datum = datum_olvas(dc["olv"][0]) if dc else None
        s.datum_mod = "ocr" if s.datum else ""
        rc = s.cella.get("rsz")
        s.rendszam = rendszam_olvas(rc["olv"][0]) if rc else None
    honapok = Counter(s.datum[:7] for s in sorok if s.datum)
    fo_honap = honapok.most_common(1)[0][0] if honapok else None
    for s in sorok:
        if s.datum and fo_honap and s.datum[:7] != fo_honap and honapok[s.datum[:7]] == 1:
            s.datum, s.datum_mod = None, ""  # egyedi, kilógó hónap: OCR-hiba gyanú
    for i, s in enumerate(sorok):
        if s.datum:
            continue
        elo = next((x.datum for x in reversed(sorok[:i]) if x.datum), None)
        uto = next((x.datum for x in sorok[i + 1:] if x.datum), None)
        if elo and elo == uto:
            s.datum, s.datum_mod = elo, "a szomszédos sorok azonos dátumából (időrendes kivonat)"
        elif elo or uto:
            s.datum, s.datum_mod = (elo or uto), "nem olvasható – a szomszédos sor dátuma (csak az időszakhoz)"


TRANZ_RE = re.compile(r"tranzakci\w*\s+sz[aá]m", re.I)
KIVSZAM_RE = re.compile(r"kivonat\s*sz[aá]m", re.I)
HONAP = ["januar", "februar", "marcius", "aprilis", "majus", "junius", "julius", "augusztus", "szeptember", "oktober",
         "november", "december"]


def _fejadatok(geoms, ki: Kivonat) -> None:
    # tranzakciók száma: a címke-cella melletti (következő) cella
    for pi, s, c in _cimke_szam(geoms, TRANZ_RE, range(len(geoms))):
        i = s["cellak"].index(c)
        jel = None
        if re.search(r"\d", c["olv"][0]):
            xs = _szamszavak(c, geoms[pi], 0)
            if xs:
                jel = _szam_ujraolvas(geoms, [(pi, s, c, xs[0], xs[1])])
        elif i + 1 < len(s["cellak"]):
            nc = s["cellak"][i + 1]
            jel = _szam_ujraolvas(geoms, [(pi, s, nc, nc["i0"], nc["i1"])])
        if jel:
            v, cost = min(jel.items(), key=lambda x: x[1])
            if cost < 3 and v == int(v):
                ki.tranz_szam = int(v)
        break
    for pi, s, c in _cimke_szam(geoms, KIVSZAM_RE, range(len(geoms))):
        i = s["cellak"].index(c)
        t = c["olv"][0]
        m = re.search(r"sz[aá]m\w*\s*:?\s*(\S+)", t)
        if m:
            ki.kivonatszam = m.group(1)
        elif i + 1 < len(s["cellak"]):
            ki.kivonatszam = s["cellak"][i + 1]["olv"][0].strip() or None
        break
    for g in geoms:
        for s in g["sorok"][:12]:
            t = ekezet_nelkul(" ".join(c["olv"][0] for c in s["cellak"])).lower()
            m = re.search(r"(20\d\d)\.?\s*(" + "|".join(HONAP) + ")", t)
            if m:
                ki.honap = f"{m.group(1)}-{HONAP.index(m.group(2)) + 1:02d}"
                break
        if ki.honap:
            break
    # végösszeg: az utolsó oldal(ak) 'végösszege' sora
    for pi, s, c in reversed(_cimke_szam(geoms, VEG_RE, range(len(geoms)))):
        xs = _szamszavak(c, geoms[pi], 0)
        if not xs:
            continue
        jel = _szam_ujraolvas(geoms, [(pi, s, c, xs[0], xs[1])])
        if jel:
            ki.vegosszeg_jeloltek = jel
            v, cost = min(jel.items(), key=lambda x: x[1])
            ki.vegosszeg = v
        break


def _egyeztet(ki: Kivonat) -> None:
    """Végösszeg és tranzakciószám; egyetlen nyitott sor a végösszegből eldönthető (ha egyértelmű)."""
    jel = ki.vegosszeg_jeloltek
    nyitott = [s for s in ki.sorok if not s.ok]
    ossz = sum(s.a for s in ki.sorok if s.ok)
    if jel and len(nyitott) == 1:
        s = nyitott[0]
        lehet = []
        for t, ct in sorted(jel.items(), key=lambda x: x[1])[:5]:
            kell = t - ossz
            for cost, q, p, a in s.megoldasok:
                if abs(a - kell) < 0.5:
                    lehet.append((ct + cost, q, p, a, t))
        if lehet and len({(x[1], x[3]) for x in lehet}) == 1:
            _, s.q, s.p, s.a, t = min(lehet)
            s.ok, s.mod = True, "vegosszeg"
            ki.vegosszeg = t
            ossz += s.a
            nyitott = []
    if jel and not nyitott and not any(abs(t - ossz) < 0.5 for t in jel):
        # minden sor "ellenőrzött", de a Σ nem egyezik: ha pontosan egy sor egyetlen alternatív (szintén q × p = a)
        # megoldása hozza ki a végösszeget, az a hiba – különben marad a figyelmeztetés
        javit = []
        for s in ki.sorok:
            for cost, q, p, a in s.megoldasok:
                if abs(a - s.a) < 0.5:
                    continue
                for t, ct in jel.items():
                    if abs(ossz - s.a + a - t) < 0.5 and ct < 3:
                        javit.append((s, q, p, a, t))
        if len({(id(x[0]), x[1], x[3]) for x in javit}) == 1:
            s, q, p, a, t = javit[0]
            ossz += a - s.a
            s.q, s.p, s.a, s.mod = q, p, a, "vegosszeg"
    if jel:
        talalt = [t for t, c in jel.items() if abs(t - ossz) < 0.5]
        if not nyitott and talalt:
            ki.vegosszeg = talalt[0]
            ki.egyezik = True
        else:
            ki.egyezik = False if not nyitott else None
    if ki.egyezik is False:
        ki.figyelmeztetesek.append(
            f"a soronként ellenőrzött összegek Σ = {ossz:,.0f} Ft, a kivonat végösszege {ki.vegosszeg:,.0f} Ft – "
            f"legalább egy sor hibásan olvasott, kézi ellenőrzés kell".replace(",", " "))
    if ki.tranz_szam is not None and ki.tranz_szam != len(ki.sorok):
        ki.figyelmeztetesek.append(f"a kivonat szerint {ki.tranz_szam} tranzakció, a szkenről {len(ki.sorok)} "
                                   f"tranzakciósort ismertünk fel – kézi ellenőrzés kell")
