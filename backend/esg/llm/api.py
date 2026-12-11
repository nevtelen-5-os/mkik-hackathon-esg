"""LLM-végpontok: GET /api/llm (állapot + adatvédelmi osztály), GET /api/futtatas/{fid}/kerdesek."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from . import indulasi_naplo, vegpont_ellenorzes
from .kerdesek import megfogalmaz

router = APIRouter(tags=["llm"])
indulasi_naplo()


@router.get("/api/llm")
def llm_allapot(friss: bool = False) -> dict:
    if friss:
        from . import beallitasok, elerhetoseg
        elerhetoseg(beallitasok(), friss=True)
    return vegpont_ellenorzes()


@router.get("/api/futtatas/{fid}/kerdesek")
def kerdesek(fid: str, llm: bool = Query(True), varakozas: bool = Query(False)) -> dict:
    """A futtatás nyitott kérdései cégvezetőnek fogalmazva (LLM vagy determinisztikus sablon)."""
    from ..api.szerver import _FUTASOK
    if fid not in _FUTASOK:
        raise HTTPException(404, "Nincs ilyen futtatás")
    _, k = _FUTASOK[fid]
    return {"id": fid, **megfogalmaz(k.kerdesek, llm_hasznalat=llm, varakozas=varakozas), "llm": vegpont_ellenorzes()}
