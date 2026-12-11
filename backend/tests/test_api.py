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


def test_feltoltes_nem_ir_a_mappan_kivulre(tmp_path, monkeypatch):
    import esg.api.szerver as m
    gyoker = tmp_path / "feltoltesek"
    gyoker.mkdir()
    monkeypatch.setattr(m, "FELTOLTES", gyoker)
    c = TestClient(m.app)
    kulso = tmp_path / "kulso"
    nevek = ["../kulso/a.txt", "../../kulso/b.txt", "..\\kulso\\c.txt", "/" + str(kulso / "d.txt"),
             "/" + str(kulso / "e.txt").lstrip("/"), "\\\\" + str(kulso / "f.txt").lstrip("/").replace("/", "\\")]
    for nev in nevek:
        r = c.post("/api/futtatas", files=[("fajlok", (nev, b"x"))])
        assert r.status_code == 200, (nev, r.text)
    assert not kulso.exists()
    assert all(p.resolve().is_relative_to(gyoker) for p in gyoker.rglob("*"))
    r = c.post("/api/futtatas", files=[("fajlok", ("ceg/szamlak/x.pdf", b"x"))])
    assert (gyoker / r.json()["id"] / "ceg" / "szamlak" / "x.pdf").is_file()
    for rossz in ("..", "./", "\\..\\"):
        assert c.post("/api/futtatas", files=[("fajlok", (rossz, b"x"))]).status_code == 400, rossz
    assert c.post("/api/futtatas", files=[("fajlok", ("x" * 300, b"x"))]).status_code == 400
    assert c.post("/api/futtatas", files=[("fajlok", ("a", b"x")), ("fajlok", ("a/b", b"x"))]).status_code == 400


def test_torles_csak_futtatas_azonositoval(tmp_path, monkeypatch):
    import esg.api.szerver as m
    gyoker = tmp_path / "feltoltesek"
    (gyoker / "masik").mkdir(parents=True)
    aldozat = tmp_path / "aldozat"
    aldozat.mkdir()
    (aldozat / "fontos.txt").write_text("x")
    monkeypatch.setattr(m, "FELTOLTES", gyoker)
    c = TestClient(m.app)
    kulso = "\\\\" + str(aldozat).lstrip("/").replace("/", "\\")
    for fid in ("masik", "..", "%2e%2e", "..%5caldozat", kulso.replace("\\", "%5C"), "ABCDEF123456", "0123456789abc"):
        r = c.delete(f"/api/futtatas/{fid}")
        assert r.status_code in (400, 404, 405), (fid, r.status_code)
    assert (aldozat / "fontos.txt").exists() and (gyoker / "masik").is_dir()
    fid = c.post("/api/futtatas", files=[("fajlok", ("a.txt", b"x"))]).json()["id"]
    assert (gyoker / fid).is_dir()
    assert c.delete(f"/api/futtatas/{fid}").json() == {"torolve": fid}
    assert not (gyoker / fid).exists()
    assert c.get(f"/api/futtatas/{fid}").status_code == 404
