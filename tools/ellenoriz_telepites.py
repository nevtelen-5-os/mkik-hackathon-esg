#!/usr/bin/env python3
"""Telepítés-ellenőrzés (preflight): minden megvan-e ahhoz, hogy a program a szkennelt számlákat is beolvassa.

    python tools/ellenoriz_telepites.py              # ellenőrzés; kilépési kód 0 = rendben, 1 = hiba
    python tools/ellenoriz_telepites.py --ocr-nelkul # OCR-hiány csak figyelmeztetés (szkennelt dokumentum nélkül)
    python tools/ellenoriz_telepites.py --minden-os  # a javítási útmutató minden operációs rendszerre
    python tools/ellenoriz_telepites.py --tesseract-mappa  # csak kiírja a tesseract mappáját (start.sh / start.bat)

Azzal a Pythonnal kell futtatni, amelyik az alkalmazást is futtatja (.venv). A start.sh / start.bat ezt teszi,
és hiba esetén nem indítja el a félig működő alkalmazást.

Ellenőrzi: Python-verzió, virtuális környezet, a backend/requirements.txt minden csomagja importálható,
tesseract (PATH + a szokásos telepítési helyek Macen / Windowson / Linuxon), verzió >= 4, nyelvek, magyar
nyelvi modell (rendszer vagy a tárolóban szállított backend/esg/adatok/tessdata), végül OCR-önteszt:
egy „1 234,56 kWh” feliratú képet a tesseract és a backend saját OCR-útja is el kell olvasson.
Poppler nem kell: a PDF-oldalakat a pdfplumber a pypdfium2-vel rendereli.

Csak a standard könyvtárat használja a modul szintjén, így régi Pythonon / üres környezetben is érthető hibát ad.
"""
from __future__ import annotations

import argparse
import importlib
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

GYOKER = Path(__file__).resolve().parents[1]
BACKEND = GYOKER / "backend"
REQ = BACKEND / "requirements.txt"
VENDOR_TESSDATA = BACKEND / "esg" / "adatok" / "tessdata"
MIN_PY = (3, 10)
MIN_TESS = 4
MINTA = "1 234,56 kWh"
MINTA_NORM = "1234,56"
HUN_MINTA = "Fizetendő végösszeg"
HUN_URL = "https://github.com/tesseract-ocr/tessdata_fast/raw/main/hun.traineddata"

# pip-név -> import-név (ahol eltér); a pytest csak a tesztekhez kell
IMPORT_NEV = {"python-multipart": "python_multipart", "pillow": "PIL", "pyyaml": "yaml"}
OPCIONALIS = {"pytest"}

OS = {"Darwin": "mac", "Windows": "win"}.get(platform.system(), "linux")

if OS == "win":
    _pf = [os.environ.get(k) for k in ("ProgramFiles", "ProgramFiles(x86)", "ProgramW6432")]
    _la = os.environ.get("LOCALAPPDATA")
    TESS_HELYEK = [Path(p) / "Tesseract-OCR" / "tesseract.exe" for p in _pf if p]
    if _la:
        TESS_HELYEK += [Path(_la) / "Programs" / "Tesseract-OCR" / "tesseract.exe",
                        Path(_la) / "Tesseract-OCR" / "tesseract.exe"]
    TESS_HELYEK += [Path(os.path.expanduser("~")) / "scoop" / "shims" / "tesseract.exe",
                    Path(os.environ.get("ChocolateyInstall", r"C:\ProgramData\chocolatey")) / "bin" / "tesseract.exe"]
else:
    TESS_HELYEK = [Path(p) for p in ("/opt/homebrew/bin/tesseract", "/usr/local/bin/tesseract", "/usr/bin/tesseract",
                                     "/opt/local/bin/tesseract", "/snap/bin/tesseract",
                                     "/home/linuxbrew/.linuxbrew/bin/tesseract")]


def _utf8_kimenet() -> None:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(errors="replace")  # pl. Windows-konzol cp852: az ő/ű ne vigye el a programot
        except Exception:  # noqa: BLE001
            pass


