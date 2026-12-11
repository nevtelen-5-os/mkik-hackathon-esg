"""LLM-kapcsolat (E szerep): OpenAI-kompatibilis végpont env-ből (alap: helyi Ollama; EU: Mistral stb.).

Az LLM csak szöveges feladatra való: hiánypótló kérdések megfogalmazása (kerdesek.py) és kinyerési segítség
(kinyeres.py, determinisztikus ellenőrzéssel). Számot NEM számol, a kimeneti mezőket nem írja.
Nélküle az app teljes értékű (sablon-tartalék).

Env:
  LLM_BASE_URL          OpenAI-kompatibilis /v1 URL. Nincs megadva: http://localhost:11434/v1 (Ollama). Üres: kikapcsolva.
  LLM_MODEL             modellnév (helyi alap: qwen2.5:7b-instruct)
  LLM_API_KEY           Bearer-kulcs (helyihez nem kell)
  LLM_NEM_EU_ENGEDELY   1 = nem-EU végpont kifejezett engedélyezése (alap: 0, a hívás tiltva)
  LLM_REGIO             Azure-nál a régió (pl. swedencentral), ha a hostból nem derül ki
  LLM_LOCALHOST_CSERE   konténerben a localhost helyett ez a host (docker-compose: host.docker.internal)
"""
from __future__ import annotations

import logging
import os
import threading
import time
from urllib.parse import urlparse, urlunparse

from .osztalyozas import osztalyoz

ALAP_URL = "http://localhost:11434/v1"
ALAP_MODELL_HELYI = "qwen2.5:7b-instruct"
ALAP_MODELL = {"api.mistral.ai": "mistral-small-latest"}
ELERHETOSEG_TIMEOUT = 1.0     # mp – /api/allapot ne lassuljon
ELERHETOSEG_CACHE = 30.0      # mp
CHAT_TIMEOUT = 90.0

JAVASLATOK = [
    {"allapot": "helyi", "nev": "Ollama (helyi)", "parancs": f"ollama pull {ALAP_MODELL_HELYI} && ollama serve",
     "env": f"LLM_BASE_URL={ALAP_URL} LLM_MODEL={ALAP_MODELL_HELYI}"},
    {"allapot": "eu", "nev": "Mistral AI (EU)", "url": "https://api.mistral.ai/v1",
     "env": "LLM_BASE_URL=https://api.mistral.ai/v1 LLM_MODEL=mistral-small-latest LLM_API_KEY=…"},
]

naplo = logging.getLogger("uvicorn.error")


class LLMTiltva(RuntimeError):
    """A végpont nincs beállítva, vagy nem-EU és nincs engedélyezve."""


def _igaz(v: str | None) -> bool:
    return (v or "").strip().lower() in ("1", "true", "igen", "yes", "on")


def _localhost_csere(url: str) -> str:
    csere = os.getenv("LLM_LOCALHOST_CSERE", "").strip()
    if not csere or not url:
        return url
    p = urlparse(url)
    if p.hostname in ("localhost", "127.0.0.1", "::1"):
        netloc = csere + (f":{p.port}" if p.port else "")
        return urlunparse(p._replace(netloc=netloc))
    return url


def beallitasok() -> dict:
    url = os.getenv("LLM_BASE_URL")
    url = ALAP_URL if url is None else url.strip().rstrip("/")
    url = _localhost_csere(url)
    o = osztalyoz(url, os.getenv("LLM_REGIO"))
    modell = os.getenv("LLM_MODEL", "").strip()
    if not modell and url:
        modell = ALAP_MODELL_HELYI if o["allapot"] == "helyi" else ALAP_MODELL.get(o["hoszt"] or "", "")
    return {
        "base_url": url,
        "model": modell,
        "api_key": os.getenv("LLM_API_KEY", "").strip(),
        "nem_eu_engedely": _igaz(os.getenv("LLM_NEM_EU_ENGEDELY")),
        "osztaly": o,
    }


def _engedelyezett(b: dict) -> bool:
    a = b["osztaly"]["allapot"]
    return a in ("helyi", "eu") or (a == "nem_eu" and b["nem_eu_engedely"])


# --- elérhetőség (rövid timeout, gyorsítótárazva) ---
_cache: dict[tuple, tuple[float, bool, str]] = {}
_zar = threading.Lock()


def _fejlec(b: dict) -> dict:
    return {"Authorization": f"Bearer {b['api_key']}"} if b["api_key"] else {}


