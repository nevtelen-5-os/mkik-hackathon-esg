"""LLM-konfig, adatvédelmi osztályozás, nem-EU blokkolás, hiánypótló kérdések, kinyerési segítség.

Valós hálózat nélkül: a httpx.get/post monkeypatch-csel cserélve (a CI-ban nincs Ollama).
"""
import json
import logging
import time
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from esg import llm
from esg.llm import kerdesek as kerdesmod
from esg.llm import kinyeres
from esg.llm.osztalyozas import osztalyoz
from esg.models import Beolvasas, Kerdes, Kimenet

GYOKER = Path(__file__).resolve().parents[2]
CEG01 = GYOKER / "csomag" / "MKIK_ESG_versenyzoi_csomag" / "mintacegek" / "01_Kovaszos_Kenyer_Kft"
ENV = ["LLM_BASE_URL", "LLM_MODEL", "LLM_API_KEY", "LLM_NEM_EU_ENGEDELY", "LLM_REGIO", "LLM_LOCALHOST_CSERE"]


@pytest.fixture(autouse=True)
def tiszta(monkeypatch):
    for v in ENV:
        monkeypatch.delenv(v, raising=False)
    llm._cache.clear()
    kerdesmod._eredmeny.clear()
    kerdesmod._fut.clear()

    def tilos(*a, **k):
        raise AssertionError(f"váratlan hálózati hívás: {a}")
    monkeypatch.setattr(httpx, "get", tilos)
    monkeypatch.setattr(httpx, "post", tilos)
    yield


def _valasz(adat, status=200):
    return httpx.Response(status, json=adat, request=httpx.Request("GET", "http://x"))


class AlLLM:
    """Hamis OpenAI-kompatibilis szerver: /models + /chat/completions."""

    def __init__(self, tartalom, modellek=("qwen2.5:7b-instruct",)):
        self.tartalom, self.modellek, self.hivasok = tartalom, modellek, []

    def get(self, url, **k):
        assert url.endswith("/models")
        return _valasz({"data": [{"id": m} for m in self.modellek]})

    def post(self, url, json=None, **k):
        assert url.endswith("/chat/completions")
        self.hivasok.append((url, json))
        t = self.tartalom(json) if callable(self.tartalom) else self.tartalom
        return _valasz({"choices": [{"message": {"content": t}}]})


def _al(monkeypatch, tartalom, **kw):
    a = AlLLM(tartalom, **kw)
    monkeypatch.setattr(httpx, "get", a.get)
    monkeypatch.setattr(httpx, "post", a.post)
    return a


# --- osztályozás ---

@pytest.mark.parametrize("url", [
    "http://localhost:11434/v1", "http://127.0.0.1:11434/v1", "http://127.8.9.10/v1", "http://[::1]:11434/v1",
    "http://192.168.1.20:11434/v1", "http://10.0.0.5/v1", "http://172.20.3.4:8080/v1",
    "http://host.docker.internal:11434/v1", "http://ollama:11434/v1", "http://gpu-gep.local:11434/v1",
])
def test_helyi(url):
    assert osztalyoz(url)["allapot"] == "helyi"


@pytest.mark.parametrize("url,szolg", [
    ("https://api.mistral.ai/v1", "Mistral AI"),
    ("https://api.scaleway.ai/v1", "Scaleway Generative APIs"),
    ("https://oai.endpoints.kepler.ai.cloud.ovh.net/v1", "OVHcloud AI Endpoints"),
    ("https://openai.inference.de-txl.ionos.com/v1", "IONOS AI Model Hub"),
])
def test_eu(url, szolg):
    o = osztalyoz(url)
    assert o["allapot"] == "eu" and o["szolgaltato"] == szolg and o["regio"].startswith("EU")


@pytest.mark.parametrize("url", [
    "https://api.openai.com/v1", "https://api.anthropic.com/v1", "https://generativelanguage.googleapis.com/v1beta/openai",
    "https://api.groq.com/openai/v1", "https://api.together.xyz/v1",
])
def test_nem_eu(url):
    o = osztalyoz(url)
    assert o["allapot"] == "nem_eu" and o["szolgaltato"] != "ismeretlen"


