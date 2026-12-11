"""make ceg útvonala: CLI --ceg felülírás + --jelentes (PDF/HTML/JSON) a 01-es mintacégen."""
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
    assert (tmp_path / "jelentes_04.pdf").read_bytes().startswith(b"%PDF-")
    j = json.loads((tmp_path / "jelentes_04.json").read_text(encoding="utf-8"))
    assert [s["kod"] for s in j["vsme"]][0] == "B1" and j["kerdoiv"]


def test_pdf_jelentes_bongeszo_nelkul():
    """fpdf2 + beágyazott DejaVu: VSME B1–B11, kérdőív, anomáliák, képlet + forrás; ékezetek a szövegrétegben."""
    from fpdf import FPDF  # noqa: F401  (a függőség megvan)

    from esg.jelentes_pdf import pdf_jelentes
    from esg.models import Valaszok
    from esg.pipeline import futtat

    v = Valaszok.model_validate_json((GYOKER / "peldak/valaszok/01.json").read_text(encoding="utf-8"))
    b, k = futtat(CEG, v)
    pdf = pdf_jelentes(k, b.cegadatok, b.fajlok, b.figyelmeztetesek)
    assert pdf.startswith(b"%PDF-") and pdf.rstrip().endswith(b"%%EOF")
    assert 10_000 < len(pdf) < 2_000_000
    assert b"/FontFile2" in pdf and b"DejaVu" in pdf  # beágyazott, nem rendszerbetű
    import io

    import pdfplumber
    with pdfplumber.open(io.BytesIO(pdf)) as d:
        szoveg = "\n".join(o.extract_text() or "" for o in d.pages)
    for resz in ("B1 – Az összeállítás alapja", "B3 – Energia és üvegházhatású gázok", "B11 –", "Anomáliák",
                 "Beszállítói ESG-kérdőív", "Képlet és forrás", "Kovászos Kenyér Kft.", "00_cegadatok.json",
                 "E01 + E02", "hr/berszamfejtesi_letszam_osszesito_2025.xlsx"):
        assert resz in szoveg, resz
