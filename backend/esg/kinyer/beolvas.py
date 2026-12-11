"""Orkesztráció: cégmappa -> models.Beolvasas (az új kinyerő belépési pontja).

Folyam dokumentumonként (párhuzamosan, de determinisztikus sorrendben):
  bemenet.dokumentum() -> osztalyoz.tipus()/helyesbito() -> típus-specifikus kinyerő `tetelek(dok)`
  -> a végén helyesbito.rendez() az összes tételen.
xlsx: a régi esg.extract.xlsx; cegadatok: a régi esg.extract.cegadatok_beolvas.

HANGOS hibák: olvashatatlan / ismeretlen dokumentum, OCR-hiba, hiányzó vagy elszálló kinyerő-modul ->
FajlInfo.hiba + figyelmeztetés, ami megnevezi az érintett kimeneti mezőket. Alacsony OCR-bizonyosságú tétel ->
figyelmeztetés soronként. Egy fájl hibája soha nem állítja meg a futást.
"""
from __future__ import annotations

import importlib
import os
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from ..models import Beolvasas, FajlInfo, Tetel

# ------------------------------------------------------------------------------------------------ fájlkörök
KIHAGY_NEV = {"thumbs.db", ".ds_store", "desktop.ini", "00_cegadatok.json", "tulajdonosi_valaszok.md"}
DOK_KITERJ = {".pdf", ".jpg", ".jpeg", ".jpe", ".jfif", ".png", ".tif", ".tiff", ".webp", ".bmp", ".gif",
              ".heic", ".heif", ".avif"}
XLSX_KITERJ = {".xlsx", ".xlsm"}
# ezeket nem olvassuk, de adatot hordozhatnak -> hangos jelzés
GYANUS_KITERJ = {".doc", ".docx", ".odt", ".rtf", ".xls", ".ods", ".csv", ".txt", ".eml", ".msg", ".zip", ".rar",
                 ".7z", ".xml", ".html", ".htm", ".pages", ".numbers", ".key", ".ppt", ".pptx"}
CSENDES_KITERJ = {".json", ".md"}
FORMATUM = {".jpeg": "jpg", ".jpe": "jpg", ".jfif": "jpg", ".tiff": "tif", ".xlsm": "xlsx"}
_MAGIKUS = (b"%PDF", b"\xff\xd8\xff", b"\x89PNG", b"II*\x00", b"MM\x00*", b"GIF8", b"BM")

ALACSONY_BIZONYOSSAG = 0.70  # ocr_bizonyossag ez alatt -> soronkénti figyelmeztetés

TIPUS_MODUL = {
    "villamos_energia": "szamla_villany",
    "foldgaz": "szamla_gaz",
    "tavho": "szamla_tavho_viz",
    "viz": "szamla_tavho_viz",
    "pb_gaz": "szamla_pb",
    "uzemanyag_kivonat": "kivonat",
    "hulladek": "egyeb",
    "egyeb": "egyeb",
}
# a dokumentumtípus kiesése mely kimeneti mezőket érinti
TIPUS_MEZOK = {
    "villamos_energia": "E01 (hálózati villany), E02 (napelem), E08–E11, G02–G04",
    "foldgaz": "E03 (földgáz), E08, E10, G01, G03, G04",
    "tavho": "E04 (távhő), E08–E11, G02–G04",
    "viz": "V01 (vízkivétel)",
    "pb_gaz": "E07 (LPG/PB-gáz), E08, E10, G01, G03, G04",
    "uzemanyag_kivonat": "E05 (gázolaj), E06 (benzin), E07 (LPG), E08, E10, G01, G03, G04",
    "hulladek": "H01–H07 (hulladék)",
    "egyeb": "valószínűleg egyik sem (nem mennyiségi dokumentum)",
}
ISMERETLEN_MEZOK = "bármely energia-, kibocsátás- vagy vízmező (E01–E11, G01–G04, V01)"
# ezeknél a típusoknál a 0 tétel természetes (nem mennyiségi dokumentum) -> nem hiba
URES_RENDBEN = {"egyeb"}

