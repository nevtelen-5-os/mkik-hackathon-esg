"""Statikus konfiguráció: mezőkatalógus, emissziós tényezők, kérdőív (esg/adatok/*.json)."""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

ADATOK = Path(__file__).parent / "adatok"


def _json(nev: str) -> Any:
    return json.loads((ADATOK / nev).read_text(encoding="utf-8"))


@lru_cache
def mezok_katalogus() -> dict:
    return _json("mezok.json")


@lru_cache
def mezok() -> dict[str, dict]:
    """id -> mező leírás (megnevezes, mertekegyseg, tipus, tizedes, suly, hivatkozas)."""
    return {m["id"]: m for m in mezok_katalogus()["mezok"]}


@lru_cache
def anomalia_kodok() -> dict[str, str]:
    return {a["kod"]: a["jelentes"] for a in mezok_katalogus()["anomalia_kodok"]}


@lru_cache
def tenyezok() -> dict:
    """Emissziós tényezők és átváltások (tenyezok, atvaltasok)."""
    return _json("emisszios_tenyezok_verseny_konvencio.json")


@lru_cache
def kerdoiv() -> dict:
    """Beszállítói ESG-kérdőív (konfigurálható: a fájl cserélhető a hivatalosra)."""
    return _json("esg_kerdoiv_verseny_valtozat.json")


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9áéíóöőúüű]", "", s.lower())


def ceg_azonosito(cegadatok: dict, ceg_mappa: str | Path | None = None) -> str:
    """Cégazonosító (01..04): 00_cegadatok.json `azonosito` mezője, ha van; különben a cégnév
    egyeztetése a mezok.json cégeivel; különben a mappanév elején álló 2 számjegy; végül "04"."""
    if str(cegadatok.get("azonosito", "")) in {c["azonosito"] for c in mezok_katalogus()["cegek"]}:
        return str(cegadatok["azonosito"])
    nev = _norm(cegadatok.get("cegnev", ""))
    for c in mezok_katalogus()["cegek"]:
        if nev and _norm(c["cegnev"]) == nev:
            return c["azonosito"]
    if ceg_mappa is not None:
        m = re.match(r"(\d{2})_", Path(ceg_mappa).name)
        if m:
            return m.group(1)
    return "04"
