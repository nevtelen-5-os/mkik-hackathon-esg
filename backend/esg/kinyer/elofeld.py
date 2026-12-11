"""Képelőfeldolgozás OCR előtt: `normalizal(kep) -> (kep_szurke, forgatas, ferdeseg)`.

Lépések (mind olcsó, a teljes felbontáson legfeljebb néhány PIL/numpy művelet):
  1. szürkévé alakítás (RGB/RGBA/P/1/I;16 …),
  2. telefonfotó: ha a kép egyértelműen fotó (világos lap sötétebb asztal-háttéren), a lap négyszögét megkeressük és
     perspektivikusan kiegyenesítjük; különben kihagyjuk,
  3. megvilágítás-kiegyenlítés (osztás a nagy elmosású háttérrel) – csak ha a háttér tényleg egyenetlen,
  4. orientáció (0/90/180/270) és ferdeség (±10°) – egyetlen vetítési-profil keresés a tinta-pontokon (numpy bincount,
     NEM képforgatás szögenként): a tengely (0 vs 90) a jobb profil, a 0 vs 180 a felső/alsó nyúlványok aránya
     (magyar szövegben ékezet + nagybetű + szám + b/d/f/h/k/l/t felfelé lóg ki, lefelé csak g/j/p/q/y);
     ha ez bizonytalan, tesseract dönt (vendored hun modell, kis szövegsáv minden jelölt irányban),
  5. enyhe zajszűrés (medián 3) csak zajos képen.

A kimenet szürkeárnyalatos (NEM binarizált – az ocr.py dönt). Tiszta, álló oldalon a kimenet pixelre azonos a szürke
bemenettel (no-op).

Visszatérési értékek:
  forgatas – a BEMENET észlelt elforgatása fokban, az óramutatóval ellentétesen (PIL `Image.rotate` konvenció):
             0/90/180/270. A javítás `rotate(-forgatas)` volt.
  ferdeseg – a bemenet (forgatás utáni) észlelt ferdesége fokban, CCW-pozitív; a javítás `rotate(-ferdeseg)` volt.
             0.0, ha nem kellett javítani (|ferdeség| < 0,15°).
"""
from __future__ import annotations

import csv
import io
import os
import shutil
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path
from typing import Optional

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

TESSDATA = Path(__file__).resolve().parents[1] / "adatok" / "tessdata"

MAX_FERDESEG = 10.0       # fok
MIN_FERDESEG = 0.15       # ez alatt nem forgatunk (no-op)
ZAJ_KUSZOB = 8.0          # háttér-zaj (átlagos |px - medián3|) e fölött enyhe mediánszűrés
_KIS = 1600               # elemző kép hosszabb oldala (px)
_FOTO = 240               # fotó-/háttér-elemzés hosszabb oldala (px)


# ---------------------------------------------------------------- segédek
def _szurke(kep) -> Image.Image:
    if isinstance(kep, np.ndarray):
        a = kep
        if a.ndim == 3:
            a = a[..., :3].astype(np.float32) @ np.array([0.299, 0.587, 0.114], np.float32)
        if a.dtype != np.uint8:
            mx = float(a.max()) if a.size else 0.0
            if mx > 255:
                a = a * (255.0 / mx)
            a = np.clip(a, 0, 255).astype(np.uint8)
        return Image.fromarray(a, "L")
    im = kep
    if im.mode == "L":
        return im
    if im.mode in ("RGBA", "LA", "PA") or (im.mode == "P" and "transparency" in im.info):
        hatter = Image.new("RGBA", im.size, (255, 255, 255, 255))
        hatter.alpha_composite(im.convert("RGBA"))
        return hatter.convert("L")
    if im.mode in ("I;16", "I;16B", "I;16L", "I", "F"):
        a = np.asarray(im, dtype=np.float32)
        mx = float(a.max()) if a.size else 0.0
        if mx > 255:
            a = a * (255.0 / mx)
        return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "L")
    return im.convert("L")


def _kicsinyit(im: Image.Image, hossz: int) -> tuple[Image.Image, float]:
    """(kicsinyített kép, skála = kicsi/eredeti). Nagyítani nem nagyít."""
    s = min(1.0, hossz / max(im.size))
    if s >= 1.0:
        return im, 1.0
    meret = (max(1, round(im.width * s)), max(1, round(im.height * s)))
    return im.resize(meret, Image.BOX if s < 0.5 else Image.BILINEAR), s


