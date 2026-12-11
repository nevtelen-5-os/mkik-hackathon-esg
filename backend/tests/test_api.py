from pathlib import Path

from fastapi.testclient import TestClient

GYOKER = Path(__file__).resolve().parents[2]
CEG = GYOKER / "csomag" / "MKIK_ESG_versenyzoi_csomag" / "mintacegek" / "01_Kovaszos_Kenyer_Kft"


def test_feltoltes_es_letoltes(tmp_path, monkeypatch):
    import esg.api.szerver as m
    monkeypatch.setattr(m, "FELTOLTES", tmp_path)
    c = TestClient(m.app)
    assert c.get("/api/allapot").json()["ok"]
    fajlok = [("fajlok", (f"01_Kovaszos_Kenyer_Kft/{p.relative_to(CEG).as_posix()}", p.read_bytes()))
              for p in CEG.rglob("*") if p.is_file()]
    r = c.post("/api/futtatas", files=fajlok, data={"valaszok": (GYOKER / "peldak/valaszok/01.json").read_text()})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["ceg"] == "01" and len(d["ertekek"]) == 54
    assert c.get(f"/api/futtatas/{d['id']}/kimenet.json").json()["formatum"] == "MKIK-ESG-2026"
    assert c.get(f"/api/futtatas/{d['id']}/kimenet.csv").text.startswith("#formatum;MKIK-ESG-2026")
    assert len(c.get(f"/api/futtatas/{d['id']}/jelentes").json()["vsme"]) == 11
    pdf = c.get(f"/api/futtatas/{d['id']}/jelentes.pdf")
    assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF-") and 'jelentes_01.pdf' in pdf.headers["content-disposition"]
    assert "B11" in c.get(f"/api/futtatas/{d['id']}/jelentes.html").text
