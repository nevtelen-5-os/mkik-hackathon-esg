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

### Bérelt szerveren

Üres Linux-szerverre (pl. Ubuntu 24.04, 2 GB memória) négy parancs, IT-csapat nélkül:
```
curl -fsSL https://get.docker.com | sudo sh                                # Docker + compose
git clone https://github.com/nevtelen-5-os/mkik-hackathon-esg.git && cd mkik-hackathon-esg
sudo docker compose up -d --build                                          # első build 1–3 perc
curl http://127.0.0.1:8000/api/allapot                                     # {"ok": true, "ocr": true, …}
```
Elérés kívülről, jelszó, HTTPS, frissítés, mentés és törlés lépésenként: [docs/SZERVER.md](docs/SZERVER.md).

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

LLM nélkül is teljes értékű: kinyerés, számolás, anomáliák, jelentés és kimenet nem függ tőle. Az LLM számot nem számol és mezőt nem ír.
Két feladata van: a hiányzó adatokra vonatkozó cégvezetői kérdések megfogalmazása (`GET /api/futtatas/{id}/kerdesek`; tartalék: rögzített sablon)
és kinyerési segítség (szövegből mezőjelölt, amelyet a kód csak szó szerinti egyezésnél fogad el).
Állapot: `GET /api/llm`, illetve `/api/allapot` → `llm`; a felület fejlécében címke (`LLM: helyi · qwen2.5:7b-instruct`, `LLM: ki`, `LLM: nem EU – letiltva`).

| Változó | Alap | Jelentés |
|---|---|---|
| `LLM_BASE_URL` | nincs megadva: `http://localhost:11434/v1`; üres: kikapcsolva | OpenAI-kompatibilis `/v1` URL |
| `LLM_MODEL` | helyi: `qwen2.5:7b-instruct`; Mistral: `mistral-small-latest` | modellnév |
| `LLM_API_KEY` | – | API-kulcs (Ollamához nem kell) |
| `LLM_NEM_EU_ENGEDELY` | `0` | `1`: nem-EU végpont kifejezett engedélyezése, figyelmeztetéssel |
| `LLM_REGIO` | – | Azure OpenAI régiója, ha a hostból nem derül ki |
| `LLM_LOCALHOST_CSERE` | compose: `host.docker.internal` | konténerben a `localhost` helyett ez a host |

Dockerrel a `.env` fájlból olvassa (`cp .env.example .env`). Docker nélkül környezeti változóként (`set -a; . ./.env; set +a; make run`);
ha nincs megadva, a helyi Ollamát keresi. Ha az Ollama nem fut, az állapot „nem elérhető”, és a program LLM nélkül fut tovább.

Helyi modell (Ollama, az adat nem hagyja el a gépet; 4,7 GB letöltés):
```
brew install ollama                                  # macOS
curl -fsSL https://ollama.com/install.sh | sh        # Linux
ollama serve &                                       # ha nem fut szolgáltatásként
ollama pull qwen2.5:7b-instruct
```
Docker + Linux: a konténer a gazdagép Ollamáját `OLLAMA_HOST=0.0.0.0 ollama serve` mellett éri el (macOS/Windows Docker Desktopon alapból).

EU-s felhő (Mistral AI, Franciaország), `.env`:
```
LLM_BASE_URL=https://api.mistral.ai/v1
LLM_MODEL=mistral-small-latest
LLM_API_KEY=<kulcs>
```
További EU-s végpontok (Scaleway, OVHcloud, IONOS, Azure OpenAI EU-régióval): [docs/ADATVEDELEM.md](docs/ADATVEDELEM.md).

## Adatvédelem

Alapból semmi nem hagyja el a gépet: beolvasás (pdfplumber, openpyxl, Tesseract OCR), számolás és PDF-készítés helyben fut.
A szerver csak a 127.0.0.1-en figyel. Feltöltések: `backend/feltoltesek/<id>/`, Dockerrel a `feltoltesek` kötet; törlés: `DELETE /api/futtatas/{id}` vagy a felületről, Dockerrel mind: `docker compose down -v`.
Az LLM-végpontot a program host alapján osztályozza (`helyi` / `eu` / `nem_eu`); nem-EU végpontot nem hív, a naplóban és a felületen jelzi, és helyi vagy EU-s alternatívát ajánl.
A kérdés-megfogalmazáshoz csak a kérdés szövege megy át, számla és tétel nem. Részletek: [docs/ADATVEDELEM.md](docs/ADATVEDELEM.md).

## Költség és erőforrás

Alapbeállítással 0 Ft: nincs fizetős szolgáltatás és külső API-hívás (az LLM alapból a helyi Ollama). Mistral használatakor a tokenalapú díj a Mistral árlistája szerint.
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

 llm/ (opcionális oldalág): helyi Ollama vagy EU-s végpont → kérdés-megfogalmazás, mezőjelölt; számot nem ír; nem-EU tiltva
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
