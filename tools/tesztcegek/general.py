#!/usr/bin/env python3
"""40 fiktív tesztcég generálása a versenyzői csomag formátumában, mindegyikhez a módszertan szerinti
helyes megoldással (referencia) és a cégvezetői válaszokkal.

    .venv/bin/python tools/tesztcegek/general.py [--ki tesztcegek] [--seed 2026] [--csak T01,T07]

Kimenet (<ki>/):
  cegek/Txx_<Név>/        a cég dokumentumai, pontosan úgy, ahogy az eszköz kapja (00_cegadatok.json, szamlak/, hr/, ...)
  referencia/Txx.json     a helyes beadandó (MKIK-ESG-2026, ceg="04") – a generátor igazságából számolva
  valaszok/Txx.json       a cégvezetői válaszok a backend Valaszok modelljében (--valaszok)
  ESETEK.md               melyik cég milyen buktatót tesztel

A referencia NEM a backendünkből jön: a generátor a dokumentumokra nyomtatott értékekből, a modszertan.md
szabályaival, törtekkel (Fraction) számol, kerekítés nélkül.
Kell: reportlab, openpyxl, Pillow, valamint a pdftoppm (poppler) a szkennelt oldalakhoz.
"""
from __future__ import annotations

import argparse
import calendar
import json
import random
import shutil
import sys
from dataclasses import dataclass, field
from datetime import date, timedelta
from fractions import Fraction as F
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dokumentumok as D  # noqa: E402
from forgatokonyvek import CEGEK  # noqa: E402

GYOKER = Path(__file__).resolve().parents[2]
CSOMAG = GYOKER / "csomag" / "MKIK_ESG_versenyzoi_csomag"
MEZOK = json.loads((CSOMAG / "kimeneti_formatum" / "mezok.json").read_text(encoding="utf-8"))
_T = json.loads((CSOMAG / "tamogato_anyagok" / "emisszios_tenyezok_verseny_konvencio.json").read_text(encoding="utf-8"))
TF = {k: {"co2": F(str(v["kgco2e"])), "kwh": F(str(v["kwh"]))} for k, v in _T["tenyezok"].items()}
KWH_PER_GJ = F(str(_T["atvaltasok"]["kWh_per_GJ"]))
PALACK_KG = F(str(_T["atvaltasok"]["kg_per_PB_palack_11_5"]))
MINIMALBER = 290800
EV0, EV1 = date(2025, 1, 1), date(2025, 12, 31)
HONAPOK = ["január", "február", "március", "április", "május", "június", "július", "augusztus",
           "szeptember", "október", "november", "december"]
SZEZON_FUTES = [1.0, .9, .72, .5, .26, .12, .08, .08, .2, .45, .75, .95]
SZEZON_HUTES = [.92, .9, .93, .96, 1.0, 1.12, 1.22, 1.2, 1.02, .96, .93, .95]

SZOLG = {
    "villany_A": {"nev": "Duna-Tisza Minta Energia Zrt.", "cim": "1095 Budapest, Mintakapu u. 1.", "adoszam": "99999626-2-41", "pre": "DTM"},
    "villany_B": {"nev": "Pannon Minta Áramszolgáltató Kft.", "cim": "7621 Pécs, Feszültség tér 3.", "adoszam": "99998815-2-02", "pre": "PMA"},
    "gaz_A": {"nev": "Kárpát Minta Gázszolgáltató Zrt.", "cim": "1117 Budapest, Próbaút 22.", "adoszam": "99999716-2-41", "pre": "KMG"},
    "gaz_B": {"nev": "Mecsek Minta Gázhálózati Kft.", "cim": "7630 Pécs, Égéshő u. 11.", "adoszam": "99998431-2-02", "pre": "MMG"},
    "viz": {"nev": "Regionális Minta Víziközmű Zrt.", "cim": "1134 Budapest, Kútfő u. 2.", "adoszam": "99999172-2-41", "pre": "RMV"},
    "tavho": {"nev": "Városi Minta Távhőszolgáltató Zrt.", "cim": "1116 Budapest, Hőközpont u. 8.", "adoszam": "99997264-2-43", "pre": "VMT"},
    "pb": {"nev": "PB-Minta Palackforgalmazó Bt.", "cim": "2600 Vác, Palack u. 9.", "adoszam": "99999782-2-13", "pre": "PBM"},
    "pbt": {"nev": "Tartály-Minta Propán Kft.", "cim": "6720 Szeged, Tartály köz 4.", "adoszam": "99996120-2-06", "pre": "TMP"},
    "kartya_A": {"nev": "FlottaMinta Kártya Kft.", "cim": "2040 Budaörs, Kártyás u. 5.", "pre": "FMK"},
    "kartya_B": {"nev": "Útitárs Minta Flottakártya Zrt.", "cim": "1239 Budapest, Kútoszlop u. 17.", "pre": "UMF"},
}
KUTAK = ["Cegléd, Pesti út", "M3 Füzesabony pihenő", "M5 Kiskunfélegyháza P+K", "M1 Tatabánya pihenő",
         "Szolnok, Thököly út", "Debrecen, Kishegyesi út", "Hatvan, Rákóczi út", "Szeged, Kossuth Lajos sgt.",
         "Székesfehérvár, Budai út", "Győr, Fehérvári út", "M0 Gyál pihenő", "Kecskemét, Izsáki út",
         "Hegyeshalom határ", "Miskolc, Pesti út", "Pécs, Siklósi út", "Veszprém, Házgyári út"]
NEM_UZEMANYAG = [("AdBlue", "l", 189.0, (15, 45)), ("Autómosó – prémium", "db", 4990.0, (1, 1)),
                 ("Téli ablakmosó folyadék", "db", 2390.0, (1, 3)), ("Motorolaj 5W-30", "l", 4290.0, (1, 5)),
                 ("Kávé, szendvics", "db", 1890.0, (1, 2)), ("Hűtőfolyadék G12", "l", 2190.0, (1, 4))]


def napok(a: date, b: date) -> int:
    return (b - a).days + 1


def atfedes(a: date, b: date) -> int:
    x, y = max(a, EV0), min(b, EV1)
    return max(0, (y - x).days + 1)


def dat(d: date, stilus="A") -> str:
    return d.strftime("%Y. %m. %d.") if stilus == "B" else d.strftime("%Y.%m.%d.")


def honap_vege(y, m):
    return date(y, m, calendar.monthrange(y, m)[1])


def plusz_honap(d: date, n: int) -> date:
    m = d.month - 1 + n
    y = d.year + m // 12
    m = m % 12 + 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def idoszakok(ciklus: int, nap: int, eleje_at: bool, vege_at: bool) -> list[tuple[date, date]]:
    """Egymáshoz illeszkedő elszámolási időszakok, amelyek lefedik 2025-öt."""
    if nap != 1:   # hó közepi leolvasás: mindkét végén átnyúlik
        start = date(2024, 12, nap)
        ki = []
        while start <= EV1:
            veg = plusz_honap(start, ciklus) - timedelta(days=1)
            ki.append((start, veg))
            start = veg + timedelta(days=1)
        return ki
    ki = []
    start = date(2024, 12, 1) if eleje_at else EV0
    elso = True
    while start <= EV1:
        n = ciklus + (1 if elso and eleje_at else 0)
        veg = honap_vege(*_ym(plusz_honap(start, n - 1)))
        if veg >= date(2025, 12, 1) and vege_at:
            veg = date(2026, 1, 31)
        if veg > EV1 and not vege_at:
            veg = EV1
        ki.append((start, veg))
        start = veg + timedelta(days=1)
        elso = False
    return ki


def _ym(d: date):
    return d.year, d.month


def havi_mennyiseg(a: date, b: date, havi: float, szezon: list[float], rng: random.Random, zaj=0.06) -> int:
    """Napi bontásban (szezonális profil) az időszak mennyisége."""
    s = 0.0
    d = a
    while d <= b:
        s += havi * szezon[d.month - 1] / calendar.monthrange(d.year, d.month)[1]
        d += timedelta(days=1)
    return max(1, round(s * rng.uniform(1 - zaj, 1 + zaj)))


@dataclass
class Ceg:
    spec: dict
    rng: random.Random
    mappa: Path
    anomaliak: set = field(default_factory=set)
    esetek: list = field(default_factory=list)
    # igazság (Fraction)
    villany_kwh: F = F(0)
    villany_go_kwh: F = F(0)
    napelem_kwh: F = F(0)
    gaz_kwh: F = F(0)
    tavho_kwh: F = F(0)
    gazolaj_l: F = F(0)
    benzin_l: F = F(0)
    lpg_l: F = F(0)
    lpg_kg: F = F(0)
    viz_m3: F = F(0)
    forrasok: dict = field(default_factory=dict)
    kerdesek: list = field(default_factory=list)   # (kérdés, válasz) a tulajdonosi_valaszok.md-be
    egyeb: dict = field(default_factory=dict)

    @property
    def f(self):
        return self.spec.get("flags", set())

    def eset(self, szoveg: str, kod: str | None = None):
        self.esetek.append(szoveg)
        if kod:
            self.anomaliak.add(kod)

    def ugyfel_kv(self, hely: dict) -> list[tuple[str, str]]:
        s = self.spec
        return [("Vevő", f"{s['nev']}\n{s['szekhely']}\nAdószám: {s['adoszam']}"), ("Felhasználási hely", hely["cim"])]

    def fajlnev(self, alap: str, sorszam: str) -> str:
        if "rendetlen_nevek" in self.f and self.rng.random() < 0.45:
            return self.rng.choice([f"szamla_{sorszam}", f"Scan_{self.rng.randint(1000, 9999)}",
                                    f"{alap.replace('_', ' ')}", f"letoltes ({self.rng.randint(1, 9)})"])
        return alap