class Naplo:
    def __init__(self, csendes: bool = False):
        self.hibak: list[tuple[str, str]] = []
        self.figy: list[tuple[str, str]] = []
        self.csendes = csendes

    def ok(self, mit: str, reszlet: str = "") -> None:
        if not self.csendes:
            print(f"[ OK ] {mit}" + (f" – {reszlet}" if reszlet else ""))

    def info(self, mit: str) -> None:
        if not self.csendes:
            print(f"       {mit}")

    def figyelem(self, mit: str, javitas: str = "") -> None:
        print(f"[FIGY] {mit}")
        self.figy.append((mit, javitas))

    def hiba(self, mit: str, javitas: str = "") -> None:
        print(f"[HIBA] {mit}")
        self.hibak.append((mit, javitas))


# ---------------------------------------------------------------- útmutatók
def utmutato_tesseract(minden: bool) -> str:
    r = {
        "mac": "macOS (Homebrew):  brew install tesseract tesseract-lang\n"
               "  (MacPorts: sudo port install tesseract tesseract-hun)",
        "linux": "Linux:  Debian/Ubuntu: sudo apt install tesseract-ocr tesseract-ocr-hun\n"
                 "        Fedora: sudo dnf install tesseract tesseract-langpack-hun · Arch: sudo pacman -S tesseract tesseract-data-hun",
        "win": "Windows:  UB-Mannheim telepítő: https://github.com/UB-Mannheim/tesseract/wiki\n"
               "  (a telepítőben: Additional language data -> Hungarian bepipálva; alapértelmezett hely:\n"
               "   C:\\Program Files\\Tesseract-OCR – a start.bat ott magától megtalálja, PATH-ba tenni nem kötelező)\n"
               "  vagy: winget install UB-Mannheim.TesseractOCR",
    }
    return "\n".join(r[k] for k in (("mac", "linux", "win") if minden else (OS,)))


def utmutato_hun(tessdata: str | None, minden: bool) -> str:
    """tessdata: a helyi tesseract által kiírt mappa – csak a saját OS útmutatójában használjuk."""
    def hol(os_nev: str, alap: str) -> str:
        return tessdata if (tessdata and os_nev == OS) else alap
    sorok = []
    if OS == "mac" or minden:
        sorok.append("macOS:  brew install tesseract-lang   (minden nyelv)  vagy csak a magyar:\n"
                     f"  curl -L -o \"{hol('mac', '$(brew --prefix)/share/tessdata')}/hun.traineddata\" {HUN_URL}")
    if OS == "linux" or minden:
        sorok.append("Linux:  sudo apt install tesseract-ocr-hun  (Fedora: tesseract-langpack-hun, Arch: tesseract-data-hun)  vagy:\n"
                     f"  sudo curl -L -o \"{hol('linux', '/usr/share/tesseract-ocr/5/tessdata')}/hun.traineddata\" {HUN_URL}")
    if OS == "win" or minden:
        sorok.append("Windows:  a UB-Mannheim telepítőt újrafuttatva: Additional language data -> Hungarian;  vagy töltsd le:\n"
                     f"  {HUN_URL}\n"
                     f"  és másold ide (rendszergazdaként): {hol('win', r'C:\Program Files\Tesseract-OCR\tessdata')}\\hun.traineddata")
    if os.environ.get("TESSDATA_PREFIX"):
        sorok.append(f"A TESSDATA_PREFIX be van állítva ({os.environ['TESSDATA_PREFIX']}) – a tesseract csak ott keres; "
                     "ellenőrizd, vagy töröld a változót.")
    if VENDOR_TESSDATA.is_dir():
        sorok.append(f"Rendszermódosítás nélkül: másold a hun.traineddata-t ide: {VENDOR_TESSDATA}")
    return "\n".join(sorok)


# ---------------------------------------------------------------- ellenőrzések
def ell_python(n: Naplo) -> None:
    v = sys.version_info
    if v[:2] < MIN_PY:
        n.hiba(f"Python {v.major}.{v.minor} túl régi ({sys.executable}); kell: {MIN_PY[0]}.{MIN_PY[1]}+",
               "Telepíts újabb Pythont: macOS: brew install python@3.12 · Linux: sudo apt install python3 python3-venv · "
               "Windows: https://www.python.org/downloads/ (a telepítőben: Add python.exe to PATH), majd töröld a .venv mappát.")
    else:
        n.ok(f"Python {v.major}.{v.minor}.{v.micro}", sys.executable)
    if sys.prefix != getattr(sys, "base_prefix", sys.prefix):
        n.ok("virtuális környezet", sys.prefix)
    else:
        n.figyelem(f"nem virtuális környezetben fut ({sys.executable})",
                   "Ajánlott: ./start.sh (Windows: start.bat) vagy make install – ezek .venv-et hoznak létre.")


