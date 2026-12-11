"""Bemenet: fájl -> alap.Dokumentum (oldalak szavakkal, koordinátákkal).

- `dokumentum(path, rel)`: a típust a TARTALOM (mágikus bájtok) dönti el, nem a kiterjesztés.
  PDF: oldalanként pdfplumber-szavak (PDF-pontban, az oldal bal felső sarkától). Ha az oldalon nincs érdemi
  szövegréteg (< 30 érdemi karakter), vagy a szövegréteg szemét (hibás betűkódolás, rossz szkenner-OCR), az oldalt
  300 dpi-n rendereljük és `ocr.oldal_ocr`-rel olvassuk (pixelkoordináták, kep az oldalon). A /Rotate-et a pdfium
  renderelése és a pdfminer is alkalmazza.
  Kép (jpg/png/tiff többoldalas/webp/bmp/gif/heic): EXIF-forgatás, alfa fehérre lapítva, dekompressziós-bomba
  védelem, túl nagy kép kicsinyítése -> képkockánként `ocr.oldal_ocr`.
  `path` lehet útvonal-lista is (egy dokumentum több képfájlból, lásd `csoportosit`).
- Sérült / jelszavas / ismeretlen fájl: `Dokumentum(hiba=...)`, soha nem dob kivételt.
- `csoportosit(paths)`: `<alap>_1.oldal.jpg, <alap>_2.oldal.jpg …` -> egy csoport, oldalszám szerint rendezve.
"""
from __future__ import annotations

import io
import os
import re
import threading
import unicodedata
import warnings
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Sequence, Union

from PIL import Image, ImageOps

from .alap import Dokumentum, Oldal, Szo

