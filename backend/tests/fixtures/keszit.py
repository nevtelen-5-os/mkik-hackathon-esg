"""Tesztadat a C-nek: a 01–03 mintacég számláinak tétellistája az ADATSZERZODES.md szerint.

    python tests/fixtures/keszit.py        (a backend mappából)

Ez NEM a termék kinyerője (az B: esg/extract). Célja, hogy a számítómotor B-től függetlenül tesztelhető
legyen, és B lássa, milyen tétellistát vár C. A szkennelt (JPG) kivonat helyett egy összesített, `szkennelt`
jelölésű tétel kerül be, amelynek mennyisége a referencia-megoldásból visszaszámolt érték (csak teszthez!).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pdfplumber

ITT = Path(__file__).resolve().parent
GYOKER = ITT.parents[2]
CSOMAG = GYOKER / "csomag" / "MKIK_ESG_versenyzoi_csomag"
CEGEK = {"01": "01_Kovaszos_Kenyer_Kft", "02": "02_Precizfem_Kft", "03": "03_Tiszaut_Trans_Kft"}

SZAM = r"-?−?\d{1,3}(?:[  .]\d{3})*(?:,\d+)?"


def hu(s: str) -> float:
    s = s.replace("−", "-").replace(" ", "").replace(" ", "")
    if re.fullmatch(r"-?\d{1,3}(\.\d{3})+", s):  # ponttal tagolt ezresek: 329.488
        s = s.replace(".", "")
    return float(s.replace(",", "."))


def iso(d: str) -> str:
    y, m, n = re.findall(r"\d+", d)[:3]
    return f"{y}-{int(m):02d}-{int(n):02d}"


def keres(minta: str, szoveg: str):
    m = re.search(minta, szoveg, re.M)
    return m


def szamla_tetel(rel: str, txt: str) -> list[dict]:
    t: dict = {"forras": {"fajl": rel, "oldal": 1}}
    m = keres(r"(?:Számla sorszáma|Számlaszám) (\S+)", txt)
    t["szamlaszam"] = m.group(1) if m else None
    m = keres(r"(?:Elszámolási|Teljesítési) időszak (\d{4}\. ?\d{2}\. ?\d{2}\.) [–-] (\d{4}\. ?\d{2}\. ?\d{2}\.)", txt)
    if m:
        t["idoszak_tol"], t["idoszak_ig"] = iso(m.group(1)), iso(m.group(2))
    m = keres(rf"Nettó összesen ({SZAM})", txt)
    if m:
        t["osszeg_ft"] = hu(m.group(1))
    m = keres(r"Helyesbített számla (\S+)", txt)
    if m:
        t["helyesbitett_szamlaszam"] = m.group(1)
    fej = " ".join(txt.splitlines()[:6]).lower()
    rel = ("foldgaz" if "földgáz" in fej else "tavho" if "távhő" in fej else "viz" if "víz" in fej
           else "villamos" if "villamos" in fej else rel)
    if "villamos" in rel:
        m = (keres(rf"Helyes mennyiség ({SZAM}) kWh", txt) or keres(rf"Elszámolt fogyasztás ({SZAM}) kWh", txt)
             or keres(rf"Fogyasztott mennyiség összesen ({SZAM}) kWh", txt))
        t.update(tipus="villamos_energia", alfajta="halozat", mennyiseg=hu(m.group(1)), egyseg="kWh")
        t["forras"]["szoveg"] = m.group(0)
        a = keres(rf"(?:Nyitó mérőállás|Mérőóra induló állása) ({SZAM}) kWh", txt)
        z = keres(rf"(?:Záró mérőállás|Mérőóra záró állása) ({SZAM}) kWh", txt)
        if a and z:
            t["meroallas_nyito"], t["meroallas_zaro"] = hu(a.group(1)), hu(z.group(1))
        if re.search(r"származási garancia|zöldáram", txt, re.I):
            t["megujulo_igazolt"] = True
            m = re.search(r"[^.\n]*\d+(?:,\d+)?\s*%-a\s+megújuló[^.\n]*", txt)
            if m:  # részleges garancia: a mondat a megjegyzésbe (a C ebből olvassa az arányt)
                t["megjegyzes"] = m.group(0).strip()
    elif "foldgaz" in rel:
        t.update(tipus="foldgaz")
        if "helyesbitett_szamlaszam" in t:
            m = keres(rf"Helyes mennyiség ({SZAM}) m³ / ({SZAM}) kWh", txt)
            if m:
                t.update(mennyiseg=hu(m.group(2)), egyseg="kWh",
                         tovabbi_mennyisegek=[{"mennyiseg": hu(m.group(1)), "egyseg": "m3"}])
            else:
                m = keres(rf"Helyes mennyiség ({SZAM}) (kWh|MJ|GJ|m³)", txt)
                t.update(mennyiseg=hu(m.group(1)), egyseg=m.group(2).replace("m³", "m3"))
            e = keres(rf"Eredetileg elszámolt ({SZAM}) m³ / ({SZAM}) kWh", txt)
            k = keres(rf"Különbözet ({SZAM}) m³ / ({SZAM}) kWh", txt)
            if e:
                t["eredeti_mennyiseg"] = hu(e.group(2))
            if k:
                t["kulonbozet"] = hu(k.group(2))
            t["forras"]["szoveg"] = m.group(0)
        else:
            m = keres(rf"Elszámolt (?:energia|hőmennyiség|energiamennyiség) ({SZAM}) (kWh|MJ|GJ)", txt)
            v = keres(rf"Elfogyasztott gázmennyiség ({SZAM}) m³", txt)
            if m:
                t.update(mennyiseg=hu(m.group(1)), egyseg=m.group(2))
                if v:
                    t["tovabbi_mennyisegek"] = [{"mennyiseg": hu(v.group(1)), "egyseg": "m3"}]
            else:  # csak m³ + hőérték
                m = v
                t.update(mennyiseg=hu(v.group(1)), egyseg="m3")
            t["forras"]["szoveg"] = m.group(0)
            h = keres(rf"(?:Elszámolási hőérték|elszámolási hőérték\)) ({SZAM}) MJ/m³", txt)
            if h:
                t["hoertek_mj_m3"] = hu(h.group(1))
            a = keres(rf"Nyitó mérőállás ({SZAM}) m³", txt)
            z = keres(rf"Záró mérőállás ({SZAM}) m³", txt)
            if a and z:
                t["meroallas_nyito"], t["meroallas_zaro"] = hu(a.group(1)), hu(z.group(1))
    elif "tavho" in rel:
        m = keres(rf"Helyes mennyiség ({SZAM}) (GJ|MJ|kWh)", txt) or keres(rf"Elszámolt hőmennyiség ({SZAM}) (GJ|MJ|kWh)", txt)
        t.update(tipus="tavho", mennyiseg=hu(m.group(1)), egyseg=m.group(2))
        t["forras"]["szoveg"] = m.group(0)
        a = keres(rf"Nyitó mérőállás ({SZAM}) (?:GJ|MJ|kWh)", txt)
        z = keres(rf"Záró mérőállás ({SZAM}) (?:GJ|MJ|kWh)", txt)
        if a and z:
            t["meroallas_nyito"], t["meroallas_zaro"] = hu(a.group(1)), hu(z.group(1))
    elif "viz" in rel:
        m = keres(rf"Helyes mennyiség ({SZAM}) m³", txt) or keres(rf"Vízfogyasztás ({SZAM}) m³", txt)
        t.update(tipus="viz", mennyiseg=hu(m.group(1)), egyseg="m3")
        t["forras"]["szoveg"] = m.group(0)
        a = keres(rf"Nyitó mérőállás ({SZAM}) m³", txt)
        z = keres(rf"Záró mérőállás ({SZAM}) m³", txt)
        if a and z:
            t["meroallas_nyito"], t["meroallas_zaro"] = hu(a.group(1)), hu(z.group(1))
    elif "pb_gaz" in rel:
        m = keres(rf"palack ({SZAM}) kg.*? ({SZAM}) db", txt)
        t.update(tipus="pb_gaz", alfajta="palack", mennyiseg=hu(m.group(2)), egyseg="db", palack_kg=hu(m.group(1)))
        t["forras"]["szoveg"] = m.group(0)
    else:
        return []
    return [t]


TRANZ = re.compile(
    rf"^(?P<d>\d{{4}}\.\d{{2}}\.\d{{2}}\.) (?P<kut>.+?) (?P<rsz>[A-Z]+-\d+) (?P<termek>.+?) "
    rf"(?P<m>\d{{1,3}}(?: \d{{3}})*,\d+) (?P<e>[^\s\d]+) (?P<ar>[\d ]+,\d+) (?P<ossz>[\d ]+)$")


def alfajta(termek: str) -> str:
    t = termek.lower()
    if "gázolaj" in t or "diesel" in t:
        return "gazolaj"
    if "benzin" in t:
        return "benzin"
    if "lpg" in t or "autógáz" in t:
        return "lpg"
    return "nem_uzemanyag"


def kivonat_tetelek(rel: str, pdf) -> list[dict]:
    out = []
    for i, oldal in enumerate(pdf.pages, start=1):
        for sor in (oldal.extract_text() or "").splitlines():
            m = TRANZ.match(sor.strip())
            if not m:
                continue
            egys = {"l": "l", "db": "db"}.get(m.group("e"), "db")
            out.append({
                "tipus": "uzemanyag", "alfajta": alfajta(m.group("termek")), "termek": m.group("termek"),
                "mennyiseg": hu(m.group("m")), "egyseg": egys, "datum": iso(m.group("d")),
                "idoszak_tol": iso(m.group("d")), "idoszak_ig": iso(m.group("d")),
                "rendszam": m.group("rsz"), "osszeg_ft": hu(m.group("ossz")),
                "forras": {"fajl": rel, "oldal": i, "szoveg": sor.strip()},
            })
    return out


def ceg_tetelek(ceg: str) -> list[dict]:
    mappa = CSOMAG / "mintacegek" / CEGEK[ceg]
    out: list[dict] = []
    for p in sorted(mappa.rglob("*.pdf")):
        rel = p.relative_to(mappa).as_posix()
        with pdfplumber.open(p) as pdf:
            if "uzemanyag" in rel:
                out += kivonat_tetelek(rel, pdf)
            else:
                out += szamla_tetel(rel, "\n".join(pg.extract_text() or "" for pg in pdf.pages))
    # szkennelt kivonat(ok): összesített tétel a referenciából visszaszámolva (CSAK teszthez)
    kepek = sorted(mappa.rglob("*.jpg"))
    if kepek:
        ref = json.loads(next((CSOMAG / "fejlesztesi_referencia").glob(f"{ceg}_*.json")).read_text(encoding="utf-8"))
        for fajta, mezo, kwh_l in (("gazolaj", "E05", 10.0), ("benzin", "E06", 9.1)):
            ismert = sum(t["mennyiseg"] for t in out if t["tipus"] == "uzemanyag" and t.get("alfajta") == fajta)
            hiany = ref["ertekek"][mezo] * 1000 / kwh_l - ismert
            if abs(hiany) > 1e-6:
                rel = kepek[0].relative_to(mappa).as_posix()
                ho = re.search(r"(\d{4})-(\d{2})", rel)
                tol = f"{ho.group(1)}-{ho.group(2)}-01" if ho else None
                out.append({"tipus": "uzemanyag", "alfajta": fajta, "termek": fajta, "mennyiseg": hiany,
                            "egyseg": "l", "idoszak_tol": tol, "idoszak_ig": tol, "datum": tol,
                            "szkennelt": True, "ocr_bizonyossag": 0.9,
                            "megjegyzes": "TESZT: a szkennelt kivonat összesítése (referenciából)",
                            "forras": {"fajl": rel, "oldal": 1}})
        # egy nem üzemanyag tétel is jelölje, hogy a szkennelt kivonaton is lehet ilyen (anomália-teszt)
    return out


if __name__ == "__main__":
    for ceg in (sys.argv[1:] or CEGEK):
        tet = ceg_tetelek(ceg)
        (ITT / f"tetelek_{ceg}.json").write_text(json.dumps(tet, ensure_ascii=False, indent=1), encoding="utf-8")
        print(ceg, len(tet), "tétel")