@pytest.mark.parametrize("url", ["https://llm.pelda-ceg.hu/v1", "http://8.8.8.8/v1", "https://api.mistral.ai.evil.com/v1"])
def test_ismeretlen_nem_eu(url):
    o = osztalyoz(url)
    assert o["allapot"] == "nem_eu" and o["szolgaltato"] == "ismeretlen"


@pytest.mark.parametrize("url", ["", "   ", None])
def test_ures(url):
    assert osztalyoz(url) == {"allapot": "nincs", "hoszt": None, "szolgaltato": None, "regio": None}


def test_azure():
    assert osztalyoz("https://ceg-swedencentral.openai.azure.com/openai/v1")["allapot"] == "eu"
    assert osztalyoz("https://ceg.openai.azure.com/openai/v1")["allapot"] == "nem_eu"          # nem dönthető el
    assert osztalyoz("https://ceg.openai.azure.com/openai/v1", "westeurope")["allapot"] == "eu"
    assert osztalyoz("https://ceg.openai.azure.com/openai/v1", "eastus")["allapot"] == "nem_eu"
    assert osztalyoz("https://ceg-eastus.openai.azure.com/openai/v1")["allapot"] == "nem_eu"


# --- konfig, blokkolás, engedély ---

def test_alapertelmezes_helyi_ollama():
    b = llm.beallitasok()
    assert b["base_url"] == "http://localhost:11434/v1" and b["model"] == "qwen2.5:7b-instruct"
    assert b["osztaly"]["allapot"] == "helyi"


def test_ures_kikapcsol(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "")
    v = llm.vegpont_ellenorzes()
    assert v["allapot"] == "nincs" and v["engedelyezett"] is False and v["elerheto"] is None
    with pytest.raises(llm.LLMTiltva):
        llm.chat([{"role": "user", "content": "x"}])


def test_localhost_csere_kontenerben(monkeypatch):
    monkeypatch.setenv("LLM_LOCALHOST_CSERE", "host.docker.internal")
    b = llm.beallitasok()
    assert b["base_url"] == "http://host.docker.internal:11434/v1" and b["osztaly"]["allapot"] == "helyi"


def test_nem_eu_blokkolva(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "https://api.openai.com/v1")
    monkeypatch.setenv("LLM_MODEL", "gpt-4o-mini")
    v = llm.vegpont_ellenorzes()          # a tilos httpx.get miatt itt hálózat nem mehet ki
    assert v["allapot"] == "nem_eu" and v["engedelyezett"] is False and v["elerheto"] is None
    assert "letiltva" in v["uzenet"]
    env = " ".join(j["env"] for j in v["javaslatok"])
    assert "https://api.mistral.ai/v1" in env and "localhost:11434" in env
    assert any("ollama pull" in j.get("parancs", "") for j in v["javaslatok"])
    with pytest.raises(llm.LLMTiltva):
        llm.chat([{"role": "user", "content": "x"}])
    assert llm.hasznalhato() is False


def test_nem_eu_engedellyel_figyelmeztet(monkeypatch, caplog):
    monkeypatch.setenv("LLM_BASE_URL", "https://api.openai.com/v1")
    monkeypatch.setenv("LLM_MODEL", "gpt-4o-mini")
    monkeypatch.setenv("LLM_API_KEY", "titok")
    monkeypatch.setenv("LLM_NEM_EU_ENGEDELY", "1")
    a = _al(monkeypatch, "ok", modellek=("gpt-4o-mini",))
    v = llm.vegpont_ellenorzes()
    assert v["allapot"] == "nem_eu" and v["engedelyezett"] is True and v["elerheto"] is True
    assert "engedélyezve" in v["uzenet"] and v["javaslatok"]
    with caplog.at_level(logging.WARNING, logger="uvicorn.error"):
        assert llm.chat([{"role": "user", "content": "x"}]) == "ok"
    assert "nem EU-s végpont hívása" in caplog.text and len(a.hivasok) == 1
    assert "titok" not in json.dumps(v)


