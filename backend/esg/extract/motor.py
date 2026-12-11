"""Tesseract kötegelt futtatása (B szerep): sok kis kép (táblázat-cellák) egyetlen tesseract-folyamatban.

A tesseract CLI listafájlt is elfogad (`tesseract lista.txt stdout`): a modell egyszer töltődik be, a képek egymás után
futnak, a TSV/hOCR kimenet oldalszáma (page_num / ocr_page) a lista sorrendje. Ez cellánkénti OCR-nél nagyságrendekkel
gyorsabb, mint képenként új folyamat. A köteg több párhuzamos folyamatra oszlik (OMP_THREAD_LIMIT=1 folyamatonként).

A nyelvi adat (tessdata) feloldása: ha a rendszer tesseractja ismeri a kért nyelvet, azt használjuk; különben a
csomagban szállított tessdata_fast modelleket (esg/adatok/tessdata: hun, eng). Ha egyik sincs, vagy maga a tesseract
hiányzik: OCRHiba – hangos, kifejezett hiba, soha nem csendes 0.
"""
from __future__ import annotations

import csv
import html
import io
import os
import re
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from typing import Optional

SAJAT_TESSDATA = Path(__file__).resolve().parents[1] / "adatok" / "tessdata"
FOLYAMATOK = max(1, min(4, (os.cpu_count() or 2)))
IDOKORLAT = 300


class OCRHiba(RuntimeError):
    """Az OCR nem futtatható (nincs tesseract / nincs nyelvi adat / a tesseract hibával állt le)."""


@lru_cache(maxsize=1)
def tesseract_ut() -> Optional[str]:
    for jelolt in (os.environ.get("TESSERACT_CMD"), shutil.which("tesseract"), "/opt/homebrew/bin/tesseract",
                   "/usr/local/bin/tesseract", "/usr/bin/tesseract",
                   r"C:\Program Files\Tesseract-OCR\tesseract.exe", r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"):
        if jelolt and Path(jelolt).is_file() and os.access(jelolt, os.X_OK):
            return jelolt
    try:
        import pytesseract  # a pytesseract beállított útvonala (tesseract_cmd), ha van
        c = pytesseract.pytesseract.tesseract_cmd
        if c and shutil.which(c):
            return shutil.which(c)
    except Exception:  # noqa: BLE001
        pass
    return None


@lru_cache(maxsize=8)
def _nyelvek(tessdata: Optional[str]) -> frozenset:
    exe = tesseract_ut()
    if not exe:
        return frozenset()
    cmd = [exe, "--list-langs"] + (["--tessdata-dir", tessdata] if tessdata else [])
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    except Exception:  # noqa: BLE001
        return frozenset()
    sorok = (r.stdout + "\n" + r.stderr).splitlines()
    return frozenset(s.strip() for s in sorok if re.fullmatch(r"[A-Za-z_]+", s.strip() or "-"))


@lru_cache(maxsize=8)
def tessdata(lang: str) -> Optional[str]:
    """A `lang` nyelvhez használandó --tessdata-dir (None = a rendszer alapértelmezése)."""
    if os.environ.get("ESG_TESSDATA"):
        return os.environ["ESG_TESSDATA"]
    if SAJAT_TESSDATA.is_dir() and (SAJAT_TESSDATA / f"{lang}.traineddata").is_file():
        # a szállított modell az elsődleges: ugyanaz az eredmény minden gépen (a rendszer modellje más lehet)
        if lang in _nyelvek(str(SAJAT_TESSDATA)):
            return str(SAJAT_TESSDATA)
    if lang in _nyelvek(None):
        return None
    raise OCRHiba(f"Nincs '{lang}' nyelvi adat a tesseracthoz (sem a rendszerben, sem itt: {SAJAT_TESSDATA}).")


def elerheto() -> tuple[bool, str]:
    """(használható-e az OCR, magyarázat)."""
    exe = tesseract_ut()
    if not exe:
        return False, ("Nincs telepítve a Tesseract OCR – a szkennelt dokumentumok NEM olvashatók be. "
                       "Telepítés: macOS `brew install tesseract`, Debian/Ubuntu `apt install tesseract-ocr`, "
                       "Windows: UB-Mannheim tesseract telepítő.")
    try:
        tessdata("hun")
        tessdata("eng")
    except OCRHiba as e:
        return False, str(e)
    return True, exe


def _kimenet(imgs, psm: int, wl: Optional[str], lang: str, hocr: bool, extra: tuple = ()) -> str:
    exe = tesseract_ut()
    if not exe:
        raise OCRHiba(elerheto()[1])
    td = tessdata(lang)
    with tempfile.TemporaryDirectory(prefix="esg_ocr_") as d:
        utak = []
        for i, im in enumerate(imgs):
            p = os.path.join(d, f"{i:05d}.png")
            im.save(p, compress_level=1)
            utak.append(p)
        lista = os.path.join(d, "lista.txt")
        Path(lista).write_text("\n".join(utak) + "\n", encoding="utf-8")
        cmd = [exe, lista, "stdout"] + (["--tessdata-dir", td] if td else []) + ["-l", lang, "--psm", str(psm)]
        if hocr:
            cmd += ["-c", "tessedit_create_hocr=1", "-c", "tessedit_create_txt=0", "-c", "lstm_choice_mode=2"]
        else:
            cmd += ["-c", "tessedit_create_tsv=1", "-c", "tessedit_create_txt=0"]
        if wl:
            cmd += ["-c", f"tessedit_char_whitelist={wl}"]
        for e in extra:
            cmd += ["-c", e]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=IDOKORLAT,
                               env=dict(os.environ, OMP_THREAD_LIMIT="1"))
        except subprocess.TimeoutExpired as e:
            raise OCRHiba(f"a tesseract {IDOKORLAT} s alatt nem végzett ({len(imgs)} kép)") from e
        if r.returncode != 0:
            raise OCRHiba(f"a tesseract hibával állt le ({r.returncode}): {r.stderr.strip()[-300:]}")
        return r.stdout


