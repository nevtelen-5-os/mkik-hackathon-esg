"""Kinyerési segítség B-nek: szövegből mezőjelölt (dokumentumtípus, mennyiség + mértékegység) LLM-mel,
amit determinisztikus kód ellenőriz. A számot a kód olvassa ki a forrásszövegből, nem az LLM.

Használat (backend/esg/extract/, ha a szabályalapú kinyerés nem talált mennyiséget):

    from esg.llm.kinyeres import mezojelolt
    j = mezojelolt(oldal_szovege, cimke="Elszámolt fogyasztás")   # None, ha nincs használható LLM
    if j and j["ellenorizve"]:
        Tetel(tipus=j["tipus"], mennyiseg=j["mennyiseg"], egyseg=j["egyseg"],
              forras=Forras(fajl=..., oldal=..., szoveg=j["szoveg_reszlet"]), megjegyzes="LLM-jelölt, ellenőrizve")
"""
from __future__ import annotations

import json
import re
from typing import get_args

from ..models import Egyseg, TetelTipus
from . import LLMTiltva, beallitasok, chat, hasznalhato, naplo

TIPUSOK = set(get_args(TetelTipus))
EGYSEGEK = set(get_args(Egyseg))
MAX_SZOVEG = 6000

# a dokumentumon előforduló írásmódok -> Egyseg
EGYSEG_ALAKOK = {
    "kWh": ["kwh"], "m3": ["m3", "m³", "köbméter"], "l": ["liter", "l", "ltr"], "MJ": ["mj"], "GJ": ["gj"],
    "kg": ["kg", "kilogramm"], "t": ["tonna", "t"], "db": ["db", "darab"],
}
_SZOKOZOK = re.compile(r"[\s   ]+")

RENDSZER = (
    "Magyar számla vagy kivonat szövegéből egy mezőjelöltet adsz. Csak JSON objektumot válaszolj: "
    '{"tipus": <' + "|".join(sorted(TIPUSOK)) + '|null>, '
    '"szam_szoveg": <a mennyiség pontosan úgy, ahogy a szövegben áll, pl. "6 191" vagy "1.234,5"|null>, '
    '"egyseg": <' + "|".join(sorted(EGYSEGEK)) + "|null>}. "
    "Ne számolj, ne válts át, ne kerekíts. Ha bizonytalan vagy, null."
)


def _norm(s: str) -> str:
    return _SZOKOZOK.sub(" ", s).strip()


def szam_ertelmez(s: str) -> float | None:
    """Magyar írásmódú szám: '6 191' -> 6191, '1.234,5' -> 1234.5, '12,5' -> 12.5, '3.5' -> 3.5."""
    t = _SZOKOZOK.sub("", s or "").lstrip("+")
    if not re.fullmatch(r"-?\d[\d.,]*", t):
        return None
    if "," in t:
        t = t.replace(".", "").replace(",", ".") if t.count(",") == 1 else None
    elif re.fullmatch(r"-?\d{1,3}(\.\d{3})+", t):
        t = t.replace(".", "")
    try:
        return float(t) if t is not None else None
    except ValueError:
        return None


def _szam_helye(szam: str, szoveg: str) -> int:
    """A szám szó szerinti előfordulása, ami nem egy nagyobb szám része ('191' nem jó a '6 191'-ben); -1, ha nincs."""
    for m in re.finditer(re.escape(szam), szoveg):
        elotte, utana = szoveg[:m.start()], szoveg[m.end():]
        if re.search(r"\d[ .,]?$", elotte) or re.match(r"(\d|[.,]\d| \d{3}(?!\d))", utana):
            continue
        return m.start()
    return -1


def _egyseg_utana(egyseg: str, utana: str) -> bool:
    """Az egység közvetlenül a szám után áll (pl. '6 191 kWh', '12,5 m³')."""
    u = utana.lower()
    return any(re.match(rf"\s*{re.escape(a)}(?![a-záéíóöőúüű0-9])", u) for a in EGYSEG_ALAKOK.get(egyseg, []))


def ellenoriz(nyers: dict, szoveg: str) -> dict:
    """Determinisztikus ellenőrzés: típus/egység a megengedett körből, a szám szó szerint a szövegben,
    az egység közvetlenül utána. A mennyiséget a kód értelmezi a forrásszövegből."""
    sz = _norm(szoveg)
    hibak: list[str] = []
    tipus = nyers.get("tipus") if nyers.get("tipus") in TIPUSOK else None
    if nyers.get("tipus") is not None and tipus is None:
        hibak.append(f"ismeretlen típus: {nyers.get('tipus')!r}")
    egyseg = nyers.get("egyseg") if nyers.get("egyseg") in EGYSEGEK else None
    if nyers.get("egyseg") is not None and egyseg is None:
        hibak.append(f"ismeretlen egység: {nyers.get('egyseg')!r}")
    szam_szoveg = _norm(str(nyers["szam_szoveg"])) if nyers.get("szam_szoveg") not in (None, "") else None
    mennyiseg, reszlet = None, None
    if szam_szoveg is not None:
        poz = _szam_helye(szam_szoveg, sz)
        if poz < 0:
            hibak.append(f"a szám nincs a szövegben: {szam_szoveg!r}")
        else:
            mennyiseg = szam_ertelmez(szam_szoveg)
            if mennyiseg is None:
                hibak.append(f"nem szám: {szam_szoveg!r}")
            elif egyseg and not _egyseg_utana(egyseg, sz[poz + len(szam_szoveg):]):
                hibak.append(f"az egység ({egyseg}) nem a szám után áll")
            reszlet = sz[max(0, poz - 40):poz + len(szam_szoveg) + 12].strip()
    else:
        hibak.append("nincs szám")
    return {"tipus": tipus, "mennyiseg": mennyiseg, "egyseg": egyseg, "szam_szoveg": szam_szoveg,
            "szoveg_reszlet": reszlet, "ellenorizve": not hibak and mennyiseg is not None and egyseg is not None,
            "hibak": hibak}


def mezojelolt(szoveg: str, *, cimke: str | None = None) -> dict | None:
    """LLM-jelölt + ellenőrzés. None: nincs engedélyezett/elérhető LLM, vagy hibás válasz.
    Visszatérés: ellenoriz() eredménye + {'fogalmazta': 'llm', 'modell'}."""
    if not szoveg or not szoveg.strip() or not hasznalhato():
        return None
    kerdes = (f"Keresett mező: {cimke}\n" if cimke else "") + "Szöveg:\n" + szoveg[:MAX_SZOVEG]
    try:
        valasz = chat([{"role": "system", "content": RENDSZER}, {"role": "user", "content": kerdes}],
                      response_format={"type": "json_object"})
        nyers = json.loads(valasz)
    except LLMTiltva:
        return None
    except Exception as e:  # noqa: BLE001
        naplo.warning("LLM: kinyerési jelölt sikertelen (%s)", type(e).__name__)
        return None
    if not isinstance(nyers, dict):
        return None
    return {**ellenoriz(nyers, szoveg), "fogalmazta": "llm", "modell": beallitasok()["model"]}