def test_elerhetoseg_gyorsitotar(monkeypatch):
    a = AlLLM("x")
    hivas = []
    monkeypatch.setattr(httpx, "get", lambda url, **k: hivas.append(url) or a.get(url))
    assert llm.vegpont_ellenorzes()["elerheto"] is True
    assert llm.vegpont_ellenorzes()["elerheto"] is True
    assert len(hivas) == 1


def test_elerhetoseg_hiba_es_hianyzo_modell(monkeypatch):
    def nincs(*a, **k):
        raise httpx.ConnectError("refused")
    monkeypatch.setattr(httpx, "get", nincs)
    v = llm.vegpont_ellenorzes()
    assert v["allapot"] == "helyi" and v["elerheto"] is False and "Nem elérhető" in v["uzenet"]
    assert v["javaslatok"] and "ollama pull" in v["javaslatok"][0]["parancs"]
    llm._cache.clear()
    _al(monkeypatch, "x", modellek=("llama3:8b",))
    v = llm.vegpont_ellenorzes()
    assert v["elerheto"] is False and "qwen2.5:7b-instruct" in v["uzenet"]


def test_indulasi_naplo(monkeypatch, caplog):
    monkeypatch.setenv("LLM_BASE_URL", "https://api.groq.com/openai/v1")
    with caplog.at_level(logging.WARNING, logger="uvicorn.error"):
        v = llm.indulasi_naplo()
    assert v["allapot"] == "nem_eu" and "letiltva" in caplog.text and "api.mistral.ai" in caplog.text


# --- API ---

@pytest.fixture
def kliens(monkeypatch, tmp_path):
    import esg.api.szerver as m
    monkeypatch.setattr(m, "FELTOLTES", tmp_path)
    return TestClient(m.app), m


KERDESEK = [
    Kerdes(kulcs="iso14001", kerdes="Van tanúsított környezetirányítási rendszerük (ISO 14001)?"),
    Kerdes(kulcs="korrupcios_eliteles_db", kerdes="Korrupció/vesztegetés miatti elítélések száma", tipus="szam"),
    Kerdes(kulcs="egyeb.hianyzo_viz_2025_03", tipus="szoveg",
           kerdes="Hiányzik a(z) víz számlája (2025-03-01 – 2025-03-31). Mi történt vele? Ha megvan, töltse fel."),
]


def _futtatas(m, fid="teszt01"):
    m._FUTASOK[fid] = (Beolvasas(ceg_mappa="x", cegadatok={}),
                       Kimenet(ceg="01", ertekek={"E01": 78.512}, kerdesek=KERDESEK))
    return fid


def test_api_llm_es_allapot_nem_eu(kliens, monkeypatch):
    c, _ = kliens
    monkeypatch.setenv("LLM_BASE_URL", "https://api.openai.com/v1")
    for v in (c.get("/api/llm").json(), c.get("/api/allapot").json()["llm"]):
        assert set(v) == {"allapot", "hoszt", "szolgaltato", "regio", "engedelyezett", "elerheto", "modell",
                          "uzenet", "javaslatok"}
        assert v["allapot"] == "nem_eu" and v["hoszt"] == "api.openai.com" and v["engedelyezett"] is False


def test_api_llm_kikapcsolva(kliens, monkeypatch):
    c, _ = kliens
    monkeypatch.setenv("LLM_BASE_URL", "")
    assert c.get("/api/llm").json()["allapot"] == "nincs"
    assert c.get("/api/allapot").json()["ok"] is True


