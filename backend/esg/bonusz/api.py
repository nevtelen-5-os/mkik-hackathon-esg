"""Bónusz API (APIRouter; a szerver.py csak include_router-rel köti be).

GET  /api/futtatas/{fid}/bonusz          javaslatok, támogatások, havi bontás, évek összevetése
POST /api/futtatas/{fid}/bonusz/elozo    előző évi kimenet-JSON feltöltése (fájl) -> összevetés
DELETE /api/futtatas/{fid}/bonusz/elozo  az előző évi adat elvetése
GET  /api/futtatas/{fid}/bonusz.csv      javaslatok táblázatosan (továbbadható)
"""
from __future__ import annotations

import csv
import io

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import PlainTextResponse

from . import bonusz, elozo_betolt
from .javaslatok import _szam

router = APIRouter(tags=["bónusz"])
_ELOZO: dict[str, dict] = {}  # futtatás-id -> normalizált előző évi kimenet (memóriában)


def _futas(fid: str):
    from ..api.szerver import _FUTASOK  # késleltetett import: nincs körkörös függés
    if fid not in _FUTASOK:
        _ELOZO.pop(fid, None)  # törölt futtatás: az előző évi adat se maradjon meg
        raise HTTPException(404, "Nincs ilyen futtatás")
    return _FUTASOK[fid]


def _eredmeny(fid: str) -> dict:
    b, k = _futas(fid)
    return bonusz(k, b.cegadatok, b.tetelek, _ELOZO.get(fid))


@router.get("/api/futtatas/{fid}/bonusz")
def bonusz_lekeres(fid: str) -> dict:
    return _eredmeny(fid)


@router.post("/api/futtatas/{fid}/bonusz/elozo")
async def elozo_feltoltes(fid: str, fajl: UploadFile = File(...)) -> dict:
    _futas(fid)
    try:
        _ELOZO[fid] = elozo_betolt((await fajl.read()).decode("utf-8-sig"), fajl.filename or "elozo.json")
    except (ValueError, UnicodeDecodeError) as e:
        raise HTTPException(422, f"Hibás előző évi kimenet: {e}") from e
    return _eredmeny(fid)


@router.delete("/api/futtatas/{fid}/bonusz/elozo")
def elozo_torles(fid: str) -> dict:
    _ELOZO.pop(fid, None)
    return _eredmeny(fid)


@router.get("/api/futtatas/{fid}/bonusz.csv")
def bonusz_csv(fid: str) -> PlainTextResponse:
    return PlainTextResponse(csv_szoveg(_eredmeny(fid)), media_type="text/csv; charset=utf-8", headers={
        "Content-Disposition": f'attachment; filename="javaslatok_{fid}.csv"'})


def csv_szoveg(e: dict) -> str:
    tam = {t["id"]: t for t in e["tamogatasok"]}
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["javaslat", "terulet", "kivalto_adat", "hatas", "hatas_keplet", "tamogatas", "tamogatas_url", "allapot"])
    for j in e["javaslatok"]:
        kiv = "; ".join(f"{x['mezo']} = {_szam(x['ertek'])}"
                        f"{' ' + x['mertekegyseg'] if x.get('mertekegyseg') not in (None, '–') else ''} ({x['feltetel']})"
                        for x in j["kivalto_adat"])
        h = j.get("hatas") or {}
        hatas = " ".join(str(v) for v in [h.get("mennyiseg"), h.get("egyseg")] if v is not None)
        if h.get("tco2e"):
            hatas += f"; {h['tco2e']} tCO2e/év"
        if h.get("ft"):
            hatas += f"; {h['ft']} Ft/év"
        w.writerow([j["cim"], j["terulet"], kiv, hatas, h.get("keplet", ""),
                    " | ".join(tam[t]["nev"] for t in j["tamogatasok"]),
                    " | ".join(tam[t]["forras_url"] for t in j["tamogatasok"]),
                    " | ".join(tam[t]["allapot"] for t in j["tamogatasok"])])
    return "﻿" + buf.getvalue()
