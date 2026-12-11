# KKV ESG-jelentés asszisztens

Bemenet: egy kisvállalat éves dokumentumai (számlák PDF-ben és szkennelt JPG-ként, HR-, flotta- és hulladék-xlsx, cégadatok).
Kimenet: VSME B1–B11 jelentés, beszállítói ESG-kérdőív, a versenyformátumú gépi kimenet (54 mező, JSON/CSV, `MKIK-ESG-2026`) és PDF/HTML-jelentés.
Minden szám mellett képlet és forrás (fájl, sor); a buktatók anomáliakódként jelennek meg (`HELYESBITO_SZAMLA`, `MERTEKEGYSEG_MJ`, `HIANYZO_SZAMLA`, `KIUGRO_ERTEK` stb.).
A számolás determinisztikus Python a `modszertan.md` szerint; internet és LLM nem kell hozzá.

## Futtatás

```
./start.sh        # macOS / Linux
start.bat         # Windows
```
Ha fut a Docker, azzal indít (`docker compose up -d --build`), különben helyi Pythonnal (`.venv`, frontend build npm-mel), majd megnyitja a böngészőt:
http://127.0.0.1:8000 (API-leírás: `/docs`). Foglalt 8000-es portnál a következő szabadot választja; `PORT=8010 ./start.sh` felülírja,
`NO_DOCKER=1` a Dockert kihagyja, `NO_BROWSER=1` a böngészőt. Leállítás: Ctrl+C, Dockerrel `docker compose down`.

### Dockerrel

```
docker compose up --build              # http://127.0.0.1:8000; más port: PORT=8010 docker compose up --build
docker compose down                    # leállítás; a feltöltések törlése is: docker compose down -v
```
Egy image: buildelt frontend, Python 3.12, Tesseract magyar nyelvvel. A port csak a 127.0.0.1-en figyel, a feltöltések a `feltoltesek` volume-ba kerülnek.

### Docker nélkül

| | macOS | Debian / Ubuntu | Windows |
|---|---|---|---|
| Python 3.10+ | `brew install python` | `sudo apt install python3 python3-venv` | `winget install Python.Python.3.12` |
| Node.js 18+ (felület buildje) | `brew install node` | `sudo apt install nodejs npm` (Ubuntu 24.04+, Debian 12+; régebbin nodejs.org) | `winget install OpenJS.NodeJS.LTS` |
| Tesseract + magyar nyelv (szkennelt képek) | `brew install tesseract tesseract-lang` | `sudo apt install tesseract-ocr tesseract-ocr-hun` | `winget install UB-Mannheim.TesseractOCR`, telepítéskor a Hungarian nyelvvel; `tesseract.exe` legyen a PATH-ban |
| make | `xcode-select --install` | `sudo apt install make` | nincs: `start.bat` |

```
make install      # .venv + Python-csomagok + frontend build (npm ci, vite build)
make run          # http://127.0.0.1:8000 (API + buildelt felület)
make dev          # fejlesztés: backend :8000 (reload) + vite :5173
```
Tesseract nélkül a program fut, a szkennelt képek kimaradnak (`/api/allapot` → `"ocr": false`). A feltöltések helye: `backend/feltoltesek/` (`FELTOLTES_MAPPA`).

## Parancssor

```
cd backend
../.venv/bin/python -m esg futtat <cégmappa> -o kimenet.json --csv kimenet.csv \
  --valaszok ../peldak/valaszok/01.json --reszletes reszletes.json --jelentes <mappa>
python3 ../tools/osszevet.py kimenet.json <referencia.json>      # mezőnkénti egyezés, pontszám
```
`--reszletes`: minden mező képlete, forrássorai és a beolvasott tételek. `--jelentes`: `jelentes_<cég>.pdf`, `.html`, `.json`.
A cégvezetői válaszok (`--valaszok`) sablonja: `peldak/valaszok/sablon.json`.

Rejtett (04-es) cég egy paranccsal:
```
make ceg CEG=<cégmappa> [VALASZOK=<valaszok.json>] [AZON=04] [KI=kimenet]
```
Eredmény a `kimenet/` mappában: `kimenet_04.json`, `kimenet_04.csv`, `reszletes_04.json`, `jelentes_04.pdf/.html/.json`; a végén lefut az `ellenorzo.py`.
Leadási lépések: [docs/LEADAS.md](docs/LEADAS.md).