def _tsv_feldolgoz(out: str, n: int) -> list[list[dict]]:
    res: list[list[dict]] = [[] for _ in range(n)]
    for r in csv.DictReader(io.StringIO(out), delimiter="\t", quoting=csv.QUOTE_NONE):
        t = (r.get("text") or "").strip()
        if not t or r.get("level") != "5":
            continue
        i = int(r["page_num"]) - 1
        if 0 <= i < n:
            res[i].append({"text": t, "left": int(r["left"]), "top": int(r["top"]), "width": int(r["width"]),
                           "height": int(r["height"]), "conf": float(r["conf"]),
                           "line": (int(r["block_num"]), int(r["par_num"]), int(r["line_num"]))})
    return res


_LAP = re.compile(r"<div class='ocr_page'")
_SZO = re.compile(r"<span class='ocrx_word'[^>]*title='bbox (\d+) (\d+) (\d+) (\d+); x_wconf (\d+)'>(.*?)"
                  r"(?=<span class='ocrx_word'|</p>|$)", re.S)
_CSOP = re.compile(r"<span class='ocrx_cinfo' id='lstm_choices[^']*'>(.*?)</span>\s*</span>", re.S)
_VAL = re.compile(r"<span class='ocrx_cinfo' id='choice[^']*' title='x_confs ([\d.]+)'>(.*?)</span>", re.S)


def _hocr_feldolgoz(out: str, n: int) -> list[list[dict]]:
    lapok = _LAP.split(out)[1:]
    res: list[list[dict]] = []
    for lap in lapok[:n]:
        szavak = []
        for m in _SZO.finditer(lap):
            x0, y0, x1, y1, conf, test = m.groups()
            szoveg = html.unescape(re.sub(r"<[^>]+>.*", "", test, flags=re.S)).strip()
            valaszt = []
            for g in _CSOP.finditer(test):
                alt = [(html.unescape(c), float(p)) for p, c in _VAL.findall(g.group(1))]
                if alt:
                    valaszt.append(alt)
            szavak.append({"text": szoveg, "left": int(x0), "top": int(y0), "width": int(x1) - int(x0),
                           "height": int(y1) - int(y0), "conf": float(conf), "valaszt": valaszt})
        res.append(szavak)
    while len(res) < n:
        res.append([])
    return res


def _kotegelt(imgs, psm, wl, lang, hocr, extra=()) -> list[list[dict]]:
    imgs = list(imgs)
    if not imgs:
        return []
    n = min(FOLYAMATOK, max(1, len(imgs) // 6))
    darabok = [imgs[i::n] for i in range(n)]

    def egy(d):
        out = _kimenet(d, psm, wl, lang, hocr, extra)
        return _hocr_feldolgoz(out, len(d)) if hocr else _tsv_feldolgoz(out, len(d))
    if n == 1:
        reszek = [egy(darabok[0])]
    else:
        with ThreadPoolExecutor(n) as ex:
            reszek = list(ex.map(egy, darabok))
    eredm: list = [None] * len(imgs)
    for j, resz in enumerate(reszek):
        for k, r in enumerate(resz):
            eredm[j + k * n] = r
    return eredm


def tsv(imgs, psm: int = 7, wl: Optional[str] = None, lang: str = "hun") -> list[list[dict]]:
    """Képenként a szavak (text, left, top, width, height, conf, line)."""
    return _kotegelt(imgs, psm, wl, lang, False)


def hocr(imgs, psm: int = 7, wl: Optional[str] = None, lang: str = "eng") -> list[list[dict]]:
    """Képenként a szavak + karakterenkénti LSTM-alternatívák (valaszt: [[(karakter, valószínűség %), ...], ...])."""
    return _kotegelt(imgs, psm, wl, lang, True)


def szoveg(img, psm: int = 4, lang: str = "hun") -> str:
    """Egy kép teljes szövege (sorokba rendezve a TSV-ből)."""
    szavak = tsv([img], psm, None, lang)[0]
    sorok: dict = {}
    for w in szavak:
        sorok.setdefault(w["line"], []).append(w)
    return "\n".join(" ".join(w["text"] for w in sorted(ws, key=lambda w: w["left"])) for ws in sorok.values())