# ---------------------------------------------------------------- közművek

def _osszesito(netto: float):
    n = round(netto)
    afa = round(n * 0.27)
    return [("Nettó összesen", D.hu(n)), ("ÁFA 27%", D.hu(afa)), ("Fizetendő bruttó", D.hu(n + afa))]


def villany(c: Ceg, hely: dict, hi: int, cfg: dict):
    f, rng = c.f, c.rng
    stilus = cfg.get("stilus", "A")
    sz = SZOLG[f"villany_{stilus}"]
    ez, tz = (".", ",") if stilus == "B" else (" ", ",")
    per = idoszakok(cfg.get("ciklus", 1), cfg.get("nap", 1), cfg.get("eleje_at", False), cfg.get("vege_at", False))
    if any(a < EV0 or b > EV1 for a, b in per):
        c.eset(f"villany ({hely['rovid']}): a tárgyéven átnyúló számla, napok arányában", "IDOSZAK_ATNYULIK")
    mennyisegek = [havi_mennyiseg(a, b, cfg["havi"], cfg.get("szezon", SZEZON_HUTES), rng) for a, b in per]
    belso = [i for i, (a, b) in enumerate(per) if a >= EV0 and b <= EV1 and 0 < i < len(per) - 1]
    kiugro = hianyzo = helyesb = None
    if cfg.get("kiugro"):
        kiugro = rng.choice(belso)
        mennyisegek[kiugro] = round(mennyisegek[kiugro] * rng.uniform(3.2, 4.5))
        c.eset(f"villany ({hely['rovid']}): kiugróan magas időszak ({dat(per[kiugro][0])}), de valós – beleszámít", "KIUGRO_ERTEK")
        c.kerdesek.append((f"Miért ilyen magas a {dat(per[kiugro][0])} kezdetű villanyszámla?",
                           cfg.get("kiugro_ok", "Meghibásodott a hűtőkompresszor, napokig a tartalék hűtés ment teljes terhelésen. A mérés valós.")))
    if cfg.get("hianyzo"):
        hianyzo = rng.choice([i for i in belso if i != kiugro])
        c.eset(f"villany ({hely['rovid']}): hiányzó számla ({dat(per[hianyzo][0])}–{dat(per[hianyzo][1])}), a szomszédos mérőállásokból pótolható", "HIANYZO_SZAMLA")
        c.kerdesek.append((f"Hol van a {dat(per[hianyzo][0])}–{dat(per[hianyzo][1])} közötti villanyszámla ({hely['rovid']})?",
                           "Nem találjuk, valószínűleg elkeveredett a könyvelőnél. Újat még nem kértünk; a következő számlán rajta van a nyitó mérőállás."))
    if cfg.get("helyesbito"):
        helyesb = rng.choice([i for i in belso if i not in (kiugro, hianyzo) and (hianyzo is None or abs(i - hianyzo) > 1)])
        c.eset(f"villany ({hely['rovid']}): helyesbítő számla – csak a helyesbített mennyiség számít", "HELYESBITO_SZAMLA")
    go = cfg.get("go_arany", 0)
    meroallas = rng.randint(40_000, 900_000)
    pod = f"HU000{rng.randint(100, 999)}F11-S{rng.randint(10**9, 10**10 - 1)}"
    mero = str(rng.randint(10**7, 10**8 - 1))
    for i, ((a, b), q) in enumerate(zip(per, mennyisegek)):
        nyito, zaro = meroallas, meroallas + q
        meroallas = zaro
        resz = F(q * atfedes(a, b), napok(a, b))
        c.villany_kwh += resz
        c.villany_go_kwh += resz * F(go)
        if i == hianyzo:
            continue
        sorszam = f"{sz['pre']}-{b.year}-{hi:02d}{c.spec['szam']:02d}{i + 1:03d}"
        kelte = b + timedelta(days=6)
        q_nyomtatott, zaro_ny = q, zaro
        if i == helyesb:
            hiba = round(q * rng.uniform(0.12, 0.3)) * rng.choice([1, -1])
            q_nyomtatott, zaro_ny = q + hiba, zaro + hiba
        ref_fajl = _villany_pdf(c, sz, stilus, ez, tz, hely, sorszam, kelte, a, b, nyito, zaro_ny, q_nyomtatott, pod, mero, go, cfg)
        alap = f"{b:%Y-%m}" if cfg.get("ciklus", 1) == 1 else f"{a:%Y-%m}_{b:%m}"
        nev = c.fajlnev(f"{alap}_villamos_energia_szamla{hely['utotag']}", sorszam)
        cel = c.mappa / "szamlak" / cfg.get("mappa", "villamos_energia") / f"{nev}.pdf"
        _kiir(c, ref_fajl, cel, cfg, i)
        if i == helyesb:
            hsz = f"{sz['pre']}-{b.year}-H{hi:02d}{c.spec['szam']:02d}{i + 1:03d}"
            kv = [("Számla sorszáma", hsz), ("Számla kelte", dat(kelte + timedelta(days=19), stilus)),
                  ("Fizetési határidő", dat(kelte + timedelta(days=34), stilus))] + c.ugyfel_kv(hely)[:1] + [
                  ("Helyesbített számla", sorszam),
                  ("Helyesbítés oka", f"Téves mérőállás-rögzítés (leolvasási hiba). A helyes záró mérőállás: {D.hu(zaro, 0, ez)} kWh."),
                  ("Felhasználási hely", hely["cim"]), ("Elszámolási időszak", f"{dat(a, stilus)} – {dat(b, stilus)}"),
                  ("Eredetileg elszámolt", f"{D.hu(q_nyomtatott, 0, ez)} kWh"), ("Helyes mennyiség", f"{D.hu(q, 0, ez)} kWh"),
                  ("Különbözet", f"{D.hu(q - q_nyomtatott, 0, ez)} kWh")]
            d = q - q_nyomtatott
            tet = [["Villamos energia díj – helyesbítés", f"{D.hu(d, 0, ez)} kWh", "48,60 Ft/kWh", D.hu(d * 48.6, 0, ez)],
                   ["Rendszerhasználati díjak – helyesbítés", f"{D.hu(d, 0, ez)} kWh", "21,35 Ft/kWh", D.hu(d * 21.35, 0, ez)]]
            p = c.mappa / "_tmp" / f"{hsz}.pdf"
            D.szamla_pdf(p, sz, "Helyesbítő számla (villamos energia)", kv, tet, _osszesito(d * 69.95))
            nev = c.fajlnev(f"{alap}_villamos_energia_HELYESBITO_szamla{hely['utotag']}", hsz)
            _kiir(c, p, c.mappa / "szamlak" / cfg.get("mappa", "villamos_energia") / f"{nev}.pdf", {}, -1)
    c.forrasok["E01"] = f"szamlak/villamos_energia – {len(per)} elszámolási időszak ({hely['rovid']})"


def _villany_pdf(c, sz, stilus, ez, tz, hely, sorszam, kelte, a, b, nyito, zaro, q, pod, mero, go, cfg):
    p = c.mappa / "_tmp" / f"{sorszam}.pdf"
    if stilus == "A":
        kv = [("Számla sorszáma", sorszam), ("Számla kelte", dat(kelte)), ("Fizetési határidő", dat(kelte + timedelta(days=15)))] \
            + c.ugyfel_kv(hely) + [("POD azonosító", pod), ("Mérő gyári száma", mero),
                                   ("Elszámolási időszak", f"{dat(a)} – {dat(b)}"), ("Nyitó mérőállás", f"{D.hu(nyito)} kWh"),
                                   ("Záró mérőállás", f"{D.hu(zaro)} kWh"), ("Elszámolt fogyasztás", f"{D.hu(q)} kWh")]
        tet = [["Villamos energia díj", f"{D.hu(q)} kWh", "48,60 Ft/kWh", D.hu(q * 48.6)],
               ["Rendszerhasználati díjak", f"{D.hu(q)} kWh", "21,35 Ft/kWh", D.hu(q * 21.35)],
               ["Pénzeszközök (KÁT, szénipari, kedvezményes)", f"{D.hu(q)} kWh", "3,12 Ft/kWh", D.hu(q * 3.12)]]
        netto = q * 73.07
    else:  # B: kéttarifás, ponttal tagolt ezresek, más címkék – a részösszegeket nem szabad a teljeshez hozzáadni
        nappali = round(q * 0.68)
        ejsz = q - nappali
        kv = [("Számlaszám", sorszam), ("Kiállítás dátuma", dat(kelte, "B")), ("Esedékesség", dat(kelte + timedelta(days=15), "B"))] \
            + c.ugyfel_kv(hely) + [("Mérési pont (POD)", pod), ("Teljesítési időszak", f"{dat(a, 'B')} - {dat(b, 'B')}"),
                                   ("Mérőóra induló állása", f"{D.hu(nyito, 0, '.')} kWh"),
                                   ("Mérőóra záró állása", f"{D.hu(zaro, 0, '.')} kWh"),
                                   ("Fogyasztott mennyiség összesen", f"{D.hu(q, 0, '.')} kWh")]
        tet = [["Energiadíj – nappali (A1 zóna)", f"{D.hu(nappali, 0, '.')} kWh", "52,10 Ft/kWh", D.hu(nappali * 52.1, 0, '.')],
               ["Energiadíj – éjszakai (A2 zóna)", f"{D.hu(ejsz, 0, '.')} kWh", "38,40 Ft/kWh", D.hu(ejsz * 38.4, 0, '.')],
               ["Hálózathasználati díj", f"{D.hu(q, 0, '.')} kWh", "21,35 Ft/kWh", D.hu(q * 21.35, 0, '.')]]
        netto = nappali * 52.1 + ejsz * 38.4 + q * 21.35
    if go:
        kv.append(("Származási garancia", f"A vételezett villamos energia {round(go * 100)}%-a megújuló forrásból származik, "
                                         f"származási garanciával igazolva (HU-GO tanúsítvány: GO-2025-{c.rng.randint(10000, 99999)})."))
    D.szamla_pdf(p, sz, "Villamosenergia-számla", kv, tet, _osszesito(netto))
    return p