### Fejlesztési javaslatok, támogatások, évek összevetése

```
cd backend
../.venv/bin/python -m esg.bonusz <cégmappa> --valaszok v.json [--elozo elozo_kimenet.json] -o bonusz.json --csv javaslatok.csv
```
API: `GET /api/futtatas/{id}/bonusz`, `GET /api/futtatas/{id}/bonusz.csv`, `POST /api/futtatas/{id}/bonusz/elozo` (előző évi kimenet-JSON).
Szabályok, küszöbök: `backend/esg/adatok/javaslatok.json`; támogatások forrás-URL-lel és állapottal (kamarai programok jelölve): `backend/esg/adatok/tamogatasok.json`.
Javaslatonként: kiváltó mező, érték, küszöb, forrásfájlok; becsült hatás = a cég saját értéke × a csomag emissziós tényezője.
A PDF/HTML-jelentésben külön szakasz; az 54 mezős beadandó nem változik.

## LLM (opcionális)

LLM nélkül is teljes értékű: kinyerés, számolás, anomáliák, jelentés és kimenet nem függ tőle. Az LLM számot nem számol és mezőt nem ír;
két feladata van: a hiányzó adatokra vonatkozó kérdések megfogalmazása (tartalék: rögzített sablon) és kinyerési segítség
(szövegből mezőjelölt, amelyet determinisztikus kód ellenőriz). Állapot: `GET /api/llm`, illetve `/api/allapot` → `llm`.

| Változó | Jelentés |
|---|---|
| `LLM_BASE_URL` | OpenAI-kompatibilis végpont; üres = LLM kikapcsolva |
| `LLM_MODEL` | modellnév; helyi alap: `qwen2.5:7b-instruct` |
| `LLM_API_KEY` | API-kulcs (Ollamához nem kell) |
| `LLM_NEM_EU_ENGEDELY` | `0` (alap): nem-EU végpontot nem hív; `1`: kifejezett engedély, figyelmeztetéssel |

Dockerrel a `.env` fájlból olvassa (`cp .env.example .env`); Docker nélkül környezeti változóként kell megadni (`set -a; . ./.env; set +a; make run`).

Helyi modell (Ollama, az adat nem hagyja el a gépet; kb. 4,7 GB letöltés):
```
brew install ollama                                  # macOS
curl -fsSL https://ollama.com/install.sh | sh        # Linux
ollama serve &                                       # ha nem fut szolgáltatásként
ollama pull qwen2.5:7b-instruct
```
```
LLM_BASE_URL=http://localhost:11434/v1               # Dockerből: http://host.docker.internal:11434/v1
LLM_MODEL=qwen2.5:7b-instruct
```
EU-s felhő (Mistral AI, Franciaország):
```
LLM_BASE_URL=https://api.mistral.ai/v1
LLM_MODEL=mistral-small-latest
LLM_API_KEY=<kulcs>
```
Ha az Ollama nem fut, az állapot „nem elérhető”, és a program LLM nélkül fut tovább.

## Adatvédelem

A feltöltött fájlok a gépen maradnak; a beolvasás (pdfplumber, openpyxl, Tesseract OCR), a számolás és a PDF-készítés helyben fut, külső hívás nélkül.
A szerver csak a 127.0.0.1-en figyel. Egy futtatás adatai törölhetők (`DELETE /api/futtatas/{id}`, illetve a felületről).
LLM csak helyi vagy EU-s végponttal hívható; nem-EU végpontot a program felismer, jelez és letilt, helyette helyi vagy EU-s alternatívát ajánl.
Részletek: [docs/ADATVEDELEM.md](docs/ADATVEDELEM.md).

## Költség és erőforrás

Alapbeállítással 0 Ft: nincs fizetős szolgáltatás és külső API-hívás. Mistral használatakor a tokenalapú díj a Mistral árlistája szerint.
Mérés (Apple M, colima, arm64): image 537 MB a lemezen (132 MB letöltés, `docker images`); memória üresjáratban 64 MiB (`docker stats`), csúcs 128 MiB (01-es cég API-feldolgozása + mind a 40 PDF szövegkinyerése, cgroup `memory.peak`).
PDF-jelentés (VSME B1–B11 + kérdőív + anomáliák, 01-es cég, 6 oldal, 50 KB): 0,5 s a konténerben.
`make install` friss klónban 16 s, `make test` 9,5 s, `make ellenoriz` (3 mintacég) 1,1 s (Apple M, Python 3.15).

