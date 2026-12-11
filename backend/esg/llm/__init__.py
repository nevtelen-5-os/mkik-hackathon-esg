"""LLM-kapcsolat (E szerep): OpenAI-kompatibilis végpont .env-ből (Ollama helyben / Mistral EU).

Az LLM csak szöveges feladatra való (dokumentumtípus-felismerés segítése, magyarázó szöveg a jelentésbe);
számot NEM számol, és a kimeneti mezőket nem írja.
"""
from __future__ import annotations

import os
from urllib.parse import urlparse

# EU-ban feldolgozó / helyi hosztok. TODO(E): bővíteni, dokumentálni (docs/), forrással.
EU_HOSZTOK = {"api.mistral.ai": "Mistral AI (FR, EU)"}
HELYI_HOSZTOK = {"localhost", "127.0.0.1", "::1", "ollama", "host.docker.internal"}


def beallitasok() -> dict:
    return {
        "base_url": os.getenv("LLM_BASE_URL", "").rstrip("/"),
        "model": os.getenv("LLM_MODEL", ""),
        "api_key_megadva": bool(os.getenv("LLM_API_KEY")),
    }


def vegpont_ellenorzes(base_url: str | None = None) -> dict:
    """{'allapot': 'nincs'|'helyi'|'eu'|'nem_eu', 'hoszt':..., 'uzenet':...}. Nem-EU végpontnál a hívás tiltva."""
    url = base_url if base_url is not None else beallitasok()["base_url"]
    if not url:
        return {"allapot": "nincs", "hoszt": None, "uzenet": "LLM nincs beállítva"}
    hoszt = urlparse(url).hostname or ""
    if hoszt in HELYI_HOSZTOK or hoszt.endswith(".local"):
        return {"allapot": "helyi", "hoszt": hoszt, "uzenet": "Helyi feldolgozás"}
    if hoszt in EU_HOSZTOK:
        return {"allapot": "eu", "hoszt": hoszt, "uzenet": EU_HOSZTOK[hoszt]}
    return {"allapot": "nem_eu", "hoszt": hoszt, "uzenet": "Nem igazolt EU-s végpont – hívás letiltva"}


def chat(messages: list[dict], **kwargs) -> str:
    """Egy chat-completion hívás. Nem-EU végpontra kivételt dob."""
    import httpx

    ell = vegpont_ellenorzes()
    if ell["allapot"] in ("nincs", "nem_eu"):
        raise RuntimeError(ell["uzenet"])
    b = beallitasok()
    headers = {"Authorization": f"Bearer {os.getenv('LLM_API_KEY')}"} if b["api_key_megadva"] else {}
    r = httpx.post(f"{b['base_url']}/chat/completions", headers=headers, timeout=120,
                   json={"model": b["model"], "messages": messages, "temperature": 0, **kwargs})
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]
