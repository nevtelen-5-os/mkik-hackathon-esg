"""Hiánypótló kérdések megfogalmazása a cégvezetőnek (Kimenet.kerdesek -> rövid magyar kérdés).

LLM-mel, ha van engedélyezett és elérhető végpont; különben (vagy hibás LLM-válasznál) determinisztikus sablonnal.
Az LLM számot nem találhat ki: minden számjegy-sorozatnak szerepelnie kell az eredeti kérdésben, különben sablon.
"""
from __future__ import annotations

import hashlib
import json
import re
import threading
import time

from ..models import Kerdes
from . import LLMTiltva, beallitasok, chat, hasznalhato, naplo

MAX_HOSSZ = 240
KERDES_TIMEOUT = 120.0
_SZAMOK = re.compile(r"\d+")

RENDSZER = (
    "Egy magyar kisvállalat cégvezetőjének fogalmazol hiánypótló kérdéseket az ESG-jelentéshez. "
    "Minden bemeneti kérdésből egy rövid, természetes, magázó kérdés legyen (Önök / a cég), egy mondat. "
    "Ne használj többes szám első személyt (mi, nálunk). "
    "Ne adj hozzá új számot, dátumot, összeget vagy tényt; a bemenet számai, dátumai, rendszámai, mértékegységei "
    "változatlanok maradnak. Ne magyarázz.\n"
    "Ha a bemenet már jó, rövid kérdés, hagyd változatlanul.\n"
    'Példa bemenet: [{"valasz_tipusa": "szám", "kerdes": "Korrupció/vesztegetés miatti elítélések száma"}, '
    '{"valasz_tipusa": "szám", "kerdes": "Korrupció/vesztegetés miatti bírságok összege (Ft)"}, '
    '{"valasz_tipusa": "szöveg", "kerdes": "Hiányzik a(z) víz számlája (2025-03-01 – 2025-03-31). Mi történt vele?"}]\n'
    'Példa válasz: {"kerdesek": ["Hány jogerős elítélés volt a cég ellen korrupció vagy vesztegetés miatt?", '
    '"Mekkora összegű bírságot szabtak ki a cégre korrupció vagy vesztegetés miatt (Ft)?", '
    '"Hol van a 2025-03-01 – 2025-03-31 közötti vízszámla? Ha megvan, kérjük, töltse fel."]}\n'
    'Válasz: csak JSON {"kerdesek": [...]}, pontosan annyi elemmel, ahány bemeneti kérdés van, azonos sorrendben.'
)

_VALASZ = {"igen_nem": "igen / nem", "szam": "szám", "szoveg": "szöveg"}


def sablon(k: Kerdes) -> str:
    """Determinisztikus megfogalmazás LLM nélkül."""
    t = " ".join(k.kerdes.split())
    if t.endswith("?") or k.tipus == "szoveg":
        return t
    if k.tipus == "szam":
        return f"Kérjük, adja meg: {t[:1].lower()}{t[1:]}"
    return f"{t}?"


def _ervenyes(uj: object, eredeti: str) -> bool:
    if not isinstance(uj, str):
        return False
    uj = uj.strip()
    if not uj or len(uj) > MAX_HOSSZ or "\n" in uj:
        return False
    return set(_SZAMOK.findall(uj)) <= set(_SZAMOK.findall(eredeti))


# kulcs -> (időpont, megfogalmazott kérdések | None = sikertelen); futó háttérhívások kulcsai
_eredmeny: dict[str, tuple[float, list[str | None] | None]] = {}
_fut: set[str] = set()
_zar = threading.Lock()
UJRAPROBA = 120.0  # mp sikertelen hívás után


def _bemenet(kerdesek: list[Kerdes]) -> list[dict]:
    return [{"valasz_tipusa": _VALASZ[k.tipus], "kerdes": k.kerdes} for k in kerdesek]


def _kulcs(kerdesek: list[Kerdes]) -> str:
    b = beallitasok()
    return hashlib.sha256(json.dumps([b["base_url"], b["model"], _bemenet(kerdesek)],
                                     ensure_ascii=False).encode()).hexdigest()


def _llm_hivas(kerdesek: list[Kerdes]) -> list[str | None] | None:
    try:
        szoveg = chat([{"role": "system", "content": RENDSZER},
                       {"role": "user", "content": json.dumps(_bemenet(kerdesek), ensure_ascii=False)}],
                      response_format={"type": "json_object"}, max_tokens=1200, timeout=KERDES_TIMEOUT)
        adat = json.loads(szoveg)
        lista = adat.get("kerdesek") if isinstance(adat, dict) else adat
    except LLMTiltva:
        return None
    except Exception as e:  # noqa: BLE001 – LLM-hiba sosem állítja meg az appot
        naplo.warning("LLM: kérdés-megfogalmazás sikertelen (%s) – sablon", type(e).__name__)
        return None
    if not isinstance(lista, list) or len(lista) != len(kerdesek):
        naplo.warning("LLM: kérdés-megfogalmazás hibás formátum – sablon")
        return None
    return [" ".join(u.split()) if _ervenyes(u, k.kerdes) else None for u, k in zip(lista, kerdesek)]


def _futtat(kulcs: str, kerdesek: list[Kerdes]) -> None:
    try:
        ki = _llm_hivas(kerdesek)
        with _zar:
            _eredmeny[kulcs] = (time.monotonic(), ki)
    finally:
        with _zar:
            _fut.discard(kulcs)


def megfogalmaz(kerdesek: list[Kerdes], *, llm_hasznalat: bool = True, varakozas: bool = False) -> dict:
    """{'fogalmazta': 'llm'|'sablon'|'vegyes', 'modell', 'folyamatban', 'kerdesek': [{kulcs, tipus, eredeti,
    kerdes, fogalmazta}]}. varakozas=False: amíg az LLM dolgozik (háttérszál), a sablon megy vissza
    folyamatban=True jelzéssel; a következő kérés már az LLM-szöveget adja."""
    uj: list[str | None] = [None] * len(kerdesek)
    folyamatban = False
    if llm_hasznalat and kerdesek and hasznalhato():
        kulcs = _kulcs(kerdesek)
        with _zar:
            van = _eredmeny.get(kulcs)
            fut = kulcs in _fut
            indit = not fut and (van is None or (van[1] is None and time.monotonic() - van[0] > UJRAPROBA))
            if indit and not varakozas:
                _fut.add(kulcs)
        if van and van[1] is not None:
            uj = van[1]
        elif indit and varakozas:
            _futtat(kulcs, kerdesek)
            uj = (_eredmeny.get(kulcs) or (0, None))[1] or uj
        elif indit:
            threading.Thread(target=_futtat, args=(kulcs, kerdesek), daemon=True).start()
            folyamatban = True
        else:
            folyamatban = fut
    sorok = [{"kulcs": k.kulcs, "tipus": k.tipus, "eredeti": k.kerdes,
              "kerdes": u if u else sablon(k), "fogalmazta": "llm" if u else "sablon"}
             for k, u in zip(kerdesek, uj)]
    fajtak = {s["fogalmazta"] for s in sorok}
    fogalmazta = "vegyes" if len(fajtak) > 1 else (fajtak.pop() if fajtak else "sablon")
    return {"fogalmazta": fogalmazta, "modell": beallitasok()["model"] if any(uj) else None,
            "folyamatban": folyamatban, "kerdesek": sorok}
