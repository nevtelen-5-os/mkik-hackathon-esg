"""extract -> calc, egy helyen (CLI és API ugyanezt hívja).

Hibatűrés (21:50-es ismeretlen cég): a futás SOHA nem áll le egy rossz fájl / hiányos cégadat miatt.
- extract: fájlonként elkapja a hibát (FajlInfo.hiba + figyelmeztetes); ha maga a beolvasás dől el,
  üres Beolvasas + figyelmeztetés.
- cégadatok: típusellenőrzés/javítás (pl. telephelyek nem lista), hibás érték -> figyelmeztetés.
- calc: ha a teljes számolás kivételt dob, fokozatosan egyszerűsített bemenettel újrapróbál
  (táblázatok nélkül, tételek nélkül, válaszok nélkül, végül üres), így mindig van 54 mezős Kimenet.
"""
from __future__ import annotations

import traceback
from pathlib import Path
from typing import Optional

from . import calc, extract
from .katalogus import ceg_azonosito, mezok
from .models import Beolvasas, Kimenet, Valaszok


def _hiba(e: BaseException) -> str:
    return f"{type(e).__name__}: {e}"


def cegadatok_tisztit(c: object, figyelmeztetesek: list[str]) -> dict:
    """Hibás típusú cégadatokat javít, hogy a calc ne dőljön el (a hiányzó adat -> nyitott kérdés)."""
    if not isinstance(c, dict):
        figyelmeztetesek.append(f"00_cegadatok.json: nem objektum ({type(c).__name__}), figyelmen kívül hagyva")
        return {}
    c = dict(c)
    t = c.get("telephelyek")
    if t is not None:
        if isinstance(t, dict):
            t = [t]
        if not isinstance(t, list):
            figyelmeztetesek.append(f"00_cegadatok.json: 'telephelyek' nem lista ({t!r}), figyelmen kívül hagyva")
            t = []
        jo = [x for x in t if isinstance(x, dict)]
        if len(jo) != len(t):
            figyelmeztetesek.append("00_cegadatok.json: 'telephelyek' nem objektum elemei kihagyva")
        for x in jo:
            for k, v in list(x.items()):
                if k.endswith("_m2") and not isinstance(v, (int, float)):
                    try:
                        x[k] = float(str(v).replace(" ", "").replace(",", "."))
                    except ValueError:
                        figyelmeztetesek.append(f"00_cegadatok.json: telephely {k}={v!r} nem szám, 0-nak vettük")
                        x[k] = 0
        c["telephelyek"] = jo
    for k, v in list(c.items()):
        if k.endswith(("_mft", "_m2", "_fo")) and v is not None and not isinstance(v, (int, float)):
            try:
                c[k] = float(str(v).replace(" ", "").replace(",", "."))
            except ValueError:
                figyelmeztetesek.append(f"00_cegadatok.json: {k}={v!r} nem szám, figyelmen kívül hagyva")
                c.pop(k)
    if "cegnev" in c and not isinstance(c["cegnev"], str):
        c["cegnev"] = str(c["cegnev"])
    return c


def _ures_kimenet(ceg: str) -> Kimenet:
    alap = {"logikai": False, "egesz": 0}
    return Kimenet(ceg=ceg, ertekek={k: alap.get(f["tipus"], 0.0) for k, f in mezok().items()})


def beolvas_biztonsagos(ceg_mappa: str | Path) -> Beolvasas:
    try:
        b = extract.beolvas(ceg_mappa)
    except Exception as e:  # noqa: BLE001 – a beolvasás egésze se állítsa meg a futást
        traceback.print_exc()
        b = Beolvasas(ceg_mappa=str(ceg_mappa), cegadatok={},
                      figyelmeztetesek=[f"Beolvasás sikertelen: {_hiba(e)}"])
    if not b.cegadatok and (Path(ceg_mappa) / "00_cegadatok.json").exists():
        b.figyelmeztetesek.append("00_cegadatok.json: nem olvasható / nem érvényes JSON objektum – cégadatok nélkül")
    elif not (Path(ceg_mappa) / "00_cegadatok.json").exists():
        b.figyelmeztetesek.append("Nincs 00_cegadatok.json – a cégadat-mezők nyitott kérdések")
    b.cegadatok = cegadatok_tisztit(b.cegadatok, b.figyelmeztetesek)
    return b


def szamol_biztonsagos(b: Beolvasas, valaszok: Optional[Valaszok], ceg: str) -> Kimenet:
    """calc.szamol, ha elhasal: egyre egyszerűbb bemenettel újra (a figyelmeztetés a b-be kerül)."""
    probak = [
        ("teljes", b.tetelek, b.tablazatok, valaszok),
        ("táblázatok nélkül", b.tetelek, [], valaszok),
        ("tételek nélkül", [], b.tablazatok, valaszok),
        ("válaszok nélkül", b.tetelek, b.tablazatok, None),
        ("üres bemenettel", [], [], None),
    ]
    for nev, tetelek, tablazatok, v in probak:
        try:
            k = calc.szamol(tetelek, b.cegadatok, v, tablazatok=tablazatok, ceg=ceg)
            if nev != "teljes":
                b.figyelmeztetesek.append(f"Számolás csak {nev} sikerült – az eredmény hiányos, ellenőrizendő")
            return k
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            b.figyelmeztetesek.append(f"Számolás ({nev}) hiba: {_hiba(e)}")
    b.figyelmeztetesek.append("Számolás sikertelen – alapértékekkel (0/nem) kitöltött kimenet")
    return _ures_kimenet(ceg)


def futtat(ceg_mappa: str | Path, valaszok: Optional[Valaszok] = None) -> tuple[Beolvasas, Kimenet]:
    b = beolvas_biztonsagos(ceg_mappa)
    try:
        ceg = ceg_azonosito(b.cegadatok, ceg_mappa)
    except Exception:  # noqa: BLE001
        ceg = "04"
    k = szamol_biztonsagos(b, valaszok, ceg)
    # biztos ami biztos: mind az 54 mező legyen benne (a hiányzó típus szerinti 0/False)
    alap = _ures_kimenet(k.ceg).ertekek
    k.ertekek = {mid: k.ertekek.get(mid, v) for mid, v in alap.items()}
    return b, k
