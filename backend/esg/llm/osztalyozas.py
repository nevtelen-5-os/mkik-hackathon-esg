"""LLM-végpont osztályozása adatvédelmi szempontból: helyi | eu | nem_eu | nincs.

Csak a host (és Azure-nál a régió) alapján dönt, hálózati hívás nélkül. Ami nem ismert, az nem_eu.
"""
from __future__ import annotations

import ipaddress
from urllib.parse import urlparse

HELYI_NEVEK = {"localhost", "host.docker.internal", "ollama"}
HELYI_UTOTAGOK = (".local", ".localhost")

# host -> (szolgáltató, régió): EU-s székhelyű szolgáltató EU-s adatközpontban.
EU_HOSZTOK: dict[str, tuple[str, str]] = {
    "api.mistral.ai": ("Mistral AI", "EU (FR)"),                      # Mistral AI SAS, Párizs
    "api.scaleway.ai": ("Scaleway Generative APIs", "EU (FR)"),       # Scaleway SAS, Párizs
    # IONOS AI Model Hub. Forrás: https://docs.ionos.com/cloud/ai/ai-model-hub/governance-and-compliance/data-handling
    # („All inference is performed in … data centers in Germany”)
    "openai.inference.de-txl.ionos.com": ("IONOS AI Model Hub", "EU (DE)"),
}
# host-utótag -> (szolgáltató, régió)
EU_UTOTAGOK: dict[str, tuple[str, str]] = {
    ".ai.cloud.ovh.net": ("OVHcloud AI Endpoints", "EU (FR)"),         # OVH SAS, Roubaix
    ".inference.de-txl.ionos.com": ("IONOS AI Model Hub", "EU (DE)"),
}

# Azure OpenAI / AI Foundry: a host az erőforrás nevét tartalmazza, a régiót nem. EU-s csak akkor, ha a név
# vagy az LLM_REGIO EU-s Azure-régió; a telepítés legyen Standard (regionális) vagy Data Zone EU, ne Global.
# Forrás: https://learn.microsoft.com/en-us/azure/foundry/foundry-models/concepts/deployment-types
# („Global types: May be processed in any Azure region”; Data Zone: „only within the … data zone (US, EU, …)”)
AZURE_UTOTAGOK = (".openai.azure.com", ".cognitiveservices.azure.com", ".services.ai.azure.com")
AZURE_EU_REGIOK = (
    "swedencentral", "francecentral", "francesouth", "germanywestcentral", "germanynorth", "westeurope",
    "northeurope", "italynorth", "polandcentral", "spaincentral", "austriaeast", "belgiumcentral",
    "denmarkeast", "finlandcentral", "greececentral",
)

# Ismert nem-EU szolgáltatók (US). Minden más ismeretlen host is nem_eu.
NEM_EU_HOSZTOK: dict[str, tuple[str, str]] = {
    "api.openai.com": ("OpenAI", "US"),
    "api.anthropic.com": ("Anthropic", "US"),
    "generativelanguage.googleapis.com": ("Google Gemini API", "US / globális"),
    "api.groq.com": ("Groq", "US"),
    "api.together.xyz": ("Together AI", "US"),
    "openrouter.ai": ("OpenRouter", "US"),
}


def hoszt(url: str) -> str:
    try:
        return (urlparse(url if "://" in url else f"http://{url}").hostname or "").lower().rstrip(".")
    except ValueError:
        return ""


def _helyi(h: str) -> bool:
    if h in HELYI_NEVEK or h.endswith(HELYI_UTOTAGOK):
        return True
    try:
        ip = ipaddress.ip_address(h)
    except ValueError:
        return False
    return ip.is_loopback or ip.is_private or ip.is_link_local


def osztalyoz(url: str | None, regio: str | None = None) -> dict:
    """{'allapot', 'hoszt', 'szolgaltato', 'regio'}. regio: LLM_REGIO (Azure-nál számít)."""
    if not url or not url.strip():
        return {"allapot": "nincs", "hoszt": None, "szolgaltato": None, "regio": None}
    h = hoszt(url.strip())
    if not h:
        return {"allapot": "nem_eu", "hoszt": None, "szolgaltato": "ismeretlen", "regio": None}
    if _helyi(h):
        szolg = "Ollama" if h == "ollama" or url.rstrip("/").endswith(":11434/v1") else "helyi végpont"
        return {"allapot": "helyi", "hoszt": h, "szolgaltato": szolg, "regio": "helyi gép / saját hálózat"}
    if h in EU_HOSZTOK:
        s, r = EU_HOSZTOK[h]
        return {"allapot": "eu", "hoszt": h, "szolgaltato": s, "regio": r}
    for ut, (s, r) in EU_UTOTAGOK.items():
        if h.endswith(ut):
            return {"allapot": "eu", "hoszt": h, "szolgaltato": s, "regio": r}
    if h.endswith(AZURE_UTOTAGOK):
        reg = (regio or "").lower().replace(" ", "").replace("-", "")
        nev = h.split(".")[0].replace("-", "")
        talalt = next((r for r in AZURE_EU_REGIOK if r == reg or r in nev), None)
        if talalt:
            return {"allapot": "eu", "hoszt": h, "szolgaltato": "Azure OpenAI", "regio": f"EU ({talalt})"}
        return {"allapot": "nem_eu", "hoszt": h, "szolgaltato": "Azure OpenAI",
                "regio": regio or "nem dönthető el"}
    if h in NEM_EU_HOSZTOK:
        s, r = NEM_EU_HOSZTOK[h]
        return {"allapot": "nem_eu", "hoszt": h, "szolgaltato": s, "regio": r}
    return {"allapot": "nem_eu", "hoszt": h, "szolgaltato": "ismeretlen", "regio": None}