def _otsu(a: np.ndarray) -> float:
    h = np.bincount(a[::2, ::2].ravel(), minlength=256).astype(np.float64)
    p = h / max(h.sum(), 1.0)
    w = np.cumsum(p)
    mu = np.cumsum(p * np.arange(256))
    mt = mu[-1]
    with np.errstate(divide="ignore", invalid="ignore"):
        sb = (mt * w - mu) ** 2 / (w * (1 - w))
    sb = np.nan_to_num(sb)
    return float(np.argmax(sb))


def _szomszedok(a: np.ndarray) -> np.ndarray:
    """A 3×3 szomszédság 9 eltolt példánya (szélen ismétlés) – a PIL rangszűrői itt lassúak."""
    p = np.pad(a, 1, mode="edge")
    h, w = a.shape
    return np.stack([p[i:i + h, j:j + w] for i in range(3) for j in range(3)])


def _max3(a: np.ndarray) -> np.ndarray:
    return _szomszedok(a).max(axis=0)


def _min3(a: np.ndarray) -> np.ndarray:
    return _szomszedok(a).min(axis=0)


def _median3(a: np.ndarray) -> np.ndarray:
    return np.partition(_szomszedok(a), 4, axis=0)[4]


# ---------------------------------------------------------------- 2. telefonfotó
def _perspektiva_egyutthatok(cel, forras) -> list[float]:
    """PIL PERSPECTIVE együtthatók: a kimeneti (cel) pont -> bemeneti (forras) pont leképezés."""
    A, b = [], []
    for (x, y), (u, v) in zip(cel, forras):
        A.append([x, y, 1, 0, 0, 0, -u * x, -u * y]); b.append(u)
        A.append([0, 0, 0, x, y, 1, -v * x, -v * y]); b.append(v)
    return list(np.linalg.solve(np.array(A, float), np.array(b, float)))