def _kiir(c: Ceg, tmp_pdf: Path, cel: Path, cfg: dict, i: int):
    """A kész PDF a helyére, vagy szkennelt változatként (ha az adott időszak szkennelt)."""
    cel.parent.mkdir(parents=True, exist_ok=True)
    if i >= 0 and i in cfg.get("szkennelt", ()):
        alap = cel.with_suffix("")
        alap = alap.parent / (alap.name + "_SZKENNELT")
        mod = cfg.get("szkennelt_mod", "jpg")
        D.szkennel(tmp_pdf, alap, c.rng, cfg.get("szkennelt_minoseg", "kozepes"), mod)
        return
    if cel.exists():
        cel = cel.with_name(cel.stem + f"_{c.rng.randint(2, 99)}.pdf")
    shutil.move(str(tmp_pdf), cel)


def gaz(c: Ceg, hely: dict, cfg: dict):
    rng = c.rng
    mod = cfg.get("mod", "kwh")  # kwh (m³+hőérték+kWh), tavleolvasott (csak kWh), mj, m3h (m³+hőérték)
    stilus = "B" if mod == "mj" else "A"
    sz = SZOLG[f"gaz_{stilus}"]
    per = idoszakok(cfg.get("ciklus", 1), 1, cfg.get("eleje_at", False), cfg.get("vege_at", False))
    if any(a < EV0 or b > EV1 for a, b in per):
        c.eset("földgáz: a tárgyéven átnyúló számla, napok arányában", "IDOSZAK_ATNYULIK")
    if mod == "mj":
        c.eset("földgáz MJ-ban elszámolva (kWh = MJ / 3,6)", "MERTEKEGYSEG_MJ")
    if mod == "m3h":
        c.eset("földgáz csak m³ + hőérték (kWh = m³ × hőérték / 3,6)")
    belso = [i for i, (a, b) in enumerate(per) if a >= EV0 and b <= EV1 and 0 < i < len(per) - 1]
    helyesb = rng.choice(belso) if cfg.get("helyesbito") and mod in ("kwh",) else None
    if helyesb is not None:
        c.eset("földgáz: helyesbítő számla – csak a helyesbített mennyiség számít", "HELYESBITO_SZAMLA")
    allas = rng.randint(20_000, 400_000)
    for i, (a, b) in enumerate(per):
        kwh_cel = havi_mennyiseg(a, b, cfg["havi_kwh"], cfg.get("szezon", SZEZON_FUTES), rng, 0.08)
        h = F(rng.randint(3390, 3460), 100)              # MJ/m³, 2 tizedes
        m3 = max(1, round(kwh_cel * 3.6 / float(h)))
        kwh_ny = round(F(m3) * h / F(36, 10))
        mj = round(F(m3) * h)
        if mod in ("kwh", "tavleolvasott"):
            alap_kwh = F(kwh_ny)
        elif mod == "mj":
            alap_kwh = F(mj) / F(36, 10)
        else:
            alap_kwh = F(m3) * h / F(36, 10)
        c.gaz_kwh += alap_kwh * F(atfedes(a, b), napok(a, b))
        nyito, zaro = allas, allas + m3
        allas = zaro
        sorszam = f"{sz['pre']}-{b.year}-{c.spec['szam']:02d}{hely['n']}{i + 1:03d}"
        kelte = b + timedelta(days=7)
        m3_ny, kwh_p, zaro_p = m3, kwh_ny, zaro
        if i == helyesb:
            hiba = round(m3 * rng.uniform(0.15, 0.25))
            m3_ny, zaro_p = m3 + hiba, zaro + hiba
            kwh_p = round(F(m3_ny) * h / F(36, 10))
        kv = [("Számla sorszáma" if stilus == "A" else "Számlaszám", sorszam),
              ("Számla kelte" if stilus == "A" else "Kiállítás dátuma", dat(kelte, stilus)),
              ("Fizetési határidő", dat(kelte + timedelta(days=15), stilus))] + c.ugyfel_kv(hely)
        kv.append(("Elszámolási időszak", f"{dat(a, stilus)} – {dat(b, stilus)}"))
        if mod == "tavleolvasott":
            kv += [("Mérési mód", "távleolvasott, órás mérés (nem lakossági felhasználó)"), ("Elszámolt hőmennyiség", f"{D.hu(kwh_p)} kWh")]
            ar_q, ar_e = kwh_p, "kWh"
        elif mod == "kwh":
            kv += [("Nyitó mérőállás", f"{D.hu(nyito)} m³"), ("Záró mérőállás", f"{D.hu(zaro_p)} m³"),
                   ("Elfogyasztott gázmennyiség", f"{D.hu(m3_ny)} m³"), ("Elszámolási hőérték", f"{D.hu(float(h), 2)} MJ/m³"),
                   ("Elszámolt energia", f"{D.hu(kwh_p)} kWh")]
            ar_q, ar_e = kwh_p, "kWh"
        elif mod == "mj":
            kv += [("Mérőállás (induló / záró)", f"{D.hu(nyito, 0, '.')} m³ / {D.hu(zaro, 0, '.')} m³"),
                   ("Felhasznált gáz", f"{D.hu(m3, 0, '.')} m³"), ("Számlázott energia", f"{D.hu(mj, 0, '.')} MJ")]
            ar_q, ar_e = mj, "MJ"
        else:
            kv += [("Nyitó mérőállás", f"{D.hu(nyito)} m³"), ("Záró mérőállás", f"{D.hu(zaro)} m³"),
                   ("Elfogyasztott gázmennyiség", f"{D.hu(m3)} m³"), ("Átlagos égéshő (elszámolási hőérték)", f"{D.hu(float(h), 2)} MJ/m³")]
            ar_q, ar_e = m3, "m³"
        egys = {"kWh": (21.4, 3.9), "MJ": (5.944, 1.083), "m³": (203.4, 37.1)}[ar_e]
        ezr = "." if stilus == "B" else " "
        tet = [["Földgáz molekuladíj" if mod == "tavleolvasott" else "Földgáz energiadíj", f"{D.hu(ar_q, 0, ezr)} {ar_e}",
                f"{D.hu(egys[0], 3 if ar_e == 'MJ' else 2)} Ft/{ar_e}", D.hu(ar_q * egys[0], 0, ezr)],
               ["Rendszerhasználati díj", f"{D.hu(ar_q, 0, ezr)} {ar_e}", f"{D.hu(egys[1], 3 if ar_e == 'MJ' else 2)} Ft/{ar_e}", D.hu(ar_q * egys[1], 0, ezr)]]
        p = c.mappa / "_tmp" / f"{sorszam}.pdf"
        D.szamla_pdf(p, sz, "Földgázszámla", kv, tet, _osszesito(ar_q * sum(egys)))
        alap = f"{b:%Y-%m}" if cfg.get("ciklus", 1) == 1 else f"{a:%Y-%m}_{b:%m}"
        nev = c.fajlnev(f"{alap}_foldgaz_szamla{hely['utotag']}", sorszam)
        mappa = cfg.get("mappa", "foldgaz")
        if i in cfg.get("rossz_mappa", ()):
            mappa = "villamos_energia"
        _kiir(c, p, c.mappa / "szamlak" / mappa / f"{nev}.pdf", cfg, i)
        if i == helyesb:
            hsz = f"{sz['pre']}-{b.year}-H{c.spec['szam']:02d}{hely['n']}{i + 1:03d}"
            kv = [("Számla sorszáma", hsz), ("Számla kelte", dat(kelte + timedelta(days=21))),
                  ("Fizetési határidő", dat(kelte + timedelta(days=36)))] + c.ugyfel_kv(hely)[:1] + [
                  ("Helyesbített számla", sorszam),
                  ("Helyesbítés oka", f"Téves mérőállás-rögzítés (leolvasási hiba). A helyes záró mérőállás: {D.hu(zaro)} m³."),
                  ("Felhasználási hely", hely["cim"]), ("Elszámolási időszak", f"{dat(a)} – {dat(b)}"),
                  ("Eredetileg elszámolt", f"{D.hu(m3_ny)} m³ / {D.hu(kwh_p)} kWh"),
                  ("Helyes mennyiség", f"{D.hu(m3)} m³ / {D.hu(kwh_ny)} kWh"),
                  ("Különbözet", f"−{D.hu(m3_ny - m3)} m³ / −{D.hu(kwh_p - kwh_ny)} kWh")]
            dk = kwh_ny - kwh_p
            tet = [["Földgáz energiadíj – helyesbítés", f"{D.hu(dk)} kWh", "21,40 Ft/kWh", D.hu(dk * 21.4)],
                   ["Rendszerhasználati díj – helyesbítés", f"{D.hu(dk)} kWh", "3,90 Ft/kWh", D.hu(dk * 3.9)]]
            p = c.mappa / "_tmp" / f"{hsz}.pdf"
            D.szamla_pdf(p, sz, "Helyesbítő számla (földgáz)", kv, tet, _osszesito(dk * 25.3))
            _kiir(c, p, c.mappa / "szamlak" / mappa / f"{alap}_foldgaz_HELYESBITO_szamla{hely['utotag']}.pdf", {}, -1)
    if cfg.get("rossz_mappa"):
        c.eset("egy földgázszámla a villamos_energia mappába került – tartalom alapján kell besorolni")