def _req_sorok() -> list[tuple[str, str | None]]:
    out = []
    for s in REQ.read_text(encoding="utf-8").splitlines():
        s = s.split("#", 1)[0].strip()
        if not s or s.startswith("-"):
            continue
        m = re.match(r"([A-Za-z0-9_.\-]+)(?:\[[^\]]*\])?\s*(?:==\s*([^\s;,]+))?", s)
        if m:
            out.append((m.group(1), m.group(2)))
    return out


def ell_csomagok(n: Naplo) -> bool:
    try:
        from importlib import metadata
    except ImportError:  # pragma: no cover
        metadata = None
    hianyzik, elter = [], []
    for nev, pin in _req_sorok():
        mod = IMPORT_NEV.get(nev.lower(), nev.lower().replace("-", "_"))
        try:
            importlib.import_module(mod)
        except Exception as e:  # noqa: BLE001
            if nev.lower() in OPCIONALIS:
                n.figyelem(f"{nev} nem importálható ({e}) – csak a tesztekhez (make test) kell")
            else:
                hianyzik.append(f"{nev} ({type(e).__name__}: {e})")
            continue
        if pin and metadata is not None:
            try:
                v = metadata.version(nev)
                if v != pin:
                    elter.append(f"{nev} {v} (requirements: {pin})")
            except Exception:  # noqa: BLE001
                pass
    if hianyzik:
        n.hiba("hiányzó / hibás Python-csomag: " + "; ".join(hianyzik),
               f"\"{sys.executable}\" -m pip install -r \"{REQ}\"")
        return False
    n.ok(f"Python-csomagok ({len(_req_sorok())} db, {REQ.relative_to(GYOKER)})")
    if elter:
        n.figyelem("eltérő csomagverzió: " + ", ".join(elter), f"\"{sys.executable}\" -m pip install -r \"{REQ}\"")
    try:
        importlib.import_module("pypdfium2")
        n.ok("PDF-renderelés (pypdfium2, a pdfplumber függősége)", "poppler nem kell")
    except Exception as e:  # noqa: BLE001
        n.hiba(f"pypdfium2 nem importálható ({e}) – szkennelt PDF-oldal nem renderelhető",
               f"\"{sys.executable}\" -m pip install --force-reinstall -r \"{REQ}\"")
    sys.path.insert(0, str(BACKEND))
    try:
        importlib.import_module("esg.pipeline")
        importlib.import_module("esg.api")
        n.ok("backend importálható (esg.pipeline, esg.api)")
    except Exception as e:  # noqa: BLE001
        n.hiba(f"a backend nem importálható: {type(e).__name__}: {e}",
               "Hiányos klón vagy csomag? git status; pip install -r backend/requirements.txt")
        return False
    return True


def tesseract_keres() -> tuple[str | None, bool]:
    """(út, a PATH-on van-e). ESG_TESSERACT: kifejezett út (a backend tesseract-rétege is ezt nézi)."""
    kezi = os.environ.get("ESG_TESSERACT", "").strip()
    if kezi and os.path.isfile(kezi):
        return kezi, shutil.which("tesseract") == kezi
    p = shutil.which("tesseract")
    if p:
        return p, True
    for h in TESS_HELYEK:
        if h.is_file() and os.access(str(h), os.X_OK):
            return str(h), False
    return None, False


def _futtat(cmd: list[str], env: dict | None = None, timeout: int = 60) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, timeout=timeout, env=env,
                          encoding="utf-8", errors="replace")


def tess_verzio(exe: str) -> tuple[tuple[int, int] | None, str]:
    p = _futtat([exe, "--version"])
    szoveg = (p.stdout or "") + (p.stderr or "")
    m = re.search(r"tesseract\s+v?(\d+)\.(\d+)", szoveg, re.I)
    return ((int(m.group(1)), int(m.group(2))) if m else None), (szoveg.strip().splitlines() or [""])[0]


