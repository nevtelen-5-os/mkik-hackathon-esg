"""Kép -> szavak dobozokkal (Tesseract, a vendored tessdata-val: esg/adatok/tessdata).

API (KONTRAKTUS.md):
  oldal_ocr(kep, rel, oldal) -> alap.Oldal
      Előfeldolgozás (elofeld.normalizal; ha nincs: szürkeárnyalat + autokontraszt), alacsony felbontásnál (<200 dpi)
      ×2 felskálázás, tesseract psm 6 / 4 (szükség esetén 11) közül a jobb, TSV. A Szo dobozok a NORMALIZÁLT kép
      pixeleiben vannak (Oldal.szelesseg/magassag = annak mérete, Oldal.kep = az a kép). Az alacsony bizonyosságú,
      számjegyet tartalmazó szavakra második menet (kivágat, számjegy-whitelist, több változat) -> Szo.alternativak.
  cella(kep, box, szam=True) -> list[(str, conf)]
      Egy kivágat többféle olvasata (skála 2/3, binarizálás-változatok, psm 7/8, számnál whitelist), bizonyosság
      szerint csökkenő sorrendben, egyedi szövegekkel.
  cellak(kep, boxok, szam=True) -> list[list[(str, conf)]]
      Ugyanez sok kivágatra egyszerre: egy tesseract-folyamat konfigurációnként (listafájl), párhuzamosan.

Ha a tesseract vagy a nyelvi modell hiányzik: OcrNemElerheto (telepítési útmutatóval) – soha nem csendes üres eredmény.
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
from functools import lru_cache
from pathlib import Path
from typing import Iterable, Optional

from PIL import Image, ImageFilter, ImageOps

from .alap import Oldal, Szo

TESSDATA = Path(__file__).resolve().parents[1] / "adatok" / "tessdata"
IDOKORLAT = 300            # s / tesseract-folyamat
ALACSONY_DPI = 200         # ez alatt ×2 felskálázás OCR előtt
ALT_KUSZOB = 85.0          # ennél kisebb conf-ú, számjegyes szavakra második menet (alternatívák)
SZAM_WL = "0123456789.,-"
_SZAMJEGY = re.compile(r"\d")
TELEPITES = ("Telepítés: macOS `brew install tesseract`; Debian/Ubuntu `apt install tesseract-ocr`; "
             "Windows: UB-Mannheim tesseract telepítő (vagy TESSERACT_CMD környezeti változó). "
             f"A magyar modell (hun.traineddata) helye: {TESSDATA} (vagy ESG_TESSDATA környezeti változó).")


class OcrNemElerheto(RuntimeError):
    """A tesseract vagy a nyelvi modell nem érhető el – a szkennelt dokumentumok NEM olvashatók."""


# --------------------------------------------------------------------------------------------- tesseract elérése
@lru_cache(maxsize=1)
def _exe() -> str:
    for j in (os.environ.get("TESSERACT_CMD"), shutil.which("tesseract"), "/opt/homebrew/bin/tesseract",
              "/usr/local/bin/tesseract", "/usr/bin/tesseract",
              r"C:\Program Files\Tesseract-OCR\tesseract.exe", r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"):
        if j and Path(j).is_file() and os.access(j, os.X_OK):
            return j
    raise OcrNemElerheto("Nincs telepítve a Tesseract OCR – a szkennelt dokumentumok nem olvashatók be. " + TELEPITES)


@lru_cache(maxsize=1)
def _nyelv() -> tuple[str, str]:
    """(tessdata-könyvtár, nyelv). Elsődleges: vendored hun; tartalék: eng (hangos megjegyzéssel az oldalon)."""
    exe = _exe()
    td = os.environ.get("ESG_TESSDATA") or str(TESSDATA)
    try:
        r = subprocess.run([exe, "--tessdata-dir", td, "--list-langs"], capture_output=True, text=True, timeout=30)
        nyelvek = {s.strip() for s in (r.stdout + "\n" + r.stderr).splitlines()}
    except Exception as e:  # noqa: BLE001
        raise OcrNemElerheto(f"A tesseract nem indítható ({exe}): {e}. " + TELEPITES) from e
    for lang in ("hun", "eng"):
        if lang in nyelvek and (Path(td) / f"{lang}.traineddata").is_file():
            return td, lang
    raise OcrNemElerheto(f"Nincs 'hun' (és 'eng') nyelvi modell itt: {td}. " + TELEPITES)


def elerheto() -> tuple[bool, str]:
    """(használható-e az OCR, magyarázat / nyelv)."""
    try:
        td, lang = _nyelv()
    except OcrNemElerheto as e:
        return False, str(e)
    return True, f"{_exe()} ({lang}, {td})"


def _futtat(kepek: list[Image.Image], psm: int, wl: Optional[str] = None) -> list[list[dict]]:
    """Egy tesseract-folyamat a képek listájára (listafájl); képenként a szavak (TSV, level 5)."""
    if not kepek:
        return []
    exe = _exe()
    td, lang = _nyelv()
    with tempfile.TemporaryDirectory(prefix="esg_ocr_") as d:
        utak = []
        for i, im in enumerate(kepek):
            p = os.path.join(d, f"{i:05d}.png")
            im.save(p, compress_level=1)
            utak.append(p)
        if len(utak) == 1:
            bemenet = utak[0]
        else:
            bemenet = os.path.join(d, "lista.txt")
            Path(bemenet).write_text("\n".join(utak) + "\n", encoding="utf-8")
        cmd = [exe, bemenet, "stdout", "--tessdata-dir", td, "-l", lang, "--psm", str(psm),
               "-c", "tessedit_create_tsv=1", "-c", "tessedit_create_txt=0", "-c", "preserve_interword_spaces=0"]
        if wl:
            cmd += ["-c", f"tessedit_char_whitelist={wl}"]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=IDOKORLAT,
                               env=dict(os.environ, OMP_THREAD_LIMIT="1"))
        except subprocess.TimeoutExpired as e:
            raise RuntimeError(f"a tesseract {IDOKORLAT} s alatt nem végzett ({len(kepek)} kép)") from e
        if r.returncode != 0:
            raise RuntimeError(f"a tesseract hibával állt le ({r.returncode}): {r.stderr.strip()[-300:]}")
    res: list[list[dict]] = [[] for _ in kepek]
    for row in csv.DictReader(io.StringIO(r.stdout), delimiter="\t", quoting=csv.QUOTE_NONE):
        t = (row.get("text") or "").strip()
        if not t or row.get("level") != "5":
            continue
        try:
            i = int(row["page_num"]) - 1
            w = {"text": t, "x0": int(row["left"]), "y0": int(row["top"]),
                 "x1": int(row["left"]) + int(row["width"]), "y1": int(row["top"]) + int(row["height"]),
                 "conf": max(0.0, float(row["conf"])),
                 "line": (int(row["block_num"]), int(row["par_num"]), int(row["line_num"]))}
        except (KeyError, TypeError, ValueError):
            continue
        if 0 <= i < len(res):
            res[i].append(w)
    return res


def _parhuzamos(feladatok: list[tuple]) -> list:
    """[(kepek, psm, wl), ...] párhuzamosan (folyamatonként 1 szál)."""
    if len(feladatok) == 1:
        return [_futtat(*feladatok[0])]
    with ThreadPoolExecutor(min(len(feladatok), max(1, os.cpu_count() or 2))) as ex:
        return list(ex.map(lambda f: _futtat(*f), feladatok))


# --------------------------------------------------------------------------------------------- előfeldolgozás
def _alap_norm(kep: Image.Image) -> Image.Image:
    kep = ImageOps.exif_transpose(kep)
    if kep.mode in ("RGBA", "LA", "P"):
        kep = kep.convert("RGBA")
        hatter = Image.new("RGBA", kep.size, (255, 255, 255, 255))
        kep = Image.alpha_composite(hatter, kep)
    return ImageOps.autocontrast(kep.convert("L"), cutoff=1)


def _normalizal(kep: Image.Image) -> tuple[Image.Image, list[str]]:
    megj: list[str] = []
    try:
        from .elofeld import normalizal  # másik agent modulja – lusta import
    except ImportError:
        normalizal = None
    if normalizal is not None:
        try:
            k, forg, ferd = normalizal(kep)
            if forg:
                megj.append(f"OCR: elforgatva {forg}°")
            if ferd and abs(float(ferd)) >= 0.2:
                megj.append(f"OCR: ferdeség-korrekció {float(ferd):.1f}°")
            if k.mode != "L":
                k = k.convert("L")
            if "dpi" in kep.info and "dpi" not in k.info and k.size == kep.size:
                k.info["dpi"] = kep.info["dpi"]
            return k, megj
        except Exception as e:  # noqa: BLE001 – az előfeldolgozás hibája ne vigye el az OCR-t
            megj.append(f"OCR: az előfeldolgozás hibára futott ({type(e).__name__}: {e}); egyszerű normalizálás")
    return _alap_norm(kep), megj


def _dpi(eredeti: Image.Image, kep: Image.Image) -> float:
    """A (normalizált) kép tényleges felbontása: a fájl dpi-je (méretaránnyal), különben A4-becslés."""
    d = eredeti.info.get("dpi")
    try:
        dx = float(d[0]) if d else 0.0
    except (TypeError, ValueError, IndexError):
        dx = 0.0
    if 30 <= dx <= 2400:
        ea = max(eredeti.size)
        return dx * max(kep.size) / ea if ea else dx
    # A4 (210×297 mm) feltételezés: a hosszabb oldal 11.69"
    return max(kep.size) / 11.69


# --------------------------------------------------------------------------------------------- oldal OCR
def _pont(szavak: list[dict]) -> float:
    """Mennyire jó egy olvasat: a bizonyosan olvasott karakterek összege (a szemét zajszavak ~0-t érnek)."""
    s = 0.0
    for w in szavak:
        t = w["text"]
        if len(t) == 1 and not t.isalnum():
            continue
        s += len(t) * max(0.0, w["conf"] - 30.0) / 70.0
    return s


def _atlag(szavak: list[dict]) -> float:
    if not szavak:
        return 0.0
    n = sum(len(w["text"]) for w in szavak)
    return sum(w["conf"] * len(w["text"]) for w in szavak) / max(n, 1)


def oldal_ocr(kep: Image.Image, rel: str, oldal: int) -> Oldal:
    eredeti = kep
    norm, megj = _normalizal(kep)
    dpi = _dpi(eredeti, norm)
    skala = 2 if dpi < ALACSONY_DPI else 1
    if skala > 1 and max(norm.size) * skala > 7000:   # óriási, de dpi-adat nélküli kép: ne nőjön tovább
        skala = 1
    ocr_kep = norm.resize((norm.width * skala, norm.height * skala), Image.LANCZOS) if skala > 1 else norm
    if skala > 1:
        megj.append(f"OCR: alacsony felbontás (~{dpi:.0f} dpi), ×{skala} felskálázva")

    p6, p4 = _parhuzamos([([ocr_kep], 6, None), ([ocr_kep], 4, None)])
    jelolt = {6: p6[0], 4: p4[0]}
    psm = max(jelolt, key=lambda k: _pont(jelolt[k]))
    if len(jelolt[psm]) < 25 or _atlag(jelolt[psm]) < 60:
        jelolt[11] = _futtat([ocr_kep], 11)[0]   # szórt szöveg (fotó, kevés sor): ritka-szöveg mód
        psm = max(jelolt, key=lambda k: _pont(jelolt[k]))
    nyers = jelolt[psm]

    # második menet az alacsony bizonyosságú, számjegyes szavakra
    gyanus = [i for i, w in enumerate(nyers) if w["conf"] < ALT_KUSZOB and _SZAMJEGY.search(w["text"])]
    alt: dict[int, list[str]] = {}
    if gyanus:
        boxok = [(nyers[i]["x0"], nyers[i]["y0"], nyers[i]["x1"], nyers[i]["y1"]) for i in gyanus]
        olvasatok = cellak(ocr_kep, boxok, szam=True, gyors=True)
        for i, ol in zip(gyanus, olvasatok):
            sajat = nyers[i]["text"]
            alt[i] = [t for t, _c in ol if t != sajat][:4]

    szavak = []
    for i, w in enumerate(nyers):
        szavak.append(Szo(w["text"], w["x0"] / skala, w["y0"] / skala, w["x1"] / skala, w["y1"] / skala,
                          conf=float(w["conf"]), alternativak=alt.get(i, [])))
    _td, lang = _nyelv()
    if lang != "hun":
        megj.append("OCR: nincs magyar nyelvi modell, angol modellel olvasva – ékezetes szavak hibásak lehetnek")
    atl = _atlag(nyers)
    if not szavak:
        megj.append("OCR: az oldalon nem található olvasható szöveg")
    elif atl < 60:
        megj.append(f"OCR: gyenge minőségű olvasat (átlagos bizonyosság {atl:.0f}%) – az értékek ellenőrizendők")
    megj.append(f"OCR: psm {psm}, {len(szavak)} szó, átlagos bizonyosság {atl:.0f}%")
    return Oldal(fajl=rel, oldal=oldal, szelesseg=float(norm.width), magassag=float(norm.height), szavak=szavak,
                 forras="ocr", kep=norm, dpi=round(dpi, 1), megjegyzesek=megj)


# --------------------------------------------------------------------------------------------- cella-olvasás
def _otsu(g: Image.Image) -> int:
    h = g.histogram()[:256]
    n = sum(h)
    if not n:
        return 128
    osszeg = sum(i * c for i, c in enumerate(h))
    sb = wb = 0.0
    legjobb, kuszob = -1.0, 128
    for t in range(256):
        wb += h[t]
        if wb == 0:
            continue
        wf = n - wb
        if wf == 0:
            break
        sb += t * h[t]
        mb, mf = sb / wb, (osszeg - sb) / wf
        v = wb * wf * (mb - mf) ** 2
        if v > legjobb:
            legjobb, kuszob = v, t
    return kuszob


def _kivag(kep: Image.Image, box) -> Optional[Image.Image]:
    x0, y0, x1, y1 = (float(v) for v in box)
    if x1 < x0:
        x0, x1 = x1, x0
    if y1 < y0:
        y0, y1 = y1, y0
    if x1 - x0 < 2 or y1 - y0 < 2:
        return None
    h = y1 - y0
    pad = max(2.0, h * 0.15)
    x0, y0 = max(0, int(x0 - pad)), max(0, int(y0 - pad))
    x1, y1 = min(kep.width, int(round(x1 + pad))), min(kep.height, int(round(y1 + pad)))
    if x1 - x0 < 2 or y1 - y0 < 2:
        return None
    g = kep.crop((x0, y0, x1, y1))
    g = g if g.mode == "L" else g.convert("L")
    lo, hi = g.getextrema()
    return None if hi - lo < 40 else g     # üres (egyszínű) kivágat: nincs mit olvasni


def _valtozatok(g: Image.Image, gyors: bool) -> list[Image.Image]:
    """Kivágat-változatok: ~40 px-es betűmagasságra (×2/×3), szürke / Otsu / vastagított; fehér kerettel."""
    g = ImageOps.autocontrast(g, cutoff=1)
    kimenet = []
    skalak = (2, 3) if not gyors else (3,)
    for s in skalak:
        f = max(1, min(s, 200 // max(g.height, 1)))
        n = g.resize((g.width * f, g.height * f), Image.LANCZOS)
        t = _otsu(n)
        b = n.point(lambda p, t=t: 255 if p > t else 0)
        valt = [n, b] if gyors else [n, b, b.filter(ImageFilter.MinFilter(3)), n.filter(ImageFilter.SHARPEN)]
        for v in valt:
            kimenet.append(ImageOps.expand(v, border=12, fill=255))
    return kimenet


def _sor_szoveg(szavak: list[dict]) -> tuple[str, float]:
    if not szavak:
        return "", 0.0
    szavak = sorted(szavak, key=lambda w: (w["line"], w["x0"]))
    t = " ".join(w["text"] for w in szavak)
    return t, min(w["conf"] for w in szavak)


def cellak(kep: Image.Image, boxok: Iterable, szam: bool = True, gyors: bool = False) -> list[list[tuple[str, float]]]:
    """Sok kivágat (kep pixeleiben) olvasása; kivágatonként [(szöveg, conf)], conf szerint csökkenő, egyedi."""
    boxok = list(boxok)
    if not boxok:
        return []
    keszlet: list[Image.Image] = []
    tulaj: list[int] = []
    for j, b in enumerate(boxok):
        g = _kivag(kep, b)
        if g is None:
            continue
        for v in _valtozatok(g, gyors):
            keszlet.append(v)
            tulaj.append(j)
    if not keszlet:
        return [[] for _ in boxok]
    wl = SZAM_WL if szam else None
    psmek = (7,) if gyors else (7, 8)
    feladatok = []
    nproc = max(1, min(4, (os.cpu_count() or 2) // max(1, len(psmek)), len(keszlet) // 40 or 1))
    for psm in psmek:
        for k in range(nproc):
            feladatok.append((keszlet[k::nproc], psm, wl, k))
    if szam and not gyors:   # whitelist nélküli olvasat is (pl. 'kWh' a cellában, vagy a whitelist torzít)
        feladatok.append((keszlet[0::1], 7, None, -1))
    eredm = _parhuzamos([(f[0], f[1], f[2]) for f in feladatok])
    gyujt: list[dict[str, float]] = [dict() for _ in boxok]
    for (kepek, _psm, _wl, k), res in zip(feladatok, eredm):
        for idx, szavak in enumerate(res):
            glob = idx if k < 0 else k + idx * nproc
            t, c = _sor_szoveg(szavak)
            if not t:
                continue
            j = tulaj[glob]
            if t not in gyujt[j] or gyujt[j][t] < c:
                gyujt[j][t] = c
    ki = []
    for d in gyujt:
        # gyakoriság helyett a legjobb conf; egyenlőségnél a rövidebb (kevesebb zaj)
        ki.append(sorted(d.items(), key=lambda tc: (-tc[1], len(tc[0]))))
    return ki


def cella(kep: Image.Image, box, szam: bool = True) -> list[tuple[str, float]]:
    """Egy kivágat (box = x0, y0, x1, y1 a kep pixeleiben) többféle olvasata, conf szerint csökkenő."""
    return cellak(kep, [box], szam=szam)[0]
