#!/usr/bin/env python3
"""Füstteszt a futó szolgáltatás ellen (stdlib only): health -> mintacég feltöltése -> kimenet.json -> törlés.

    python3 tools/fusteszt.py [--url http://127.0.0.1:8000] [--ceg 01_Kovaszos_Kenyer_Kft] [-o kimenet.json]
Kilépési kód: 0 rendben, 1 hiba.
"""
import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

GYOKER = Path(__file__).resolve().parent.parent
MINTA = GYOKER / "csomag" / "MKIK_ESG_versenyzoi_csomag" / "mintacegek"
TILTOTT = {"tulajdonosi_valaszok.md"}  # versenyszabály: a program nem olvashatja be


def var_health(url: str, mp: int) -> dict:
    vege = time.time() + mp
    while True:
        try:
            with urllib.request.urlopen(f"{url}/api/allapot", timeout=5) as r:
                return json.load(r)
        except (urllib.error.URLError, ConnectionError, TimeoutError):
            if time.time() > vege:
                raise
            time.sleep(2)


def multipart(fajlok: list[tuple[str, bytes]], mezok: dict[str, str]) -> tuple[bytes, str]:
    hatar = uuid.uuid4().hex
    t = bytearray()
    for nev, ertek in mezok.items():
        t += f'--{hatar}\r\nContent-Disposition: form-data; name="{nev}"\r\n\r\n'.encode() + ertek.encode() + b"\r\n"
    for fnev, adat in fajlok:
        t += (f'--{hatar}\r\nContent-Disposition: form-data; name="fajlok"; filename="{fnev}"\r\n'
              "Content-Type: application/octet-stream\r\n\r\n").encode("utf-8") + adat + b"\r\n"
    t += f"--{hatar}--\r\n".encode()
    return bytes(t), f"multipart/form-data; boundary={hatar}"


def keres(url: str, data: bytes | None = None, ctype: str | None = None, method: str | None = None):
    req = urllib.request.Request(url, data=data, method=method)
    if ctype:
        req.add_header("Content-Type", ctype)
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.load(r)


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--url", default="http://127.0.0.1:8000")
    p.add_argument("--ceg", default="01_Kovaszos_Kenyer_Kft")
    p.add_argument("-o", "--kimenet", default="kimenet_fusteszt.json")
    p.add_argument("--varakozas", type=int, default=120)
    a = p.parse_args()

    allapot = var_health(a.url, a.varakozas)
    print("allapot:", json.dumps(allapot, ensure_ascii=False))
    with urllib.request.urlopen(f"{a.url}/", timeout=10) as r:
        html = r.read().decode("utf-8", "replace")
    if 'id="root"' not in html:
        print("HIBA: a felület (/) nem a buildelt frontendet adja", file=sys.stderr)
        return 1
    print("felulet: / ->", r.status, f"{len(html)} bájt")
    demo = sorted((GYOKER / "frontend" / "public").glob("demo/*/szamlak/*/*.pdf"))[:1]
    for f in demo:
        ut = f.relative_to(GYOKER / "frontend" / "public").as_posix()
        with urllib.request.urlopen(f"{a.url}/{urllib.parse.quote(ut)}", timeout=10) as r:
            if not r.read(5).startswith(b"%PDF"):
                print(f"HIBA: /{ut} nem a PDF-et adja", file=sys.stderr)
                return 1
        print("statikus:", f"/{ut} -> PDF")
    mappa = MINTA / a.ceg
    fajlok = [(f"{a.ceg}/{f.relative_to(mappa).as_posix()}", f.read_bytes())
              for f in sorted(mappa.rglob("*")) if f.is_file() and f.name not in TILTOTT]
    mezok = {}
    valasz = GYOKER / "peldak" / "valaszok" / f"{a.ceg[:2]}.json"
    if valasz.exists():
        mezok["valaszok"] = valasz.read_text(encoding="utf-8")
    body, ctype = multipart(fajlok, mezok)
    t0 = time.time()
    d = keres(f"{a.url}/api/futtatas", body, ctype)
    print(f"futtatas: id={d['id']} ceg={d['ceg']} fajlok={len(fajlok)} mezok={len(d['ertekek'])} "
          f"anomaliak={[x['kod'] for x in d['anomaliak']]} ({time.time() - t0:.1f} s)")
    ki = keres(f"{a.url}/api/futtatas/{d['id']}/kimenet.json")
    with urllib.request.urlopen(f"{a.url}/api/futtatas/{d['id']}/kimenet.pdf", timeout=60) as r:
        if not r.read(5).startswith(b"%PDF"):
            print("HIBA: kimenet.pdf nem PDF", file=sys.stderr)
            return 1
    print("pdf: kimenet.pdf rendben")
    Path(a.kimenet).write_text(json.dumps(ki, ensure_ascii=False, indent=2), encoding="utf-8")
    torles = keres(f"{a.url}/api/futtatas/{d['id']}", method="DELETE")
    print("torles:", torles)
    if allapot.get("ok") is not True or len(d["ertekek"]) != 54 or ki.get("formatum") != "MKIK-ESG-2026":
        print("HIBA: váratlan válasz", file=sys.stderr)
        return 1
    print("kimenet ->", a.kimenet)
    return 0


if __name__ == "__main__":
    sys.exit(main())
