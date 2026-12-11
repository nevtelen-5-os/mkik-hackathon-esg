"""Helyesbítő számlák, duplikátumok, tárgyéven kívüli dokumentumok rendezése – a teljes kinyerés UTÁN fut.

    rendez(tetelek) -> (tetelek, figyelmeztetesek)

Munkamegosztás a calc-cal (esg/calc) – hogy semmit ne kezeljünk kétszer:

* Időarányosítás: a CALC végzi (kozos.targyev_arany, energia._tetel_arany): a számla-tétel az
  idoszak_tol/ig napjainak tárgyévre eső arányával, a kártyasor a `datum` évével számít. Ezért itt az
  átnyúló számla VÁLTOZATLAN időszakkal megy tovább (nem vágjuk, nem arányosítunk), különben kétszer
  arányosítanánk.
* Tárgyéven kívüli tételek: a calc ezeket 0 aránnyal venné, de a hiányzó-számla/kiugró-érték anomáliák és
  a forráslisták megzavarodnának tőlük, ezért itt ELDOBJUK őket (fájlonként egy figyelmeztetéssel).
  Kivétel: a tárgyévhez közvetlenül csatlakozó (2024-12-31-én végződő / 2026-01-01-jén kezdődő) mérőállásos
  számla marad – a calc ennek mérőállásából pótolja a hiányzó első/utolsó hónapot, mennyisége 0-val számít.
* Helyesbítő: a calc (kozos.ervenyes_szamlak) csak azt tudja, hogy a `helyesbitett_szamlaszam`-mal hivatkozott
  eredeti kiesik, és a helyesbítő `mennyiseg`-e a helyes mennyiség. Itt: az eredetit szám szerint (OCR-tűrő
  összevetéssel), ennek hiányában azonos típus+időszak(+eredeti mennyiség) alapján megkeressük és
  ELTÁVOLÍTJUK; a helyesbítő `helyesbitett_szamlaszam`-ját kitöltjük (a calc HELYESBITO_SZAMLA anomáliája
  ebből jön), és ha a kinyerő csak a különbözetet tette a `mennyiseg`-be, a helyes mennyiséget visszaállítjuk.
  Sztornó (negatív, az eredetit kioltó) számlánál mindkettő kiesik.
* Duplikátumok: a calc NEM kezeli – itt dokumentum szinten (fájlonként) szűrjük: ugyanaz a számla szkennelve
  és PDF-ben, ugyanaz kétszer (`… (1).pdf`, más mappában). A jobb példány marad (szövegréteg > OCR, nagyobb
  OCR-bizonyosság, nem „másolat” nevű), az eltérő értékeket hangosan jelezzük.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import PurePosixPath
from typing import Optional

from esg import models

TARGYEV = 2025
EV_ELEJE = date(TARGYEV, 1, 1)
EV_VEGE = date(TARGYEV, 12, 31)

_OCR_SZAMLASZAM = str.maketrans({"O": "0", "Q": "0", "D": "0", "I": "1", "L": "1", "|": "1", "S": "5", "B": "8",
                                 "Z": "2", "G": "6"})


# ------------------------------------------------------------------ segédek

def _datum(s: Optional[str]) -> Optional[date]:
    if not s:
        return None
    m = re.match(r"\s*(\d{4})[-.](\d{1,2})[-.](\d{1,2})", str(s))
    if not m:
        return None
    try:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def _szamlaszam(s: Optional[str]) -> str:
    """Összevetéshez normalizált számlaszám: nagybetű, csak betű+szám, OCR-tévesztések egységesítve."""
    if not s:
        return ""
    return re.sub(r"[^0-9A-Z|]", "", s.upper()).translate(_OCR_SZAMLASZAM)


def _szam_egyezik(a: Optional[str], b: Optional[str]) -> bool:
    """Azonos számlaszám (OCR-tévesztést csak karakter-megfeleltetéssel tűrünk: az egymást követő számlák
    száma is csak egy karakterben tér el, ezért szerkesztési távolságot NEM használunk)."""
    na, nb = _szamlaszam(a), _szamlaszam(b)
    return bool(na) and na == nb


def _kozel(a: Optional[float], b: Optional[float], rel: float = 1e-6) -> bool:
    if a is None or b is None:
        return False
    return abs(a - b) <= max(abs(a), abs(b), 1.0) * rel


def _nev(t: models.Tetel) -> str:
    return t.szamlaszam or t.forras.fajl


def _helyesbito(t: models.Tetel) -> bool:
    return bool(t.helyesbitett_szamlaszam) or t.eredeti_mennyiseg is not None or t.kulonbozet is not None


def _fajl_ev(fajl: str) -> Optional[int]:
    """'2024-12_uzemanyagkartya_kivonat.pdf' / '2026-01 kivonat.pdf' -> év (csak a fájlnév elején)."""
    m = re.match(r"((?:19|20)\d\d)(?:[-_. ](?:0[1-9]|1[0-2]|Q[1-4]))(?!\d)", PurePosixPath(fajl).name, re.I)
    return int(m.group(1)) if m else None


def _megjegyzes(t: models.Tetel, s: str) -> None:
    t.megjegyzes = f"{t.megjegyzes}; {s}" if t.megjegyzes else s


# ------------------------------------------------------------------ 1. tárgyéven kívüli tételek

def _targyeven_kivul(t: models.Tetel) -> Optional[str]:
    """Indoklás, ha a tétel egészében a tárgyéven kívül esik; különben None."""
    d = _datum(t.datum)
    if d is not None:
        return None if d.year == TARGYEV else f"tranzakció napja {d.isoformat()}"
    tol, ig = _datum(t.idoszak_tol), _datum(t.idoszak_ig)
    if tol and ig:
        if ig < tol:
            tol, ig = ig, tol
        if ig < EV_ELEJE or tol > EV_VEGE:
            return f"időszak {tol.isoformat()} – {ig.isoformat()}"
        return None
    egy = tol or ig
    if egy is not None:
        # csak az egyik vég ismert: akkor dobjuk, ha az is messze (>1 év) van – különben a calc dönt
        if egy.year not in (TARGYEV - 1, TARGYEV, TARGYEV + 1):
            return f"időszak {egy.isoformat()}"
        return None
    ev = _fajl_ev(t.forras.fajl)
    if ev is not None and ev != TARGYEV:
        return f"a dokumentumon nincs dátum, a fájlnév szerint {ev}"
    return None


def _csatlakozo_meroallasos(t: models.Tetel) -> bool:
    """Közvetlenül a tárgyév előtt végződő / utána kezdődő mérőállásos számla (a calc mérőállás-pótlásához)."""
    if t.datum or (t.meroallas_nyito is None and t.meroallas_zaro is None):
        return False
    tol, ig = _datum(t.idoszak_tol), _datum(t.idoszak_ig)
    return (ig is not None and ig == EV_ELEJE - timedelta(days=1)) or (tol is not None and tol == EV_VEGE + timedelta(days=1))


def _gyanus_ev(d: date) -> bool:
    """Tárgyévi kivonatban OCR-tévesztésnek tekintett év: nem szomszédos év, vagy szomszédos év, de nem a
    tárgyévhez csatlakozó hónap (valódi határ-tranzakció csak 2024 decemberében / 2026 januárjában lehet)."""
    if d.year == TARGYEV:
        return False
    if d.year == TARGYEV - 1:
        return d.month != 12
    if d.year == TARGYEV + 1:
        return d.month != 1
    return True


def _ocr_ev_javitas(tetelek: list[models.Tetel], fig: list[str]) -> None:
    """Kártyasor OCR-rel félreolvasott éve (pl. 2075-11-21 / 2023-04-21 egy 2025-ös kivonatban): ha a fájl
    sorainak többsége tárgyévi, a gyanús évű sorok évét tárgyévre javítjuk (hangosan, fájlonként egyszer)."""
    fajlonkent: dict[str, list[models.Tetel]] = defaultdict(list)
    for t in tetelek:
        if _datum(t.datum):
            fajlonkent[t.forras.fajl].append(t)
    for fajl, lst in fajlonkent.items():
        evek = Counter(_datum(t.datum).year for t in lst)
        if evek[TARGYEV] <= len(lst) / 2:
            continue
        javitott = []
        for t in lst:
            d = _datum(t.datum)
            if not _gyanus_ev(d):
                continue
            try:
                uj = d.replace(year=TARGYEV)
            except ValueError:  # febr. 29
                continue
            regi = t.datum
            t.datum = uj.isoformat()
            for mezo in ("idoszak_tol", "idoszak_ig"):
                if _datum(getattr(t, mezo)) == d:
                    setattr(t, mezo, uj.isoformat())
            _megjegyzes(t, f"a dátum évét OCR-hibának vettük: {regi} -> {t.datum}")
            javitott.append(regi)
        if javitott:
            fig.append(f"{fajl}: {len(javitott)} sor dátumának évét {TARGYEV}-re javítottuk "
                       f"({', '.join(sorted(set(javitott))[:5])}{' …' if len(set(javitott)) > 5 else ''}; a kivonat "
                       f"többi sora {TARGYEV}-es, valószínű OCR-tévesztés) – ellenőrizze!")


def _targyev_szures(tetelek: list[models.Tetel], fig: list[str]) -> list[models.Tetel]:
    _ocr_ev_javitas(tetelek, fig)
    kint: dict[str, list[tuple[models.Tetel, str]]] = defaultdict(list)
    ossz: Counter = Counter(t.forras.fajl for t in tetelek)
    out = []
    for t in tetelek:
        ok = _targyeven_kivul(t)
        if ok is None:
            out.append(t)
        elif _csatlakozo_meroallasos(t):
            _megjegyzes(t, f"a tárgyéven kívüli számla ({ok}) csak a mérőállás miatt marad; mennyisége nem számít")
            out.append(t)
        else:
            kint[t.forras.fajl].append((t, ok))
    for fajl, lst in kint.items():
        if len(lst) == ossz[fajl]:
            fig.append(f"{fajl}: a dokumentum teljes egészében {TARGYEV}-en kívül esik ({lst[0][1]}"
                       f"{' …' if len(lst) > 1 else ''}) – nem számít bele ({len(lst)} tétel kihagyva).")
        else:
            fig.append(f"{fajl}: {len(lst)} tétel {TARGYEV}-en kívül esik ({lst[0][1]}"
                       f"{' …' if len(lst) > 1 else ''}) – ezek nem számítanak bele, a többi "
                       f"{ossz[fajl] - len(lst)} igen.")
    return out


# ------------------------------------------------------------------ 2. duplikátumok (dokumentum szinten)

def _sor_kulcs(t: models.Tetel) -> tuple:
    return (t.tipus, t.datum or "", t.idoszak_tol or "", t.idoszak_ig or "", round(t.mennyiseg, 2), t.egyseg)


def _minoseg(fajl: str, lst: list[models.Tetel]) -> tuple:
    """Nagyobb = jobb példány."""
    szk = any(t.szkennelt for t in lst)
    bizt = [t.ocr_bizonyossag for t in lst if t.ocr_bizonyossag is not None]
    nev = PurePosixPath(fajl).stem.lower()
    masolat = bool(re.search(r"\(\d+\)$|[-_ ]?(?:copy|masolat|másolat)\b|_\d+$", nev))
    return (not szk, (sum(bizt) / len(bizt)) if bizt else 1.0, not masolat, len(lst), -len(fajl), fajl)


def _azonos_dok(a: list[models.Tetel], b: list[models.Tetel]) -> Optional[str]:
    """Ha a két dokumentum ugyanaz: rövid indoklás; különben None."""
    if {t.tipus for t in a} != {t.tipus for t in b}:
        return None
    if any(map(_helyesbito, a)) != any(map(_helyesbito, b)):
        return None
    sza = {_szamlaszam(t.szamlaszam) for t in a if t.szamlaszam}
    szb = {_szamlaszam(t.szamlaszam) for t in b if t.szamlaszam}
    van_datum = any(t.datum for t in a + b)
    ka, kb = Counter(map(_sor_kulcs, a)), Counter(map(_sor_kulcs, b))
    kozos = sum((ka & kb).values())
    if van_datum:
        # tranzakciós kivonat: a sorok tartalma dönt (egy kivonat több fájlba szkennelt oldalai azonos kivonatszámmal
        # NEM duplikátumai egymásnak; a teljes kivonat viszont tartalmazza az oldal-fájl sorait -> az oldal dupla)
        if kozos >= 2 and kozos >= 0.8 * min(len(a), len(b)):
            return f"{kozos} azonos tételsor"
        return None
    if sza and sza == szb:
        return f"azonos számlaszám ({', '.join(sorted({t.szamlaszam for t in a if t.szamlaszam}))})"
    # eltérő / hiányzó (olvashatatlan) számlaszám: pontosan azonos időszak és mennyiség(ek)
    if kozos == len(a) == len(b) and all(t.idoszak_tol and t.idoszak_ig for t in a):
        return ("azonos időszak és mennyiség" + (", de eltérő számlaszám – OCR-tévesztés?" if sza and szb else ""))
    return None


def _duplikatum_szures(tetelek: list[models.Tetel], fig: list[str]) -> list[models.Tetel]:
    dok: dict[str, list[models.Tetel]] = defaultdict(list)
    for t in tetelek:
        dok[t.forras.fajl].append(t)
    fajlok = sorted(dok, key=lambda f: _minoseg(f, dok[f]), reverse=True)  # legjobb elöl
    megtart: list[str] = []
    eldob: set[str] = set()
    for f in fajlok:
        parok = [(g, ok) for g in megtart if (ok := _azonos_dok(dok[g], dok[f]))]
        if not parok:
            megtart.append(f)
            continue
        if all(len(dok[f]) > len(dok[g]) and any(t.datum for t in dok[f]) for g, _ in parok):
            # a most vizsgált kivonat a bővebb (pl. a teljes kivonat a külön szkennelt oldalak mellett): ez marad
            for g, ok in parok:
                megtart.remove(g)
                eldob.add(g)
                fig.append(_dupla_uzenet(g, f, ok, dok))
            megtart.append(f)
            continue
        g, ok = parok[0]
        eldob.add(f)
        fig.append(_dupla_uzenet(f, g, ok, dok))
    return [t for t in tetelek if t.forras.fajl not in eldob]


def _dupla_uzenet(ki: str, marad: str, ok: str, dok: dict[str, list[models.Tetel]]) -> str:
    uzenet = f"{ki}: ugyanaz a dokumentum, mint {marad} ({ok}) – egyszer számít, ez a példány kimarad."
    if Counter(_sor_kulcs(t) for t in dok[ki]) - Counter(_sor_kulcs(t) for t in dok[marad]):
        uzenet += (f" FIGYELEM: a két példány mennyiségei eltérnek ({_osszeg_szoveg(dok[marad])} vs "
                   f"{_osszeg_szoveg(dok[ki])}) – a(z) {marad} értékét használjuk, ellenőrizze!")
    return uzenet


def _osszeg_szoveg(lst: list[models.Tetel]) -> str:
    egys: dict[str, float] = defaultdict(float)
    for t in lst:
        egys[t.egyseg] += t.mennyiseg
    return ", ".join(f"{v:g} {e}" for e, v in egys.items())


# ------------------------------------------------------------------ 3. helyesbítő számlák

def _helyes_mennyiseg(h: models.Tetel, eredeti: Optional[models.Tetel], fig: list[str]) -> None:
    """Ha a kinyerő csak a különbözetet tette a mennyiségbe, a helyes (teljes) mennyiséget visszaállítja."""
    alap = h.eredeti_mennyiseg if h.eredeti_mennyiseg is not None else (eredeti.mennyiseg if eredeti else None)
    if h.kulonbozet is None or alap is None:
        return
    kul = h.kulonbozet
    if _kozel(alap + kul, h.mennyiseg, 1e-3) or _kozel(alap - kul, h.mennyiseg, 1e-3):
        return  # a mennyiség már a helyes (eredeti ± különbözet) érték
    if _kozel(h.mennyiseg, kul) or _kozel(h.mennyiseg, -kul) or _kozel(h.mennyiseg, abs(kul)):
        # a mennyiség = különbözet: előjelet az eredeti/helyes viszonyból nem tudunk – a feltüntetett előjel dönt
        uj = alap + kul
        if uj < 0:
            fig.append(f"{h.forras.fajl}: helyesbítő számla – az eredeti ({alap:g}) + különbözet ({kul:g}) negatív, "
                       f"a mennyiséget kézzel ellenőrizni kell!")
            return
        _megjegyzes(h, f"helyes mennyiség = eredeti {alap:g} + különbözet {kul:g} = {uj:g} {h.egyseg}")
        h.mennyiseg = uj
        return
    fig.append(f"{h.forras.fajl}: helyesbítő számla – a helyes mennyiség ({h.mennyiseg:g}) ≠ eredeti ({alap:g}) "
               f"± különbözet ({kul:g}); a helyes mennyiséget használjuk, ellenőrizze!")


def _eredeti_keres(h: models.Tetel, jeloltek: list[models.Tetel]) -> tuple[list[models.Tetel], str]:
    """(az eredeti számla tételei, hogyan találtuk)."""
    if h.helyesbitett_szamlaszam:
        talalt = [t for t in jeloltek if _szam_egyezik(t.szamlaszam, h.helyesbitett_szamlaszam)]
        # több tételes eredeti (pl. hálózati + betáplált): csak az azonos alfajtájú tételt helyesbíti
        azonos = [t for t in talalt if (t.alfajta or "") == (h.alfajta or "")]
        if azonos:
            talalt = azonos
        if talalt:
            return talalt, "számlaszám"
    # azonos mérő/időszak: azonos típus (+alfajta), azonos időszak
    tol, ig = _datum(h.idoszak_tol), _datum(h.idoszak_ig)
    if tol is None or ig is None:
        return [], ""
    talalt = [t for t in jeloltek if t.tipus == h.tipus and (t.alfajta or "") == (h.alfajta or "")
              and _datum(t.idoszak_tol) == tol and _datum(t.idoszak_ig) == ig]
    if len(talalt) > 1 and h.eredeti_mennyiseg is not None:
        talalt = [t for t in talalt if _kozel(t.mennyiseg, h.eredeti_mennyiseg, 1e-3)]
    if len({t.forras.fajl for t in talalt}) == 1:
        return talalt, "azonos típus és időszak"
    return ([], "tobb") if talalt else ([], "")


def _helyesbito_rendez(tetelek: list[models.Tetel], fig: list[str]) -> list[models.Tetel]:
    helyesbitok = [t for t in tetelek if _helyesbito(t)]
    if not helyesbitok:
        return tetelek
    # a helyesbítendő jelöltek: nem-helyesbítő számlatételek (kártyasor nem)
    eredetiek = [t for t in tetelek if not _helyesbito(t) and not t.datum]
    torol: set[int] = set()
    for h in helyesbitok:
        # helyesbítő-lánc: egy későbbi helyesbítő a korábbi helyesbítőt is helyesbítheti
        jeloltek = eredetiek + [t for t in helyesbitok if t is not h and t.szamlaszam]
        talalt, mod = _eredeti_keres(h, [t for t in jeloltek if t.tipus == h.tipus and id(t) not in torol])
        if not talalt:
            if mod == "tobb":
                fig.append(f"{h.forras.fajl}: helyesbítő számla ({_nev(h)}) – több lehetséges eredeti számla azonos "
                           f"időszakkal, nem tudjuk melyiket helyesbíti; MINDEGYIK benne maradt, ellenőrizze "
                           f"(duplán számolhat)!")
            elif h.helyesbitett_szamlaszam:
                fig.append(f"{h.forras.fajl}: helyesbítő számla ({_nev(h)}) – a helyesbített {h.helyesbitett_szamlaszam} "
                           f"számla nincs a mappában; a helyesbítő mennyisége számít.")
            else:
                fig.append(f"{h.forras.fajl}: helyesbítő számlának tűnik (eredeti/különbözet sor), de az eredeti "
                           f"számla nem azonosítható; a mennyisége számít, ellenőrizze!")
            _helyes_mennyiseg(h, None, fig)
            continue
        e0 = talalt[0]
        if not h.helyesbitett_szamlaszam and e0.szamlaszam:
            h.helyesbitett_szamlaszam = e0.szamlaszam
        elif h.helyesbitett_szamlaszam and e0.szamlaszam and h.helyesbitett_szamlaszam != e0.szamlaszam:
            # OCR-tévesztett hivatkozás: a calc pontos egyezést keres
            h.helyesbitett_szamlaszam = e0.szamlaszam
        e_ossz = sum(t.mennyiseg for t in talalt)
        # sztornó: negatív, az eredetit pontosan kioltó számla -> mindkettő kiesik
        if h.mennyiseg < 0 and _kozel(-h.mennyiseg, e_ossz, 1e-3):
            torol.update(id(t) for t in talalt)
            torol.add(id(h))
            fig.append(f"{h.forras.fajl}: sztornó számla ({_nev(h)}) – a(z) {_nev(e0)} számlát teljesen érvényteleníti; "
                       f"egyik sem számít (az új számlának külön kell szerepelnie).")
            continue
        _helyes_mennyiseg(h, e0 if len(talalt) == 1 else None, fig)
        if h.mennyiseg < 0:
            fig.append(f"{h.forras.fajl}: helyesbítő számla ({_nev(h)}) negatív mennyiséggel ({h.mennyiseg:g}) – "
                       f"nem egyértelmű, kézzel ellenőrizni kell! Az eredeti ({_nev(e0)}) benne maradt.")
            continue
        torol.update(id(t) for t in talalt)
        fig.append(f"{h.forras.fajl}: helyesbítő számla ({_nev(h)}) – a(z) {_nev(e0)} ({e0.forras.fajl}, "
                   f"{e_ossz:g} {e0.egyseg}) helyett a helyesbített {h.mennyiseg:g} {h.egyseg} számít "
                   f"(párosítás: {mod}).")
    return [t for t in tetelek if id(t) not in torol]


# ------------------------------------------------------------------ belépési pont

def rendez(tetelek: list[models.Tetel]) -> tuple[list[models.Tetel], list[str]]:
    """Tárgyéven kívüli tételek, dokumentum-duplikátumok és helyesbített eredeti számlák kiszűrése.

    Visszaad: (megmaradó tételek az eredeti sorrendben, figyelmeztetések). Az átnyúló számlák időszaka
    változatlan (a calc arányosít). A bemenetet nem módosítja (másolatokon dolgozik)."""
    tetelek = [t.model_copy(deep=True) for t in tetelek]
    fig: list[str] = []
    tetelek = _targyev_szures(tetelek, fig)
    tetelek = _duplikatum_szures(tetelek, fig)
    tetelek = _helyesbito_rendez(tetelek, fig)
    return tetelek, fig