_SOROZAT = re.compile(r"^(?P<alap>.+?)[_\- ]?(?P<n>\d+)\.?\s*oldal\.(?P<ext>\w+)$", re.I)
_MEGJ_HANGOS = re.compile(r"HIBA|HIÁNYZ|FIGYELEM|nem olvas|olvashatatlan|sikertelen|nem futott|nem elérhető", re.I)


@dataclass
class _Feladat:
    utak: list[Path]
    relek: list[str]


@dataclass
class _Eredmeny:
    tetelek: list[Tetel] = field(default_factory=list)
    infok: list[FajlInfo] = field(default_factory=list)
    figyelmeztetesek: list[str] = field(default_factory=list)
    hianyzo_modul: Optional[tuple[str, str]] = None  # (modul, rel) – összesítve jelezzük


# ------------------------------------------------------------------------------------------------ modulok
def _modulok() -> tuple[dict, dict]:
    """A kinyerő modulok egyenként, védetten (egy hiányzó/hibás modul nem dönti be a többit)."""
    nevek = ["bemenet", "osztalyoz", "helyesbito", *sorted(set(TIPUS_MODUL.values()))]
    mod, hiba = {}, {}
    for n in nevek:
        try:
            mod[n] = importlib.import_module(f"{__package__}.{n}")
        except Exception as e:  # noqa: BLE001 – a hiányzó modul hangos figyelmeztetés, nem összeomlás
            hiba[n] = f"{type(e).__name__}: {e}"
    return mod, hiba


# ------------------------------------------------------------------------------------------------ fájllista
def _kihagy(ut: Path) -> bool:
    n = ut.name
    return n.lower() in KIHAGY_NEV or n.startswith("~$") or n.startswith(".") or n.startswith("._")


def _dokumentumszeru(ut: Path) -> bool:
    if ut.suffix.lower() in DOK_KITERJ:
        return True
    try:
        with open(ut, "rb") as f:
            fej = f.read(16)
    except OSError:
        return False
    return fej.startswith(_MAGIKUS) or (fej[:4] == b"RIFF" and fej[8:12] == b"WEBP") or fej[4:8] == b"ftyp"


def _csoportok(utak: list[Path], bemenet_mod) -> list[list[Path]]:
    """`<alap>_N.oldal.jpg` sorozatok egy dokumentummá; a többi fájl önálló. Sorrend: az első tag szerint."""
    csop: Optional[list[list[Path]]] = None
    cs_fn = getattr(bemenet_mod, "csoportosit", None) if bemenet_mod else None
    if cs_fn:
        try:
            r = cs_fn(list(utak))
            if isinstance(r, dict):
                r = list(r.values())
            lista = [[Path(x)] if isinstance(x, (str, Path)) else [Path(y) for y in x] for x in r]
            lista = [l for l in lista if l]
            if sorted(p for l in lista for p in l) == sorted(utak):  # csak ha pontosan lefedi a bemenetet
                csop = lista
        except Exception:  # noqa: BLE001 – lent a saját csoportosítás
            csop = None
    if csop is None:
        sor: dict = {}
        csop = []
        for ut in utak:
            m = _SOROZAT.match(ut.name)
            if m and ut.suffix.lower() in DOK_KITERJ - {".pdf"}:
                kulcs = (ut.parent, m.group("alap"), m.group("ext").lower())
                if kulcs not in sor:
                    sor[kulcs] = []
                    csop.append(sor[kulcs])
                sor[kulcs].append((int(m.group("n")), ut))
            else:
                csop.append(ut)
        csop = [[u for _, u in sorted(c)] if isinstance(c, list) else [c] for c in csop]
    return sorted(csop, key=lambda c: min(c))


# ------------------------------------------------------------------------------------------------ dokumentum
def _formatum(ut: Path) -> str:
    e = ut.suffix.lower()
    return FORMATUM.get(e, e.lstrip(".") or "egyeb")