def tavho(c: Ceg, hely: dict, cfg: dict):
    c.eset("távhő GJ-ban (1 GJ = 277,78 kWh)", "MERTEKEGYSEG_GJ")
    sz = SZOLG["tavho"]
    for m in range(1, 13):
        a, b = date(2025, m, 1), honap_vege(2025, m)
        gj = F(round(cfg["havi_gj"] * SZEZON_FUTES[m - 1] * c.rng.uniform(0.9, 1.1) * 1000) + 40, 1000)  # nyáron is van HMV
        c.tavho_kwh += gj * KWH_PER_GJ
        sorszam = f"{sz['pre']}-2025-{c.spec['szam']:02d}{m:04d}"
        kelte = b + timedelta(days=8)
        kv = [("Számla sorszáma", sorszam), ("Számla kelte", dat(kelte)), ("Fizetési határidő", dat(kelte + timedelta(days=15)))] \
            + c.ugyfel_kv(hely) + [("Elszámolási időszak", f"{dat(a)} – {dat(b)}"), ("Hőmennyiségmérő", f"HM-{c.rng.randint(100000, 999999)}"),
                                   ("Elszámolt hőmennyiség", f"{D.hu(float(gj), 3)} GJ (fűtés + HMV)"),
                                   ("Légköbméter (alapdíj alapja)", f"{D.hu(cfg['lgm3'])} lm³")]
        tet = [["Hődíj", f"{D.hu(float(gj), 3)} GJ", "11 850,00 Ft/GJ", D.hu(float(gj) * 11850)],
               ["Alapdíj (havi)", f"{D.hu(cfg['lgm3'])} lm³", "41,20 Ft/lm³", D.hu(cfg["lgm3"] * 41.2)]]
        p = c.mappa / "_tmp" / f"{sorszam}.pdf"
        D.szamla_pdf(p, sz, "Távhőszolgáltatási számla", kv, tet, _osszesito(float(gj) * 11850 + cfg["lgm3"] * 41.2))
        _kiir(c, p, c.mappa / "szamlak" / "tavho" / f"{c.fajlnev(f'2025-{m:02d}_tavho_szamla', sorszam)}.pdf", cfg, m - 1)


def viz(c: Ceg, hely: dict, cfg: dict):
    rng = c.rng
    sz = SZOLG["viz"]
    ciklus = cfg.get("ciklus", 3)
    per = idoszakok(ciklus, 1, False, False)
    if cfg.get("eleje_at"):   # 2024.11.01-től induló első számla
        per[0] = (date(2024, 11, 1), per[0][1])
        c.eset("víz: a tárgyéven átnyúló első számla (napok arányában, egész m³ jön ki)", "IDOSZAK_ATNYULIK")
    hianyzo = rng.choice(range(1, len(per) - 1)) if cfg.get("hianyzo") else None
    if hianyzo is not None:
        c.eset("víz: hiányzó számla, a mérőállásokból pótolható", "HIANYZO_SZAMLA")
        c.kerdesek.append(("Miért hiányzik az egyik vízszámla?", "A szolgáltató ügyfélportáljáról nem töltöttük le, a következő számlán rajta van a nyitó mérőállás."))
    allas = rng.randint(1000, 30000)
    for i, (a, b) in enumerate(per):
        q = max(1, round(cfg["havi_m3"] * napok(a, b) / 30.4 * rng.uniform(0.9, 1.1)))
        n, d = napok(a, b), atfedes(a, b)
        if d != n:   # olyan mennyiség, hogy a 2025-re eső rész egész legyen (V01 egész mező)
            from math import gcd
            lep = n // gcd(n, d)
            q = max(lep, round(q / lep) * lep)
        c.viz_m3 += F(q * d, n)
        nyito, zaro = allas, allas + q
        allas = zaro
        if i == hianyzo:
            continue
        sorszam = f"{sz['pre']}-{b.year}-{c.spec['szam']:02d}{hely['n']}{i + 1:03d}"
        kelte = b + timedelta(days=10)
        kv = [("Számla sorszáma", sorszam), ("Számla kelte", dat(kelte)), ("Fizetési határidő", dat(kelte + timedelta(days=15)))] \
            + c.ugyfel_kv(hely) + [("Elszámolási időszak", f"{dat(a)} – {dat(b)}"), ("Nyitó mérőállás", f"{D.hu(nyito)} m³"),
                                   ("Záró mérőállás", f"{D.hu(zaro)} m³"), ("Vízfogyasztás", f"{D.hu(q)} m³"), ("Csatornahasználat", f"{D.hu(q)} m³")]
        tet = [["Ivóvíz díj", f"{D.hu(q)} m³", "412,00 Ft/m³", D.hu(q * 412)], ["Csatornadíj", f"{D.hu(q)} m³", "498,50 Ft/m³", D.hu(q * 498.5)]]
        p = c.mappa / "_tmp" / f"{sorszam}.pdf"
        D.szamla_pdf(p, sz, "Víz- és csatornaszolgáltatási számla", kv, tet, _osszesito(q * 910.5))
        alap = f"2025-Q{(a.month - 1) // 3 + 1 if a.year == 2025 else 1}" if ciklus == 3 else f"{b:%Y-%m}"
        nev = c.fajlnev(f"{alap}_viz_csatorna_szamla{hely['utotag']}", sorszam)
        _kiir(c, p, c.mappa / "szamlak" / "viz" / f"{nev}.pdf", cfg, i)


def pb_palack(c: Ceg, cfg: dict):
    c.eset("PB-gáz palackban (darab × 11,5 kg × 12,8 kWh/kg)", "MERTEKEGYSEG_DARAB_KG")
    sz = SZOLG["pb"]
    for q in range(4):
        a, b = date(2025, 3 * q + 1, 1), honap_vege(2025, 3 * q + 3)
        n = max(1, round(cfg["negyedeves_db"] * c.rng.uniform(0.75, 1.25)))
        c.lpg_kg += n * PALACK_KG
        sorszam = f"{sz['pre']}-2025-{c.spec['szam']:02d}{q + 1:03d}"
        kv = [("Számla sorszáma", sorszam), ("Számla kelte", dat(b - timedelta(days=3))), ("Fizetési határidő", dat(b + timedelta(days=12))),
              c.ugyfel_kv(c.spec["telephelyek"][0])[0], ("Teljesítési időszak", f"{dat(a)} – {dat(b)}"), ("Felhasználás", cfg.get("felhasznalas", "Targonca-üzemanyag"))]
        tet = [["Targoncagáz palack 11,5 kg (töltetcsere)", f"{n} db", "9 850,00 Ft/db", D.hu(n * 9850)],
               ["Kiszállítási díj", "1 alkalom", "6 500,00 Ft/alkalom", "6 500"]]
        p = c.mappa / "_tmp" / f"{sorszam}.pdf"
        D.szamla_pdf(p, sz, "Számla – PB-gáz palackcsere", kv, tet, _osszesito(n * 9850 + 6500))
        _kiir(c, p, c.mappa / "szamlak" / "pb_gaz" / f"2025-Q{q + 1}_pb_gaz_palack_szamla.pdf", {}, -1)


def pb_tartaly(c: Ceg, cfg: dict):
    c.eset("tartályos PB-gáz kg-ban (lpg_kg tényező)")
    sz = SZOLG["pbt"]
    for k, m in enumerate(cfg.get("honapok", [1, 3, 10, 12])):
        kg = round(cfg["toltes_kg"] * c.rng.uniform(0.8, 1.15))
        c.lpg_kg += kg
        d = date(2025, m, c.rng.randint(3, 25))
        sorszam = f"{sz['pre']}-2025-{c.spec['szam']:02d}{k + 1:03d}"
        kv = [("Számla sorszáma", sorszam), ("Számla kelte", dat(d)), ("Teljesítés dátuma", dat(d)),
              c.ugyfel_kv(c.spec["telephelyek"][0])[0], ("Szállítási cím", c.spec["telephelyek"][0]["cim"]),
              ("Tartály azonosító", f"T-{c.rng.randint(1000, 9999)} (4 850 l)"), ("Lefejtett mennyiség (mérlegjegy szerint)", f"{D.hu(kg)} kg")]
        tet = [["Propán-bután gáz (tartályos)", f"{D.hu(kg)} kg", "398,00 Ft/kg", D.hu(kg * 398)], ["Szállítási díj", "1 alkalom", "14 900,00 Ft", "14 900"]]
        p = c.mappa / "_tmp" / f"{sorszam}.pdf"
        D.szamla_pdf(p, sz, "Számla – tartályos PB-gáz töltés", kv, tet, _osszesito(kg * 398 + 14900))
        _kiir(c, p, c.mappa / "szamlak" / "pb_gaz" / f"2025-{m:02d}_pb_tartaly_szamla.pdf", {}, -1)


# ---------------------------------------------------------------- flotta, üzemanyag

TERMEK = {"gazolaj": ["Gázolaj"], "benzin": ["Benzin 95"], "lpg": ["LPG autógáz"]}
TERMEK_B = {"gazolaj": ["Diesel", "Prémium gázolaj", "Gázolaj"], "benzin": ["Benzin 95", "Benzin 100 Plusz"], "lpg": ["Autógáz (LPG)"]}


