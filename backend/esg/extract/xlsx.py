"""Excel-táblák (openpyxl) nyers beolvasása. B szerep. Számolás nincs – C dolgozik a nyers sorokból."""
from __future__ import annotations

import unicodedata
from pathlib import Path

import openpyxl

from ..models import Tablazat, TablazatSor

# mappanév / fájlnév / lapnév kulcsszó -> kategória
KATEGORIAK = [
    ("ledolgozott", "hr_ledolgozott_orak"),
    ("baleset", "munkabaleset"),
    ("hulladek", "hulladek"),
    ("flotta", "flotta"),
    ("napelem", "napelem"),
    ("berszamfejt", "hr_munkavallalok"),
    ("letszam", "hr_munkavallalok"),
    ("munkavallal", "hr_munkavallalok"),
]


def _ekezet_nelkul(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()


def kategoria(rel: str, lap: str) -> str:
    s = _ekezet_nelkul(lap + " " + rel)
    for kulcs, kat in KATEGORIAK:
        if kulcs in s:
            return kat
    return "egyeb"


def _nem_ures(r: tuple) -> list:
    return [c for c in r if c is not None and str(c).strip()]


def _fejlecszeru(r: tuple) -> bool:
    """Legalább 2 nem üres cella, és mind szöveg (nincs benne szám/dátum)."""
    ne = _nem_ures(r)
    return len(ne) >= 2 and all(isinstance(c, str) for c in ne)


def _egy_szoveg(r: tuple) -> bool:
    ne = _nem_ures(r)
    return len(ne) == 1 and isinstance(ne[0], str)


def _fejlec_sor(sorok: list[tuple]) -> int:
    """Az első sor, amelyben legalább 2 nem üres szöveges cella van."""
    for i, r in enumerate(sorok[:15]):
        if sum(1 for c in r if isinstance(c, str) and c.strip()) >= 2:
            return i
    return 0


def _fejlec(r: tuple) -> list[str]:
    return [str(c).strip() if c is not None and str(c).strip() else f"oszlop_{j + 1}" for j, c in enumerate(r)]


def _uj_tabla(sorok: list[tuple], i: int, fejlec: list[str]) -> tuple[int, str | None] | None:
    """Üres sor után: kezdődik-e itt új tábla? Opcionális cím-sor(ok) + fejlécszerű sor + utána adatsor.
    Vissza: (fejlécsor indexe, cím) vagy None. A régi fejléc ismétlése nem új tábla."""
    cim, k = None, i
    while k < len(sorok) and k - i < 4 and (not _nem_ures(sorok[k]) or _egy_szoveg(sorok[k])):
        if _egy_szoveg(sorok[k]) and cim is None:
            cim = str(_nem_ures(sorok[k])[0]).strip()
        k += 1
    if k >= len(sorok) or not _fejlecszeru(sorok[k]):
        return None
    jelolt = {c.lower() for c in _fejlec(sorok[k]) if not c.startswith("oszlop_")}
    regi = {c.lower() for c in fejlec if not c.startswith("oszlop_")}
    if len(jelolt & regi) * 2 >= len(jelolt):          # ugyanaz a fejléc (pl. ismételt) -> nem új tábla
        return None
    kov = next((r for r in sorok[k + 1:] if _nem_ures(r)), None)
    if kov is None or _fejlecszeru(kov) or _egy_szoveg(kov):   # adatsor nélkül ez nem fejléc
        return None
    return k, cim


def xlsx_tablazatok(ut: Path, rel: str) -> list[Tablazat]:
    """Minden munkalap -> Tablazat(ok) (fejléc + adatsorok, Excel-sorszámmal).
    - Az üres sorokat, a 'FIKTÍV MINTAADAT' sort, az ismételt fejlécsort és a tábla végi, üres sorral
      elválasztott egycellás szöveges lábjegyzetet kihagyja.
    - Ha egy lapon üres sor után új cím/fejléc + adatsor jön, az külön Tablazat (pl. munkavállalók +
      ledolgozott órák egy lapon); ilyenkor a kategória a tábla saját címéből/fejlécéből jön."""
    wb = openpyxl.load_workbook(ut, data_only=True, read_only=True)
    out = []
    for ws in wb.worksheets:
        sorok = [tuple(r) for r in ws.iter_rows(values_only=True)]
        if not sorok:
            continue
        h = _fejlec_sor(sorok)
        cim = sorok[0][0] if h > 0 and isinstance(sorok[0][0], str) else None
        tablak = [{"cim": cim, "fejlec": _fejlec(sorok[h]), "sorok": []}]
        akt = tablak[0]
        ures_elotte = False
        i = h + 1
        while i < len(sorok):
            r = sorok[i]
            nem_ures = _nem_ures(r)
            if not nem_ures:
                ures_elotte = True
                i += 1
                continue
            if ures_elotte:
                uj = _uj_tabla(sorok, i, akt["fejlec"])
                if uj:
                    k, ucim = uj
                    akt = {"cim": ucim, "fejlec": _fejlec(sorok[k]), "sorok": []}
                    tablak.append(akt)
                    i, ures_elotte = k + 1, False
                    continue
            elo_ures, ures_elotte = ures_elotte, False
            if len(nem_ures) == 1 and isinstance(nem_ures[0], str):
                if "FIKTÍV" in nem_ures[0].upper():
                    i += 1
                    continue
                # lábjegyzet: üres sor után, és utána már csak üres / egycellás szöveges sor jön
                if elo_ures and akt["sorok"] and all(not _nem_ures(x) or _egy_szoveg(x) for x in sorok[i + 1:]):
                    i += 1
                    continue
            if _fejlecszeru(r) and \
                    [str(c).strip() for c in r if c is not None] == [c for c in akt["fejlec"] if not c.startswith("oszlop_")]:
                i += 1                                    # ismételt fejlécsor (pl. nyomtatási oldaltörés)
                continue
            f = akt["fejlec"]
            akt["sorok"].append(TablazatSor(sor=i + 1, ertekek={f[j]: c for j, c in enumerate(r) if j < len(f)}))
            i += 1
        tobb = len(tablak) > 1
        for n, t in enumerate(tablak):
            # záró üres oszlopok (nincs fejléc és adat sem) le
            while t["fejlec"] and t["fejlec"][-1].startswith("oszlop_") and \
                    all(s.ertekek.get(t["fejlec"][-1]) is None for s in t["sorok"]):
                for s in t["sorok"]:
                    s.ertekek.pop(t["fejlec"][-1], None)
                t["fejlec"].pop()
            kat = "egyeb"
            if tobb:
                if t["cim"]:
                    kat = kategoria("", t["cim"])
                elif n > 0:
                    kat = kategoria("", " ".join(t["fejlec"]))
            if kat == "egyeb":
                kat = kategoria(rel, ws.title)
            out.append(Tablazat(kategoria=kat, fajl=rel, lap=ws.title, cim=t["cim"],
                                fejlec=t["fejlec"], sorok=t["sorok"]))
    wb.close()
    return out
