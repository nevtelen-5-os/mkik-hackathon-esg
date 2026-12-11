# Docker nélküli útvonal. Kell: python3 (3.10+), node (18+); OCR-hez tesseract + magyar nyelvi csomag.
# Egy lépésben (venv + csomagok + felület + ellenőrzés + indítás): ./start.sh  (Windows: start.bat)
PYTHON ?= python3
PY ?= $(CURDIR)/.venv/bin/python
# Telepítés-ellenőrzés a run/minta/ceg előtt: hiányzó tesseract / magyar modell esetén megáll (nem ad csendben 0-t).
# Kikapcsolás: make ceg ... ESG_OCR_NELKUL=1 (a szkennelt számlák kimaradnak!)
ELLENORIZ_TELEPITES = "$(PY)" tools/ellenoriz_telepites.py --csendes
# tesseract a PATH-ra, ha a szokásos helyen van (Homebrew, MacPorts, Linuxbrew), de a PATH-on nem
ifeq ($(shell command -v tesseract 2>/dev/null),)
TESS_MAPPA := $(shell "$(PY)" tools/ellenoriz_telepites.py --tesseract-mappa 2>/dev/null)
ifneq ($(TESS_MAPPA),)
export PATH := $(TESS_MAPPA):$(PATH)
endif
endif
CSOMAG := csomag/MKIK_ESG_versenyzoi_csomag
CEGEK := 01_Kovaszos_Kenyer_Kft 02_Precizfem_Kft 03_Tiszaut_Trans_Kft

.PHONY: install run dev test minta ellenoriz ceg clean ellenoriz-telepites

install:
	$(PYTHON) -m venv .venv
	"$(PY)" -m pip install -q -r backend/requirements.txt
	cd frontend && npm ci --no-audit --no-fund && npm run build
	"$(PY)" tools/ellenoriz_telepites.py --frontend

ellenoriz-telepites:  ## Python, csomagok, tesseract + magyar modell, OCR-önteszt (javítási útmutatóval)
	"$(PY)" tools/ellenoriz_telepites.py --frontend

run:  ## egy port: http://127.0.0.1:8000 (API + buildelt frontend)
	$(ELLENORIZ_TELEPITES)
	cd backend && "$(PY)" -m uvicorn esg.api:app --host 127.0.0.1 --port 8000

dev:  ## backend :8000 (reload) + vite :5173
	cd backend && "$(PY)" -m uvicorn esg.api:app --reload --port 8000 & \
	cd frontend && npm run dev

test:
	cd backend && "$(PY)" -m pytest -q -s tests

minta:  ## 01-03 -> kimenet/kimenet_0X.json + .csv
	$(ELLENORIZ_TELEPITES)
	mkdir -p kimenet
	for c in $(CEGEK); do n=$${c%%_*}; \
	  (cd backend && "$(PY)" -m esg futtat ../$(CSOMAG)/mintacegek/$$c -o ../kimenet/kimenet_$$n.json \
	    --csv ../kimenet/kimenet_$$n.csv --valaszok ../peldak/valaszok/$$n.json); done

ellenoriz: minta
	for c in $(CEGEK); do n=$${c%%_*}; \
	  python3 -I $(CSOMAG)/kimeneti_formatum/ellenorzo.py kimenet/kimenet_$$n.json $(CSOMAG)/fejlesztesi_referencia/$${c}_referencia.json | head -2; done

# Rejtett cég (21:50): make ceg CEG=<cégmappa> [VALASZOK=<valaszok.json>] [AZON=04]
# -> kimenet/kimenet_$(AZON).json + .csv, reszletes_$(AZON).json, jelentes_$(AZON).html/.json/.pdf, formátum-ellenőrzés
AZON ?= 04
ceg:
	@test -n "$(CEG)" || { echo "Használat: make ceg CEG=<cégmappa> [VALASZOK=<valaszok.json>] [AZON=04]"; exit 2; }
	@test -d "$(CEG)" || { echo "Nincs ilyen mappa: $(CEG)"; exit 2; }
	$(ELLENORIZ_TELEPITES)
	mkdir -p kimenet
	CEGUT="$$(cd "$(CEG)" && pwd)"; VUT="$$(cd "$$(dirname "$(VALASZOK)")" 2>/dev/null && pwd)/$$(basename "$(VALASZOK)")"; \
	cd backend && "$(PY)" -m esg futtat "$$CEGUT" --ceg $(AZON) \
	  -o ../kimenet/kimenet_$(AZON).json --csv ../kimenet/kimenet_$(AZON).csv \
	  --reszletes ../kimenet/reszletes_$(AZON).json --jelentes ../kimenet \
	  $(if $(VALASZOK),--valaszok "$$VUT")
	-@sh tools/pdf.sh "$(CURDIR)/kimenet/jelentes_$(AZON).html" "$(CURDIR)/kimenet/jelentes_$(AZON).pdf"
	python3 -I $(CSOMAG)/kimeneti_formatum/ellenorzo.py kimenet/kimenet_$(AZON).json
	@ls -l kimenet/*_$(AZON).*

clean:
	rm -rf kimenet feltoltesek frontend/dist