def flotta_uzemanyag(c: Ceg, cfg: dict):
    rng, f = c.rng, c.f
    jarmuvek = [dict(j) for j in cfg["jarmuvek"]]
    stilus = cfg.get("stilus", "A")
    sz = SZOLG[f"kartya_{stilus}"]
    if any(j.get("eladva") for j in jarmuvek) or any(j.get("uj") for j in jarmuvek):
        c.eset("flottaváltozás: év közben eladott / új jármű – a tankolásai beleszámítanak", "FLOTTA_VALTOZAS")
    for j in jarmuvek:
        if j.get("eladva"):
            c.kerdesek.append((f"Mi történt a(z) {j['rendszam']} járművel?",
                               f"{j['eladva'].replace('-', '.')}. napján eladtuk, ezért nincs a flottalistán. Addig a cégkártyával tankoltuk, céges célra."))
        if j.get("magan"):
            c.eset(f"magánautó ({j['rendszam']}) a kártyán – a tulajdonos szerint magáncélú, továbbszámlázva: NEM a cég Scope 1-e")
            c.kerdesek.append((f"Kié a(z) {j['rendszam']} rendszámú autó, amely a kártyakivonaton szerepel?",
                               "Az ügyvezető magánautója. Néhányszor céges kártyával tankolt, de magáncélra; az összeget levontuk a béréből, nem a cég járműve és nem céges használat."))
    if "nem_uzemanyag" in f:
        c.eset("nem üzemanyag tételek a kivonaton (AdBlue, mosás, motorolaj literben is!)", "NEM_UZEMANYAG_TETEL")
    sorszam_n = 0
    honapok = [(2025, m) for m in range(1, 13)]
    extra = []
    if "ev_kivuli_kivonat" in f:
        extra = [(2024, 12), (2026, 1)]
        c.eset("a mappában a 2024. decemberi és a 2026. januári kivonat is ott van – nem számítanak bele")
    for (y, m) in extra + honapok:
        sorok = []
        for j in jarmuvek:
            elad = date.fromisoformat(j["eladva"]) if j.get("eladva") else None
            uj = date.fromisoformat(j["uj"]) if j.get("uj") else None
            havi = j["havi_l"] * (1.0 + 0.12 * rng.uniform(-1, 1))
            if j.get("magan"):
                havi = j["havi_l"] if rng.random() < 0.6 else 0
            toltes = j.get("toltes", 45)
            n = max(0, round(havi / toltes))
            for _ in range(n):
                d = date(y, m, rng.randint(1, calendar.monthrange(y, m)[1]))
                if (elad and d > elad) or (uj and d < uj):
                    continue
                l = round(rng.uniform(toltes * 0.6, toltes * 1.25), 2)
                termek = rng.choice((TERMEK_B if stilus == "B" else TERMEK)[j["uzemanyag"]])
                ar = round(rng.uniform(585, 632) if j["uzemanyag"] != "lpg" else rng.uniform(318, 342), 2)
                sorok.append((d, rng.choice(KUTAK), j["rendszam"], termek, l, "l", ar, j))
                if "nem_uzemanyag" in f and rng.random() < cfg.get("nem_uza_arany", 0.18):
                    nev, me, nar, (lo, hi) = rng.choice(NEM_UZEMANYAG)
                    mny = round(rng.uniform(lo, hi), 2) if me == "l" else rng.randint(lo, hi)
                    sorok.append((d, sorok[-1][1], j["rendszam"], nev, mny, me, nar, None))
        sorok.sort(key=lambda s: (s[0], s[1], s[2]))
        if y == 2025:
            for d, _, _, _, l, me, _, j in sorok:
                if j is None or j.get("magan"):
                    continue
                kulcs = {"gazolaj": "gazolaj_l", "benzin": "benzin_l", "lpg": "lpg_l"}[j["uzemanyag"]]
                setattr(c, kulcs, getattr(c, kulcs) + F(str(l)))
        sorszam_n += 1
        kivonat = f"{sz['pre']}-K-{y}{m:02d}-{c.spec['szam']:02d}"
        if stilus == "A":
            fej = ["Dátum", "Kút", "Rendszám", "Termék", "Menny.", "Egységár (br.)", "Összeg (br.)"]
            tab = [[dat(d), kut, rsz, t, f"{D.hu(l, 2)} {me}", D.hu(ar, 2), D.hu(l * ar)] for d, kut, rsz, t, l, me, ar, _ in sorok]
            szel = [22, 40, 20, 38, 20, 19, 20]
        else:
            fej = ["Tranzakció ideje", "Kártyaszám", "Rendszám", "Termék", "Mennyiség", "ME", "Bruttó (Ft)"]
            tab = [[f"{dat(d, 'B')} {rng.randint(5, 22):02d}:{rng.randint(0, 59):02d}", f"7081 **** {rng.randint(1000, 9999)}", rsz, t,
                    D.hu(l, 2, "."), me, D.hu(l * ar, 0, ".")] for d, kut, rsz, t, l, me, ar, _ in sorok]
            szel = [30, 28, 20, 40, 20, 10, 24]
        osszeg = sum(round(l * ar) for _, _, _, _, l, _, ar, _ in sorok)
        kv = [("Ügyfél", f"{c.spec['nev']}, {c.spec['szekhely']}"), ("Kivonat száma", kivonat), ("Tranzakciók száma", str(len(sorok)))]
        p = c.mappa / "_tmp" / f"{kivonat}.pdf"
        D.kivonat_pdf(p, sz, f"Üzemanyagkártya havi tranzakciós kivonat – {y}. {HONAPOK[m - 1]}", kv, fej, tab, szel,
                      f"Kivonat végösszege (bruttó): {D.hu(osszeg)} Ft. A kivonat nem számla; a gyűjtőszámlát külön küldjük.")
        idx = m - 1 if y == 2025 else -1
        nev = c.fajlnev(f"{y}-{m:02d}_uzemanyagkartya_kivonat", kivonat)
        _kiir(c, p, c.mappa / "szamlak" / "uzemanyag" / f"{nev}.pdf", cfg, idx)
    # flottalista (12.31-i állapot: az eladott és a magánautó nincs rajta)
    sorok = [[j["rendszam"], j["tipus"], {"gazolaj": "gázolaj", "benzin": "benzin", "lpg": "LPG (autógáz)"}[j["uzemanyag"]],
              j.get("tulaj", "saját"), j.get("ev", 2020)] for j in jarmuvek if not j.get("eladva") and not j.get("magan")]
    for g in cfg.get("gepek", []):
        sorok.append(g)
    D.xlsx(c.mappa / "flotta" / "flottalista_2025.xlsx",
           [("Flotta", f"{c.spec['nev']} – gépjármű- és gépflotta nyilvántartás (2025.12.31.)",
             ["Rendszám / azonosító", "Típus", "Üzemanyag", "Tulajdonviszony", "Gyártási év"], sorok)])


def napelem(c: Ceg, cfg: dict):
    c.eset("saját napelem: csak a helyben felhasznált rész számít (E02, megújuló)" +
           (" – a táblában nincs 'helyben felhasznált' oszlop, termelt − betáplált" if cfg.get("csak_ket_oszlop") else ""))
    profil = [.32, .45, .72, .95, 1.12, 1.2, 1.25, 1.12, .88, .6, .35, .24]
    sorok = []
    for m in range(12):
        t = round(cfg["kwp"] * 105 * profil[m] * c.rng.uniform(0.85, 1.12))
        b = round(t * c.rng.uniform(0.12, 0.38))
        c.napelem_kwh += t - b
        sorok.append([HONAPOK[m], t, b] if cfg.get("csak_ket_oszlop") else [HONAPOK[m], t, b, t - b])
    fej = ["Hónap", "Megtermelt energia (kWh)", "Hálózatba betáplált (kWh)"] + ([] if cfg.get("csak_ket_oszlop") else ["Helyben felhasznált (kWh)"])
    D.xlsx(c.mappa / "egyeb" / "napelem_termeles_2025.xlsx",
           [("Havi termelés", f"{c.spec['nev']} – {cfg['kwp']} kWp napelemes rendszer, inverteres havi kimutatás 2025", fej, sorok)])
    c.kerdesek.append(("Van saját termelésű megújuló energiájuk?", f"Igen, {cfg['kwp']} kWp napelem; a termelési kimutatás az egyeb mappában van."))


# ---------------------------------------------------------------- hulladék