def _feldolgoz(fe: _Feladat, mod: dict, modhiba: dict) -> _Eredmeny:
    er = _Eredmeny()
    rel = fe.relek[0]
    nev = rel if len(fe.relek) == 1 else f"{rel} (+{len(fe.relek) - 1} oldalfájl)"
    infok = [FajlInfo(fajl=r, formatum=_formatum(u)) for u, r in zip(fe.utak, fe.relek)]
    er.infok = infok

    def hiba(uzenet: str, figy: str) -> _Eredmeny:
        for i in infok:
            i.hiba = uzenet
            i.feldolgozva = False
        er.figyelmeztetesek.append(figy)
        return er

    if "bemenet" not in mod:
        return hiba(f"a bemeneti modul nem tölthető be ({modhiba.get('bemenet')})",
                    f"{nev}: NEM FELDOLGOZOTT DOKUMENTUM – a bemeneti modul hibás ({modhiba.get('bemenet')}). "
                    f"Érintett mezők: {ISMERETLEN_MEZOK}; kézzel kell rögzíteni.")
    derr = "a bemenet nem adott vissza dokumentumot"
    try:
        dok = mod["bemenet"].dokumentum(fe.utak[0] if len(fe.utak) == 1 else fe.utak, rel)
    except Exception as e:  # noqa: BLE001
        dok = None
        derr = f"{type(e).__name__}: {e}"
    if dok is None:
        return hiba(f"beolvasási hiba: {derr}",
                    f"{nev}: NEM OLVASHATÓ DOKUMENTUM ({derr}). Érintett mezők: {ISMERETLEN_MEZOK}; kézzel kell rögzíteni.")
    for i in infok:
        i.szkennelt = bool(dok.szkennelt)
    # oldal-szintű hangos megjegyzések (hiányzó oldal, részleges OCR-hiba …)
    for o in dok.oldalak:
        for m in o.megjegyzesek:
            if _MEGJ_HANGOS.search(m):
                er.figyelmeztetesek.append(f"{nev} ({o.oldal}. oldal): {m}")
    if dok.hiba:
        ocr = re.search(r"ocr|tesseract", dok.hiba, re.I)
        jelleg = "SZKENNELT DOKUMENTUM NEM OLVASHATÓ (OCR)" if (ocr or dok.szkennelt) else "NEM OLVASHATÓ DOKUMENTUM"
        return hiba(dok.hiba, f"{nev}: {jelleg} – {dok.hiba}. Az adatai HIÁNYOZNAK a kimenetből; érintett mezők: "
                              f"{ISMERETLEN_MEZOK}. Kézzel kell rögzíteni.")

    # --- típus
    if "osztalyoz" not in mod:
        return hiba(f"az osztályozó modul nem tölthető be ({modhiba.get('osztalyoz')})",
                    f"{nev}: NEM FELDOLGOZOTT – a dokumentumtípus-felismerő hibás ({modhiba.get('osztalyoz')}). "
                    f"Érintett mezők: {ISMERETLEN_MEZOK}.")
    try:
        tipus = mod["osztalyoz"].tipus(dok) or "ismeretlen"
        dok.tipus = tipus
        try:
            dok.helyesbito = bool(mod["osztalyoz"].helyesbito(dok))
        except Exception as e:  # noqa: BLE001
            er.figyelmeztetesek.append(f"{nev}: a helyesbítő-felismerés elszállt ({type(e).__name__}: {e}); "
                                       f"rendes számlaként kezeljük – ellenőrizni kell.")
    except Exception as e:  # noqa: BLE001
        return hiba(f"típusfelismerés hiba: {type(e).__name__}: {e}",
                    f"{nev}: NEM FELDOLGOZOTT – a típusfelismerés elszállt ({type(e).__name__}: {e}). "
                    f"Érintett mezők: {ISMERETLEN_MEZOK}.")

    modnev = TIPUS_MODUL.get(tipus)
    if modnev is None:
        return hiba(f"ismeretlen dokumentumtípus ({tipus})",
                    f"{nev}: ISMERETLEN DOKUMENTUMTÍPUS – nem tudtuk eldönteni, milyen számla/kivonat ez, ezért "
                    f"NEM került be a kimenetbe. Érintett mezők: {ISMERETLEN_MEZOK}. Kézzel kell ellenőrizni.")
    mezok = TIPUS_MEZOK.get(tipus, ISMERETLEN_MEZOK)
    if modnev not in mod:
        if tipus in URES_RENDBEN:
            er.hianyzo_modul = (modnev, nev)
            for i in infok:
                i.feldolgozva = False
            return er
        return hiba(f"a(z) {modnev} kinyerő nem tölthető be ({modhiba.get(modnev)})",
                    f"{nev}: {tipus} dokumentum NEM FELDOLGOZOTT – a(z) {modnev} kinyerő modul hibás/hiányzik "
                    f"({modhiba.get(modnev)}). Érintett mezők: {mezok}; kézzel kell rögzíteni.")
    fn = _kinyero(mod[modnev], tipus)
    if fn is None:
        return hiba(f"a(z) {modnev} modulnak nincs kinyerő függvénye",
                    f"{nev}: {tipus} dokumentum NEM FELDOLGOZOTT – a(z) {modnev} modulban nincs tetelek(). "
                    f"Érintett mezők: {mezok}; kézzel kell rögzíteni.")
    try:
        tetelek = list(fn(dok) or [])
    except Exception as e:  # noqa: BLE001
        return hiba(f"kinyerési hiba: {type(e).__name__}: {e}",
                    f"{nev}: {tipus} dokumentum kinyerése ELSZÁLLT ({type(e).__name__}: {e}). "
                    f"Érintett mezők: {mezok}; kézzel kell rögzíteni.")
    if tipus == "egyeb" and not tetelek:
        ok = _zaj_ok(mod[modnev], dok)
        if ok:
            er.figyelmeztetesek.append(f"{nev}: nem számít bele – {ok}.")
            return er
        for i in infok:
            i.hiba = "nem mennyiségi / fel nem ismert dokumentum"
        er.figyelmeztetesek.append(
            f"{nev}: FEL NEM ISMERT dokumentum (se számla, se kivonat) – NEM került be a kimenetbe. Ha mégis "
            f"energia-/víz-/üzemanyag-bizonylat, kézzel kell rögzíteni ({ISMERETLEN_MEZOK}).")
        return er
    if not tetelek and tipus not in URES_RENDBEN:
        return hiba("nem találtunk benne mennyiségi tételt",
                    f"{nev}: {tipus} dokumentum, de NEM találtunk benne mennyiségi tételt (ismeretlen elrendezés vagy "
                    f"olvashatatlan szám). Érintett mezők: {mezok}; kézzel kell ellenőrizni.")

    # több típusú dokumentum (pl. rezsi-továbbszámlázó számla: villany + víz egy számlán)
    for extra in _tovabbi_tipusok(mod["osztalyoz"], dok, tipus):
        m2 = TIPUS_MODUL[extra]
        mezok2 = TIPUS_MEZOK.get(extra, ISMERETLEN_MEZOK)
        fn2 = _kinyero(mod[m2], extra) if m2 in mod else None
        ok2 = modhiba.get(m2, "nincs tetelek()")
        try:
            uj = list(fn2(dok) or []) if fn2 else None
        except Exception as e:  # noqa: BLE001
            uj, ok2 = None, f"{type(e).__name__}: {e}"
        if not uj:
            ok = "nem találtunk benne tételt" if uj == [] else f"a(z) {m2} kinyerő hibás ({ok2})"
            er.figyelmeztetesek.append(f"{nev}: a dokumentum {extra} részét NEM sikerült kiolvasni ({ok}). "
                                       f"Érintett mezők: {mezok2}; kézzel kell ellenőrizni.")
            continue
        tetelek += [t for t in uj if t not in tetelek]

    for t in tetelek:
        if dok.szkennelt and not t.szkennelt:
            t.szkennelt = True
        b = t.ocr_bizonyossag
        if b is not None and b < ALACSONY_BIZONYOSSAG:
            hol = f"{t.forras.fajl}" + (f" ({t.forras.oldal}. oldal)" if t.forras.oldal else "")
            mi = t.termek or t.alfajta or t.tipus
            er.figyelmeztetesek.append(
                f"{hol}: BIZONYTALAN OCR-olvasat ({b:.0%}) – {mi} {t.mennyiseg:g} {t.egyseg}"
                + (f", {t.datum}" if t.datum else "") + (f" [{t.forras.szoveg}]" if t.forras.szoveg else "")
                + f"; érintett mezők: {mezok}. Kézzel ellenőrizendő.")
    er.tetelek = tetelek
    return er


