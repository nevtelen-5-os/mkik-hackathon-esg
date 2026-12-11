"""make ceg útvonala: CLI --ceg felülírás + --jelentes (HTML/JSON) a 01-es mintacégen."""
import json
import subprocess
import sys
from pathlib import Path

GYOKER = Path(__file__).resolve().parents[2]
CEG = GYOKER / "csomag" / "MKIK_ESG_versenyzoi_csomag" / "mintacegek" / "01_Kovaszos_Kenyer_Kft"


def test_cli_ceg_es_jelentes(tmp_path):
    ki = tmp_path / "kimenet_04.json"
    subprocess.run([sys.executable, "-m", "esg", "futtat", str(CEG), "--ceg", "4", "-o", str(ki),
                    "--jelentes", str(tmp_path)], check=True, cwd=GYOKER / "backend")
    d = json.loads(ki.read_text(encoding="utf-8"))
    assert d["ceg"] == "04" and len(d["ertekek"]) == 54
    html = (tmp_path / "jelentes_04.html").read_text(encoding="utf-8")
    for kod in ("B1", "B3", "B8", "B11", "Beszállítói ESG-kérdőív"):
        assert kod in html
    j = json.loads((tmp_path / "jelentes_04.json").read_text(encoding="utf-8"))
    assert [s["kod"] for s in j["vsme"]][0] == "B1" and j["kerdoiv"]
