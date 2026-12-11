#!/usr/bin/env python3
"""A C számítómotor (backend/esg/calc) bemutatója és ellenőrző pultja. Csak standard könyvtár.

    python c-ui/szerver.py        ->  http://127.0.0.1:8862

Végpontok: GET / (index.html), GET /api/cegek, POST /api/szamol {"ceg": "01"}.
Bemenet: backend/tests/fixtures/tetelek_<ceg>.json + a mintacég xlsx-táblái + peldak/valaszok/<ceg>.json.
A pont a tools/osszevet.py szabályával készül a fejlesztési referenciához.
"""
from __future__ import annotations

import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ITT = Path(__file__).resolve().parent
GYOKER = ITT.parent
sys.path.insert(0, str(GYOKER / "backend"))
sys.path.insert(1, str(GYOKER / "tools"))

from esg import calc, extract, katalogus  # noqa: E402
from esg.models import Tetel, Valaszok  # noqa: E402
from osszevet import osszevet  # noqa: E402

CIM, PORT = "127.0.0.1", int(os.getenv("ESG_C_UI_PORT", "8862"))
CSOMAG = GYOKER / "csomag" / "MKIK_ESG_versenyzoi_csomag"
CEGEK = {"01": "01_Kovaszos_Kenyer_Kft", "02": "02_Precizfem_Kft", "03": "03_Tiszaut_Trans_Kft"}
MAX_TORZS = 64 * 1024


class Hiba(Exception):
    def __init__(self, uzenet: str, kod: int = 400):
        super().__init__(uzenet)
        self.kod = kod


def _json_fajl(ut: Path):
    try:
        return json.loads(ut.read_text(encoding="utf-8"))
    except OSError:
        raise Hiba(f"Hiányzó fájl: {ut.relative_to(GYOKER).as_posix()}", 500)
    except ValueError as e:
        raise Hiba(f"Hibás JSON ({ut.relative_to(GYOKER).as_posix()}): {e}", 500)


def cegek() -> list[dict]:
    nevek = {c["azonosito"]: c["cegnev"] for c in katalogus.mezok_katalogus()["cegek"]}
    return [{"azonosito": k, "cegnev": nevek.get(k, m), "mappa": m} for k, m in CEGEK.items()]


_GYORSITOTAR: dict[str, tuple[tuple, dict]] = {}
_ZAR = threading.Lock()


def _ujjlenyomat(ceg: str) -> tuple:
    """A bemenetek és a C-kód módosítási ideje: ha egyik sem változott, a korábbi eredmény újra adható."""
    fajlok = [GYOKER / "backend" / "tests" / "fixtures" / f"tetelek_{ceg}.json",
              GYOKER / "peldak" / "valaszok" / f"{ceg}.json"]
    fajlok += sorted((GYOKER / "backend" / "esg" / "calc").glob("*.py"))
    fajlok += sorted((CSOMAG / "mintacegek" / CEGEK[ceg]).rglob("*.xlsx"))
    return tuple(p.stat().st_mtime_ns if p.exists() else 0 for p in fajlok)


def szamol(ceg: str) -> dict:
    if ceg not in CEGEK:
        raise Hiba(f"Ismeretlen cég: {ceg!r}. Választható: {', '.join(CEGEK)}.")
    ujj = _ujjlenyomat(ceg)
    with _ZAR:
        talalat = _GYORSITOTAR.get(ceg)
        if talalat and talalat[0] == ujj:
            return talalat[1]
        eredmeny = _szamol(ceg)
        _GYORSITOTAR[ceg] = (ujj, eredmeny)
        return eredmeny