def _kinyero(modul, tipus: str):
    """A modul kinyerő függvénye: `tetelek(dok)`; az egyeb modulnál hulladek_pdf / üres (zaj-dokumentum)."""
    if callable(getattr(modul, "tetelek", None)):
        return modul.tetelek
    if tipus == "hulladek" and callable(getattr(modul, "hulladek_pdf", None)):
        return modul.hulladek_pdf
    if tipus == "egyeb":
        return lambda dok: []
    return None


def _tovabbi_tipusok(osztalyoz, dok, tipus: str) -> list[str]:
    """osztalyoz.tipusok(dok): a fő típuson kívüli további mennyiségi típusok (ha a modul tudja)."""
    fn = getattr(osztalyoz, "tipusok", None)
    if not callable(fn) or tipus in ("egyeb", "ismeretlen"):
        return []
    try:
        lista = list(fn(dok) or [])
    except Exception:  # noqa: BLE001 – a fő típus már megvan
        return []
    out = []
    for t in lista:
        if t != tipus and t in TIPUS_MODUL and t not in URES_RENDBEN and t != "hulladek" and t not in out:
            out.append(t)
    return out


def _zaj_ok(modul, dok) -> Optional[str]:
    fn = getattr(modul, "zaj_ok", None)
    if not callable(fn):
        return None
    try:
        return fn(dok)
    except Exception:  # noqa: BLE001 – csak a figyelmeztetés szövegéhez kell
        return None


