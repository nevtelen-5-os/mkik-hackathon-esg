#!/usr/bin/env bash
# A 01–03 mintacég kimenetének egyezése a referenciával (ellenorzo.py + osszevet.py). Nem bukik el alacsony pontnál.
# Használat: tools/pontok.sh [kimenet_mappa]   (előtte: make minta)
set -u
cd "$(dirname "$0")/.."
KI=${1:-kimenet}
CS=csomag/MKIK_ESG_versenyzoi_csomag
echo "| Cég | Formátum | Pont (/30) | Egyező mezők | Anomáliák |"
echo "|---|---|---|---|---|"
for c in 01_Kovaszos_Kenyer_Kft 02_Precizfem_Kft 03_Tiszaut_Trans_Kft; do
  n=${c%%_*}; f="$KI/kimenet_$n.json"; ref="$CS/fejlesztesi_referencia/${c}_referencia.json"
  if [ ! -f "$f" ]; then echo "| $n | nincs kimenet | – | – | – |"; continue; fi
  if python3 -I "$CS/kimeneti_formatum/ellenorzo.py" "$f" >/dev/null 2>&1; then form=rendben; else form=HIBÁS; fi
  python3 - "$f" "$ref" "$n" "$form" <<'PY'
import json, sys
sys.path.insert(0, "tools")
from osszevet import osszevet
k, r = (json.load(open(p, encoding="utf-8")) for p in sys.argv[1:3])
e = osszevet(k, r)
an = len(e["anomalia_talalt"]); ossz = an + len(e["anomalia_hianyzik"])
extra = f", +{len(e['anomalia_felesleges'])} felesleges" if e["anomalia_felesleges"] else ""
print(f"| {sys.argv[3]} | {sys.argv[4]} | {e['pont']} | {e['egyezik']}/{e['osszes']} | {an}/{ossz}{extra} |")
PY
done