def _szamol(ceg: str) -> dict:
    mappa = CEGEK[ceg]
    b = extract.beolvas(CSOMAG / "mintacegek" / mappa)
    tetelek = [Tetel(**t) for t in _json_fajl(GYOKER / "backend" / "tests" / "fixtures" / f"tetelek_{ceg}.json")]
    valaszok = Valaszok(**_json_fajl(GYOKER / "peldak" / "valaszok" / f"{ceg}.json"))
    k = calc.szamol(tetelek, b.cegadatok, valaszok, tablazatok=b.tablazatok, ceg=ceg)
    ref = _json_fajl(CSOMAG / "fejlesztesi_referencia" / f"{mappa}_referencia.json")
    e = osszevet(k.beadando(), ref)
    jelentes = katalogus.anomalia_kodok()
    hianyzik = set(e["anomalia_hianyzik"])
    felesleges = set(e["anomalia_felesleges"])
    anomaliak = [
        {"kod": a, "jelentes": jelentes.get(a, a),
         "allapot": "hianyzik" if a in hianyzik else ("felesleges" if a in felesleges else "talalt")}
        for a in list(k.anomaliak) + sorted(hianyzik)
    ]
    return {
        "ceg": ceg,
        "cegnev": b.cegadatok.get("cegnev") or next(c["cegnev"] for c in cegek() if c["azonosito"] == ceg),
        "tetelek_szama": len(tetelek),
        "ertekek": k.ertekek,
        "reszletek": {m: r.model_dump(exclude_none=True) for m, r in k.reszletek.items()},
        "anomaliak": anomaliak,
        "kerdesek": [q.model_dump() for q in k.kerdesek],
        "mezok": [
            {"id": m["id"], "megnevezes": m["megnevezes"], "mertekegyseg": m.get("mertekegyseg"),
             "tipus": m["tipus"], "tizedes": m.get("tizedes", 0), "suly": m["suly"]}
            for m in katalogus.mezok().values()
        ],
        "osszevetes": {
            "pont": e["pont"], "max_pont": 30, "egyezik": e["egyezik"], "osszes": e["osszes"],
            "sorok": {s["id"]: {"ok": s["ok"], "vart": s["vart"], "kapott": s["kapott"]} for s in e["sorok"]},
            "anomalia_talalt": e["anomalia_talalt"], "anomalia_hianyzik": e["anomalia_hianyzik"],
            "anomalia_felesleges": e["anomalia_felesleges"],
        },
    }


class Kezelo(BaseHTTPRequestHandler):
    server_version = "ESG-C-UI/1.0"

    def _kuld(self, kod: int, torzs: bytes, tipus: str) -> None:
        self.send_response(kod)
        self.send_header("Content-Type", tipus)
        self.send_header("Content-Length", str(len(torzs)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(torzs)

    def _json(self, adat, kod: int = 200) -> None:
        self._kuld(kod, json.dumps(adat, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    timeout = 30  # nyitva hagyott, törzs nélküli kapcsolat ne fogja a szálat

    def _vedett(self, fn) -> None:
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]").lower()
        if host not in ("127.0.0.1", "localhost", "::1"):  # DNS-újrakötés ellen
            self._json({"hiba": "Csak helyi címről érhető el."}, 403)
            return
        if self.command == "POST" and "application/json" not in (self.headers.get("Content-Type") or ""):
            self._json({"hiba": "A kérés típusa application/json legyen."}, 415)
            return
        try:
            fn()
        except Hiba as e:
            self._json({"hiba": str(e)}, e.kod)
        except (BrokenPipeError, ConnectionError):
            pass
        except Exception as e:  # a pult soha ne adjon stacktrace-t a böngészőnek
            self.log_error("Belső hiba: %r", e)
            self._json({"hiba": "A számítás nem sikerült (részletek a pult konzolján)."}, 500)

    def do_GET(self) -> None:
        ut = self.path.split("?", 1)[0]

        def fut():
            if ut in ("/", "/index.html"):
                try:
                    self._kuld(200, (ITT / "index.html").read_bytes(), "text/html; charset=utf-8")
                except OSError:
                    raise Hiba("Hiányzik a c-ui/index.html.", 500)
            elif ut == "/api/cegek":
                self._json({"cegek": cegek()})
            else:
                raise Hiba("Nincs ilyen végpont.", 404)

        self._vedett(fut)

    def do_POST(self) -> None:
        ut = self.path.split("?", 1)[0]

        def fut():
            if ut != "/api/szamol":
                raise Hiba("Nincs ilyen végpont.", 404)
            try:
                hossz = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                raise Hiba("Hibás Content-Length.")
            if hossz < 0 or hossz > MAX_TORZS:
                raise Hiba("Túl nagy kérés.", 413)
            try:
                keres = json.loads(self.rfile.read(hossz).decode("utf-8") or "{}")
            except ValueError:
                raise Hiba("A kérés törzse nem érvényes JSON.")
            if not isinstance(keres, dict) or not isinstance(keres.get("ceg"), str):
                raise Hiba('Várt forma: {"ceg": "01"}.')
            self._json(szamol(keres["ceg"]))

        self._vedett(fut)

    def log_message(self, fmt, *args) -> None:
        sys.stderr.write("%s  %s\n" % (self.log_date_time_string(), fmt % args))


def main() -> int:
    try:
        szerver = ThreadingHTTPServer((CIM, PORT), Kezelo)
    except OSError as e:
        print(f"A {CIM}:{PORT} cím nem nyitható meg: {e}", file=sys.stderr)
        return 1
    print(f"ESG számítómotor, ellenőrző pult: http://{CIM}:{PORT}", flush=True)
    try:
        szerver.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        szerver.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