def elerhetoseg(b: dict | None = None, *, friss: bool = False) -> tuple[bool | None, str]:
    """(elérhető, megjegyzés). None: nincs vagy tiltott végpont (azt nem is keressük meg)."""
    import httpx

    b = b or beallitasok()
    if not b["base_url"] or not _engedelyezett(b):
        return None, ""
    kulcs = (b["base_url"], b["model"], bool(b["api_key"]))
    with _zar:
        c = _cache.get(kulcs)
        if c and not friss and time.monotonic() - c[0] < ELERHETOSEG_CACHE:
            return c[1], c[2]
    ok, megj = False, ""
    try:
        r = httpx.get(f"{b['base_url']}/models", headers=_fejlec(b), timeout=ELERHETOSEG_TIMEOUT)
        if r.status_code == 200:
            ok = True
            try:
                nevek = {m.get("id") for m in r.json().get("data", [])}
            except (ValueError, AttributeError):
                nevek = set()
            if nevek and b["model"] and b["model"] not in nevek:
                ok, megj = False, f"a modell nincs letöltve: {b['model']}"
        else:
            megj = f"HTTP {r.status_code}"
    except httpx.HTTPError as e:
        megj = type(e).__name__
    with _zar:
        _cache[kulcs] = (time.monotonic(), ok, megj)
    return ok, megj


def _uzenet(b: dict, elerheto: bool | None, megj: str) -> str:
    o = b["osztaly"]
    if o["allapot"] == "nincs":
        return "LLM kikapcsolva"
    if o["allapot"] == "nem_eu":
        if b["nem_eu_engedely"]:
            return f"Nem EU-s végpont ({o['hoszt']}) – engedélyezve (LLM_NEM_EU_ENGEDELY=1)"
        return f"Nem EU-s végpont ({o['hoszt']}) – hívás letiltva"
    if elerheto is False:
        return f"Nem elérhető: {b['base_url']}" + (f" ({megj})" if megj else "")
    return ("Helyi végpont" if o["allapot"] == "helyi" else f"EU-s végpont: {o['szolgaltato']}")


def vegpont_ellenorzes(base_url: str | None = None, *, ellenoriz: bool = True) -> dict:
    """GET /api/llm és /api/allapot['llm'] tartalma.

    {allapot: nincs|helyi|eu|nem_eu, hoszt, szolgaltato, regio, engedelyezett, elerheto, modell, uzenet, javaslatok}
    """
    b = beallitasok()
    if base_url is not None:
        b = {**b, "base_url": base_url.rstrip("/"), "osztaly": osztalyoz(base_url, os.getenv("LLM_REGIO"))}
    o = b["osztaly"]
    elerheto, megj = elerhetoseg(b) if ellenoriz else (None, "")
    javaslatok: list[dict] = []
    if o["allapot"] == "nem_eu":
        javaslatok = JAVASLATOK
    elif o["allapot"] == "helyi" and elerheto is False:
        javaslatok = JAVASLATOK[:1]
    return {
        "allapot": o["allapot"], "hoszt": o["hoszt"], "szolgaltato": o["szolgaltato"], "regio": o["regio"],
        "engedelyezett": bool(b["base_url"]) and _engedelyezett(b),
        "elerheto": elerheto,
        "modell": b["model"] or None,
        "uzenet": _uzenet(b, elerheto, megj),
        "javaslatok": javaslatok,
    }


def hasznalhato() -> bool:
    """Van engedélyezett és elérhető végpont (gyorsítótárazott ellenőrzés)."""
    b = beallitasok()
    return bool(b["base_url"]) and _engedelyezett(b) and elerhetoseg(b)[0] is True


def chat(messages: list[dict], *, timeout: float = CHAT_TIMEOUT, **kwargs) -> str:
    """Egy chat-completion hívás. Nincs/tiltott végpontra LLMTiltva; nem-EU engedéllyel figyelmeztet a logban."""
    import httpx

    b = beallitasok()
    o = b["osztaly"]
    if not b["base_url"]:
        raise LLMTiltva("LLM kikapcsolva")
    if not _engedelyezett(b):
        raise LLMTiltva(f"Nem EU-s végpont ({o['hoszt']}) – hívás letiltva (LLM_NEM_EU_ENGEDELY=0)")
    if o["allapot"] == "nem_eu":
        naplo.warning("LLM: nem EU-s végpont hívása (%s) – LLM_NEM_EU_ENGEDELY=1", o["hoszt"])
    r = httpx.post(f"{b['base_url']}/chat/completions", headers=_fejlec(b), timeout=timeout,
                   json={"model": b["model"], "messages": messages, "temperature": 0, **kwargs})
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]


def indulasi_naplo() -> dict:
    """Induláskor egy sor a logba (hálózati ellenőrzés nélkül)."""
    v = vegpont_ellenorzes(ellenoriz=False)
    if v["allapot"] == "nem_eu":
        naplo.warning("LLM: %s | %s | alternatíva: %s vagy %s", v["uzenet"], v["szolgaltato"],
                      JAVASLATOK[0]["env"], JAVASLATOK[1]["env"])
    else:
        naplo.info("LLM: %s | %s | %s", v["allapot"], v["hoszt"] or "-", v["modell"] or "-")
    return v