def _lap_negyszog(g: Image.Image) -> Optional[np.ndarray]:
    """Ha a kép egyértelműen fotó (világos lap, körben sötétebb háttér), a lap 4 sarka (bf, jf, ja, ba) az eredeti
    kép koordinátáiban; különben None."""
    kis, s = _kicsinyit(g, _FOTO)
    a = np.asarray(kis, dtype=np.uint8)
    h, w = a.shape
    if h < 50 or w < 50:
        return None
    t = _otsu(a)
    lap = a > t
    # a lap és a háttér fényességkülönbsége legyen jelentős
    if not lap.any() or lap.all():
        return None
    lap_f, asztal_f = float(a[lap].mean()), float(a[~lap].mean())
    if lap_f - asztal_f < 40:
        return None
    lap = a > asztal_f + 0.35 * (lap_f - asztal_f)   # az árnyékos lap-rész is lap legyen
    # keret: a kép szélének legalább fele háttér (szkennelésnél a szél fehér papír)
    sav = max(2, min(h, w) // 40)
    keret = np.concatenate([lap[:sav].ravel(), lap[-sav:].ravel(), lap[:, :sav].ravel(), lap[:, -sav:].ravel()])
    if keret.mean() > 0.5:
        return None
    # összefüggő lap-komponens a középpontból (floodfill), nyitással megtisztítva
    m = Image.fromarray(_max3(_min3(lap.astype(np.uint8) * 255)), "L").copy()  # copy: írható (floodfill)
    ma = np.asarray(m)
    ys, xs = np.nonzero(ma[h // 4: 3 * h // 4, w // 4: 3 * w // 4])
    if len(ys) == 0:
        return None
    # a középhez legközelebbi lap-pixel
    k = np.argmin((ys - h // 4) ** 2 + (xs - w // 4) ** 2)
    mag = (int(xs[k]) + w // 4, int(ys[k]) + h // 4)
    ImageDraw.floodfill(m, mag, 128)
    komp = np.asarray(m) == 128
    arany = komp.mean()
    if not (0.25 <= arany <= 0.97):
        return None
    yy, xx = np.nonzero(komp)
    osszeg, kul = xx + yy, xx - yy
    sarkok = np.array([
        [xx[np.argmin(osszeg)], yy[np.argmin(osszeg)]],   # bal-felső
        [xx[np.argmax(kul)], yy[np.argmax(kul)]],         # jobb-felső
        [xx[np.argmax(osszeg)], yy[np.argmax(osszeg)]],   # jobb-alsó
        [xx[np.argmin(kul)], yy[np.argmin(kul)]],         # bal-alsó
    ], dtype=float)
    # a négyszög területe feleljen meg a komponensnek (különben nem négyszög alakú a lap – nem nyúlunk hozzá)
    x, y = sarkok[:, 0], sarkok[:, 1]
    terulet = 0.5 * abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))
    if terulet <= 0 or not (0.85 <= komp.sum() / terulet <= 1.1):
        return None
    # közel téglalap legyen (telefonfotó enyhe perspektívával): szemközti oldalak aránya és sarokszögek
    bf, jf, ja, ba = sarkok
    oldal = [np.linalg.norm(jf - bf), np.linalg.norm(ja - jf), np.linalg.norm(ja - ba), np.linalg.norm(ba - bf)]
    if min(oldal) < 20 or min(oldal[0], oldal[2]) / max(oldal[0], oldal[2]) < 0.85 \
            or min(oldal[1], oldal[3]) / max(oldal[1], oldal[3]) < 0.85:
        return None
    for i in range(4):
        u, v = sarkok[i - 1] - sarkok[i], sarkok[(i + 1) % 4] - sarkok[i]
        cos = float(np.dot(u, v) / (np.linalg.norm(u) * np.linalg.norm(v)))
        if abs(cos) > 0.26:                  # ~75°–105°
            return None
    return (sarkok + 0.5) / s


def _kiegyenesit(g: Image.Image, sarkok: np.ndarray) -> Image.Image:
    bf, jf, ja, ba = sarkok
    sz = int(round(max(np.linalg.norm(jf - bf), np.linalg.norm(ja - ba))))
    m = int(round(max(np.linalg.norm(ba - bf), np.linalg.norm(ja - jf))))
    cel = [(0, 0), (sz, 0), (sz, m), (0, m)]
    eh = _perspektiva_egyutthatok(cel, [tuple(p) for p in sarkok])
    return g.transform((sz, m), Image.PERSPECTIVE, eh, Image.BICUBIC, fillcolor=255)


# ---------------------------------------------------------------- 3. megvilágítás
def _hatter(g: Image.Image) -> tuple[Image.Image, np.ndarray]:
    kis, _ = _kicsinyit(g, 100)
    bg = Image.fromarray(_max3(_max3(np.asarray(kis))), "L")   # a szöveg eltűnik
    bg = bg.filter(ImageFilter.GaussianBlur(2.5))
    return bg, np.asarray(bg, dtype=np.float32)


def _kiegyenlit(g: Image.Image) -> tuple[Image.Image, bool]:
    bg, b = _hatter(g)
    lo, hi = np.percentile(b, 2), np.percentile(b, 98)
    if hi - lo < 18 and lo > 215:
        return g, False                       # egyenletes, világos háttér: nem nyúlunk hozzá
    nagy = np.asarray(bg.resize(g.size, Image.BILINEAR), dtype=np.float32)
    a = np.asarray(g, dtype=np.float32)
    ki = a * (255.0 / np.maximum(nagy, 16.0))
    return Image.fromarray(np.clip(ki, 0, 255).astype(np.uint8), "L"), True


# ---------------------------------------------------------------- 4. orientáció + ferdeség
def _hosszu_futasok(m: np.ndarray, L: int) -> np.ndarray:
    """A legalább L hosszú vízszintes tinta-futások pixelei (vonalzók)."""
    h, w = m.shape
    if w <= L:
        return np.zeros_like(m)
    c = np.zeros((h, w + 1), np.int32)
    np.cumsum(m, axis=1, out=c[:, 1:])
    teli = (c[:, L:] - c[:, :-L]) == L            # [x, x+L) teli
    ki = np.zeros((h, w + 1), np.int32)
    ki[:, :w - L + 1] += teli
    ki[:, L:] -= teli
    return np.cumsum(ki, axis=1)[:, :w] > 0


def _profil(xs, ys, theta_fok: float) -> np.ndarray:
    t = np.deg2rad(theta_fok)
    yp = xs * np.sin(t) + ys * np.cos(t)      # PIL rotate(theta) (CCW) után vízszintes sorok vetülete
    yp = np.round(yp - yp.min()).astype(np.int64)
    return np.bincount(yp)


def _pont(xs, ys, theta_fok: float) -> float:
    p = _profil(xs, ys, theta_fok).astype(np.float64)
    return float(np.dot(p, p))


def _legjobb_szog(xs, ys, alap: float) -> tuple[float, float]:
    durva = [alap + d for d in np.arange(-MAX_FERDESEG, MAX_FERDESEG + 0.01, 1.0)]
    pk = [_pont(xs, ys, a) for a in durva]
    best = durva[int(np.argmax(pk))]
    for lepes in (0.25, 0.05):
        jel = [best + d * lepes for d in range(-4, 5)]
        pk2 = [_pont(xs, ys, a) for a in jel]
        best = jel[int(np.argmax(pk2))]
    return best, max(max(pk), _pont(xs, ys, best))


def _nyulvany(xs, ys, theta_fok: float) -> tuple[float, int]:
    """(felső-alsó nyúlvány aránya [-1, 1], használt sorok száma) a theta szerint álló keretben (y lefelé nő)."""
    p = _profil(xs, ys, theta_fok).astype(np.float64)
    fel = le = 0.0
    sorok = 0
    n = len(p)
    i = 0
    while i < n:
        if p[i] <= 0:
            i += 1
            continue
        j = i
        while j < n and p[j] > 0:
            j += 1
        seg = p[i:j]
        if 6 <= len(seg) <= 80 and seg.sum() > 40:
            mag = np.nonzero(seg >= 0.5 * seg.max())[0]
            a, b = mag[0], mag[-1]
            if b - a + 1 >= 3:
                fel += seg[:a].sum()
                le += seg[b + 1:].sum()
                sorok += 1
        i = j
    if fel + le <= 0:
        return 0.0, sorok
    return (fel - le) / (fel + le), sorok


# ---------------------------------------------------------------- tesseract döntőbíró (csak bizonytalan esetben)
@lru_cache(maxsize=1)
def _tesseract() -> Optional[str]:
    for j in (os.environ.get("TESSERACT_CMD"), shutil.which("tesseract"), "/opt/homebrew/bin/tesseract",
              "/usr/local/bin/tesseract", "/usr/bin/tesseract"):
        if j and Path(j).is_file() and os.access(j, os.X_OK):
            return j
    return None


def _ocr_pontszam(kepek: list[Image.Image]) -> Optional[list[float]]:
    """Képenként: a jó szavak (conf ≥ 60, ≥ 2 betű/szám) bizonyosság-összege. None, ha a tesseract nem futtatható."""
    exe = _tesseract()
    if not exe or not (TESSDATA / "hun.traineddata").is_file():
        return None
    with tempfile.TemporaryDirectory(prefix="esg_osd_") as d:
        utak = []
        for i, im in enumerate(kepek):
            p = os.path.join(d, f"{i}.png")
            im.save(p, compress_level=1)
            utak.append(p)
        lista = os.path.join(d, "l.txt")
        Path(lista).write_text("\n".join(utak) + "\n", encoding="utf-8")
        try:
            r = subprocess.run([exe, lista, "stdout", "--tessdata-dir", str(TESSDATA), "-l", "hun", "--psm", "6",
                                "-c", "tessedit_create_tsv=1", "-c", "tessedit_create_txt=0"],
                               capture_output=True, text=True, timeout=60, env=dict(os.environ, OMP_THREAD_LIMIT="1"))
        except (subprocess.TimeoutExpired, OSError):
            return None
    if r.returncode != 0:
        return None
    pont = [0.0] * len(kepek)
    for sor in csv.DictReader(io.StringIO(r.stdout), delimiter="\t", quoting=csv.QUOTE_NONE):
        if sor.get("level") != "5":
            continue
        t = (sor.get("text") or "").strip()
        try:
            c = float(sor.get("conf") or -1)
            i = int(sor["page_num"]) - 1
        except (TypeError, ValueError, KeyError):
            continue
        if c >= 60 and sum(ch.isalnum() for ch in t) >= 2 and 0 <= i < len(pont):
            pont[i] += c / 100.0
    return pont


def _ocr_sav(g: Image.Image, maszk: np.ndarray) -> Image.Image:
    """A legsűrűbb szöveges sáv (kb. 6 sor) az álló (felbontás: ~150 dpi A4-szélesség) képből."""
    h, w = maszk.shape
    sor = maszk.sum(axis=1).astype(np.float64)
    mag = max(40, h // 8)
    if h > mag:
        c = np.concatenate([[0.0], np.cumsum(sor > w * 0.01)])
        vatt = c[mag:] - c[:-mag]       # szöveget tartalmazó sorok száma az ablakban
        y0 = int(np.argmax(vatt))
    else:
        y0, mag = 0, h
    sk = g.width / w
    return g.crop((0, int(y0 * sk), g.width, int(min(h, y0 + mag) * sk)))


def _orientacio_ocr(g: Image.Image, maszk: np.ndarray, jeloltek: list[int],
                    ferd: Optional[dict] = None) -> Optional[int]:
    """Döntőbíró: a jelölt forgatásokkal visszaforgatott kép legsűrűbb szövegsávját tesseract olvassa (egy folyamat),
    a legtöbb jó szót adó irány nyer. None, ha a tesseract nem futtatható vagy semmit sem olvasott."""
    kis, _ = _kicsinyit(g, 1240)
    if maszk.shape != (kis.height, kis.width):
        maszk = np.asarray(Image.fromarray(maszk.astype(np.uint8) * 255).resize(kis.size)) > 127
    kepek = []
    maszk_kep = Image.fromarray(maszk.astype(np.uint8) * 255, "L")
    for r in jeloltek:
        f = (ferd or {}).get(r % 180, 0.0)       # a sáv előbb kiegyenesítve (ferde sávot a tesseract rosszul olvas)
        kk = kis.rotate(-f, resample=Image.BILINEAR, fillcolor=255) if abs(f) >= MIN_FERDESEG else kis
        mk = np.asarray(maszk_kep.rotate(-f)) > 127 if abs(f) >= MIN_FERDESEG else maszk
        # a bemenet r fokkal CCW forgatott -> r fokkal CW (np.rot90 negatív k) állítjuk vissza
        k = (r // 90) % 4
        kr = kk.rotate(-r, expand=True) if k else kk
        mr = np.rot90(mk, -k) if k else mk
        kepek.append(_ocr_sav(kr, mr))
    pont = _ocr_pontszam(kepek)
    if pont is None or max(pont) <= 0:
        return None
    return jeloltek[int(np.argmax(pont))]


def _elemez(g: Image.Image) -> tuple[int, float, dict]:
    """(forgatas, ferdeseg, info) a (kiegyenlített) szürke képen."""
    kis, s = _kicsinyit(g, _KIS)
    a = np.asarray(kis, dtype=np.uint8)
    info: dict = {}
    h0, w0 = a.shape
    kozep = kis.crop((w0 // 4, h0 // 4, w0 // 4 + min(400, w0 // 2), h0 // 4 + min(400, h0 // 2)))
    ka = np.asarray(kozep, np.int16)
    med = _median3(ka)
    hatter = med > 180                       # csak a háttéren mérünk: a betűszélek nem zaj
    zaj = float(np.mean(np.abs(ka - med)[hatter])) if hatter.sum() > 1000 else 0.0
    info["zaj"] = zaj
    if zaj > ZAJ_KUSZOB:
        a = _median3(a).astype(np.uint8)
    t = min(max(_otsu(a), 90.0), 210.0)
    m = a < t
    if m.mean() < 0.0005 or m.mean() > 0.6:
        return 0, 0.0, info                   # üres vagy teljesen fekete oldal: nincs mit eldönteni
    # vonalzók nélkül (vízszintes + függőleges) a szöveg-pontok
    L = max(30, round(max(a.shape) / 45))
    szoveg = m & ~_hosszu_futasok(m, L) & ~_hosszu_futasok(m.T, L).T
    ys, xs = np.nonzero(m)
    tys, txs = np.nonzero(szoveg)
    if len(tys) < 200:
        tys, txs = ys, xs
    rng = np.random.default_rng(0)
    if len(xs) > 250_000:
        k = rng.choice(len(xs), 250_000, replace=False)
        xs, ys = xs[k], ys[k]
    if len(txs) > 250_000:
        k = rng.choice(len(txs), 250_000, replace=False)
        txs, tys = txs[k], tys[k]
    xs, ys, txs, tys = (v.astype(np.float64) for v in (xs, ys, txs, tys))

    # tengely + ferdeség: a szöveg-pontokon (vonalzó nélkül) dönt a tengelyről, a ferdeséget a teljes maszkon finomítja
    sz0, p0 = _legjobb_szog(txs, tys, 0.0)
    sz90, p90 = _legjobb_szog(txs, tys, 90.0)
    info["tengely_arany"] = p0 / max(p90, 1.0)
    alap = 0.0 if p0 >= p90 else 90.0
    # sűrű táblázatnál az oszlopok is erős profilt adnak: csak nagy arány dönt egyedül, és a javított oldal ne legyen
    # fekvő (a számlák/kivonatok álló lapok; fekvő eredmény esetén az OCR dönt mind a 4 irányról)
    h_, w_ = a.shape
    fekvo = (w_ > h_ * 1.05) if alap == 0.0 else (h_ > w_ * 1.05)
    tengely_biztos = max(p0, p90) / max(min(p0, p90), 1.0) > 1.6 and not fekvo
    szog, _ = _legjobb_szog(xs, ys, alap)
    if abs(szog - alap) > MAX_FERDESEG - 0.01:
        szog = (sz0 if alap == 0 else sz90)   # a keresés széle: a szöveg-pontok becslése megbízhatóbb
    ferd = szog - alap

    # 0 vs 180 (ill. 90 vs 270): nyúlványok
    ny, sorok = _nyulvany(txs, tys, szog)
    info["nyulvany"] = ny
    info["sorok"] = sorok
    if alap == 0.0:
        forg = 0 if ny >= 0 else 180
    else:
        # theta=90 keretben y' = x: a 90°-kal CCW forgatott bemenet szövegének "fent"-je (-x irány) a kis y'
        forg = 90 if ny >= 0 else 270
    biztos = tengely_biztos and abs(ny) >= 0.2 and sorok >= 3
    if not biztos:
        jel = [0, 180, 90, 270] if not tengely_biztos else ([0, 180] if alap == 0 else [90, 270])
        fd = {0: sz0, 90: sz90 - 90.0}
        o = _orientacio_ocr(g, m, jel, fd)
        if o is None and len(jel) == 2:
            o = _orientacio_ocr(g, m, [0, 180, 90, 270], fd)
        info["ocr"] = o
        if o is not None:
            if (o in (90, 270)) != (alap == 90.0):
                # a tengely megfordult: a ferdeséget a másik tengely becsléséből vesszük
                ferd = (sz90 - 90.0) if o in (90, 270) else sz0
                forg = o
            elif not (abs(ny) >= 0.2 and sorok >= 3):
                forg = o                  # azonos tengely: a 0/180 döntést csak bizonytalan nyúlványnál veszi át
    return forg, ferd, info


def _forgat(g: Image.Image, forg: int, ferd: float) -> Image.Image:
    if forg == 90:
        g = g.transpose(Image.ROTATE_270)
    elif forg == 180:
        g = g.transpose(Image.ROTATE_180)
    elif forg == 270:
        g = g.transpose(Image.ROTATE_90)
    if abs(ferd) >= MIN_FERDESEG:
        g = g.rotate(-ferd, resample=Image.BICUBIC, expand=True, fillcolor=255)
    return g


# ---------------------------------------------------------------- fő belépési pont
def normalizal(kep) -> tuple[Image.Image, int, float]:
    """PIL kép (vagy numpy tömb) -> (álló, kiegyenesített szürke PIL 'L' kép, forgatas 0/90/180/270, ferdeseg fok).

    Tiszta, álló, egyenes szkennelt oldalon a kimenet azonos a szürke bemenettel. Nem dob kivételt képhibára:
    üres / apró kép változatlanul (szürkén) jön vissza 0, 0.0 értékkel.
    """
    if isinstance(kep, Image.Image):
        try:
            if kep.getexif().get(0x0112, 1) != 1:     # EXIF Orientation: a pixeleket előbb állítjuk
                kep = ImageOps.exif_transpose(kep)
        except Exception:  # noqa: BLE001 – sérült EXIF: marad, ahogy van
            pass
    g = _szurke(kep)
    if g.width < 32 or g.height < 32:
        return g, 0, 0.0

    sarkok = _lap_negyszog(g)
    if sarkok is not None:
        g = _kiegyenesit(g, sarkok)
    g, _ = _kiegyenlit(g)
    forg, ferd, info = _elemez(g)
    if abs(ferd) < MIN_FERDESEG:
        ferd = 0.0
    if forg or ferd:
        g = _forgat(g, forg, ferd)
    if info.get("zaj", 0.0) > ZAJ_KUSZOB:
        g = Image.fromarray(_median3(np.asarray(g)), "L")
    return g, int(forg), round(float(ferd), 2)