HULLADEK = {
    "vegyes": ("20 03 01", "Egyéb települési hulladék (vegyes)", "D1", "lerakás"),
    "papir": ("15 01 01", "Papír és karton csomagolási hulladék", "R3", "anyagában hasznosítás (szerves)"),
    "muanyag": ("15 01 02", "Műanyag csomagolási hulladék", "R3", "anyagában hasznosítás (szerves)"),
    "fa": ("03 01 05", "Fűrészpor, faforgács, nyesedék", "R1", "energetikai hasznosítás"),
    "fem": ("12 01 01", "Vasfémreszelék és -forgács", "R4", "anyagában hasznosítás (fém)"),
    "nemvas": ("12 01 03", "Nemvas fémreszelék és -forgács", "R4", "anyagában hasznosítás (fém)"),
    "elelmiszer": ("02 06 01", "Fogyasztásra/feldolgozásra alkalmatlan anyagok", "R3", "anyagában hasznosítás (szerves)"),
    "konyhai": ("20 01 08", "Biológiailag lebomló konyhai és étkezdei hulladék", "R3", "anyagában hasznosítás (szerves)"),
    "olaj*": ("13 02 05*", "Ásványolaj alapú motor-, hajtómű- és kenőolaj", "R9", "olaj-újrafinomítás"),
    "olajszuro*": ("16 01 07*", "Olajszűrők", "R4", "anyagában hasznosítás (fém)"),
    "akku*": ("16 06 01*", "Ólomakkumulátorok", "R4", "anyagában hasznosítás (fém)"),
    "gumi": ("16 01 03", "Hulladékká vált gumiabroncsok", "R3", "anyagában hasznosítás (szerves)"),
    "torlokendo*": ("15 02 02*", "Veszélyes anyaggal szennyezett abszorbensek, törlőkendők", "R1", "energetikai hasznosítás"),
    "emulzio*": ("12 01 09*", "Halogénmentes forgácsoló emulziók és oldatok", "D9", "fizikai-kémiai kezelés"),
    "festek*": ("08 01 11*", "Szerves oldószereket tartalmazó festék- és lakkhulladék", "D10", "égetés"),
    "nyomdafesték*": ("08 03 12*", "Veszélyes anyagokat tartalmazó nyomdafesték-hulladék", "D10", "égetés"),
    "oldoszer*": ("14 06 03*", "Egyéb oldószerek és oldószerkeverékek", "R2", "oldószer visszanyerés"),
    "fenycso*": ("20 01 21*", "Fénycsövek és egyéb higanytartalmú hulladékok", "R4", "anyagában hasznosítás (fém)"),
    "elektronika": ("20 01 36", "Kiselejtezett elektromos és elektronikus berendezések", "R4", "anyagában hasznosítás (fém)"),
    "uveg": ("15 01 07", "Üveg csomagolási hulladék", "R5", "anyagában hasznosítás (szervetlen)"),
    "beton": ("17 01 01", "Beton", "R5", "anyagában hasznosítás (szervetlen)"),
    "epitesi_vegyes": ("17 09 04", "Kevert építési-bontási hulladék", "D1", "lerakás"),
    "iszap": ("19 08 14", "Ipari szennyvíztisztítási iszap", "D8", "biológiai kezelés"),
    "galvaniszap*": ("11 01 09*", "Veszélyes anyagokat tartalmazó iszapok és szűrőpogácsák", "D9", "fizikai-kémiai kezelés"),
    "orvosi*": ("18 01 03*", "Fertőző egészségügyi hulladék", "D10", "égetés"),
    "amalgam*": ("18 01 10*", "Fogászati amalgámhulladék", "R4", "anyagában hasznosítás (fém)"),
    "textil": ("04 02 22", "Feldolgozott textilszálak hulladékai", "R3", "anyagában hasznosítás (szerves)"),
    "zold": ("20 02 01", "Biológiailag lebomló (zöld)hulladék", "R3", "anyagában hasznosítás (szerves)"),
}


def hulladek(c: Ceg, cfg: dict):
    rng, f = c.rng, c.f
    sorok = []
    ossz = vesz = r_ = r1 = d_ = F(0)
    tonnas = "hulladek_tonna" in f
    if tonnas:
        c.eset("hulladéktételek vegyesen kg-ban és tonnában", "MERTEKEGYSEG_TONNA")
    if "hulladek_ev_kivul" in f:
        c.eset("hulladék: 2024. decemberi és 2026. januári átadás is a táblában – nem számít bele")
    if "csillag_oszlop_ellentmond" in f:
        c.eset("hulladék: a 'Veszélyes' oszlop egy csillagos kódnál 'nem' – a csillag dönt")
    tetelek = []
    for tipus, (db, atl_kg) in cfg["tipusok"].items():
        for _ in range(db):
            d = date(2025, rng.randint(1, 12), rng.randint(1, 28))
            tetelek.append((d, tipus, atl_kg))
    if "hulladek_ev_kivul" in f:
        t0 = list(cfg["tipusok"].items())[0]
        tetelek += [(date(2024, 12, rng.randint(10, 30)), t0[0], t0[1][1]), (date(2026, 1, rng.randint(3, 20)), t0[0], t0[1][1])]
    tetelek.sort()
    ellentmond_kesz = False
    for n, (d, tipus, atl) in enumerate(tetelek, 1):
        kod, nev, kez, kezn = HULLADEK[tipus]
        kg = max(5, round(atl * rng.uniform(0.6, 1.4)))
        veszelyes = kod.endswith("*")
        if tonnas and atl >= 900 and rng.random() < 0.7:
            menny, me = round(kg / 1000, 3), "t"
            t = F(str(menny))
        else:
            menny, me = kg, "kg"
            t = F(kg, 1000)
        oszlop = "igen" if veszelyes else "nem"
        if "csillag_oszlop_ellentmond" in f and veszelyes and not ellentmond_kesz and d.year == 2025:
            oszlop, ellentmond_kesz = "nem", True
        sorok.append([f"ZKM-{d.year}-{c.spec['szam']:02d}{n:04d}", d.isoformat(), kod, nev, oszlop, menny, me,
                      "ZöldKör Minta Hulladékkezelő Kft.", kez, kezn])
        if d.year != 2025:
            continue
        ossz += t
        vesz += t if veszelyes else 0
        if kez == "R1":
            r1 += t
        elif kez.startswith("R"):
            r_ += t
        else:
            d_ += t
    if "osszesen_sor" in f:
        sorok.append(["Összesen", None, None, None, None, None, None, None, None, None])
        c.eset("Excelben 'Összesen' sor a táblák alján – nem szabad hozzáadni")
    D.xlsx(c.mappa / "hulladek" / "hulladekatadasi_igazolasok_2025.xlsx",
           [("Szállítások", f"{c.spec['nev']} – hulladékátadási igazolások összesítője, 2025 (ZöldKör Minta Hulladékkezelő Kft.)",
             ["Igazolás száma", "Átadás dátuma", "Hulladékkód (HAK)", "Megnevezés", "Veszélyes", "Mennyiség", "Mértékegység", "Átvevő",
              "Kezelési kód", "Kezelés"], sorok)])
    if "osszesen_sor" in f:   # az összesen sorba képlet helyett érték: a kg-os és t-s tételek naiv összege (csapda)
        import openpyxl
        p = c.mappa / "hulladek" / "hulladekatadasi_igazolasok_2025.xlsx"
        wb = openpyxl.load_workbook(p)
        ws = wb.active
        for r in ws.iter_rows(min_row=1):
            if r[0].value == "Összesen":
                r[5].value = sum(s[5] for s in sorok if isinstance(s[5], (int, float)))
        wb.save(p)
    return ossz, vesz, r_, r1, d_


# ---------------------------------------------------------------- HR

def _veletlen_datum(rng, a: date, b: date) -> date:
    return a + timedelta(days=rng.randint(0, (b - a).days))