CEL_DPI = 300
MIN_SZOVEG = 30                 # ennél kevesebb érdemi karakter = nincs szövegréteg
MAX_OLDAL_PIXEL = 36_000_000    # egy oldalkép legfeljebb ennyi pixel (A2 @ 300 dpi)
MAX_DEKOD_PIXEL = 180_000_000   # nem-JPEG kép teljes dekódolásának felső határa (dekompressziós bomba)
MAX_JPEG_PIXEL = 2_000_000_000  # JPEG: draft-módú (1/2..1/8) dekódolással ekkoráig olvasható
MAX_OLDALAK = 200
X_TURES = 1.5                   # pdfplumber x_tolerance: a „12 345” ezres-tagolású szám két szó maradjon
KEP_FEDES_SZKEN = 0.8           # egy kép ennyit fed: szkennelt oldal (natív dpi-n renderelve)
KEP_FEDES_VEGYES = 0.5          # ennyi képfedés: láthatatlan szövegréteg -> saját OCR; látható -> vegyes oldal
VEGYES_MAX_SZOVEG = 400         # ... ha a szövegréteg ennél kevesebb érdemi karakter
PARHUZAMOS = max(1, min(4, (os.cpu_count() or 2) // 2))

_LABLEC = re.compile(r"FIKTÍV (?:MINTA|TESZT)ADAT.*|^\s*\d+\s*/\s*\d+\s*$|\d+\.\s*oldal\s*$|^\s*-?\s*\d+\s*-?\s*$", re.I)
_PDFIUM_ZAR = threading.RLock()  # a pdfium nem szálbiztos
_PIL_ZAR = threading.Lock()
_HEIF = {"kesz": False, "ok": False}

# ================================================================= szövegréteg-minőség (szemét-OCR felismerése)
MAGYAR_BETU = "aábcdeéfghiíjklmnoóöőpqrstuúüűvwxyzäôõûũ"
MAGANHANGZO = set("aáeéiíoóöőuúüűyäôõû")
# gyakori magyar szavak / számla-szókincs: a „szótárszerű” tokenek aránya (csak megerősítés, nem feltétel)
SZOTAR = set("""
a az és is nem van volt lesz meg ha de hogy mint vagy illetve szerint alapján után előtt között alatt felett össz
összesen összeg összege végösszeg nettó bruttó áfa áfával áfás fizetendő fizetés fizetési határidő módja átutalás
készpénz bankkártya számla számlaszám számla száma sorszám sorszáma kelte kelt dátum dátuma teljesítés teljesítési
időszak elszámolási elszámolás elszámolt fogyasztás fogyasztási mennyiség mennyisége egységár egység egységára ár díj
díjak díja alapdíj energiadíj rendszerhasználati villamos energia villamosenergia földgáz gáz víz csatorna távhő
hulladék üzemanyag gázolaj benzin dízel diesel liter kwh mwh gj mj kg db darab tonna adószám adószáma vevő eladó
szállító vásárló címe cím név neve ügyfél ügyfélszám azonosító felhasználási hely mérő mérőállás mérőóra nyitó záró
leolvasás leolvasott tétel tételek megnevezés termék szolgáltatás szolgáltató kft zrt bt nyrt kht budapest utca út tér
körút oldal kivonat tranzakció tranzakciók kártya kártyaszám rendszám kút helyesbítő helyesbített eredeti különbözet
sztornó módosító számlázott fizetve befizetés egyenleg tartozás túlfizetés jóváírás terhelés kedvezmény engedmény
megjegyzés közlemény bankszámlaszám iban swift telefon email honlap www ügyfélszolgálat oka téves hiba helyes január
február március április május június július augusztus szeptember október november december hó havi negyedéves éves
napelem termelés termelt betáplált vételezett hálózat hálózati teljesítmény fázis zóna tarifa nappali éjszakai csúcs
hőmennyiség hőérték égéshő fűtés melegvíz hmv légköbméter köbméter mérési pont pod hrsz ksh teáor vtsz szj ft huf eur
forint euró százalék kulcs adó adóalap adóösszeg jövedéki termékdíj környezetvédelmi tanúsítvány garancia származási
megújuló forrásból zöld igazolás átvételi átadás átvevő átadó ewc kód gyűjtés szállítás kezelés lerakás veszélyes
nem-veszélyes palack propán bután pb lpg autógáz adblue mosó olaj motorolaj kenőolaj kávé szendvics pihenő
""".split())
# magyar betűgyakoriság (%, írott szöveg) – az eltolt betűkódolás / betűleves ettől messze esik
BETU_GYAKORISAG = {
    "a": 8.89, "á": 3.44, "b": 1.93, "c": 0.56, "d": 1.88, "e": 9.99, "é": 3.79, "f": 0.82, "g": 3.31, "h": 1.30,
    "i": 4.20, "í": 0.65, "j": 1.15, "k": 5.11, "l": 6.36, "m": 3.10, "n": 5.42, "o": 4.09, "ó": 0.99, "ö": 1.04,
    "ő": 0.86, "p": 1.17, "q": 0.01, "r": 4.63, "s": 6.06, "t": 7.06, "u": 1.18, "ú": 0.36, "ü": 0.53, "ű": 0.43,
    "v": 1.98, "w": 0.05, "x": 0.05, "y": 2.07, "z": 4.29,
}
_SZO = re.compile(r"[^\W\d_]+(?:[-'’][^\W\d_]+)*")
_SZAM_TOKEN = re.compile(r"[-−–+]?(?:\d{1,3}(?:[  .,]\d{3})+|\d+)(?:[.,]\d+)*[.,]?%?$")
# azonosító / dátum / rendszám: NAGYBETŰ-szám szegmensek elválasztóval (KMG-2025-391004, 2025.07.07, ABC-123, 12/A)
_KOD_TOKEN = re.compile(r"(?:[A-ZÁÉÍÓÖŐÚÜŰ0-9]+[-/.:_])+[A-ZÁÉÍÓÖŐÚÜŰ0-9]+[.]?$|[A-Z]{1,6}\d+[A-Z]?$|\d+[A-Z]{1,2}$")
EGYSEGEK = ("kWh|MWh|GWh|kW|MW|Wh|W|m3|m³|m2|m²|dm3|l|L|ltr|kg|t|db|Ft|HUF|EUR|€|%|GJ|MJ|km|h|nap|hó|év|"
            "°C|C|bar|kVA|A|V|g|q|t/év|Ft/l|Ft/kWh|Ft/m3|Ft/db")
_MERTEK_TOKEN = re.compile(rf"[-−]?\d+(?:[.,]\d+)?(?:{EGYSEGEK})[.,:;)]?$|(?:m|dm|km|CO|NO|SO|PM|Q|A|H)[0-9]{{1,2}}[³²]?$|"
                           r"m[³²]$|\d{1,2}(?:-?(?:es|as|os|ös|ik|én|án|a|e|i|jén))$", re.I)
_SZO_ELVALASZTO = re.compile(r"[-/.,:()+&’']")  # ezek lehetnek szó / szám között egy tokenen belül
_PUNKT = set(".,;:!?()[]{}\"'„”“’-–—/\\%&@#*+=<>|_~^`$€§°…·•")


@dataclass
class Minoseg:
    szemet: bool
    pont: float            # 0 = szemét, 1 = tiszta szöveg
    tokenek: int
    rossz_karakter: float  # pótlójel, magánhasználatú kód, vezérlő, (cid:…)
    furcsa_token: float    # se szó, se szám, se kód (betű-szám-jel keverék)
    betu_hasonlosag: float  # a betűeloszlás koszinusz-hasonlósága a magyarhoz (1 = magyar)
    szotar: float          # gyakori magyar szó aránya a betűs tokenek között
    ok: str


def _szo_hiheto(w: str) -> bool:
    """Egy betűs token alakra lehet-e szó (kis/nagy/kezdőbetűs/CamelCase, magán- és mássalhangzó-eloszlás)."""
    if len(w) <= 2:
        return True
    if "-" in w or "'" in w or "’" in w:
        return all(_szo_hiheto(r) for r in re.split(r"[-'’]", w) if r)
    belso_nagy = sum(1 for c in w[1:] if c.isupper())
    if not (w.islower() or w.isupper() or belso_nagy <= 2):
        return False
    if any(c.isalpha() and not ("a" <= c.lower() <= "z" or c.lower() in MAGYAR_BETU) for c in w):
        # nem latin betű (görög, cirill, …): csak akkor fogadjuk el, ha a szó egységesen az
        return all(unicodedata.name(c, "").split(" ")[0] == unicodedata.name(w[0], "").split(" ")[0] for c in w)
    kis = w.lower()
    mgh = sum(1 for c in kis if c in MAGANHANGZO)
    if len(w) <= 5 and w.isupper():
        return True  # rövidítés: KFT, ZRT, POD, HMV, ÁFA
    if mgh == 0:
        return len(w) <= 4 or kis in SZOTAR  # rövidítés: Kft, krt, hrsz, kWh, Nyrt
    if mgh / len(kis) > 0.8:
        return False
    if re.search(r"[^aáeéiíoóöőuúüűyäôõû]{6,}", kis):
        return False
    return not re.search(r"(.)\1\1", kis)


def _token_rendben(t: str) -> bool:
    if _SZAM_TOKEN.match(t) or _KOD_TOKEN.match(t) or _MERTEK_TOKEN.match(t):
        return True
    if _SZO.fullmatch(t):
        return _szo_hiheto(t)
    if t.count("@") == 1 and re.fullmatch(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", t):
        return True
    if re.match(r"(?:https?://|www\.)[\w.-]+", t, re.I):
        return True
    # összetett token („Fizetendő:12”, „2025.01.01-2025.01.31”, „kWh/hó”, „(fiktív)”): csak megengedett
    # elválasztó lehet a darabok között, és minden darab önmagában rendben van
    if re.search(r"[^\w\-/.,:()+&’'%³²°€]", t):
        return False
    darabok = [d for d in _SZO_ELVALASZTO.split(t) if d]
    return bool(darabok) and all(
        (_SZO.fullmatch(d) and _szo_hiheto(d)) or _SZAM_TOKEN.match(d) or _KOD_TOKEN.match(d) or _MERTEK_TOKEN.match(d)
        for d in darabok)


def _betu_hasonlosag(s: str) -> tuple[float, int]:
    db: dict[str, int] = {}
    for c in s.lower():
        if c.isalpha():
            db[c] = db.get(c, 0) + 1
    n = sum(db.values())
    if not n:
        return 1.0, 0
    skal = sum(BETU_GYAKORISAG.get(c, 0.0) * v for c, v in db.items())
    na = sum(v * v for v in db.values()) ** 0.5
    nb = sum(v * v for v in BETU_GYAKORISAG.values()) ** 0.5
    return skal / (na * nb), n


def szoveg_minoseg(s: str) -> Minoseg:
    """A PDF-szövegréteg olvashatósága. Szemét: hibás betűkódolás (pótlójelek, (cid:12), eltolt kódok), a szkenner
    rossz OCR-ja (betű-szám-jel keverék tokenek, írásjel-leves), vagy nem magyar betűeloszlású betűsor."""
    s = s or ""
    nem_ures = [c for c in s if not c.isspace()]
    n = len(nem_ures)
    if n == 0:
        return Minoseg(False, 1.0, 0, 0.0, 0.0, 1.0, 0.0, "üres")
    cid = len(re.findall(r"\(cid:\d+\)", s))
    rossz = sum(1 for c in nem_ures if c == "�" or unicodedata.category(c) in ("Co", "Cc", "Cs", "Cn"))
    rossz_arany = min(1.0, (rossz + cid * 6) / n)
    tokenek = [t.strip(".,;:!?()[]{}\"'„”“’") for t in s.replace("(cid:", " (cid:").split()]
    tokenek = [t for t in tokenek if t]
    furcsa = betus = szotarban = 0
    for t in tokenek:
        if all(c in _PUNKT for c in t):
            # egy-két írásjel (–, :, /) és az ismételt jel (-----, ....., ****) rendben, a „;:.,~” leves nem
            furcsa += len(t) > 2 and len(set(t)) > 1
            continue
        if re.fullmatch(r"[*xX•]{3,}[-*xX•\d]*", t):  # maszkolt kártyaszám: ****1234, XXXX-XXXX-1234
            continue
        if _SZO.fullmatch(t):
            betus += 1
            szotarban += t.lower() in SZOTAR
        furcsa += not _token_rendben(t)
    furcsa_arany = furcsa / max(1, len(tokenek))
    szotar_arany = szotarban / betus if betus else 0.0
    hasonlo, betuk = _betu_hasonlosag(s)
    pont = 1.0 - 3.0 * furcsa_arany - 5.0 * rossz_arany - (2.0 * max(0.0, 0.85 - hasonlo) if betuk >= 60 else 0.0)
    pont = round(max(0.0, min(1.0, pont + min(0.15, szotar_arany / 2))), 3)
    ok = ""
    if rossz_arany > 0.05:
        ok = f"{rossz_arany:.0%} olvashatatlan karakter (hibás betűkódolás)"
    elif betuk >= 60 and hasonlo < 0.75:
        ok = f"a betűeloszlás nem magyar szövegé (hasonlóság {hasonlo:.2f}) – eltolt betűkódolás / betűleves"
    elif len(tokenek) >= 8 and furcsa_arany > 0.22:
        ok = f"a szavak {furcsa_arany:.0%}-a értelmetlen betű-/szám-/jelkeverék (rossz szkenner-OCR)"
    elif len(tokenek) >= 8 and pont < 0.45:
        ok = f"gyenge minőségű szövegréteg (pont {pont:.2f}, furcsa szavak {furcsa_arany:.0%})"
    return Minoseg(bool(ok), pont, len(tokenek), round(rossz_arany, 3), round(furcsa_arany, 3), round(hasonlo, 3),
                   round(szotar_arany, 3), ok or "rendben")


def erdemi(s: str) -> str:
    """A szöveg a fiktív fej-/lábléc és az oldalszám nélkül, szóközök nélkül (ennyi az érdemi tartalom)."""
    return "".join(_LABLEC.sub("", sor) for sor in (s or "").splitlines()).replace(" ", "").replace("\t", "")


def szemet(s: str) -> Optional[str]:
    """Ha a szövegréteg van, de olvashatatlan: az ok (szöveg); különben None."""
    if len(erdemi(s)) < MIN_SZOVEG:
        return None
    q = szoveg_minoseg(s)
    return q.ok if q.szemet else None


# ================================================================= típusfelismerés (mágikus bájtok)
def _kep_fajta(fej: bytes) -> Optional[str]:
    if fej[:3] == b"\xff\xd8\xff":
        return "jpeg"
    if fej[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if fej[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if fej[:4] in (b"II*\x00", b"MM\x00*", b"II+\x00", b"MM\x00+"):
        return "tiff"
    if fej[:4] == b"RIFF" and fej[8:12] == b"WEBP":
        return "webp"
    if fej[:2] == b"BM" and len(fej) >= 18 and int.from_bytes(fej[14:18], "little") in (12, 16, 40, 52, 56, 64, 108, 124):
        return "bmp"
    if fej[4:8] == b"ftyp":
        markak = {fej[8:12]} | {fej[i:i + 4] for i in range(16, min(len(fej), 64), 4)}
        if markak & {b"avif", b"avis"}:
            return "avif"
        if markak & {b"heic", b"heix", b"hevc", b"hevx", b"heim", b"heis", b"mif1", b"msf1"}:
            return "heif"
    if fej[:12] == b"\x00\x00\x00\x0cjP  \r\n\x87\n" or fej[:4] == b"\xff\x4f\xff\x51":
        return "jp2"
    return None


def fajta(path: Union[str, Path]) -> str:
    """'pdf' | 'kep' | 'ures' | 'egyeb' | 'nem_olvashato' – a fájl tartalma alapján."""
    try:
        with open(path, "rb") as f:
            fej = f.read(4096)
    except OSError:
        return "nem_olvashato"
    if not fej:
        return "ures"
    if fej[:5] == b"%PDF-" or b"%PDF-" in fej[:1024]:
        return "pdf"
    if _kep_fajta(fej):
        return "kep"
    return "egyeb"


# ================================================================= csoportosítás (<alap>_N.oldal.jpg)
_OLDAL_FAJL = re.compile(r"^(?P<alap>.+?)[ _-](?P<n>\d{1,3})\.oldal\.(?P<kit>[A-Za-z0-9]+)$", re.I)


def csoportosit(paths: Sequence[Union[str, Path]]) -> list[list[Union[str, Path]]]:
    """A több fájlra szkennelt dokumentum (`x_1.oldal.jpg`, `x_2.oldal.jpg`) egy csoport, oldalszám szerint;
    minden más fájl egyelemű csoport. A csoportok sorrendje az első előfordulás sorrendje."""
    csoportok: list[list] = []
    kulcs_index: dict[tuple, int] = {}
    szamok: dict[int, list[int]] = {}
    for p in paths:
        pp = Path(p)
        m = _OLDAL_FAJL.match(pp.name)
        if not m:
            csoportok.append([p])
            continue
        k = (str(pp.parent), m.group("alap").casefold())
        if k not in kulcs_index:
            kulcs_index[k] = len(csoportok)
            csoportok.append([])
            szamok[kulcs_index[k]] = []
        i = kulcs_index[k]
        csoportok[i].append(p)
        szamok[i].append(int(m.group("n")))
    for i, sz in szamok.items():
        csoportok[i] = [p for _, p in sorted(zip(sz, csoportok[i]), key=lambda t: t[0])]
    return csoportok


def _oldalszam(p: Union[str, Path]) -> Optional[int]:
    m = _OLDAL_FAJL.match(Path(p).name)
    return int(m.group("n")) if m else None


# ================================================================= OCR-hívás
def _ocr(kep: Image.Image, rel: str, n: int, dpi: Optional[float], megj: list[str]) -> Oldal:
    """ocr.oldal_ocr hívása; hiba esetén üres, hangosan megjelölt oldal (nem dob)."""
    try:
        from . import ocr  # lusta import: másik modul, a kontraktus szerint
        o = ocr.oldal_ocr(kep, rel, n)
    except Exception as e:  # noqa: BLE001
        return Oldal(rel, n, float(kep.width), float(kep.height), [], forras="ocr", kep=kep, dpi=dpi,
                     megjegyzesek=megj + [f"OCR-HIBA: az oldal nem olvasható ({type(e).__name__}: {e})"])
    o.fajl, o.oldal, o.forras = rel, n, "ocr"
    if o.kep is None:
        o.kep = kep
    if o.dpi is None:
        o.dpi = dpi
    if not o.szelesseg or not o.magassag:
        o.szelesseg, o.magassag = float(o.kep.width), float(o.kep.height)
    o.megjegyzesek = megj + list(o.megjegyzesek or [])
    return o


def _parhuzamos(feladatok: list) -> list[Oldal]:
    """feladatok: kész Oldal-ak vagy (OCR-t igénylő) argumentum nélküli hívhatók; az eredmény sorrendje a
    feladatoké. A hívhatók szálkészletben futnak (a tesseract külön folyamat, a GIL nem köti)."""
    hivhatok = [i for i, f in enumerate(feladatok) if callable(f)]
    out = list(feladatok)
    if len(hivhatok) <= 1 or PARHUZAMOS <= 1:
        for i in hivhatok:
            out[i] = feladatok[i]()
        return out
    with ThreadPoolExecutor(max_workers=min(PARHUZAMOS, len(hivhatok)), thread_name_prefix="bemenet") as ex:
        for i, o in zip(hivhatok, ex.map(lambda i: feladatok[i](), hivhatok)):
            out[i] = o
    return out


# ================================================================= képek
def _heif_regisztral() -> bool:
    if not _HEIF["kesz"]:
        _HEIF["kesz"] = True
        try:
            import pillow_heif
            pillow_heif.register_heif_opener()
            _HEIF["ok"] = True
        except Exception:  # noqa: BLE001
            _HEIF["ok"] = False
    return _HEIF["ok"]


def _megnyit_kep(adat: bytes) -> Image.Image:
    """Image.open a PIL saját bomba-ellenőrzése nélkül: a méretet mi ellenőrizzük dekódolás ELŐTT."""
    with _PIL_ZAR:
        regi = Image.MAX_IMAGE_PIXELS
        Image.MAX_IMAGE_PIXELS = None
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", Image.DecompressionBombWarning)
                return Image.open(io.BytesIO(adat))
        finally:
            Image.MAX_IMAGE_PIXELS = regi


def _dpi_info(fr: Image.Image) -> Optional[float]:
    d = fr.info.get("dpi")
    if not d:
        try:
            ex = fr.getexif()
            x, egys = ex.get(282), ex.get(296, 2)
            if x:
                d = (float(x) * (2.54 if egys == 3 else 1.0),) * 2
        except Exception:  # noqa: BLE001
            d = None
    try:
        x = float(min(d[0], d[1])) if d else 0.0
    except (TypeError, ValueError, IndexError):
        return None
    return x or None


def _hiheto_dpi(d: Optional[float], w: int, h: int) -> bool:
    """A tárolt dpi valódi-e: nem az alapértelmezett 72/96, és papírméretet ad (2"–40")."""
    if not d or d < 50 or d > 4800 or round(d) in (72, 96):
        return False
    return 2.0 <= max(w, h) / d <= 40.0


def _mod_8bit(fr: Image.Image, megj: list[str]) -> Image.Image:
    """Bármilyen PIL-mód -> 'L' vagy 'RGB'; az átlátszó kép fehér háttérre lapítva."""
    m = fr.mode
    if m in ("L", "RGB"):
        return fr
    if m == "1":
        return fr.convert("L")
    if m in ("RGBA", "LA", "La", "PA", "RGBa") or (m == "P" and "transparency" in fr.info):
        rgba = fr.convert("RGBA")
        hatter = Image.new("RGBA", fr.size, (255, 255, 255, 255))
        hatter.alpha_composite(rgba)
        megj.append("átlátszó kép: fehér háttérre lapítva")
        out = hatter.convert("RGB")
        return out.convert("L") if m in ("LA", "La") else out
    if m == "CMYK":
        icc = fr.info.get("icc_profile")
        if icc:
            try:
                from PIL import ImageCms
                forras = ImageCms.ImageCmsProfile(io.BytesIO(icc))
                return ImageCms.profileToProfile(fr, forras, ImageCms.createProfile("sRGB"), outputMode="RGB")
            except Exception:  # noqa: BLE001
                pass
        return fr.convert("RGB")
    if m.startswith("I;16") or m in ("I", "F"):
        f = fr.convert("F") if m != "F" else fr
        lo, hi = f.getextrema()
        if hi <= lo:
            return Image.new("L", fr.size, 255)
        return f.point(lambda v: (v - lo) * 255.0 / (hi - lo)).convert("L")
    return fr.convert("RGB")


def _kep_normal(fr: Image.Image, megj: list[str]) -> tuple[Image.Image, float]:
    """Képkocka -> ('L'/'RGB' kép, tényleges dpi): EXIF-forgatás, mód, kicsinyítés ~300 dpi / 36 MP alá."""
    d_tarolt = _dpi_info(fr)
    try:
        orient = fr.getexif().get(274, 1)
    except Exception:  # noqa: BLE001
        orient = 1
    if orient not in (None, 1):
        fr = ImageOps.exif_transpose(fr)
        megj.append(f"EXIF-tájolás ({orient}) alkalmazva")
    fr = _mod_8bit(fr, megj)
    w, h = fr.size
    if _hiheto_dpi(d_tarolt, w, h):
        d = float(d_tarolt)
    else:
        d = round(max(w, h) / 11.69, 1)  # A4 hosszú oldala 11,69"
    cel = CEL_DPI / d if d > 360 else 1.0
    if w * h * cel * cel > MAX_OLDAL_PIXEL:
        cel = (MAX_OLDAL_PIXEL / (w * h)) ** 0.5
    if cel < 0.999:
        uj = (max(1, round(w * cel)), max(1, round(h * cel)))
        fr = fr.resize(uj, Image.LANCZOS, reducing_gap=3.0)
        megj.append(f"lekicsinyítve {w}×{h} -> {uj[0]}×{uj[1]}")
        d *= cel
    else:
        fr = fr.copy()
    fr.info["dpi"] = (round(d, 1), round(d, 1))
    return fr, round(d, 1)


def _kep_kockak(adat: bytes) -> tuple[list[tuple[Optional[Image.Image], Optional[float], list[str]]], Optional[str]]:
    """Képfájl -> [(kép | None, dpi, megjegyzések)] képkockánként, vagy ([], hiba)."""
    kf = _kep_fajta(adat[:64])
    if not _heif_regisztral() and kf == "heif":
        return [], "HEIC/HEIF kép, de a pillow-heif nincs telepítve"
    try:
        im = _megnyit_kep(adat)
    except Exception as e:  # noqa: BLE001
        return [], f"a kép nem nyitható meg ({kf or 'ismeretlen'} formátum): {type(e).__name__}: {e}"
    out = []
    with im:
        formatum = im.format or (kf or "?").upper()
        kockak = getattr(im, "n_frames", 1) or 1
        megj0: list[str] = []
        if formatum != "TIFF" and kockak > 1:  # animált GIF/PNG/WEBP, MPO (2. kép = mélységtérkép): csak az első
            megj0.append(f"{formatum} {kockak} képkockával: csak az első képkocka olvasva")
            kockak = 1
        for i in range(min(kockak, MAX_OLDALAK)):
            megj = list(megj0)
            try:
                if i:
                    im.seek(i)
                if formatum == "TIFF":
                    try:
                        if int(im.tag_v2.get(254, 0)) & 1:  # NewSubfileType: előnézet, nem oldal
                            continue
                    except Exception:  # noqa: BLE001
                        pass
                w, h = im.size
                if formatum in ("JPEG", "MPO") and w * h > MAX_DEKOD_PIXEL:
                    if w * h > MAX_JPEG_PIXEL:
                        raise ValueError(f"túl nagy kép ({w}×{h} = {w * h / 1e6:.0f} MP) – kihagyva")
                    k = 1
                    while k < 8 and w * h / (k * k) > MAX_DEKOD_PIXEL / 4:
                        k *= 2
                    im.draft(im.mode if im.mode in ("L", "RGB", "CMYK", "YCbCr") else "RGB", (w // k, h // k))
                    megj.append(f"óriás JPEG ({w}×{h}) 1/{k} méretben dekódolva")
                elif w * h > MAX_DEKOD_PIXEL:
                    raise ValueError(f"túl nagy kép ({w}×{h} = {w * h / 1e6:.0f} MP, dekompressziós-bomba "
                                     f"védelem) – kihagyva")
                im.load()
                fr = im.copy()
                if "dpi" in im.info:
                    fr.info["dpi"] = im.info["dpi"]
                if kockak > 1:
                    megj.append(f"{formatum} {i + 1}/{kockak}. oldal")
                kep, d = _kep_normal(fr, megj)
                out.append((kep, d, megj))
            except Exception as e:  # noqa: BLE001
                out.append((None, None, megj + [f"KÉPHIBA: a képkocka nem dekódolható: {type(e).__name__}: {e}"]))
        if kockak > MAX_OLDALAK:
            out[-1][2].append(f"{kockak} oldalból csak az első {MAX_OLDALAK} olvasva")
    if not out:
        return [], "a képfájlban nincs olvasható képkocka"
    return out, None


def _kep_oldalak(adat: bytes, rel: str, elso: int) -> tuple[list, Optional[str]]:
    """Képfájl -> oldal-feladatok (hívhatók) elso, elso+1, … sorszámmal; vagy ([], hiba)."""
    kockak, hiba = _kep_kockak(adat)
    if hiba:
        return [], hiba
    feladatok = []
    for j, (kep, d, megj) in enumerate(kockak):
        n = elso + j
        if kep is None:
            feladatok.append(Oldal(rel, n, 0.0, 0.0, [], forras="ocr", megjegyzesek=megj))
        else:
            feladatok.append(lambda kep=kep, n=n, d=d, megj=megj: _ocr(kep, rel, n, d, megj))
    return feladatok, None


# ================================================================= PDF
def _pdf_szavak(pg) -> list[Szo]:
    bx0, btop = float(pg.bbox[0]), float(pg.bbox[1])
    szavak = []
    for w in pg.extract_words(keep_blank_chars=False, x_tolerance=X_TURES, y_tolerance=3, use_text_flow=False):
        t = w["text"].strip()
        if not t:
            continue
        szavak.append(Szo(t, float(w["x0"]) - bx0, float(w["top"]) - btop, float(w["x1"]) - bx0,
                          float(w["bottom"]) - btop))
    return szavak


def _kep_fedes(pg, w: float, h: float) -> float:
    """Az oldal területének mekkora részét fedik a képek (0–1)."""
    bx, by = float(pg.bbox[0]), float(pg.bbox[1])
    fedes = 0.0
    for im in pg.images:
        a = max(0.0, min(float(im["x1"]), bx + w) - max(float(im["x0"]), bx)) * \
            max(0.0, min(float(im["bottom"]), by + h) - max(float(im["top"]), by))
        fedes += a / max(1.0, w * h)
    return min(1.0, fedes)


def _lathatatlan_arany(adat: bytes, i: int) -> float:
    """Az oldal szövegobjektumainak hányada láthatatlan (render mode 3 = szkenner-OCR réteg)."""
    import pypdfium2 as pdfium
    import pypdfium2.raw as pr
    with _PDFIUM_ZAR:
        doc = pdfium.PdfDocument(adat)
        try:
            page = doc[i]
            try:
                modok = [pr.FPDFTextObj_GetTextRenderMode(o.raw) for o in page.get_objects(max_depth=4)
                         if o.type == pr.FPDF_PAGEOBJ_TEXT]
            finally:
                page.close()
        finally:
            doc.close()
    return sum(1 for m in modok if m == pr.FPDF_TEXTRENDERMODE_INVISIBLE) / len(modok) if modok else 0.0


def _nativ_dpi(pg, w: float, h: float) -> Optional[float]:
    """Szkennelt oldal (egy kép fedi a lap ≥ 80%-át): a kép natív felbontása dpi-ben, különben None."""
    try:
        for im in pg.images:
            iw, ih = float(im["x1"]) - float(im["x0"]), float(im["bottom"]) - float(im["top"])
            if iw * ih >= KEP_FEDES_SZKEN * w * h and im.get("srcsize"):
                sw, sh = im["srcsize"]
                d = min(float(sw) / (iw / 72.0), float(sh) / (ih / 72.0))
                return d if d > 0 else None
    except Exception:  # noqa: BLE001
        return None
    return None


def _render(adat: bytes, i: int, nativ: Optional[float] = None) -> tuple[Image.Image, float, list[str]]:
    """A PDF i. oldala 300 dpi-n (óriás oldalnál a pixelkorlát alatt), a /Rotate alkalmazva. Szkennelt oldalt,
    amelynek képe 300 dpi-nél kisebb felbontású, a natív felbontáson renderelünk (a felskálázás az OCR dolga,
    és így a valódi dpi-t látja – a 300 dpi-re bilineárisan felhúzott kép rosszabbul olvasható)."""
    import pypdfium2 as pdfium
    megj: list[str] = []
    with _PDFIUM_ZAR:
        doc = pdfium.PdfDocument(adat)
        try:
            page = doc[i]
            try:
                w_pt, h_pt = page.get_size()
                dpi = float(CEL_DPI)
                if nativ and nativ < CEL_DPI - 10:
                    dpi = max(70.0, nativ)
                    megj.append(f"szkennelt oldal: a kép natív felbontása {nativ:.0f} dpi – azon renderelve")
                if (w_pt / 72 * dpi) * (h_pt / 72 * dpi) > MAX_OLDAL_PIXEL:
                    dpi = (MAX_OLDAL_PIXEL / ((w_pt / 72) * (h_pt / 72))) ** 0.5
                    megj.append(f"nagy oldal ({w_pt / 72:.1f}×{h_pt / 72:.1f}\") – {dpi:.0f} dpi-n renderelve")
                bm = page.render(scale=dpi / 72, draw_annots=True)
                kep = bm.to_pil().convert("RGB")
                bm.close()
            finally:
                page.close()
        finally:
            doc.close()
    kep.info["dpi"] = (round(dpi, 1), round(dpi, 1))
    return kep, dpi, megj


def _vegyes(o: Oldal, szavak: list[Szo], skala: float) -> Oldal:
    """Vegyes oldal: az OCR-oldalhoz (pixel) hozzáadjuk a szövegréteg szavait (pontból pixelre), a velük
    átfedő OCR-szavak helyett (a szövegréteg pontos)."""
    reteg = [Szo(s.szoveg, s.x0 * skala, s.y0 * skala, s.x1 * skala, s.y1 * skala) for s in szavak]

    def fedi(w: Szo) -> bool:
        cx, cy = (w.x0 + w.x1) / 2, (w.y0 + w.y1) / 2
        return any(r.x0 - 2 <= cx <= r.x1 + 2 and r.y0 - 2 <= cy <= r.y1 + 2 for r in reteg)

    o.szavak = [w for w in o.szavak if not fedi(w)] + reteg
    o.megjegyzesek.append("vegyes oldal: szövegréteg + a beágyazott kép OCR-ja")
    return o


def _megjegyez(feladat, uzenet: str):
    """Megjegyzés egy (kész vagy később elkészülő) oldalhoz."""
    if isinstance(feladat, Oldal):
        feladat.megjegyzesek.append(uzenet)
        return feladat

    def f() -> Oldal:
        o = feladat()
        o.megjegyzesek.append(uzenet)
        return o
    return f


def _pdf(adat: bytes, rel: str, elso: int) -> tuple[list, Optional[str]]:
    """PDF -> oldal-feladatok; vagy ([], hiba). A szöveges oldalak azonnal elkészülnek."""
    import pdfplumber
    try:
        pdf = pdfplumber.open(io.BytesIO(adat))
    except Exception as e:  # noqa: BLE001
        nev = type(e).__name__
        if "Password" in nev or "password" in str(e).lower() or "encrypt" in str(e).lower():
            return [], "JELSZÓVAL VÉDETT PDF – jelszó nélkül nem nyitható meg; kérjük a jelszó nélküli példányt"
        return [], f"sérült vagy nem PDF tartalmú fájl – nem nyitható meg ({nev}: {e})"
    feladatok: list = []
    with pdf:
        try:
            oldalak = pdf.pages
            n = len(oldalak)
        except Exception as e:  # noqa: BLE001
            return [], f"sérült PDF – az oldalak nem olvashatók ({type(e).__name__}: {e})"
        if n == 0:
            return [], "a PDF-ben nincs egyetlen oldal sem"
        for i in range(min(n, MAX_OLDALAK)):
            sorszam = elso + i
            megj: list[str] = []
            szavak: list[Szo] = []
            w = h = 0.0
            ok = None
            pg = None
            try:
                pg = oldalak[i]
                w, h = float(pg.width), float(pg.height)
                szavak = _pdf_szavak(pg)
                szoveg = Oldal(rel, sorszam, w, h, szavak).szoveg
                ert = len(erdemi(szoveg))
                if ert < MIN_SZOVEG:
                    ok = "nincs érdemi szövegréteg (szkennelt oldal)"
                else:
                    sz = szemet(szoveg)
                    if sz:
                        ok = f"a szövegréteg olvashatatlan ({sz})"
                    else:
                        fedes = _kep_fedes(pg, w, h)
                        if fedes >= KEP_FEDES_VEGYES:
                            if _lathatatlan_arany(adat, i) >= 0.5:
                                # szkennelt kép + láthatatlan szkenner-OCR réteg: a réteg számjegyei
                                # ellenőrizhetetlenek (gyakran hibásak) – nem bízunk benne, saját OCR
                                ok = ("szkennelt oldal láthatatlan (szkenner-OCR) szövegréteggel – "
                                      "a réteg nem megbízható")
                            elif ert < VEGYES_MAX_SZOVEG:
                                ok = "vegyes"
            except Exception as e:  # noqa: BLE001
                ok = f"a szövegréteg nem olvasható ({type(e).__name__}: {e})"
                szavak = []
            if ok is None:
                feladatok.append(Oldal(rel, sorszam, w, h, szavak, forras="szoveg", megjegyzesek=megj))
                continue
            if ok != "vegyes":
                megj.append(ok + " – OCR")

            nativ = _nativ_dpi(pg, w, h) if ok != "vegyes" else None

            def feladat(i=i, sorszam=sorszam, megj=megj, ok=ok, szavak=szavak, w=w, h=h, nativ=nativ) -> Oldal:
                try:
                    kep, dpi, rm = _render(adat, i, nativ)
                except Exception as e:  # noqa: BLE001
                    return Oldal(rel, sorszam, w, h, [] if ok != "vegyes" else szavak, forras="szoveg",
                                 megjegyzesek=megj + [f"RENDERHIBA: az oldal nem renderelhető "
                                                      f"({type(e).__name__}: {e})"])
                o = _ocr(kep, rel, sorszam, dpi, megj + rm)
                if ok == "vegyes":
                    o = _vegyes(o, szavak, dpi / 72.0)
                return o
            feladatok.append(feladat)
        if n > MAX_OLDALAK:
            feladatok[-1] = _megjegyez(feladatok[-1], f"FIGYELEM: {n} oldalból csak az első {MAX_OLDALAK} olvasva")
    return feladatok, None


# ================================================================= belépési pont
def _feladatok(path: Union[str, Path], rel: str, elso: int) -> tuple[list, Optional[str]]:
    f = fajta(path)
    if f == "nem_olvashato":
        return [], "a fájl nem olvasható (nem létezik vagy nincs jogosultság)"
    if f == "ures":
        return [], "üres fájl (0 bájt)"
    if f == "egyeb":
        return [], "ismeretlen fájltípus (se PDF, se kép a tartalom alapján)"
    adat = Path(path).read_bytes()
    if f == "pdf":
        return _pdf(adat, rel, elso)
    return _kep_oldalak(adat, rel, elso)


def dokumentum(path: Union[str, Path, Sequence[Union[str, Path]]], rel: str) -> Dokumentum:
    """Fájl (vagy egy dokumentum oldalait tartalmazó fájlok listája) -> Dokumentum. Soha nem dob kivételt."""
    try:
        utak = [path] if isinstance(path, (str, Path)) else list(path)
        feladatok: list = []
        hibak: list[str] = []
        elozo_n: Optional[int] = None
        for ut in utak:
            if len(utak) > 1:
                n = _oldalszam(ut)
                if n is not None and elozo_n is not None and n != elozo_n + 1:
                    hibak.append(f"HIÁNYZÓ OLDAL: {elozo_n + 1}–{n - 1}. oldal fájlja nincs meg")
                elozo_n = n if n is not None else elozo_n
            f, hiba = _feladatok(ut, rel, len(feladatok) + 1)
            if hiba:
                hibak.append(hiba if len(utak) == 1 else f"{Path(ut).name}: {hiba}")
            feladatok += f
        oldalak: list[Oldal] = _parhuzamos(feladatok)
        for j, o in enumerate(oldalak):
            o.oldal = j + 1
            o.fajl = rel
        if hibak and oldalak:
            oldalak[0].megjegyzesek = hibak + oldalak[0].megjegyzesek
        szkennelt = any(o.forras == "ocr" for o in oldalak)
        hiba = None
        if not oldalak:
            hiba = "; ".join(hibak) or "a fájlból egyetlen oldal sem olvasható"
        elif all(not o.szavak for o in oldalak):
            hibak_oldal = [m for o in oldalak for m in o.megjegyzesek if "HIBA" in m]
            hiba = "a dokumentumból egyetlen szó sem olvasható" + (f" ({hibak_oldal[0]})" if hibak_oldal else "")
        elif hibak:
            hiba = None  # részleges hiba: az első oldal megjegyzéseiben, hangosan
        return Dokumentum(rel, oldalak, szkennelt=szkennelt, hiba=hiba)
    except Exception as e:  # noqa: BLE001 – a beolvasás soha nem állhat le egy fájl miatt
        return Dokumentum(rel, [], hiba=f"a fájl feldolgozása nem sikerült ({type(e).__name__}: {e})")
