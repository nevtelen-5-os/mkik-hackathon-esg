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
                              "mertekegyseg": "fő",
                              "keplet": k.reszletek["M01"].keplet if "M01" in k.reszletek else ""}]
    return [{"kod": kod, "cim": VSME_CIMEK[kod], "mezok": szakaszok[kod]} for kod in VSME_CIMEK]


# ---------------------------------------------------------------- nyomtatható HTML (PDF a böngészőből / headless Chrome)

def _fmt(ertek, mezo: dict | None = None) -> str:
    if ertek is None:
        return "–"
    if isinstance(ertek, bool):
        return "igen" if ertek else "nem"
    if isinstance(ertek, (int, float)):
        tiz = (mezo or {}).get("tizedes")
        if isinstance(ertek, float) and tiz is not None:
            s = f"{ertek:,.{tiz}f}"
        elif isinstance(ertek, float):
            s = f"{ertek:,.6g}" if abs(ertek) < 1e15 else str(ertek)
        else:
            s = f"{ertek:,}"
        return s.replace(",", " ").replace(".", ",")
    return str(ertek)


def _forras_szoveg(f) -> str:
    s = f.fajl
    if f.lap:
        s += f" [{f.lap}]"
    if f.oldal:
        s += f", {f.oldal}. old."
    if f.sor:
        s += f", {f.sor}. sor"
    return s


def _forrasok_tomor(forrasok) -> list[str]:
    """Azonos fájl+lap sorai egy bejegyzésben: 'hr/x.xlsx [Munkavállalók], sor: 4, 5, 7 (3)'."""
    csop: dict[tuple, list] = {}
    for f in forrasok:
        if f.sor and not f.oldal:
            csop.setdefault((f.fajl, f.lap), []).append(f.sor)
        else:
            csop.setdefault((_forras_szoveg(f),), [])
    out = []
    for kulcs, sorok in csop.items():
        if len(kulcs) == 1:
            out.append(kulcs[0])
            continue
        fajl, lap = kulcs
        sorok = sorted(set(sorok))
        lista = ", ".join(map(str, sorok[:12])) + (", …" if len(sorok) > 12 else "")
        out.append(f"{fajl}{f' [{lap}]' if lap else ''}, sor: {lista} ({len(sorok)})")
    return out