def tess_nyelvek(exe: str, tessdata_dir: str | None = None) -> tuple[list[str], str | None, str]:
    cmd = [exe, "--list-langs"] + (["--tessdata-dir", tessdata_dir] if tessdata_dir else [])
    p = _futtat(cmd)
    szoveg = (p.stdout or "") + "\n" + (p.stderr or "")
    # 5.x: List of available languages in "/usr/share/tessdata/" (3):   4.x: List of available languages (3):
    m = re.search(r'available languages(?: in "?(.+?)"?)?\s*\(\d+\)\s*:', szoveg)
    mappa = m.group(1).rstrip("/\\") if m and m.group(1) else None
    nyelvek = []
    if m:
        for s in szoveg[m.end():].splitlines():
            s = s.strip()
            if re.fullmatch(r"[A-Za-z0-9_\-]+", s):
                nyelvek.append(s)
    return nyelvek, mappa, szoveg.strip()


def _font(meret: int):
    from PIL import ImageFont
    jeloltek = ["/System/Library/Fonts/Supplemental/Arial.ttf", "/Library/Fonts/Arial.ttf",
                "/System/Library/Fonts/Helvetica.ttc", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                "/usr/share/fonts/dejavu/DejaVuSans.ttf", "/usr/share/fonts/TTF/DejaVuSans.ttf",
                "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"]
    windir = os.environ.get("WINDIR") or os.environ.get("SystemRoot")
    if windir:
        jeloltek = [str(Path(windir) / "Fonts" / f) for f in ("arial.ttf", "segoeui.ttf", "calibri.ttf")] + jeloltek
    for j in jeloltek:
        if os.path.isfile(j):
            try:
                return ImageFont.truetype(j, meret), True
            except Exception:  # noqa: BLE001
                continue
    try:
        return ImageFont.load_default(size=meret), False  # Pillow >= 10.1: beépített Aileron (ő/ű nélkül)
    except TypeError:
        return ImageFont.load_default(), False


def minta_kep(szoveg: str, meret: int = 44):
    from PIL import Image, ImageDraw
    font, _ = _font(meret)
    d = ImageDraw.Draw(Image.new("L", (10, 10), 255))
    x0, y0, x1, y1 = d.textbbox((0, 0), szoveg, font=font)
    im = Image.new("L", (x1 - x0 + 80, y1 - y0 + 60), 255)
    ImageDraw.Draw(im).text((40 - x0, 30 - y0), szoveg, fill=0, font=font)
    return im


def minta_oldal(szoveg: str = MINTA):
    """Szkennelt oldal mása: A4-szélesség 300 dpi-n (2480 px), ~10 pt-os sor – a backend így nem nagyít rajta."""
    from PIL import Image, ImageDraw
    font, _ = _font(42)
    im = Image.new("L", (2480, 200), 255)
    ImageDraw.Draw(im).text((150, 70), szoveg, fill=0, font=font)
    return im


def _norm(s: str) -> str:
    return re.sub(r"\s+", "", s or "")


def tess_olvas(exe: str, im, nyelv: str, tessdata_dir: str | None = None) -> tuple[str, str]:
    fd, ut = tempfile.mkstemp(suffix=".png")
    os.close(fd)
    try:
        im.save(ut)
        cmd = [exe, ut, "stdout", "-l", nyelv, "--psm", "7"] + (["--tessdata-dir", tessdata_dir] if tessdata_dir else [])
        p = _futtat(cmd)
        return (p.stdout or "").strip(), (p.stderr or "").strip()
    finally:
        try:
            os.unlink(ut)
        except OSError:
            pass