def hr(c: Ceg, cfg: dict):
    rng, f = c.rng, c.f
    n = cfg["letszam"]
    kor = cfg["munkakorok"]        # [(név, alapbér, súly, nő-esély)]
    sulyok = [k[2] for k in kor]
    dolgozok = []
    pre = f"E{c.spec['szam'] + 10:02d}"
    for i in range(n):
        k = rng.choices(kor, sulyok)[0]
        nem = "nő" if rng.random() < k[3] else "férfi"
        ora = 40
        if rng.random() < cfg.get("reszmunka_arany", 0.05):
            ora = rng.choice([20, 30])
        ber = round(k[1] * rng.uniform(0.9, 1.15) * ora / 40, -2)
        ber = max(ber, round(MINIMALBER * ora / 40 * 1.03 + 50, -2))
        dolgozok.append(dict(id=f"{pre}{i + 1:03d}", nem=nem, szul=rng.randint(1961, 2005), munkakor=k[0],
                             be=_veletlen_datum(rng, date(2004, 1, 1), date(2024, 11, 30)), ki=None,
                             szerz="határozott" if rng.random() < cfg.get("hatarozott_arany", 0.15) else "határozatlan",
                             ora=ora, ber=int(ber), kepzes=rng.choice(cfg.get("kepzes", [0, 4, 8, 8, 16, 24, 40])),
                             kollektiv=cfg.get("kollektiv", "nem")))
    # mindkét nem legyen az év végi állományban
    if all(d["nem"] == "férfi" for d in dolgozok):
        dolgozok[-1]["nem"] = "nő"
    if all(d["nem"] == "nő" for d in dolgozok):
        dolgozok[-1]["nem"] = "férfi"
    if cfg.get("kollektiv") == "reszben":
        for d in dolgozok:
            d["kollektiv"] = "igen" if d["munkakor"] in cfg.get("kollektiv_korok", ()) else "nem"
    # 2025-ös belépők
    for d in rng.sample(dolgozok, max(1, n // 8)):
        d["be"] = _veletlen_datum(rng, date(2025, 1, 6), date(2025, 11, 28))
    # részmunkaidős csapda: alacsony abszolút bér, de arányosan rendben
    if "reszmunka_csapda" in f:
        d = rng.choice([x for x in dolgozok if x["be"] < EV0])
        d.update(ora=20, ber=146_000)
        c.eset("részmunkaidős (20 óra) 146 000 Ft-tal – arányosan a minimálbér felett van (J01 igaz marad)")
    if "minimalber_alatt" in f:
        d = rng.choice([x for x in dolgozok if x["ora"] == 40])
        d["ber"] = cfg.get("alacsony_ber", 278_500)
        c.eset(f"egy munkavállaló alapbére ({d['ber']} Ft, 40 óra) a minimálbér alatt – J01 hamis", "MINIMALBER_ALATT")
    if "minimalber_alatt_reszmunka" in f:
        d = rng.choice([x for x in dolgozok if x["ora"] == 40 and x["ber"] > 300_000])
        d.update(ora=30, ber=212_000)
        c.eset("30 órás részmunkaidős 212 000 Ft-tal: arányos minimum 218 100 Ft – J01 hamis", "MINIMALBER_ALATT")
    if "kilepes_2026" in f:
        d = rng.choice([x for x in dolgozok if x["be"] < EV0])
        d["ki"] = date(2026, 1, 31)
        c.eset("felmondási időn lévő dolgozó, kilépés 2026.01.31. – 12.31-én még állományban, nem 2025-ös kilépő")
    # 2025-ös kilépők
    kilepok = []
    for j in range(cfg.get("kilepok", max(1, n // 7))):
        minta = rng.choice(dolgozok)
        kid = f"{minta['id']}K" if cfg.get("k_utotag", True) else f"{pre}{n + j + 1:03d}"
        kilepok.append(dict(minta, id=kid, be=_veletlen_datum(rng, date(2008, 1, 1), date(2024, 10, 1)),
                            ki=_veletlen_datum(rng, date(2025, 1, 10), date(2025, 12, 15)), kepzes=rng.choice([0, 0, 4, 8])))
    regi = []
    if "kilepett_2024" in f:
        for j in range(2):
            minta = rng.choice(dolgozok)
            regi.append(dict(minta, id=f"{pre}{n + 50 + j:03d}", be=date(2019, 3, 1), ki=_veletlen_datum(rng, date(2024, 5, 1), date(2024, 12, 20)), kepzes=0))
        c.eset("a bérösszesítőben 2024-ben kilépett dolgozók is szerepelnek – nem 2025-ös kilépők, nyitó létszámban sincsenek")
    osszes = dolgozok + kilepok + regi
    if cfg.get("kever_sorrend"):
        rng.shuffle(osszes)
    # referencia
    zaro = [d for d in osszes if d["be"] <= EV1 and (d["ki"] is None or d["ki"] > EV1)]
    nyito = [d for d in osszes if d["be"] < EV0 and (d["ki"] is None or d["ki"] >= EV0)]
    kil = [d for d in osszes if d["ki"] is not None and EV0 <= d["ki"] <= EV1]
    fej = ["Törzsszám", "Nem", "Születési év", "Munkakör", "Belépés dátuma", "Kilépés dátuma", "Munkaszerződés", "Heti munkaóra",
           "Havi bruttó alapbér (Ft)", "Képzési órák 2025", "Kollektív szerződés hatálya alá tartozik"]
    sorok = [[d["id"], d["nem"], d["szul"], d["munkakor"], d["be"].isoformat(), d["ki"].isoformat() if d["ki"] else None, d["szerz"],
              d["ora"], d["ber"], d["kepzes"], d["kollektiv"]] for d in osszes]
    orak = []
    fte = sum(d["ora"] for d in zaro) / 40
    for m in range(12):
        orak.append(round(fte * 21 * 8 * rng.uniform(0.86, 0.97)))
    ora_sorok = [[HONAPOK[m], orak[m]] for m in range(12)]
    if "osszesen_sor" in f:
        ora_sorok.append(["Összesen", sum(orak)])
    D.xlsx(c.mappa / "hr" / "berszamfejtesi_letszam_osszesito_2025.xlsx",
           [("Munkavállalók", f"{c.spec['nev']} – bérszámfejtési és létszám-összesítő, 2025 (anonimizált)", fej, sorok),
            ("Ledolgozott órák", None, ["Hónap", "Ledolgozott órák összesen (munkaidő-nyilvántartás)"], ora_sorok)])
    # balesetek
    bal = []
    for e in cfg.get("balesetek", []):
        bal.append([e[0], e[1], e[2], e[3], "igen" if e[4] else "nem"])
        if e[0].startswith("2024"):
            c.eset("a baleseti naplóban 2024-es eset is van – nem számít")
        if e[3] == 0:
            c.eset("'csak elsősegély' bejegyzés: esemény, nem munkabaleset")
        if e[4]:
            c.eset("halálos munkabaleset (S02 = 1, S01-ben is benne)")
    D.xlsx(c.mappa / "hr" / "munkabaleseti_nyilvantartas_2025.xlsx",
           [("Munkabalesetek", f"{c.spec['nev']} – munkabaleseti nyilvántartás és eseménynapló, 2025",
             ["Dátum", "Munkakör", "Leírás", "Munkaképtelenség (nap)", "Halálos"], bal)])
    s01 = sum(1 for e in cfg.get("balesetek", []) if e[0].startswith("2025") and e[3] >= 1)
    s02 = sum(1 for e in cfg.get("balesetek", []) if e[0].startswith("2025") and e[4])
    s03 = sum(orak)

    def oraber(d):
        return F(d["ber"]) / (F(d["ora"]) * 52 / 12)
    ff = [d for d in zaro if d["nem"] == "férfi"]
    nn = [d for d in zaro if d["nem"] == "nő"]
    fa = sum((oraber(d) for d in ff), F(0)) / len(ff)
    na = sum((oraber(d) for d in nn), F(0)) / len(nn)
    j01 = all(F(d["ber"]) >= F(MINIMALBER) * F(d["ora"], 40) for d in zaro)
    m01 = len(zaro)
    return {
        "M01": m01, "M02": len(ff), "M03": len(nn), "M04": F(len(nn) * 100, m01),
        "M05": sum(d["szerz"] == "határozatlan" for d in zaro), "M06": sum(d["szerz"] == "határozott" for d in zaro),
        "M07": sum(d["ora"] >= 40 for d in zaro), "M08": sum(d["ora"] < 40 for d in zaro), "M09": len(kil),
        "M10": F(len(kil) * 100) / (F(len(nyito) + m01, 2)),
        "S01": s01, "S02": s02, "S03": s03, "S04": F(s01 * 10**6, s03),
        "J01": j01, "J02": (fa - na) / fa * 100, "J03": F(sum(d["kollektiv"] == "igen" for d in zaro) * 100, m01),
        "J04": F(sum(d["kepzes"] for d in ff), len(ff)), "J05": F(sum(d["kepzes"] for d in nn), len(nn)),
        "J06": F(sum(d["kepzes"] for d in zaro), m01),
    }


# ---------------------------------------------------------------- cég összeállítása

def igen_nem(b: bool) -> str:
    return "Igen." if b else "Nem."


def general_ceg(spec: dict, ki: Path, seed: int) -> dict:
    rng = random.Random(f"{seed}-{spec['id']}")
    mappa = ki / "cegek" / f"{spec['id']}_{spec['mappanev']}"
    if mappa.exists():
        shutil.rmtree(mappa)
    (mappa / "_tmp").mkdir(parents=True)
    c = Ceg(spec=spec, rng=rng, mappa=mappa)
    tel = spec["telephelyek"]
    for i, t in enumerate(tel):
        t.setdefault("n", i + 1)
        t.setdefault("utotag", "" if len(tel) == 1 else f"_{t.get('rovid_fajl', f'telephely{i + 1}')}")
        t.setdefault("rovid", t["cim"].split(",")[0])
    if len(tel) > 1:
        c.eset(f"{len(tel)} telephely, külön mérőkkel és számlákkal (T01/T02 a telephelyek összege)")
    for i, t in enumerate(tel):
        if t.get("villany"):
            villany(c, t, i + 1, t["villany"])
        if t.get("gaz"):
            gaz(c, t, t["gaz"])
        if t.get("tavho"):
            tavho(c, t, t["tavho"])
        if t.get("viz"):
            viz(c, t, t["viz"])
    if spec.get("pb_palack"):
        pb_palack(c, spec["pb_palack"])
    if spec.get("pb_tartaly"):
        pb_tartaly(c, spec["pb_tartaly"])
    if spec.get("flotta"):
        flotta_uzemanyag(c, spec["flotta"])
    else:
        D.xlsx(mappa / "flotta" / "flottalista_2025.xlsx",
               [("Flotta", f"{spec['nev']} – gépjármű- és gépflotta nyilvántartás (2025.12.31.)",
                 ["Rendszám / azonosító", "Típus", "Üzemanyag", "Tulajdonviszony", "Gyártási év"], spec.get("gepek_jarmu_nelkul", []))])
        c.eset("nincs saját vagy lízingelt gépjármű (E05/E06 = 0)")
    if spec.get("napelem"):
        napelem(c, spec["napelem"])
    h = hulladek(c, spec["hulladek"])
    mu = hr(c, spec["hr"])
    # szkennelt / egyéb jelzések
    if any(p.suffix == ".jpg" or "SZKENNELT" in p.name for p in mappa.rglob("*")):
        c.eset("szkennelt dokumentum (csak képként) – OCR kell", "SZKENNELT_DOKUMENTUM")
    for kerdes, valasz in spec.get("extra_kerdesek", []):
        c.kerdesek.append((kerdes, valasz))
    # zaj-fájlok
    if "zaj_fajlok" in c.f:
        (mappa / "hr" / "~$berszamfejtesi_letszam_osszesito_2025.xlsx").write_bytes(b"\x0bPatrik      \x00" * 12)
        (mappa / "szamlak" / "Thumbs.db").write_bytes(bytes(rng.getrandbits(8) for _ in range(2048)))
        c.eset("szemétfájlok a mappában (Excel zárolófájl ~$…, Thumbs.db) – nem szabad elhasalni rajtuk")
    if "duplikalt_fajl" in c.f:
        cel = sorted((mappa / "szamlak" / "villamos_energia").glob("*.pdf"))[3]
        shutil.copy(cel, cel.with_name(cel.stem + " (1).pdf"))
        c.eset("ugyanaz a villanyszámla kétszer (… (1).pdf) – egyszer számít")
    shutil.rmtree(mappa / "_tmp")

    # ---- cégadatok, tulajdonosi válaszok
    p = spec["valaszok"]
    t01 = sum(t["osszterulet"] for t in tel)
    t02 = sum(t["beepitett"] for t in tel)
    cegadatok = {
        "cegnev": spec["nev"], "szekhely": spec["szekhely"], "adoszam": f"{spec['adoszam']} (fiktív)",
        "jogi_forma": spec.get("jogi_forma", "Korlátolt felelősségű társaság"), "alapitas_datuma": spec["alapitas"],
        "fo_tevekenyseg_teaor08": spec["teaor"], "orszag": "Magyarország", "targyev": 2025,
        "netto_arbevetel_mft": spec["arbevetel"], "merlegfoosszeg_mft": spec["merleg"],
        "telephelyek": [{"cim": t["cim"], "tipus": t.get("tipus", "székhely és telephely"), "osszterulet_m2": t["osszterulet"],
                         "burkolt_beepitett_terulet_m2": t["beepitett"]} for t in tel],
        "megjegyzes": "Fiktív tesztcég, kizárólag a csapat belső tesztjéhez.",
    }
    (mappa / "00_cegadatok.json").write_text(json.dumps(cegadatok, ensure_ascii=False, indent=2), encoding="utf-8")
    korr = p.get("korrupcio", (0, 0))
    ter_valasz = (f"Összesen {D.hu(t01)} m², ebből {D.hu(t02)} m² beépített vagy burkolt." if len(tel) == 1 else
                  "A telephelyek együtt " + f"{D.hu(t01)} m², ebből {D.hu(t02)} m² beépített vagy burkolt (" +
                  "; ".join(f"{t['rovid']}: {D.hu(t['osszterulet'])} / {D.hu(t['beepitett'])} m²" for t in tel) + ").")
    md = [f"# {spec['nev']} – a tulajdonos válaszai (hiánypótló kérdésekhez)", "",
          "> Ez a fájl azt szimulálja, amit a cégvezető felelne, ha az eszköz megkérdezi. A tesztelés során az eszköz kérdéseire innen kell válaszolni.",
          "> FIKTÍV TESZTADAT – BELSŐ TESZTCÉG", "",
          f"- **Van írásos környezetvédelmi szabályzatuk vagy politikájuk?** {p.get('P01_szoveg', igen_nem(p['P01']))}",
          f"- **Van tanúsított környezetirányítási rendszerük (pl. ISO 14001)?** {p.get('P02_szoveg', igen_nem(p['P02']))}",
          f"- **Van írásos munkavédelmi szabályzatuk?** {p.get('P03_szoveg', igen_nem(p['P03']))}",
          f"- **Van etikai kódexük vagy korrupcióellenes szabályzatuk?** {p.get('P04_szoveg', igen_nem(p['P04']))}",
          "- **Volt-e korrupció vagy vesztegetés miatti elítélés, illetve bírság az elmúlt években?** " +
          (p.get("korr_szoveg") or ("Nem, egyik sem (0 eset, 0 Ft)." if korr == (0, 0) else f"{korr[0]} elítélés, {D.hu(korr[1])} Ft bírság.")),
          f"- **Működtetnek visszaélés-bejelentési rendszert?** {p.get('P05_szoveg', igen_nem(p['P05']))}",
          f"- **Van beszállítói magatartási kódexük?** {p.get('P06_szoveg', igen_nem(p['P06']))}",
          f"- **Működik a telephely védett természeti terület közelében?** {p['T03_szoveg']}",
          f"- **Mekkora a telephely területe, és mennyi ebből a beépített/burkolt?** {ter_valasz}",
          "- **Vízhiányos (vízstresszes) területen működnek?** Nem.",
          "- **Jogszabály kötelezi-e Önöket légszennyezőanyag-kibocsátás jelentésére (pl. LAIR/E-PRTR)?** " + p.get("lair", "Nem."),
          f"- **Milyen fenntarthatósági lépéseket terveznek?** {p.get('terv', 'Egyelőre nincs konkrét terv.')}"]
    md += [f"- **{k}** {v}" for k, v in c.kerdesek]
    (mappa / "tulajdonosi_valaszok.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    valaszok = {"kornyezetvedelmi_szabalyzat": p["P01"], "iso14001": p["P02"], "munkavedelmi_szabalyzat": p["P03"],
                "etikai_kodex": p["P04"], "visszaeles_bejelentes": p["P05"], "beszallitoi_kodex": p["P06"],
                "korrupcios_eliteles_db": korr[0], "korrupcios_birsag_ft": korr[1], "vedett_terulet_1km": p["T03"],
                "osszterulet_m2": t01, "beepitett_terulet_m2": t02,
                "egyeb": {k: v for k, v in c.kerdesek}}
    if korr != (0, 0):
        c.eset(f"korrupciós ügy: {korr[0]} elítélés, {D.hu(korr[1])} Ft bírság (C01/C02 ≠ 0)")
    if p["T03"]:
        c.eset("védett terület 1 km-en belül (T03 igaz)")

    # ---- referencia
    kwh = TF
    e01 = c.villany_kwh / 1000
    e02 = c.napelem_kwh / 1000
    e03 = c.gaz_kwh / 1000
    e04 = c.tavho_kwh / 1000
    e05 = c.gazolaj_l * kwh["gazolaj"]["kwh"] / 1000
    e06 = c.benzin_l * kwh["benzin"]["kwh"] / 1000
    e07 = (c.lpg_l * kwh["lpg_l"]["kwh"] + c.lpg_kg * kwh["lpg_kg"]["kwh"]) / 1000
    e08 = e01 + e02 + e03 + e04 + e05 + e06 + e07
    e09 = e02 + c.villany_go_kwh / 1000
    if c.villany_go_kwh:
        c.eset("zöldáram származási garanciával: E09-ben megújuló, de a helyalapú Scope 2-t NEM csökkenti")
    e10 = e08 - e09
    g01 = (c.gaz_kwh * kwh["foldgaz"]["co2"] + c.gazolaj_l * kwh["gazolaj"]["co2"] + c.benzin_l * kwh["benzin"]["co2"]
           + c.lpg_l * kwh["lpg_l"]["co2"] + c.lpg_kg * kwh["lpg_kg"]["co2"]) / 1000
    g02 = (c.villany_kwh * kwh["villamos_halozat"]["co2"] + c.tavho_kwh * kwh["tavho"]["co2"]) / 1000
    g03 = g01 + g02
    ossz, vesz, rr, r1, dd = h
    assert c.viz_m3.denominator == 1, "V01 nem egész"
    ertek = {
        "E01": e01, "E02": e02, "E03": e03, "E04": e04, "E05": e05, "E06": e06, "E07": e07, "E08": e08, "E09": e09, "E10": e10,
        "E11": e09 / e08 * 100 if e08 else F(0), "G01": g01, "G02": g02, "G03": g03, "G04": g03 / F(str(spec["arbevetel"])),
        "T01": t01, "T02": t02, "T03": p["T03"], "V01": int(c.viz_m3),
        "H01": ossz, "H02": vesz, "H03": ossz - vesz, "H04": rr, "H05": r1, "H06": dd, "H07": rr / ossz * 100 if ossz else F(0),
        **mu, "C01": korr[0], "C02": korr[1],
        "P01": p["P01"], "P02": p["P02"], "P03": p["P03"], "P04": p["P04"], "P05": p["P05"], "P06": p["P06"],
    }
    tipus = {m["id"]: m["tipus"] for m in MEZOK["mezok"]}
    ki_ertek = {}
    for m in MEZOK["mezok"]:
        v = ertek[m["id"]]
        if tipus[m["id"]] == "logikai":
            ki_ertek[m["id"]] = bool(v)
        elif tipus[m["id"]] == "egesz":
            assert F(v).denominator == 1, (m["id"], v)
            ki_ertek[m["id"]] = int(v)
        else:
            ki_ertek[m["id"]] = float(v)
    ref = {"formatum": "MKIK-ESG-2026", "ceg": "04", "ertekek": ki_ertek, "anomaliak": sorted(c.anomaliak),
           "_tesztceg": {"id": spec["id"], "nev": spec["nev"], "mappa": mappa.name, "esetek": c.esetek, "nehezseg": spec.get("nehezseg", "normál")}}
    (ki / "referencia").mkdir(parents=True, exist_ok=True)
    (ki / "valaszok").mkdir(parents=True, exist_ok=True)
    (ki / "referencia" / f"{spec['id']}.json").write_text(json.dumps(ref, ensure_ascii=False, indent=2), encoding="utf-8")
    (ki / "valaszok" / f"{spec['id']}.json").write_text(json.dumps(valaszok, ensure_ascii=False, indent=2), encoding="utf-8")
    return ref


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ki", default=str(GYOKER / "tesztcegek"))
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--csak", help="vesszővel elválasztott azonosítók, pl. T01,T07")
    a = ap.parse_args(argv)
    ki = Path(a.ki)
    csak = set(a.csak.split(",")) if a.csak else None
    refs = []
    for spec in CEGEK:
        if csak and spec["id"] not in csak:
            continue
        import copy
        r = general_ceg(copy.deepcopy(spec), ki, a.seed)
        refs.append(r)
        t = r["_tesztceg"]
        print(f"{t['id']} {t['nev']:<36} anomáliák={','.join(r['anomaliak']) or '–'}  esetek={len(t['esetek'])}")
    if not csak:
        sorok = ["# Tesztcégek – melyik mit tesztel", "",
                 "Generálva: `tools/tesztcegek/general.py` (determinisztikus, seed " + str(a.seed) + "). Futtatás: `make tesztcegek`.", "",
                 "| Cég | Név | Nehézség | Várt anomáliák | Buktatók |", "|---|---|---|---|---|"]
        for r in refs:
            t = r["_tesztceg"]
            sorok.append(f"| {t['id']} | {t['nev']} | {t['nehezseg']} | {', '.join(r['anomaliak']) or '–'} | " + "; ".join(t["esetek"]) + " |")
        (ki / "ESETEK.md").write_text("\n".join(sorok) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