def html_jelentes(k: Kimenet, cegadatok: dict, fajlok: list | None = None,
                  figyelmeztetesek: list[str] | None = None) -> str:
    """Önálló HTML: VSME B1–B11 + beszállítói kérdőív + anomáliák + források. Nyomtatható PDF-be."""
    from html import escape as e

    from .katalogus import anomalia_kodok

    kat = mezok()
    cegnev = cegadatok.get("cegnev") or f"Cég {k.ceg}"
    r = []
    r.append(f"<!doctype html><html lang=\"hu\"><head><meta charset=\"utf-8\">"
             f"<title>ESG-jelentés 2025 – {e(cegnev)}</title><style>"
             "body{font:10pt/1.35 -apple-system,Segoe UI,Helvetica,Arial,sans-serif;color:#111;margin:18mm 14mm}"
             "h1{font-size:16pt;margin:0 0 2mm}h2{font-size:12pt;margin:7mm 0 2mm;border-bottom:1px solid #999}"
             "table{border-collapse:collapse;width:100%;margin-bottom:3mm}"
             "th,td{border:1px solid #ccc;padding:1.2mm 2mm;vertical-align:top;text-align:left}"
             "th{background:#f0f0f0}td.sz{text-align:right;white-space:nowrap}"
             ".kis{font-size:8pt;color:#444}.meta{color:#444}"
             "h2{break-after:avoid}tr{break-inside:avoid}</style></head><body>")
    r.append(f"<h1>VSME alapmodul (B1–B11) – {e(cegnev)}</h1>")
    r.append(f"<p class=\"meta\">Tárgyév: 2025 · Cégazonosító: {e(k.ceg)} · Formátum: {e(k.formatum)}</p>")

    for sz in vsme_jelentes(k, cegadatok):
        r.append(f"<h2>{e(sz['kod'])} – {e(sz['cim'])}</h2>")
        if not sz["mezok"]:
            r.append("<p class=\"kis\">Nem releváns / nincs adat.</p>")
            continue
        r.append("<table><tr><th>Mező</th><th>Megnevezés</th><th>Érték</th><th>Egység</th>"
                 "<th>Képlet és forrás</th></tr>")
        for m in sz["mezok"]:
            mid = m["id"]
            reszl = k.reszletek.get(mid)
            forr = ""
            if reszl:
                fl = _forrasok_tomor(reszl.forrasok)
                forr = "<br>".join(e(x) for x in fl[:8]) + (f"<br>(+{len(fl) - 8})" if len(fl) > 8 else "")
                if reszl.megjegyzes:
                    forr += f"<br><b>{e(reszl.megjegyzes)}</b>"
            kep = e(m.get("keplet") or "")
            r.append(f"<tr><td>{e(mid if mid in kat else '')}</td><td>{e(m['megnevezes'])}</td>"
                     f"<td class=\"sz\">{e(_fmt(m['ertek'], kat.get(mid)))}</td>"
                     f"<td>{e(m.get('mertekegyseg') or '')}</td>"
                     f"<td class=\"kis\">{kep}{'<br>' if kep and forr else ''}{forr}</td></tr>")
        r.append("</table>")

    r.append("<h2>Anomáliák</h2>")
    if k.anomaliak:
        ak = anomalia_kodok()
        r.append("<table><tr><th>Kód</th><th>Jelentés</th></tr>")
        r += [f"<tr><td>{e(a)}</td><td>{e(ak.get(a, ''))}</td></tr>" for a in k.anomaliak]
        r.append("</table>")
    else:
        r.append("<p>Nincs.</p>")
    if k.kerdesek:
        r.append("<h2>Megválaszolatlan kérdések</h2><ul>")
        r += [f"<li>{e(q.kerdes)}</li>" for q in k.kerdesek]
        r.append("</ul>")

    r.append("<h2>Beszállítói ESG-kérdőív</h2>"
             "<table><tr><th>#</th><th>Terület</th><th>Kérdés</th><th>Válasz</th><th>Mező</th></tr>")
    for q in kerdoiv_valaszok(k):
        mez = kat.get(q["mezo"]) if q["mezo"] else None
        val = _fmt(q["valasz"], mez)
        if mez and q["valasz"] is not None and not isinstance(q["valasz"], bool):
            val += f" {mez['mertekegyseg']}"
        r.append(f"<tr><td>{e(q['id'])}</td><td>{e(q.get('terulet', ''))}</td><td>{e(q['kerdes'])}</td>"
                 f"<td class=\"sz\">{e(val)}</td><td>{e(q['mezo'] or '')}</td></tr>")
    r.append("</table>")
    r += _javaslat_html(k, cegadatok)

    if fajlok:
        r.append("<h2>Feldolgozott dokumentumok</h2><table><tr><th>Fájl</th><th>Formátum</th><th>Állapot</th></tr>")
        for f in fajlok:
            all_ = "hiba: " + f.hiba if f.hiba else ("OCR" if f.szkennelt else ("feldolgozva" if f.feldolgozva else "kihagyva"))
            r.append(f"<tr><td>{e(f.fajl)}</td><td>{e(f.formatum)}</td><td>{e(all_)}</td></tr>")
        r.append("</table>")
    if figyelmeztetesek:
        r.append("<h2>Figyelmeztetések</h2><ul>" + "".join(f"<li>{e(w)}</li>" for w in figyelmeztetesek) + "</ul>")
    r.append("</body></html>")
    return "\n".join(r)


def _javaslat_html(k: Kimenet, cegadatok: dict) -> list[str]:
    """„Fejlesztési javaslatok és támogatások” szakasz (esg/bonusz); hiba esetén kimarad."""
    from html import escape as e
    try:
        from .bonusz.javaslatok import jelentes_sorok
        js = jelentes_sorok(k, cegadatok)
    except Exception:  # noqa: BLE001 – a bónusz nem ronthatja el a jelentést
        return []
    if not js["javaslatok"]:
        return []
    br = lambda x: "<br>".join(e(s) for s in x.split("\n"))  # noqa: E731
    r = ["<h2>Fejlesztési javaslatok és támogatások</h2>", f"<p class=\"meta\">{e(js['cegmeret'])}</p>",
         "<table><tr><th>Javaslat</th><th>Kiváltó adat</th><th>Becsült hatás</th><th>Támogatás</th></tr>"]
    r += [f"<tr><td>{e(a)}</td><td class=\"kis\">{br(b)}</td><td class=\"kis\">{br(c)}</td><td class=\"kis\">{br(d)}</td></tr>"
          for a, b, c, d in js["javaslatok"]]
    r.append("</table><table><tr><th>Támogatás</th><th>Kiíró</th><th>Forrás</th><th>Állapot</th></tr>")
    r += [f"<tr><td>{e(a)}</td><td class=\"kis\">{e(b)}</td><td class=\"kis\"><a href=\"{e(c)}\">{e(c)}</a></td>"
          f"<td class=\"kis\">{e(d)}</td></tr>" for a, b, c, d in js["tamogatasok"]]
    r.append("</table>")
    return r
