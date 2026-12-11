# KKV ESG-jelentés asszisztens

Kisvállalati számlákból (PDF, szkennelt JPG, xlsx) VSME B1–B11 jelentés, beszállítói ESG-kérdőív és a
versenyformátumú gépi kimenet (54 mező, JSON/CSV – `MKIK-ESG-2026`), minden számhoz képlettel és forrással.
A számolás determinisztikus Python; az adatok a gépen maradnak (OCR helyben, LLM csak helyi vagy EU-s végponttal).

## Indítás

```
./start.sh        # macOS / Linux
start.bat         # Windows (dupla kattintás)
```
Ha fut a Docker, azzal indít (`docker compose up -d --build`), ha nem, helyi Pythonnal (`.venv`); utána megnyitja a
böngészőt: http://127.0.0.1:8000 (API-leírás: `/docs`). Foglalt 8000-es portnál a következő szabadot választja (`PORT=8010` felülírja).

### Dockerrel

```
docker compose up        # leállítás: docker compose down; feltöltések törlése: docker compose down -v
```
Egy image: buildelt frontend, Python 3.12, Tesseract magyar nyelvvel; a port csak a 127.0.0.1-en figyel.

### Docker nélkül

Kell: Python 3.10+; a felület buildjéhez Node 18+; szkennelt képekhez Tesseract magyar nyelvvel
(`brew install tesseract tesseract-lang` / `apt install tesseract-ocr tesseract-ocr-hun`).
```
make install && make run      # .venv + csomagok + frontend build, majd http://127.0.0.1:8000
make dev                      # fejlesztés: backend :8000 + vite :5173
```

### Költség és erőforrás

Alapból nincs külső hívás: OCR (Tesseract), számolás és PDF (fpdf2, beágyazott DejaVu Sans) helyben fut, LLM csak `.env`-ben megadott helyi/EU-s végponttal.
Mérés (Apple M, colima, arm64): image 537 MB a lemezen (132 MB letöltés, `docker images`); memória üresjáratban 64 MiB (`docker stats`), csúcs 128 MiB (01-es cég API-feldolgozása + mind a 40 PDF szövegkinyerése, cgroup `memory.peak`).
PDF-jelentés (VSME B1–B11 + kérdőív + anomáliák, 01-es cég, 6 oldal, 50 KB): 0,5 s a konténerben; `GET /api/futtatas/{id}/jelentes.pdf`, CLI: `--jelentes <mappa>`.

## Parancssor

```
cd backend
../.venv/bin/python -m esg futtat <ceg_mappa> -o kimenet.json --csv kimenet.csv --valaszok ../peldak/valaszok/01.json
python3 ../tools/osszevet.py kimenet.json <referencia.json>      # mezőnkénti egyezés, pontszám
```
`make minta` – a 3 mintacég kimenete a `kimenet/` mappába · `make ellenoriz` – ellenorzo.py a referenciákkal · `make test` – pytest.
`tools/pontok.sh` – pontszám-táblázat a 01–03-ra · `python3 tools/fusteszt.py` – füstteszt a futó szolgáltatás ellen (felület, feltöltés, kimenet, törlés).

### Fejlesztési javaslatok, támogatások, évek összevetése

```
../.venv/bin/python -m esg.bonusz <ceg_mappa> --valaszok v.json [--elozo elozo_kimenet.json] -o bonusz.json --csv javaslatok.csv
```
API: `GET /api/futtatas/{id}/bonusz`, `GET /api/futtatas/{id}/bonusz.csv`, `POST /api/futtatas/{id}/bonusz/elozo` (előző évi kimenet-JSON).
Szabályok, küszöbök: `backend/esg/adatok/javaslatok.json`; támogatások forrás-URL-lel és állapottal: `backend/esg/adatok/tamogatasok.json`.
Javaslatonként: kiváltó mező, érték, küszöb, forrásfájlok; becsült hatás = a cég saját értéke × a csomag emissziós tényezője.
A PDF/HTML jelentésben külön szakasz; az 54 mezős beadandó nem változik.

CI (`.github/workflows/ci.yml`): pytest, 01–03 + ellenorzo.py, frontend build, Docker build + füstteszt.

## Mappák és felelősök

| Mappa | Tartalom | Szerep |
|---|---|---|
| `backend/esg/models.py`, `docs/ADATSZERZODES.md` | adatszerződés (egyetlen igazságforrás) | A |
| `backend/esg/extract/` | PDF (pdfplumber), xlsx (openpyxl), OCR (Tesseract) → tételek | B |
| `backend/esg/calc/` | 54 mező + anomáliák a `modszertan.md` szerint | C |
| `backend/esg/api/`, `pipeline.py`, `__main__.py`, `jelentes.py` | FastAPI, CLI, VSME/kérdőív összeállítás | A |
| `frontend/` | React + Vite, magyar felület | D |
| `backend/esg/llm/`, `docs/` | LLM-konfiguráció, EU-végpont ellenőrzés, dokumentáció | E |
| `backend/esg/bonusz/` | javaslatok, támogatások, évek összevetése, havi bontás | E |
| `backend/esg/adatok/` | mezőkatalógus, emissziós tényezők, kérdőív, javaslat-szabályok, támogatások (cserélhető) | – |
| `peldak/valaszok/` | a mintacégek cégvezetői válaszai (`Valaszok` JSON) | – |
| `tools/` | `osszevet.py` (pontszám), `feltolt.py` (hackx.hu feltöltés) | – |
| `csomag/` | versenyzői csomag – nem módosítjuk | – |

## Licenc

MIT