def ell_tesseract(n: Naplo, ocr_kotelezo: bool, minden: bool) -> None:
    jel = n.hiba if ocr_kotelezo else n.figyelem
    exe, path_on = tesseract_keres()
    if not exe:
        jel("tesseract nem található (PATH és a szokásos telepítési helyek) – a szkennelt számlák kimaradnának",
            utmutato_tesseract(minden))
        return
    if path_on:
        n.ok("tesseract", exe)
    else:
        mappa = str(Path(exe).parent)
        n.figyelem(f"tesseract megvan, de nincs a PATH-on: {exe}",
                   "A start.sh / start.bat magától a PATH elejére teszi. Kézi futtatáshoz (make, python -m esg):\n"
                   + (f"  set PATH={mappa};%PATH%" if OS == "win" else f"  export PATH=\"{mappa}:$PATH\""))
        os.environ["PATH"] = mappa + os.pathsep + os.environ.get("PATH", "")  # a backend-önteszt is ezt lássa
    try:
        ver, sor = tess_verzio(exe)
    except Exception as e:  # noqa: BLE001
        jel(f"a tesseract nem futtatható ({exe}): {e}", utmutato_tesseract(minden))
        return
    if not ver:
        jel(f"a tesseract verziója nem állapítható meg: {sor!r}", utmutato_tesseract(minden))
        return
    if ver[0] < MIN_TESS:
        jel(f"tesseract {ver[0]}.{ver[1]} túl régi (kell: {MIN_TESS}+, LSTM-modellek)", utmutato_tesseract(minden))
        return
    n.ok(f"tesseract verzió {ver[0]}.{ver[1]}")
    if os.environ.get("TESSDATA_PREFIX"):
        n.info(f"TESSDATA_PREFIX={os.environ['TESSDATA_PREFIX']}")

    nyelvek, mappa, nyers = tess_nyelvek(exe)
    if not nyelvek:
        jel(f"a tesseract nem talál nyelvi modellt: {nyers[:300]}", utmutato_hun(mappa, minden))
        return
    n.ok(f"nyelvek ({mappa or '?'})", ", ".join(nyelvek))

    vendor = VENDOR_TESSDATA / "hun.traineddata"
    hun_dir = None  # None = rendszer tessdata
    if "hun" in nyelvek:
        n.ok("magyar nyelvi modell (hun)", "rendszer tessdata")
    elif vendor.is_file() and vendor.stat().st_size > 1_000_000:
        hun_dir = str(VENDOR_TESSDATA)
        n.ok("magyar nyelvi modell (hun)", f"a tárolóban szállított: {vendor.relative_to(GYOKER)}")
    else:
        jel("hiányzik a magyar nyelvi modell (hun.traineddata) – szkennelt számlán az ékezetes kulcsszavak "
            "(földgáz, gázolaj, végösszeg) nem ismerhetők fel", utmutato_hun(mappa, minden))
        return

    # --- önteszt 1: közvetlenül a tesseract binárissal
    try:
        im = minta_kep(MINTA)
    except Exception as e:  # noqa: BLE001
        jel(f"az önteszt képe nem készíthető (Pillow): {e}", f"\"{sys.executable}\" -m pip install -r \"{REQ}\"")
        return
    try:
        szoveg, err = tess_olvas(exe, im, "hun", hun_dir)
    except Exception as e:  # noqa: BLE001
        szoveg, err = "", str(e)
    if MINTA_NORM in _norm(szoveg):
        n.ok(f"OCR-önteszt (tesseract -l hun): „{MINTA}” -> „{szoveg}”")
    else:
        jel(f"OCR-önteszt sikertelen (tesseract -l hun): várt „{MINTA}”, kapott „{szoveg}” {err[:300]}",
            utmutato_hun(mappa, minden))
        return
    font_ok = _font(20)[1]
    if font_ok:
        try:
            h, _ = tess_olvas(exe, minta_kep(HUN_MINTA), "hun", hun_dir)
            if _norm(h).lower() == _norm(HUN_MINTA).lower():
                n.ok(f"ékezetes önteszt: „{h}”")
            else:
                n.figyelem(f"ékezetes önteszt: várt „{HUN_MINTA}”, kapott „{h}” – a hun modell lehet hibás",
                           utmutato_hun(mappa, minden))
        except Exception:  # noqa: BLE001
            pass

    # --- önteszt 2: a backend saját OCR-útja (ugyanaz a kód, amit a számlák beolvasása használ)
    try:
        ocr = importlib.import_module("esg.extract.ocr")
    except Exception as e:  # noqa: BLE001
        jel(f"esg.extract.ocr nem importálható: {e}")
        return
    fv = getattr(ocr, "kep_szoveg", None)
    if fv is None:
        n.figyelem("a backend OCR-öntesztje kihagyva (esg.extract.ocr.kep_szoveg nincs meg)")
        return
    try:
        bsz = fv(minta_oldal())
    except Exception as e:  # noqa: BLE001
        jel(f"a backend OCR-útja hibát dob: {type(e).__name__}: {str(e)[:300]}", utmutato_hun(mappa, minden))
        return
    if MINTA_NORM in _norm(bsz):
        n.ok(f"OCR-önteszt a backenden (esg.extract.ocr): „{bsz.strip()}”")
    else:
        jel(f"a backend OCR-útja nem olvassa a mintát: várt „{MINTA}”, kapott „{(bsz or '').strip()}” "
            "(a tesseract magában működik – a backend más nyelvet / tessdata-mappát lát?)", utmutato_hun(mappa, minden))


