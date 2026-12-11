"""VSME B1–B11 jelentés és beszállítói kérdőív a kiszámolt mezőkből (csak átrendezés, nincs számolás)."""
from __future__ import annotations

import re

from .katalogus import kerdoiv, mezok
from .models import Kimenet

VSME_CIMEK = {
    "B1": "Az összeállítás alapja", "B2": "Gyakorlatok, szabályzatok és jövőbeli kezdeményezések",
    "B3": "Energia és üvegházhatású gázok", "B4": "Levegő-, víz- és talajszennyezés", "B5": "Biodiverzitás",
    "B6": "Víz", "B7": "Erőforrás-felhasználás, körforgásos gazdaság és hulladékgazdálkodás",
    "B8": "Munkaerő – általános jellemzők", "B9": "Munkaerő – egészség és biztonság",
    "B10": "Munkaerő – javadalmazás, kollektív tárgyalások és képzés",
    "B11": "Korrupció és vesztegetés miatti elítélések és bírságok",
}


def _kerdoiv_mezo() -> dict[str, str]:
    """Kxx -> mezőazonosító a mezok.json `hivatkozas` mezőjéből."""
    out = {}
    for mid, f in mezok().items():
        for k in re.findall(r"K\d{2}", f.get("hivatkozas", "")):
            out[k] = mid
    return out


def kerdoiv_valaszok(k: Kimenet) -> list[dict]:
    """A beszállítói kérdőív kérdései kitöltve (id, kerdes, valasz, mertekegyseg, mezo)."""
    m = _kerdoiv_mezo()
    out = []
    for q in kerdoiv()["kerdesek"]:
        mid = m.get(q["id"])
        if mid:
            valasz = k.ertekek.get(mid)
        elif q["id"] == "K20":  # elítélés vagy bírság volt-e
            valasz = bool(k.ertekek.get("C01") or k.ertekek.get("C02"))
        else:
            valasz = None
        out.append({**q, "mezo": mid, "valasz": valasz})
    return out


def vsme_jelentes(k: Kimenet, cegadatok: dict) -> list[dict]:
    """VSME alapmodul szakaszai: [{kod, cim, mezok: [{id, megnevezes, ertek, mertekegyseg, keplet}]}].
    B1 a cégadatokból; B4 csak akkor, ha jogszabály kötelezi (jelenleg üres)."""
    szakaszok = {kod: [] for kod in VSME_CIMEK}
    for mid, f in mezok().items():
        for kod in re.findall(r"VSME (B\d+)", f.get("hivatkozas", "")):
            r = k.reszletek.get(mid)
            szakaszok[kod].append({"id": mid, "megnevezes": f["megnevezes"], "ertek": k.ertekek.get(mid),
                                   "mertekegyseg": f["mertekegyseg"], "keplet": r.keplet if r else ""})
    b1 = [
        {"id": kulcs, "megnevezes": nev, "ertek": cegadatok.get(kulcs), "mertekegyseg": me, "keplet": "00_cegadatok.json"}
        for kulcs, nev, me in [
            ("cegnev", "Cégnév", None), ("jogi_forma", "Jogi forma", None),
            ("fo_tevekenyseg_teaor08", "TEÁOR", None), ("orszag", "Működési ország", None),
            ("netto_arbevetel_mft", "Nettó árbevétel", "millió Ft"),
            ("merlegfoosszeg_mft", "Mérlegfőösszeg", "millió Ft"),
        ]
    ]
    szakaszok["B1"] = b1 + [{"id": "M01", "megnevezes": "Létszám", "ertek": k.ertekek.get("M01"),
                              "mertekegyseg": "fő", "keplet": ""}]
    return [{"kod": kod, "cim": VSME_CIMEK[kod], "mezok": szakaszok[kod]} for kod in VSME_CIMEK]
