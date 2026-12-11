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


def test_frontend_dist_fajlok_es_api_404(tmp_path, monkeypatch):
    """Egyportos mód: a dist/ fájljai (assets, public/demo forrásdokumentumok) a saját tartalmukkal jönnek,
    az ismeretlen /api útvonal 404, a dist-en kívüli fájl nem érhető el."""
    import esg.api.szerver as m
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "demo" / "ceg" / "szamlak").mkdir(parents=True)
    (dist / "index.html").write_text("<!doctype html><div id=root></div>")
    (dist / "assets" / "app.js").write_text("console.log(1)")
    (dist / "demo" / "ceg" / "szamlak" / "x.pdf").write_bytes(b"%PDF-1.4 teszt")
    (tmp_path / "titok.txt").write_text("titok")
    monkeypatch.setattr(m, "FRONTEND_DIST", dist)
    c = TestClient(m.app)
    assert "id=root" in c.get("/").text
    assert c.get("/assets/app.js").text == "console.log(1)"
    pdf = c.get("/demo/ceg/szamlak/x.pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF-")
    assert pdf.headers["content-type"] == "application/pdf"
    assert c.get("/demo/ceg/nincs.pdf").status_code == 404
    assert c.get("/api/nincsilyen").status_code == 404
    assert c.get("/api/futtatas/abc/rossz").status_code == 404
    assert c.get("/api/futtatas/nincs/kimenet.json").status_code == 404
    for ut in ("/..%2ftitok.txt", "/demo/..%2f..%2f..%2ftitok.txt", "/%2e%2e/titok.txt"):
        r = c.get(ut)
        assert "titok" not in r.text, ut
    assert c.get("/allapot-nezet").status_code == 200  # nem fájl -> index.html