def ell_frontend(n: Naplo) -> None:
    if (GYOKER / "frontend" / "dist" / "index.html").is_file():
        n.ok("felület (frontend/dist) buildelve")
    elif shutil.which("npm"):
        n.figyelem("a felület nincs buildelve (frontend/dist) – csak API + parancssor",
                   "cd frontend && npm ci && npm run build   (a start.sh / start.bat / make install megcsinálja)")
    else:
        n.figyelem("a felület nincs buildelve és nincs Node/npm – a program API-ként (/docs) és parancssorból működik",
                   "Felülethez Node 18+: https://nodejs.org (macOS: brew install node · Linux: sudo apt install nodejs npm), "
                   "majd: cd frontend && npm ci && npm run build")


def main(argv=None) -> int:
    _utf8_kimenet()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ocr-nelkul", action="store_true",
                    help="OCR-hiány (tesseract / magyar modell) csak figyelmeztetés; env: ESG_OCR_NELKUL=1")
    ap.add_argument("--minden-os", action="store_true", help="javítási útmutató minden operációs rendszerre")
    ap.add_argument("--tesseract-mappa", action="store_true",
                    help="csak kiírja a megtalált tesseract mappáját (üres, ha nincs), kilépési kód 0/1")
    ap.add_argument("--csendes", action="store_true", help="csak a figyelmeztetések és hibák")
    ap.add_argument("--frontend", action="store_true", help="a felület buildjét is nézze")
    a = ap.parse_args(argv)

    if a.tesseract_mappa:
        exe, _ = tesseract_keres()
        print(str(Path(exe).parent) if exe else "")
        return 0 if exe else 1

    ocr_kotelezo = not (a.ocr_nelkul or os.environ.get("ESG_OCR_NELKUL", "").strip() in ("1", "igen", "true", "yes"))
    n = Naplo(a.csendes)
    if not a.csendes:
        print(f"Telepítés-ellenőrzés – {platform.system()} {platform.release()} ({platform.machine()}), tároló: {GYOKER}")
    ell_python(n)
    csomag_ok = sys.version_info[:2] >= MIN_PY and ell_csomagok(n)
    if csomag_ok:
        ell_tesseract(n, ocr_kotelezo, a.minden_os)
    else:
        n.figyelem("a tesseract-ellenőrzés kimaradt (előbb a Python-csomagok kellenek)")
    if a.frontend:
        ell_frontend(n)

    for cim, lista in (("Javítás", n.hibak), ("Tanács", n.figy)):
        for mit, jav in lista:
            if jav:
                print(f"\n{cim} – {mit}\n  " + jav.replace("\n", "\n  "))
    if n.hibak:
        print(f"\nNEM INDÍTHATÓ: {len(n.hibak)} hiba. Javítsd a fentiek szerint, majd futtasd újra:\n"
              f"  \"{sys.executable}\" tools/ellenoriz_telepites.py")
        if ocr_kotelezo:
            print("Szkennelt dokumentum nélküli próbához (a szkennelt számlák kimaradnak!): "
                  + ("set ESG_OCR_NELKUL=1" if OS == "win" else "ESG_OCR_NELKUL=1 ./start.sh"))
        return 1
    if not a.csendes:
        print("\nRendben" + (f" ({len(n.figy)} figyelmeztetéssel)." if n.figy else "."))
    return 0


if __name__ == "__main__":
    sys.exit(main())
