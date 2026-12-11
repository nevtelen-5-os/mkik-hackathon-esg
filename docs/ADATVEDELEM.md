# Adatvédelem

## Mi hol fut

| Lépés | Hol | Kód |
|---|---|---|
| PDF-szöveg, xlsx | helyben (pdfplumber, openpyxl) | `backend/esg/extract/` |
| OCR (szkennelt JPG/PDF) | helyben (Tesseract, magyar nyelv) | `backend/esg/extract/ocr.py` |
| Számolás (54 mező, anomáliák) | helyben, determinisztikus Python | `backend/esg/calc/` |
| PDF-jelentés | helyben (fpdf2, beágyazott betűkészlet) | `backend/esg/jelentes_pdf.py` |
| Felület, PDF-előnézet | böngésző, a szerverről kiszolgálva (pdf.js a buildben) | `frontend/` |
| LLM (opcionális) | `LLM_BASE_URL` végpont; alap: helyi Ollama | `backend/esg/llm/` |

Az LLM nem számol számot, és nem ír kimeneti mezőt. Két feladata van:
- hiánypótló kérdések megfogalmazása (`GET /api/futtatas/{id}/kerdesek`); csak a kérdés szövege megy át, számla és tétel nem; LLM nélkül determinisztikus sablon;
- kinyerési jelölt szövegből (`esg.llm.kinyeres.mezojelolt`); a számot a kód olvassa ki a forrásszövegből, és csak szó szerinti egyezésnél fogadja el.

## Mi hagyja el a gépet

Alapból semmi. Külső hívás csak akkor van, ha `LLM_BASE_URL` EU-s végpontra mutat, vagy nem-EU végpontra `LLM_NEM_EU_ENGEDELY=1` mellett.

## Feltöltések

| Futtatás | Hely | Törlés |
|---|---|---|
| `make run`, `./start.sh` (Docker nélkül) | `backend/feltoltesek/<id>/` (`FELTOLTES_MAPPA`) | `DELETE /api/futtatas/{id}`, vagy a mappa törlése |
| `docker compose up` | `feltoltesek` kötet, `/data/feltoltesek/<id>/` | `DELETE /api/futtatas/{id}`; mind: `docker compose down -v` |

A futtatások eredménye memóriában is van; újraindítás után nem érhető el. A szerver csak a `127.0.0.1`-en figyel.

## LLM-végpontok osztályozása

Host (és Azure-nál régió) alapján, hálózati hívás nélkül: `backend/esg/llm/osztalyozas.py`.

| Osztály | Hostok | Hívás |
|---|---|---|
| `helyi` | `localhost`, `127.0.0.0/8`, `::1`, privát IP (10/8, 172.16/12, 192.168/16, fc00::/7), `host.docker.internal`, `ollama`, `*.local` | engedélyezett |
| `eu` | `api.mistral.ai` (Mistral AI, FR), `api.scaleway.ai` (Scaleway, FR), `*.ai.cloud.ovh.net` (OVHcloud AI Endpoints, FR), `openai.inference.de-txl.ionos.com` (IONOS AI Model Hub, DE), Azure OpenAI EU-régióval | engedélyezett |
| `nem_eu` | `api.openai.com`, `api.anthropic.com`, `generativelanguage.googleapis.com`, `api.groq.com`, `api.together.xyz`, `openrouter.ai`, minden ismeretlen host | tiltva; `LLM_NEM_EU_ENGEDELY=1` mellett engedélyezett, figyelmeztetéssel |
| `nincs` | üres `LLM_BASE_URL` | – |

Azure OpenAI (`*.openai.azure.com`, `*.cognitiveservices.azure.com`, `*.services.ai.azure.com`): `eu`, ha az erőforrás neve vagy az `LLM_REGIO` EU-s Azure-régió (pl. `swedencentral`, `westeurope`, `germanywestcentral`); különben `nem_eu`. A telepítés típusa legyen Standard (regionális) vagy Data Zone EU; a Global típus bármely régióban feldolgozhat
([Microsoft: deployment types](https://learn.microsoft.com/en-us/azure/foundry/foundry-models/concepts/deployment-types)).
IONOS: [data handling](https://docs.ionos.com/cloud/ai/ai-model-hub/governance-and-compliance/data-handling).

## Blokkolás

- `nem_eu` végpontra a hívás alapból nem megy ki (az elérhetőség-ellenőrzés sem).
- `LLM_NEM_EU_ENGEDELY=1`: a hívás kimegy; a log minden hívásnál figyelmeztet, az API és a felület piros jelzést ad.
- Induláskor a log egy sorban kiírja az osztályt; `nem_eu` esetén a javasolt alternatívákat is.
- `GET /api/llm` és `GET /api/allapot` → `llm`:
  `{allapot, hoszt, szolgaltato, regio, engedelyezett, elerheto, modell, uzenet, javaslatok}`.
- Felület: fejléc-címke (`LLM: helyi · qwen2.5:7b-instruct`, `LLM: ki`, `LLM: nem EU – letiltva`), `nem_eu` esetén piros sáv az alternatívákkal.

Alternatívák:
```
ollama pull qwen2.5:7b-instruct && ollama serve
LLM_BASE_URL=http://localhost:11434/v1 LLM_MODEL=qwen2.5:7b-instruct
LLM_BASE_URL=https://api.mistral.ai/v1 LLM_MODEL=mistral-small-latest LLM_API_KEY=…
```

## Környezeti változók

| Változó | Alap | Jelentés |
|---|---|---|
| `LLM_BASE_URL` | nincs megadva: `http://localhost:11434/v1`; üres: kikapcsolva | OpenAI-kompatibilis `/v1` URL |
| `LLM_MODEL` | helyi: `qwen2.5:7b-instruct`; Mistral: `mistral-small-latest` | modellnév |
| `LLM_API_KEY` | – | Bearer-kulcs; az API nem adja vissza |
| `LLM_NEM_EU_ENGEDELY` | `0` | `1`: nem-EU végpont engedélyezése |
| `LLM_REGIO` | – | Azure-régió, ha a hostból nem derül ki |
| `LLM_LOCALHOST_CSERE` | compose: `host.docker.internal` | konténerben a `localhost` helyett ez a host |
| `FELTOLTES_MAPPA` | `feltoltesek` (Docker: `/data/feltoltesek`) | feltöltések helye |

Elérhetőség: `GET {LLM_BASE_URL}/models`, 1 s timeout, 30 s gyorsítótár. Nem elérhető LLM mellett az app teljes értékű (sablon-kérdések).
Dockerből a gazdagép Ollamája: macOS/Windows Docker Desktopon alapból elérhető; Linuxon `OLLAMA_HOST=0.0.0.0 ollama serve`.
