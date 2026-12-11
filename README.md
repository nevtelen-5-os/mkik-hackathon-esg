# KKV ESG-jelentés asszisztens

Kisvállalati számlákból (PDF, szkennelt JPG, xlsx) VSME B1–B11 jelentés, beszállítói ESG-kérdőív és a
versenyformátumú gépi kimenet (54 mező, JSON/CSV – `MKIK-ESG-2026`), minden számhoz képlettel és forrással.
A számolás determinisztikus Python; az adatok a gépen maradnak (OCR helyben, LLM csak helyi vagy EU-s végponttal).

## Futtatás Dockerrel

```
cp .env.example .env        # opcionális (LLM, HACKX_KOD)
docker compose up --build
```
Felület: http://localhost:8080 · API: http://localhost:8000/docs

## Futtatás Docker nélkül

Kell: Python 3.10+, Node 18+, OCR-hez Tesseract magyar nyelvvel (`brew install tesseract tesseract-lang` / `apt install tesseract-ocr tesseract-ocr-hun`).

```
make install      # .venv + Python csomagok + frontend build
make run          # http://127.0.0.1:8000 (felület + API)
make dev          # fejlesztés: backend :8000 + vite :5173
```

## Parancssor

```
cd backend
../.venv/bin/python -m esg futtat <ceg_mappa> -o kimenet.json --csv kimenet.csv --valaszok ../peldak/valaszok/01.json
python3 ../tools/osszevet.py kimenet.json <referencia.json>      # mezőnkénti egyezés, pontszám
```
`make minta` – a 3 mintacég kimenete a `kimenet/` mappába · `make ellenoriz` – ellenorzo.py a referenciákkal · `make test` – pytest.

## Mappák és felelősök

| Mappa | Tartalom | Szerep |
|---|---|---|
| `backend/esg/models.py`, `docs/ADATSZERZODES.md` | adatszerződés (egyetlen igazságforrás) | A |
| `backend/esg/extract/` | PDF (pdfplumber), xlsx (openpyxl), OCR (Tesseract) → tételek | B |
| `backend/esg/calc/` | 54 mező + anomáliák a `modszertan.md` szerint | C |
| `backend/esg/api/`, `pipeline.py`, `__main__.py`, `jelentes.py` | FastAPI, CLI, VSME/kérdőív összeállítás | A |
| `frontend/` | React + Vite, magyar felület | D |
| `backend/esg/llm/`, `docs/` | LLM-konfiguráció, EU-végpont ellenőrzés, dokumentáció | E |
| `backend/esg/adatok/` | mezőkatalógus, emissziós tényezők, kérdőív (cserélhető) | – |
| `peldak/valaszok/` | a mintacégek cégvezetői válaszai (`Valaszok` JSON) | – |
| `tools/` | `osszevet.py` (pontszám), `feltolt.py` (hackx.hu feltöltés) | – |
| `csomag/` | versenyzői csomag – nem módosítjuk | – |

## Licenc

MIT