## Tesztek

```
make test         # pytest (backend/tests)
make minta        # a 3 mintacég kimenete a kimenet/ mappába
make ellenoriz    # make minta + ellenorzo.py a fejlesztési referenciákkal (formátum + automatikus pont)
tools/pontok.sh   # pontszám-táblázat a 01–03-ra
make tesztcegek   # 40 generált fiktív cég helyes megoldással, futtatás + pontozás -> kimenet/tesztcegek/EREDMENY.md
                  # (a generáláshoz: poppler, brew install poppler / apt install poppler-utils)
python3 tools/fusteszt.py --url http://127.0.0.1:8000    # füstteszt a futó szolgáltatás ellen
```
CI (`.github/workflows/ci.yml`, minden push és PR): pytest, 01–03 kimenet + egyezés a referenciával, frontend build,
Docker compose build + füstteszt (felület, feltöltés, kimenet, `ellenorzo.py`, Tesseract `hun` a konténerben, törlés).

## Architektúra

```
 böngésző (React + Vite, magyar felület)          parancssor: python -m esg futtat / make ceg
            │  HTTP, 127.0.0.1                                │
            ▼                                                 ▼
 FastAPI  backend/esg/api ──────────────► pipeline.py ◄───────┘
                                              │
             fájlok (PDF, JPG, xlsx) ──► extract/  pdfplumber · openpyxl · Tesseract OCR ──► tételek + forrássor
                                              │
                                              ▼
                                         calc/  54 mező + képlet + forrás, anomáliák (modszertan.md)
                                              ├──► bonusz/  javaslatok, támogatások, évek összevetése, havi bontás
                                              ▼
              kimenet.py  JSON/CSV (MKIK-ESG-2026)   jelentes.py / jelentes_pdf.py  VSME B1–B11 + kérdőív (HTML/PDF)

 llm/ (opcionális oldalág): helyi Ollama vagy EU-s végpont → kérdés-megfogalmazás, mezőjelölt; számot nem ír
```

| Mappa / fájl | Tartalom | Szerep |
|---|---|---|
| `backend/esg/models.py`, `docs/ADATSZERZODES.md` | adatszerződés (egyetlen igazságforrás) | A |
| `backend/esg/extract/` | PDF (pdfplumber), xlsx (openpyxl), OCR (Tesseract) → tételek | B |
| `backend/esg/calc/` | 54 mező + anomáliák a `modszertan.md` szerint | C |
| `backend/esg/api/`, `pipeline.py`, `__main__.py`, `kimenet.py`, `jelentes.py`, `jelentes_pdf.py` | FastAPI, CLI, gépi kimenet, VSME/kérdőív, PDF | A |
| `frontend/` | React + Vite, magyar felület | D |
| `backend/esg/llm/`, `docs/ADATVEDELEM.md` | LLM-kapcsolat, EU/helyi végpont-ellenőrzés | E |
| `Dockerfile`, `docker-compose.yml`, `start.sh`, `start.bat`, `Makefile`, `.github/workflows/` | indítás, Docker, CI | E |
| `backend/tests/` | pytest | A, C |
| `backend/esg/bonusz/` | javaslatok, támogatások, évek összevetése, havi bontás | E |
| `backend/esg/adatok/` | mezőkatalógus, emissziós tényezők, kérdőív, javaslat-szabályok, támogatások (cserélhető) | – |
| `peldak/valaszok/` | a mintacégek cégvezetői válaszai (`Valaszok` JSON) + sablon | – |
| `tools/` | `osszevet.py` (pontszám), `pontok.sh`, `fusteszt.py`, `feltolt.py` (hackx.hu feltöltés) | A |
| `tools/tesztcegek/`, `tesztcegek/ESETEK.md` | 40 tesztcég generátora, futtató, esetlista | A |
| `csomag/` | versenyzői csomag, változatlanul | – |

## Licenc

MIT, lásd [LICENSE](LICENSE).