def _parhuzam() -> int:
    try:
        n = int(os.environ.get("ESG_PARHUZAM", "0"))
    except ValueError:
        n = 0
    return n if n > 0 else max(2, min(6, (os.cpu_count() or 4) // 2))


# ------------------------------------------------------------------------------------------------ belépési pont
def beolvas(ceg_mappa: str | Path) -> Beolvasas:
    from ..extract import cegadatok_beolvas, xlsx  # a régi, jól működő részek

    mappa = Path(ceg_mappa)
    figy: list[str] = []
    try:
        cegadatok = cegadatok_beolvas(mappa)
    except Exception as e:  # noqa: BLE001
        cegadatok = {}
        figy.append(f"00_cegadatok.json: NEM OLVASHATÓ ({type(e).__name__}: {e}) – a cégadatok (T01, T02, "
                    f"létszám-alapú mezők) hiányoznak.")
    b = Beolvasas(ceg_mappa=str(mappa), cegadatok=cegadatok)
    if not mappa.is_dir():
        b.figyelmeztetesek = figy + [f"{mappa}: a cégmappa nem létezik vagy nem mappa – nincs mit beolvasni."]
        return b

    mod, modhiba = _modulok()
    fajlok = sorted((p for p in mappa.rglob("*") if p.is_file() and not _kihagy(p)
                     and not any(r.startswith(".") for r in p.relative_to(mappa).parts[:-1])),
                    key=lambda p: p.relative_to(mappa).as_posix())
    rel = {p: p.relative_to(mappa).as_posix() for p in fajlok}

    dok_utak, egyeb_infok = [], {}
    for ut in fajlok:
        ext = ut.suffix.lower()
        if ext in XLSX_KITERJ:
            info = FajlInfo(fajl=rel[ut], formatum=_formatum(ut))
            try:
                b.tablazatok += xlsx.xlsx_tablazatok(ut, rel[ut])
            except Exception as e:  # noqa: BLE001
                info.feldolgozva = False
                info.hiba = f"{type(e).__name__}: {e}"
                figy.append(f"{rel[ut]}: TÁBLÁZAT NEM OLVASHATÓ ({info.hiba}) – a belőle jövő mezők (HR M01–M10, "
                            f"baleset S01–S04, hulladék H01–H07, flotta, napelem E02) hiányosak lehetnek.")
            egyeb_infok[ut] = info
        elif ext in CSENDES_KITERJ:
            egyeb_infok[ut] = FajlInfo(fajl=rel[ut], formatum=_formatum(ut), feldolgozva=False)
        elif _dokumentumszeru(ut):
            dok_utak.append(ut)
        else:
            egyeb_infok[ut] = FajlInfo(fajl=rel[ut], formatum=_formatum(ut), feldolgozva=False,
                                       hiba="nem támogatott fájltípus" if ext in GYANUS_KITERJ else None)
            if ext in GYANUS_KITERJ:
                figy.append(f"{rel[ut]}: NEM FELDOLGOZOTT fájltípus ({ext}) – ha adatot tartalmaz, kézzel kell "
                            f"rögzíteni (vagy PDF/xlsx formában beadni).")

    feladatok = [_Feladat(c, [rel[u] for u in c]) for c in _csoportok(dok_utak, mod.get("bemenet"))]
    with ThreadPoolExecutor(_parhuzam()) as ex:
        eredmenyek = list(ex.map(lambda fe: _feldolgoz(fe, mod, modhiba), feladatok))

    infok: dict[str, FajlInfo] = {i.fajl: i for i in egyeb_infok.values()}
    tetelek: list[Tetel] = []
    hianyzo: dict[str, list[str]] = {}
    for er in eredmenyek:
        tetelek += er.tetelek
        figy += er.figyelmeztetesek
        for i in er.infok:
            infok[i.fajl] = i
        if er.hianyzo_modul:
            hianyzo.setdefault(er.hianyzo_modul[0], []).append(er.hianyzo_modul[1])
    for m, docs in hianyzo.items():
        figy.append(f"A(z) {m} kinyerő modul hibás/hiányzik ({modhiba.get(m)}); {len(docs)} egyéb/hulladék "
                    f"dokumentum feldolgozatlan: {', '.join(docs[:8])}{' …' if len(docs) > 8 else ''}. "
                    f"Érintett mezők: H01–H07, ha ezek hulladék-dokumentumok.")

    if tetelek:
        if "helyesbito" in mod:
            try:
                r = mod["helyesbito"].rendez(tetelek)
                if isinstance(r, tuple):
                    r, *extra = r
                    for x in extra:
                        if isinstance(x, list):
                            figy += [str(s) for s in x]
                tetelek = list(r)
            except Exception as e:  # noqa: BLE001
                figy.append(f"A helyesbítő/duplikátum-rendezés ELSZÁLLT ({type(e).__name__}: {e}) – a helyesbítő "
                            f"számlák és duplikátumok NINCSENEK kezelve, az energia-mezők (E01–E11, G01–G04, V01) "
                            f"túlszámoltak lehetnek.")
        else:
            figy.append(f"A helyesbítő-modul hibás/hiányzik ({modhiba.get('helyesbito')}) – a helyesbítő számlák és "
                        f"duplikátumok NINCSENEK kezelve; E01–E11, G01–G04, V01 túlszámolt lehet.")

    b.tetelek = tetelek
    b.fajlok = [infok[k] for k in sorted(infok)]
    seen: set[str] = set()
    b.figyelmeztetesek = [f for f in figy if not (f in seen or seen.add(f))]
    return b
