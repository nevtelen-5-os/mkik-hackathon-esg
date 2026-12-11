#!/usr/bin/env python3
"""Kimenet feltöltése a hackx.hu csapatfelületére és az eredmény kiírása.

Csak standard library. A csapat belépőkódja a HACKX_KOD környezeti változóból
vagy a repó gyökerében lévő .env fájlból jön (HACKX_KOD=XXXXX-XXXXX).

Használat:
    python tools/feltolt.py kimenet_01.json [kimenet_02.csv ...]   # feltölt + eredmény
    python tools/feltolt.py --lista                                 # korábbi feltöltések
    python tools/feltolt.py --reszletek 6                           # egy feltöltés részletei (?b=6)
    python tools/feltolt.py --json ...                              # gépi (JSON) kimenet
    python tools/feltolt.py --vegleges kimenet_04.json              # CSAK így tölthető fel a 04!
                                                                    # (formátum-ellenőrzés + begépelt megerősítés)

Kilépési kód: 0 = minden feltöltés elfogadva, 1 = elutasított feltöltés
(formátumhiba stb.), 2 = használati/belépési/hálózati hiba, 3 = 04-es cég
--vegleges nélkül, helyi formátumhiba vagy hiányzó megerősítés (nem töltött fel semmit).
"""
import argparse
import http.cookiejar
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from html.parser import HTMLParser

BASE = "https://hackx.hu/"
URL = BASE + "csapat.php"
VARAKOZAS = 6.0  # a szerver min. 5 mp-et kér két feltöltés között
REJTETT_CEG = "04"
MINTACEGEK = {"01", "02", "03"}  # ezek --vegleges nélkül is feltölthetők
REPO_GYOKER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# --------------------------------------------------------------------------- HTML

class _Elem:
    __slots__ = ("tag", "attrs", "children", "parent")

    def __init__(self, tag, attrs, parent):
        self.tag = tag
        self.attrs = dict(attrs)
        self.children = []
        self.parent = parent

    @property
    def cls(self):
        return (self.attrs.get("class") or "").split()

    def text(self):
        out = []
        for c in self.children:
            out.append(c if isinstance(c, str) else c.text())
        return re.sub(r"\s+", " ", "".join(out)).strip()

    def iter(self, tag=None):
        for c in self.children:
            if isinstance(c, _Elem):
                if tag is None or c.tag == tag:
                    yield c
                yield from c.iter(tag)

    def find(self, tag, cls=None):
        for e in self.iter(tag):
            if cls is None or cls in e.cls:
                return e
        return None


_VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link",
         "meta", "source", "track", "wbr"}


