"""T01–T03, P01–P06, C01–C02: cégadatokból és a cégvezető válaszaiból."""
from __future__ import annotations

from ..models import Forras, Kerdes, Valaszok
from .gyujto import Gyujto

# Valaszok mező -> (kimeneti mező, kérdés)
KERDESEK = [
    ("kornyezetvedelmi_szabalyzat", "P01", "Van írásos környezetvédelmi szabályzatuk vagy politikájuk?", "igen_nem"),
    ("iso14001", "P02", "Van tanúsított környezetirányítási rendszerük (ISO 14001)?", "igen_nem"),
    ("munkavedelmi_szabalyzat", "P03", "Van írásos munkavédelmi szabályzatuk?", "igen_nem"),
    ("etikai_kodex", "P04", "Van etikai kódexük vagy korrupcióellenes szabályzatuk?", "igen_nem"),
    ("visszaeles_bejelentes", "P05", "Működtetnek visszaélés-bejelentési rendszert?", "igen_nem"),
    ("beszallitoi_kodex", "P06", "Van beszállítói magatartási kódexük?", "igen_nem"),
    ("korrupcios_eliteles_db", "C01", "Korrupció/vesztegetés miatti elítélések száma", "szam"),
    ("korrupcios_birsag_ft", "C02", "Korrupció/vesztegetés miatti bírságok összege (Ft)", "szam"),
    ("vedett_terulet_1km", "T03", "Működik telephely védett természeti terület 1 km-es körzetében?", "igen_nem"),
]

VALASZ_FORRAS = Forras(fajl="cégvezetői válasz")


def szamol(g: Gyujto, cegadatok: dict, v: Valaszok) -> None:
    for attr, mezo, kerdes, _ in KERDESEK:
        ertek = getattr(v, attr)
        if ertek is not None:
            g.beallit(mezo, ertek, f"cégvezetői válasz: {kerdes}", [VALASZ_FORRAS])

    telephelyek = cegadatok.get("telephelyek", [])
    cf = Forras(fajl="00_cegadatok.json")
    if v.osszterulet_m2 is not None:
        g.beallit("T01", v.osszterulet_m2, "cégvezetői válasz", [VALASZ_FORRAS])
    elif telephelyek:
        g.beallit("T01", sum(t.get("osszterulet_m2", 0) for t in telephelyek),
                  "Σ telephelyek.osszterulet_m2", [cf])
    if v.beepitett_terulet_m2 is not None:
        g.beallit("T02", v.beepitett_terulet_m2, "cégvezetői válasz", [VALASZ_FORRAS])
    elif telephelyek:
        g.beallit("T02", sum(t.get("burkolt_beepitett_terulet_m2", 0) for t in telephelyek),
                  "Σ telephelyek.burkolt_beepitett_terulet_m2", [cf])


def nyitott_kerdesek(v: Valaszok) -> list[Kerdes]:
    """A még megválaszolatlan kérdések (UI-ban kérdezzük meg). TODO(C): anomáliákból eredő kérdések
    (pl. hiányzó havi számla, év közben eladott jármű) – kulcs: 'egyeb.<azonosito>'."""
    return [Kerdes(kulcs=attr, kerdes=k, tipus=t) for attr, _, k, t in KERDESEK if getattr(v, attr) is None]
