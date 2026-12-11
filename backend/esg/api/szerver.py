"""FastAPI: feltöltés -> pipeline -> mezők (érték + képlet + forrás) -> JSON/CSV letöltés.

Az adatok a szerveren maradnak (FELTOLTES_MAPPA, alapból ./feltoltesek), külső szolgáltatás nincs a számolásban.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import uuid
from pathlib import Path, PurePosixPath
from typing import Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, Response

from .. import jelentes, jelentes_pdf, kimenet, llm
from ..bonusz.api import router as bonusz_router
from ..katalogus import anomalia_kodok, mezok
from ..models import Beolvasas, Kimenet, Valaszok
from ..pipeline import futtat

FELTOLTES = Path(os.getenv("FELTOLTES_MAPPA", "feltoltesek")).resolve()
FRONTEND_DIST = Path(os.getenv("FRONTEND_DIST", Path(__file__).resolve().parents[3] / "frontend" / "dist"))

app = FastAPI(title="KKV ESG-jelentés asszisztens", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["*"], allow_headers=["*"])

# futtatás-id -> (Beolvasas, Kimenet); egyfelhasználós, memóriában (újraindításkor a mappából újraszámolható)
_FUTASOK: dict[str, tuple[Beolvasas, Kimenet]] = {}
app.include_router(bonusz_router)  # bónusz: javaslatok, támogatások, évek összevetése


def _biztonsagos_ut(nev: str) -> PurePosixPath:
    """Feltöltött fájlnév -> relatív út (mappa-feltöltésnél megmarad a szerkezet); abszolút út, '..', NUL nem."""
    reszek = [r for r in nev.replace("\\", "/").split("/") if r not in ("", ".", "..")]
    if not reszek or any("\0" in r for r in reszek):
        raise HTTPException(400, f"Érvénytelen fájlnév: {nev!r}")
    return PurePosixPath(*reszek)


def _mappan_belul(gyoker: Path, rel: PurePosixPath) -> Path:
    cel = (gyoker / rel).resolve()
    if not cel.is_relative_to(gyoker.resolve()) or cel == gyoker.resolve():
        raise HTTPException(400, f"Érvénytelen út: {str(rel)!r}")
    return cel


FID_MINTA = re.compile(r"[0-9a-f]{12}")


def _futtatas_mappa(fid: str) -> Path:
    if not FID_MINTA.fullmatch(fid):
        raise HTTPException(404, "Nincs ilyen futtatás")
    return _mappan_belul(FELTOLTES, PurePosixPath(fid))


def _ceg_gyoker(mappa: Path) -> Path:
    """Ha a feltöltés egyetlen almappába került (mappa-feltöltés), az a cégmappa."""
    if (mappa / "00_cegadatok.json").exists():
        return mappa
    for p in mappa.rglob("00_cegadatok.json"):
        return p.parent
    elemek = [p for p in mappa.iterdir() if not p.name.startswith(".")]
    return elemek[0] if len(elemek) == 1 and elemek[0].is_dir() else mappa


def _valasz(fid: str) -> dict:
    b, k = _FUTASOK[fid]
    return {
        "id": fid,
        "ceg": k.ceg,
        "cegadatok": b.cegadatok,
        "ertekek": kimenet.tipusra_igazit(k.ertekek),
        "anomaliak": [{"kod": a, "jelentes": anomalia_kodok().get(a, "")} for a in k.anomaliak],
        "reszletek": {m: r.model_dump() for m, r in k.reszletek.items()},
        "kerdesek": [q.model_dump() for q in k.kerdesek],
        "fajlok": [f.model_dump() for f in b.fajlok],
        "figyelmeztetesek": b.figyelmeztetesek,
        "tetelek_szama": len(b.tetelek),
    }


def _lekér(fid: str) -> tuple[Beolvasas, Kimenet]:
    _futtatas_mappa(fid)
    if fid not in _FUTASOK:
        raise HTTPException(404, "Nincs ilyen futtatás")
    return _FUTASOK[fid]


@app.get("/api/allapot")
def allapot() -> dict:
    from ..extract.ocr import tesseract_elerheto
    return {"ok": True, "ocr": tesseract_elerheto(), "llm": llm.vegpont_ellenorzes()}


@app.get("/api/mezok")
def mezok_lista() -> dict:
    return {"mezok": list(mezok().values()), "anomalia_kodok": anomalia_kodok()}


@app.post("/api/futtatas")
async def futtatas(fajlok: list[UploadFile] = File(...), valaszok: Optional[str] = Form(None)) -> dict:
    """Több fájl (mappa-feltöltésnél a fájlnév a relatív út, pl. szamlak/viz/x.pdf) + opcionális válaszok JSON."""
    fid = uuid.uuid4().hex[:12]
    mappa = _futtatas_mappa(fid)
    mappa.mkdir(parents=True)
    try:
        for f in fajlok:
            cel = _mappan_belul(mappa, _biztonsagos_ut(f.filename or "fajl"))
            cel.parent.mkdir(parents=True, exist_ok=True)
            with cel.open("wb") as ki:
                shutil.copyfileobj(f.file, ki)
    except HTTPException:
        shutil.rmtree(mappa, ignore_errors=True)
        raise
    except OSError as e:
        shutil.rmtree(mappa, ignore_errors=True)
        raise HTTPException(400, f"A fájl nem menthető ({f.filename!r}): {e.strerror}") from e
    try:
        v = Valaszok.model_validate_json(valaszok) if valaszok else None
    except ValueError as e:
        shutil.rmtree(mappa, ignore_errors=True)
        raise HTTPException(422, f"Hibás válaszok JSON: {e}") from e
    _FUTASOK[fid] = futtat(_ceg_gyoker(mappa), v)
    return _valasz(fid)


@app.post("/api/futtatas/{fid}/valaszok")
def valaszok_mentese(fid: str, v: Valaszok) -> dict:
    """Újraszámol a cégvezető válaszaival (a beolvasást nem ismétli)."""
    from .. import calc
    b, k = _lekér(fid)
    _FUTASOK[fid] = (b, calc.szamol(b.tetelek, b.cegadatok, v, tablazatok=b.tablazatok, ceg=k.ceg))
    return _valasz(fid)


@app.get("/api/futtatas/{fid}")
def futtatas_lekerdezes(fid: str) -> dict:
    _lekér(fid)
    return _valasz(fid)


@app.get("/api/futtatas/{fid}/tetelek")
def tetelek(fid: str) -> dict:
    b, _ = _lekér(fid)
    return {"tetelek": [t.model_dump() for t in b.tetelek], "tablazatok": [t.model_dump() for t in b.tablazatok]}


@app.get("/api/futtatas/{fid}/jelentes")
def vsme(fid: str) -> dict:
    b, k = _lekér(fid)
    return {"vsme": jelentes.vsme_jelentes(k, b.cegadatok), "kerdoiv": jelentes.kerdoiv_valaszok(k)}


@app.get("/api/futtatas/{fid}/jelentes.pdf")
@app.get("/api/futtatas/{fid}/kimenet.pdf", include_in_schema=False)  # letoltesUrl(id, 'pdf') a frontendben
def letolt_pdf(fid: str) -> Response:
    """VSME B1–B11 + anomáliák + beszállítói kérdőív PDF-ben (fpdf2, böngésző nélkül)."""
    b, k = _lekér(fid)
    return Response(jelentes_pdf.pdf_jelentes(k, b.cegadatok, b.fajlok, b.figyelmeztetesek),
                    media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="jelentes_{k.ceg}.pdf"'})


@app.get("/api/futtatas/{fid}/jelentes.html")
def jelentes_html(fid: str) -> HTMLResponse:
    b, k = _lekér(fid)
    return HTMLResponse(jelentes.html_jelentes(k, b.cegadatok, b.fajlok, b.figyelmeztetesek))


@app.get("/api/futtatas/{fid}/kimenet.json")
def letolt_json(fid: str) -> JSONResponse:
    _, k = _lekér(fid)
    return JSONResponse(kimenet.beadando_dict(k), headers={
        "Content-Disposition": f'attachment; filename="kimenet_{k.ceg}.json"'})


@app.get("/api/futtatas/{fid}/kimenet.csv")
def letolt_csv(fid: str) -> PlainTextResponse:
    _, k = _lekér(fid)
    return PlainTextResponse(kimenet.csv_szoveg(k), media_type="text/csv; charset=utf-8", headers={
        "Content-Disposition": f'attachment; filename="kimenet_{k.ceg}.csv"'})


@app.delete("/api/futtatas/{fid}")
def torles(fid: str) -> dict:
    """Feltöltött dokumentumok törlése (adatvédelem)."""
    mappa = _futtatas_mappa(fid)
    _FUTASOK.pop(fid, None)
    shutil.rmtree(mappa, ignore_errors=True)
    return {"torolve": fid}


# Buildelt frontend kiszolgálása (egy port: Docker, make run): dist/ fájljai (assets/, public/ -> pl. demo/), különben index.html
def _frontend_fajl(ut: str) -> Optional[Path]:
    gyoker = FRONTEND_DIST.resolve()
    index = gyoker / "index.html"
    if not index.is_file():
        return None
    f = (gyoker / ut).resolve()
    if ut and f.is_file() and f.is_relative_to(gyoker):
        return f
    return None if "." in PurePosixPath(ut).name else index


@app.get("/{_ut:path}", include_in_schema=False)
def spa(_ut: str) -> FileResponse:
    if _ut == "api" or _ut.startswith("api/"):
        raise HTTPException(404, "Nincs ilyen végpont")
    f = _frontend_fajl(_ut)
    if f is None:
        raise HTTPException(404, "Nem található")
    return FileResponse(f)