def test_kerdesek_sablon_llm_nelkul(kliens, monkeypatch):
    c, m = kliens
    monkeypatch.setenv("LLM_BASE_URL", "")
    d = c.get(f"/api/futtatas/{_futtatas(m)}/kerdesek").json()
    assert d["fogalmazta"] == "sablon" and d["modell"] is None and d["folyamatban"] is False
    assert [q["fogalmazta"] for q in d["kerdesek"]] == ["sablon"] * 3
    assert d["kerdesek"][1]["kerdes"] == "Kérjük, adja meg: korrupció/vesztegetés miatti elítélések száma"
    assert d["kerdesek"][0]["kerdes"] == KERDESEK[0].kerdes
    assert c.get("/api/futtatas/nincsilyen/kerdesek").status_code == 404


def test_kerdesek_sablon_ha_nem_eu(kliens, monkeypatch):
    c, m = kliens
    monkeypatch.setenv("LLM_BASE_URL", "https://api.openai.com/v1")
    d = c.get(f"/api/futtatas/{_futtatas(m)}/kerdesek?varakozas=true").json()
    assert d["fogalmazta"] == "sablon" and d["llm"]["engedelyezett"] is False


def test_kerdesek_llm_mockolva(kliens, monkeypatch):
    c, m = kliens
    uj = ["Van ISO 14001 tanúsítványuk?",
          "Hány elítélés volt a cég ellen korrupció miatt?",
          "Hol van a 2025-03-01 – 2025-03-31 közötti vízszámla?"]
    a = _al(monkeypatch, json.dumps({"kerdesek": uj}, ensure_ascii=False))
    d = c.get(f"/api/futtatas/{_futtatas(m)}/kerdesek?varakozas=true").json()
    assert d["fogalmazta"] == "llm" and d["modell"] == "qwen2.5:7b-instruct"
    assert [q["kerdes"] for q in d["kerdesek"]] == uj
    assert all(q["fogalmazta"] == "llm" for q in d["kerdesek"])
    body = a.hivasok[0][1]
    assert body["temperature"] == 0 and body["model"] == "qwen2.5:7b-instruct"
    # második kérés gyorsítótárból
    c.get("/api/futtatas/teszt01/kerdesek")
    assert len(a.hivasok) == 1


def test_kerdesek_llm_szamot_nem_talalhat_ki(kliens, monkeypatch):
    c, m = kliens
    uj = ["Van ISO 14001 tanúsítványuk?",
          "Igaz, hogy 3 elítélés volt?",                              # kitalált szám -> sablon
          "Hol van a 2025-03-01 – 2025-03-31 közötti vízszámla?"]
    _al(monkeypatch, json.dumps({"kerdesek": uj}, ensure_ascii=False))
    d = c.get(f"/api/futtatas/{_futtatas(m)}/kerdesek?varakozas=true").json()
    assert d["fogalmazta"] == "vegyes"
    assert [q["fogalmazta"] for q in d["kerdesek"]] == ["llm", "sablon", "llm"]


def test_kerdesek_llm_hibas_valasz(kliens, monkeypatch):
    c, m = kliens
    _al(monkeypatch, "nem json")
    d = c.get(f"/api/futtatas/{_futtatas(m)}/kerdesek?varakozas=true").json()
    assert d["fogalmazta"] == "sablon"
    _al(monkeypatch, json.dumps({"kerdesek": ["csak egy"]}))
    kerdesmod._eredmeny.clear()
    assert c.get(f"/api/futtatas/{_futtatas(m)}/kerdesek?varakozas=true").json()["fogalmazta"] == "sablon"


def test_kerdesek_hatterben(kliens, monkeypatch):
    c, m = kliens
    uj = ["A?", "B?", "C?"]
    _al(monkeypatch, lambda body: (time.sleep(0.2), json.dumps({"kerdesek": uj}))[1])
    fid = _futtatas(m)
    d = c.get(f"/api/futtatas/{fid}/kerdesek").json()
    assert d["fogalmazta"] == "sablon" and d["folyamatban"] is True
    for _ in range(50):
        d = c.get(f"/api/futtatas/{fid}/kerdesek").json()
        if not d["folyamatban"]:
            break
        time.sleep(0.05)
    assert d["fogalmazta"] == "llm" and [q["kerdes"] for q in d["kerdesek"]] == uj


