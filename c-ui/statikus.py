"""Telefonra (és bárhová) letölthető, egyetlen fájlos pult: c-ui/dist/esg-pult.html

    python c-ui/statikus.py

A 01-03 mintacég eredményét most kiszámolja, és a pult HTML-jébe ágyazza. A kész fájl szerver, internet és
telepítés nélkül nyílik meg bármely böngészőben, telefonon is (e-mailben, üzenetben, felhőből átküldhető).
Megnyitáskor nulla hálózati hívás történik.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ITT = Path(__file__).resolve().parent
sys.path.insert(0, str(ITT))

import szerver  # noqa: E402  (a szerver.py számoló függvényei; nem indít szervert)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    cegek = szerver.cegek()
    eredmenyek = {c["azonosito"]: szerver.szamol(c["azonosito"]) for c in cegek}
    adat = json.dumps({"cegek": cegek, "eredmenyek": eredmenyek}, ensure_ascii=False, separators=(",", ":"))
    for c in "<>&\u2028\u2029":  # a beágyazott JSON nem zárhatja le és nem nyithat <script> blokkot
        adat = adat.replace(c, f"\\u{ord(c):04x}")
    html = (ITT / "index.html").read_text(encoding="utf-8")
    beszur = f"<script>window.ESG_ADAT = {adat};</script>\n"
    jel = "<script>"
    if jel not in html:
        print("Hiba: az index.html-ben nincs <script> blokk.", file=sys.stderr)
        return 1
    html = html.replace(jel, beszur + jel, 1)
    ki = ITT / "dist" / "esg-pult.html"
    ki.parent.mkdir(exist_ok=True)
    ki.write_text(html, encoding="utf-8")
    for c in cegek:
        o = eredmenyek[c["azonosito"]]["osszevetes"]
        print(f"{c['azonosito']} {c['cegnev']}: {o['pont']} / 30 pont, {o['egyezik']}/{o['osszes']} mező")
    print(f"Kész: {ki} ({ki.stat().st_size / 1024:.0f} KB). Telefonra átküldve böngészőben megnyitható.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