class _Fa(HTMLParser):
    """Minimális DOM-fa (a hackx.hu HTML-je jól formált)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = _Elem("#root", [], None)
        self.cur = self.root

    def handle_starttag(self, tag, attrs):
        e = _Elem(tag, attrs, self.cur)
        self.cur.children.append(e)
        if tag not in _VOID:
            self.cur = e

    def handle_startendtag(self, tag, attrs):
        self.cur.children.append(_Elem(tag, attrs, self.cur))

    def handle_endtag(self, tag):
        if tag in _VOID:
            return
        e = self.cur
        while e is not None and e.tag != tag:
            e = e.parent
        if e is not None and e.parent is not None:
            self.cur = e.parent

    def handle_data(self, data):
        self.cur.children.append(data)


def _fa(html):
    p = _Fa()
    p.feed(html)
    p.close()
    return p.root


def _tabla(t):
    """Táblázat -> (fejléc, sorok); sor = {"cellak": [...], "class": ..., "link": ...}"""
    fejlec, sorok = [], []
    for tr in t.iter("tr"):
        ths = [c for c in tr.children if isinstance(c, _Elem) and c.tag == "th"]
        tds = [c for c in tr.children if isinstance(c, _Elem) and c.tag == "td"]
        if ths and not tds:
            fejlec = [c.text() for c in ths]
            continue
        a = tr.find("a")
        sorok.append({
            "cellak": [c.text() for c in tds],
            "elemek": tds,
            "class": tr.attrs.get("class") or "",
            "link": a.attrs.get("href") if a is not None else None,
        })
    return fejlec, sorok


def _szam(s):
    """'30 / 30' -> (30.0, 30.0); '54/54' -> ..."""
    m = re.search(r"(-?[\d\s.,]+?)\s*/\s*(-?[\d\s.,]+)", s or "")
    if not m:
        return None, None

    def f(x):
        x = x.replace(" ", "").replace(" ", "").replace(",", ".")
        try:
            v = float(x)
            return int(v) if v.is_integer() else v
        except ValueError:
            return None
    return f(m.group(1)), f(m.group(2))


def elemez(html):
    """A csapat.php oldal teljes elemzése."""
    root = _fa(html)
    main = root.find("main") or root
    out = {"uzenetek": [], "hibak": [], "reszletek": None, "feltoltesek": [], "belepve": False}

    form = None
    for f in root.iter("form"):
        if f.find("input") is not None and any(
                i.attrs.get("name") == "fajl" for i in f.iter("input")):
            form = f
    out["belepve"] = form is not None
    csrf = None
    for i in root.iter("input"):
        if i.attrs.get("name") == "csrf":
            csrf = i.attrs.get("value")
    out["_csrf"] = csrf
    if form is not None:
        m = form.find("p", "muted")
        if m is not None:
            out["most_feltoltheto"] = m.text()

    # flash üzenetek: <div class="flash ok|hiba">; "hiba" lehet csak figyelmeztetés is
    # (pl. hiányzó mező), elutasításkor a hibák a <div class="card errlist"><ul><li> listában
    for e in main.iter():
        if "flash" in e.cls:
            tipus = [c for c in e.cls if c != "flash"] or ["info"]
            out["uzenetek"].append({"tipus": " ".join(tipus), "szoveg": e.text()})
        elif "errlist" in e.cls:
            out["hibak"].extend(li.text() for li in e.iter("li"))
            if not e.find("li"):
                out["hibak"].append(e.text())

    # részletek blokk: h2 "Feltöltés részletei – ..." + grid kártyák + mezőtábla
    h2k = [e for e in main.children if isinstance(e, _Elem)]
    reszl = None
    for i, e in enumerate(h2k):
        if e.tag == "h2" and "részlet" in e.text().lower():
            reszl = {"cim": e.text(), "kartyak": {}, "mezok": [], "egyeb": []}
            m = re.search(r"–\s*(.*?)\s*\((\d+)\)\s*,\s*([\d\-: ]+)$", e.text())
            if m:
                reszl["ceg_nev"], reszl["ceg"], reszl["ido"] = m.group(1), m.group(2), m.group(3).strip()
            for f in h2k[i + 1:]:
                if f.tag == "h2":
                    break
                if f.tag == "div" and any(c.startswith("grid") for c in f.cls):
                    for card in f.iter("div"):
                        h3 = card.find("h3")
                        ps = [c for c in card.children if isinstance(c, _Elem) and c.tag == "p"]
                        if h3 is not None and ps:
                            reszl["kartyak"][h3.text()] = ps[0].text()
                            for extra in ps[1:]:  # pl. "Hiányzik: KOD1, KOD2" / "Nem várt: KOD"
                                t = extra.text()
                                if ":" in t:
                                    kk, vv = t.split(":", 1)
                                    reszl.setdefault("anomalia_megjegyzes", {})[kk.strip()] = [
                                        x.strip() for x in vv.split(",") if x.strip()]
                                else:
                                    reszl["egyeb"].append({"tag": "p", "szoveg": t})
                elif f.tag == "table":
                    fej, sorok = _tabla(f)
                    for s in sorok:
                        c = s["cellak"]
                        rec = dict(zip(fej, c)) if len(fej) == len(c) else {"cellak": c}
                        rec["_class"] = s["class"]
                        if len(c) >= 7:
                            ered = s["elemek"][6]
                            span = ered.find("span")
                            jo = span is not None and "good" in span.cls
                            sm = ered.find("small")
                            rec = {
                                "mezo": c[0], "nev": c[1], "egyseg": c[2],
                                "pontossag": c[3], "helyes": c[4], "bekuldott": c[5],
                                "eredmeny": span.text() if span is not None else c[6],
                                "suly": sm.text() if sm is not None else "",
                                "egyezik": jo,
                                "sor_class": s["class"],
                            }
                        reszl["mezok"].append(rec)
                else:
                    t = f.text()
                    if t:
                        reszl["egyeb"].append({"tag": f.tag, "class": f.attrs.get("class") or "",
                                               "szoveg": t})
            out["reszletek"] = reszl
            break

    # Feltöltéseitek táblázat
    for i, e in enumerate(h2k):
        if e.tag == "h2" and "feltöltéseitek" in e.text().lower():
            for f in h2k[i + 1:]:
                if f.tag == "table":
                    fej, sorok = _tabla(f)
                    for s in sorok:
                        c = s["cellak"]
                        if len(c) < 4:
                            continue
                        pont, maxp = _szam(c[3])
                        m = re.search(r"\((\d+)\s*/\s*(\d+)\s*mező\)", c[3])
                        b = None
                        if s["link"]:
                            q = urllib.parse.parse_qs(urllib.parse.urlparse(s["link"]).query)
                            b = (q.get("b") or [None])[0]
                        out["feltoltesek"].append({
                            "ido": c[0], "ceg": c[1].split(" ")[0], "ceg_teljes": c[1],
                            "fajl": c[2], "eredmeny": c[3],
                            "pont": pont, "max_pont": maxp,
                            "mezo_egyezik": int(m.group(1)) if m else None,
                            "mezo_osszes": int(m.group(2)) if m else None,
                            "id": b, "link": s["link"],
                        })
                    break
            break
    return out


def osszegez(oldal):
    """A részletek blokkból tömör eredmény."""
    r = oldal.get("reszletek")
    if not r:
        return None
    k = r["kartyak"]

    def kartya(kulcsszo):
        for kk, v in k.items():
            if kulcsszo in kk.lower():
                return v
        return None
    pont, maxp = _szam(kartya("pont"))
    me, mo = _szam(kartya("mező"))
    ae, ao = _szam(kartya("anomáli"))
    elteresek = [m for m in r["mezok"] if "mezo" in m and not m["egyezik"]]
    am = r.get("anomalia_megjegyzes", {})
    return {
        "ceg": r.get("ceg"), "ceg_nev": r.get("ceg_nev"), "ido": r.get("ido"),
        "pont": pont, "max_pont": maxp,
        "mezo_egyezik": me, "mezo_osszes": mo,
        "anomalia_talalt": ae, "anomalia_osszes": ao,
        "anomalia_hianyzik": am.get("Hiányzik", []),
        "anomalia_nem_vart": am.get("Nem várt", []),
        "anomalia_megjegyzes": am,
        "figyelmeztetesek": [x["szoveg"] for x in r["egyeb"]],
        "kartyak": k,
        "elteresek": elteresek,
        "egyeb": r["egyeb"],
        "mezok": r["mezok"],
    }


# --------------------------------------------------------------------------- HTTP

class Kliens:
    def __init__(self, kod):
        self.kod = kod
        self.cj = http.cookiejar.CookieJar()
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.cj))
        self.op.addheaders = [("User-Agent", "mkik-esg-feltolt/1.0 (python-urllib)")]
        self.csrf = None

    def _get(self, url):
        with self.op.open(url, timeout=60) as r:
            return r.geturl(), r.read().decode("utf-8", "replace")

    def _post(self, url, data, ctype):
        req = urllib.request.Request(url, data=data, headers={"Content-Type": ctype})
        with self.op.open(req, timeout=120) as r:
            return r.geturl(), r.read().decode("utf-8", "replace")

    def belep(self):
        _, html = self._get(URL)
        o = elemez(html)
        if o["belepve"]:
            self.csrf = o["_csrf"]
            return o
        if not o["_csrf"]:
            raise RuntimeError("nem található csrf token a belépő oldalon")
        data = urllib.parse.urlencode({"csrf": o["_csrf"], "kod": self.kod}).encode()
        _, html = self._post(URL, data, "application/x-www-form-urlencoded")
        o = elemez(html)
        if not o["belepve"]:
            msg = "; ".join(u["szoveg"] for u in o["uzenetek"]) or "ismeretlen ok"
            raise RuntimeError("sikertelen belépés: " + msg)
        self.csrf = o["_csrf"]
        return o

    def oldal(self, b=None):
        url = URL + ("?b=" + urllib.parse.quote(str(b)) if b is not None else "")
        u, html = self._get(url)
        o = elemez(html)
        if o["_csrf"]:
            self.csrf = o["_csrf"]
        return u, html, o

    def feltolt(self, utvonal):
        with open(utvonal, "rb") as f:
            tartalom = f.read()
        nev = os.path.basename(utvonal)
        ctype = "text/csv" if nev.lower().endswith(".csv") else "application/json"
        hatar = "----mkik" + uuid.uuid4().hex
        fej = (
            f"--{hatar}\r\nContent-Disposition: form-data; name=\"csrf\"\r\n\r\n{self.csrf}\r\n"
            f"--{hatar}\r\nContent-Disposition: form-data; name=\"fajl\"; filename=\"{nev}\"\r\n"
            f"Content-Type: {ctype}\r\n\r\n"
        ).encode("utf-8")
        body = fej + tartalom + f"\r\n--{hatar}--\r\n".encode()
        u, html = self._post(URL, body, "multipart/form-data; boundary=" + hatar)
        o = elemez(html)
        if o["_csrf"]:
            self.csrf = o["_csrf"]
        q = urllib.parse.parse_qs(urllib.parse.urlparse(u).query)
        o["id"] = (q.get("b") or [None])[0]
        return u, html, o


# --------------------------------------------------------------------------- helyi ellenőrzés

def ceg_a_fajlbol(utvonal):
    """A "ceg" mező kiolvasása (JSON vagy CSV). None, ha nem állapítható meg."""
    with open(utvonal, "rb") as f:
        raw = f.read()
    try:
        s = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None
    if utvonal.lower().endswith(".csv") or not s.lstrip().startswith("{"):
        for line in s.splitlines():
            m = re.match(r"\s*#\s*ceg\s*[;,]\s*\"?([^\";,\s]*)", line, re.I)
            if m:
                return _ceg_norm(m.group(1))
        return None
    try:
        d = json.loads(s)
    except ValueError:
        return None
    c = d.get("ceg") if isinstance(d, dict) else None
    return _ceg_norm(c)


def _ceg_norm(c):
    if c is None:
        return None
    c = str(c).strip()
    return c.zfill(2) if c.isdigit() else c


def kod_betolt():
    kod = os.environ.get("HACKX_KOD", "").strip()
    if kod:
        return kod
    for hely in (os.path.join(REPO_GYOKER, ".env"), os.path.join(os.getcwd(), ".env")):
        try:
            with open(hely, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line.startswith("export "):
                        line = line[7:]
                    if line.startswith("HACKX_KOD="):
                        v = line.split("=", 1)[1].strip().strip("'\"")
                        if v:
                            return v
        except OSError:
            pass
    return None


# --------------------------------------------------------------------------- 04: ellenőrzés + megerősítés

ELLENORZO = os.path.join(REPO_GYOKER, "csomag", "MKIK_ESG_versenyzoi_csomag", "kimeneti_formatum", "ellenorzo.py")
MEGEROSITES = "04 VEGLEGES"


def vegleges_ellenoriz(utvonal):
    """Helyi formátum-ellenőrzés (ellenorzo.py) + összefoglaló + begépelt megerősítés a terminálról.
    Visszaad: None ha mehet, különben hibaüzenet."""
    import hashlib
    import subprocess
    if os.path.isfile(ELLENORZO):
        r = subprocess.run([sys.executable, "-I", ELLENORZO, os.path.abspath(utvonal)],
                           capture_output=True, text=True)
        if r.returncode != 0:
            return "az ellenorzo.py elutasítja a fájlt:\n" + (r.stdout + r.stderr).strip()
    else:
        print(f"figyelem: nincs ellenorzo.py ({ELLENORZO}), formátum-ellenőrzés kihagyva", file=sys.stderr)
    with open(utvonal, "rb") as f:
        raw = f.read()
    try:
        d = json.loads(raw.decode("utf-8-sig"))
        ert, anom = d.get("ertekek", {}), d.get("anomaliak", [])
        info = f"{len(ert)} mező, anomáliák: {', '.join(anom) or '-'}"
    except ValueError:
        info = "CSV"
    if not sys.stdin.isatty():
        return "a végleges feltöltéshez interaktív terminál kell (begépelt megerősítés)"
    sys.stderr.write(
        f"\n!!! VÉGLEGES FELTÖLTÉS – rejtett cég (az UTOLSÓ feltöltés számít)\n"
        f"    fájl:   {os.path.abspath(utvonal)}\n"
        f"    módosítva: {time.strftime('%H:%M:%S', time.localtime(os.path.getmtime(utvonal)))}"
        f"   sha256: {hashlib.sha256(raw).hexdigest()[:16]}\n"
        f"    {info}\n"
        f"Gépeld be pontosan: {MEGEROSITES}\n> ")
    sys.stderr.flush()
    try:
        valasz = sys.stdin.readline().strip()
    except (OSError, KeyboardInterrupt):
        valasz = ""
    if valasz != MEGEROSITES:
        return "nincs megerősítés – nem töltöttem fel semmit"
    return None


# --------------------------------------------------------------------------- kiírás

def _p(*a):
    print(*a, file=sys.stdout)


def kiir_lista(lista):
    if not lista:
        _p("Még nincs feltöltés.")
        return
    _p(f"{'id':>4}  {'idő':19}  {'cég':3}  {'pont':>9}  {'mezők':>7}  fájl")
    for f in lista:
        pont = f"{f['pont']}/{f['max_pont']}" if f["pont"] is not None else "-"
        mez = f"{f['mezo_egyezik']}/{f['mezo_osszes']}" if f["mezo_egyezik"] is not None else "-"
        _p(f"{f['id'] or '-':>4}  {f['ido']:19}  {f['ceg']:3}  {pont:>9}  {mez:>7}  {f['fajl']}"
           + ("" if f["pont"] is not None else f"  [{f['eredmeny']}]"))


def kiir_eredmeny(e, reszletes=False):
    _p(f"== {e['fajl']}")
    for u in e.get("uzenetek", []):
        _p(f"   [{u['tipus']}] {u['szoveg']}")
    for t in e.get("hibak", []):
        _p(f"      - {t}")
    o = e.get("eredmeny")
    if not o:
        if not e.get("elfogadva"):
            _p("   ELUTASÍTVA (nincs pontszám)")
        return
    _p(f"   cég {o['ceg']} ({o['ceg_nev']}), {o['ido']}, id={e.get('id')}")
    _p(f"   pont: {o['pont']} / {o['max_pont']}   mezők: {o['mezo_egyezik']} / {o['mezo_osszes']}"
       f"   anomáliák: {o['anomalia_talalt']} / {o['anomalia_osszes']}")
    if not e.get("uzenetek"):
        for t in o["figyelmeztetesek"]:
            _p(f"   [figyelmeztetés] {t}")
    if o["anomalia_hianyzik"] or o["anomalia_nem_vart"]:
        _p(f"   anomália hiányzik: {', '.join(o['anomalia_hianyzik']) or '-'}   "
           f"nem várt: {', '.join(o['anomalia_nem_vart']) or '-'}")
    if o["elteresek"]:
        _p(f"   eltérések ({len(o['elteresek'])}):")
        for m in o["elteresek"]:
            _p(f"     {m['mezo']:4} helyes={m['helyes']:>12}  beküldött={m['bekuldott']:>12}  "
               f"{m['eredmeny']} {m['suly']}  ({m['nev']}, {m['pontossag']})")
    elif o["mezok"]:
        _p("   minden mező egyezik")
    if reszletes:
        for m in o["mezok"]:
            if "mezo" in m:
                _p(f"     {m['mezo']:4} {m['helyes']:>12} {m['bekuldott']:>12}  {m['eredmeny']} {m['suly']}")


# --------------------------------------------------------------------------- main

def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Kimenet feltöltése a hackx.hu csapatfelületére (01–03 korlátlan; 04 csak --vegleges).")
    ap.add_argument("fajlok", nargs="*", help="JSON/CSV kimeneti fájl(ok)")
    ap.add_argument("--lista", action="store_true", help="csak a feltöltések táblázata")
    ap.add_argument("--reszletek", metavar="ID", help="egy korábbi feltöltés részletei (?b=ID)")
    ap.add_argument("--json", action="store_true", help="gépi (JSON) kimenet a stdout-ra")
    ap.add_argument("-v", "--minden-mezo", action="store_true", help="szöveges módban az összes mezősor")
    ap.add_argument("--vegleges", action="store_true",
                    help="a rejtett 04-es cég feltöltésének engedélyezése (AZ UTOLSÓ SZÁMÍT!)")
    ap.add_argument("--html", metavar="KONYVTAR", help="a kapott nyers HTML mentése ide (hibakereséshez)")
    a = ap.parse_args(argv)

    if not a.fajlok and not a.lista and not a.reszletek:
        ap.print_usage(sys.stderr)
        return 2

    def hiba(msg, kod=2):
        if a.json:
            print(json.dumps({"ok": False, "hiba": msg}, ensure_ascii=False, indent=2))
        else:
            print("HIBA: " + msg, file=sys.stderr)
        return kod

    # helyi előellenőrzés: létezik-e, melyik cég, 04-es védelem
    cegek = {}
    for p in a.fajlok:
        if not os.path.isfile(p):
            return hiba(f"nincs ilyen fájl: {p}")
        c = ceg_a_fajlbol(p)
        cegek[p] = c
        if c not in MINTACEGEK and not a.vegleges:
            if c == REJTETT_CEG:
                return hiba(f"{p}: ez a rejtett 04-es cég! Az utolsó feltöltés számít, ezért csak "
                            "--vegleges kapcsolóval töltöm fel.", 3)
            return hiba(f"{p}: a \"ceg\" mező ({c!r}) nem 01/02/03 – biztonsági okból nem töltöm fel "
                        "(ha tényleg ez kell: --vegleges)", 3)
        if c in MINTACEGEK and a.vegleges:
            print(f"figyelem: --vegleges megadva, de {p} cége {c}", file=sys.stderr)
    if a.vegleges and len(a.fajlok) != 1:
        return hiba("--vegleges csak pontosan egy fájllal használható", 2)

    for p in a.fajlok:
        if cegek[p] not in MINTACEGEK:
            h = vegleges_ellenoriz(p)
            if h:
                return hiba(h, 3)

    kod = kod_betolt()
    if not kod:
        return hiba("nincs belépőkód: állítsd be a HACKX_KOD környezeti változót vagy a .env fájlt "
                    "(HACKX_KOD=XXXXX-XXXXX)")

    k = Kliens(kod)
    try:
        belepes = k.belep()
    except (RuntimeError, urllib.error.URLError, OSError) as ex:
        return hiba(str(ex))

    def ment(nev, html):
        if a.html:
            os.makedirs(a.html, exist_ok=True)
            with open(os.path.join(a.html, nev), "w", encoding="utf-8") as f:
                f.write(html)

    eredmenyek, kilepes = [], 0
    try:
        for i, p in enumerate(a.fajlok):
            if i > 0:
                time.sleep(VARAKOZAS)
            if cegek[p] == REJTETT_CEG:
                print(f"!!! VÉGLEGES feltöltés a 04-es cégre: {p}", file=sys.stderr)
            u, html, o = k.feltolt(p)
            # ha a szerver a túl gyakori feltöltést kifogásolja: várunk és egyszer újrapróbáljuk
            if not o["reszletek"] and any(re.search(r"másodperc|várj|túl gyakr", m["szoveg"], re.I)
                                          for m in o["uzenetek"]):
                time.sleep(VARAKOZAS)
                u, html, o = k.feltolt(p)
            ment(f"feltoltes_{i + 1}.html", html)
            ossz = osszegez(o)
            # elfogadva = van "flash ok" és a válasz a friss feltöltés részleteit mutatja (?b=ID);
            # elutasításkor nincs részlet, a hibák az errlist-ben vannak, és a táblába sem kerül be
            ok_uzenet = any("ok" in m["tipus"].split() for m in o["uzenetek"])
            elfogadva = ossz is not None and ok_uzenet and not o["hibak"]
            e = {
                "fajl": p, "ceg_fajlban": cegek[p], "elfogadva": elfogadva,
                "id": o.get("id") if elfogadva else None,
                "uzenetek": o["uzenetek"], "hibak": o["hibak"],
                "eredmeny": ossz if elfogadva else None,
            }
            if not elfogadva:
                kilepes = 1
            eredmenyek.append(e)
        lista = None
        if a.lista or (not a.fajlok and not a.reszletek):
            _, html, o = k.oldal()
            ment("lista.html", html)
            lista = o["feltoltesek"]
        reszl = None
        if a.reszletek:
            _, html, o = k.oldal(a.reszletek)
            ment(f"reszletek_{a.reszletek}.html", html)
            reszl = osszegez(o)
            if reszl is None:
                return hiba(f"nincs ilyen feltöltés: {a.reszletek}")
    except (urllib.error.URLError, OSError) as ex:
        return hiba(f"hálózati hiba: {ex}")

    if a.json:
        out = {"ok": kilepes == 0, "csapat_oldal": belepes.get("most_feltoltheto")}
        if eredmenyek:
            out["feltoltesek"] = eredmenyek
        if lista is not None:
            out["lista"] = lista
        if reszl is not None:
            out["reszletek"] = reszl
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        for e in eredmenyek:
            kiir_eredmeny(e, a.minden_mezo)
        if reszl is not None:
            kiir_eredmeny({"fajl": f"feltöltés #{a.reszletek}", "elfogadva": True, "id": a.reszletek,
                           "eredmeny": reszl}, a.minden_mezo)
        if lista is not None:
            kiir_lista(lista)
    return kilepes


if __name__ == "__main__":
    sys.exit(main())