def test_szamok_llm_fuggetlenek(monkeypatch):
    """A pipeline nem hív LLM-et: kikapcsolt és (hamis) elérhető LLM mellett is ugyanazok az értékek."""
    from esg.models import Valaszok
    from esg.pipeline import futtat
    v = Valaszok.model_validate_json((GYOKER / "peldak/valaszok/01.json").read_text())
    monkeypatch.setenv("LLM_BASE_URL", "")
    _, k1 = futtat(CEG01, v)
    monkeypatch.setenv("LLM_BASE_URL", "http://localhost:11434/v1")
    a = _al(monkeypatch, json.dumps({"kerdesek": [], "tipus": "viz", "szam_szoveg": "999", "egyseg": "kWh"}))
    _, k2 = futtat(CEG01, v)
    assert k1.ertekek == k2.ertekek and k1.anomaliak == k2.anomaliak
    assert a.hivasok == []


# --- kinyerési segítség ---

@pytest.mark.parametrize("s,v", [("6 191", 6191), ("6\u00a0191", 6191), ("1.234,5", 1234.5), ("12,5", 12.5),
                                 ("3.5", 3.5), ("1.234", 1234), ("42", 42), ("abc", None), ("1,2,3", None)])
def test_szam_ertelmez(s, v):
    assert kinyeres.szam_ertelmez(s) == v


SZAMLA = "DTM Zrt. Villamosenergia számla\nElszámolt fogyasztás:\u00a06\u00a0191 kWh\nFizetendő: 452 377 Ft"


def test_ellenoriz_jo():
    j = kinyeres.ellenoriz({"tipus": "villamos_energia", "szam_szoveg": "6 191", "egyseg": "kWh"}, SZAMLA)
    assert j["ellenorizve"] and j["mennyiseg"] == 6191 and j["egyseg"] == "kWh" and "6 191 kWh" in j["szoveg_reszlet"]


@pytest.mark.parametrize("nyers,hiba", [
    ({"tipus": "villamos_energia", "szam_szoveg": "6191", "egyseg": "kWh"}, "nincs a szövegben"),   # nem szó szerint
    ({"tipus": "villamos_energia", "szam_szoveg": "7 000", "egyseg": "kWh"}, "nincs a szövegben"),  # kitalált
    ({"tipus": "villamos_energia", "szam_szoveg": "191", "egyseg": "kWh"}, "nincs a szövegben"),    # szám része
    ({"tipus": "villamos_energia", "szam_szoveg": "6 191", "egyseg": "m3"}, "egység"),             # rossz egység
    ({"tipus": "napfeny", "szam_szoveg": "6 191", "egyseg": "kWh"}, "típus"),
    ({"tipus": "villamos_energia", "szam_szoveg": None, "egyseg": "kWh"}, "nincs szám"),
])
def test_ellenoriz_elutasit(nyers, hiba):
    j = kinyeres.ellenoriz(nyers, SZAMLA)
    assert not j["ellenorizve"] and any(hiba in h for h in j["hibak"])


def test_mezojelolt_llm_nelkul(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "")
    assert kinyeres.mezojelolt(SZAMLA) is None


def test_mezojelolt_mockolt_llm(monkeypatch):
    _al(monkeypatch, json.dumps({"tipus": "villamos_energia", "szam_szoveg": "6 191", "egyseg": "kWh"}))
    j = kinyeres.mezojelolt(SZAMLA, cimke="Elszámolt fogyasztás")
    assert j["ellenorizve"] and j["mennyiseg"] == 6191 and j["fogalmazta"] == "llm"
    llm._cache.clear()
    _al(monkeypatch, json.dumps({"tipus": "villamos_energia", "szam_szoveg": "6 200", "egyseg": "kWh"}))
    assert kinyeres.mezojelolt(SZAMLA)["ellenorizve"] is False


def test_mezojelolt_nem_eu_blokkolva(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "https://api.together.xyz/v1")
    assert kinyeres.mezojelolt(SZAMLA) is None
