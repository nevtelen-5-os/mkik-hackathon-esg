# Docker nélküli útvonal. Kell: python3 (3.10+), node (18+); OCR-hez tesseract + magyar nyelvi csomag.
PYTHON ?= python3
PY ?= $(CURDIR)/.venv/bin/python
CSOMAG := csomag/MKIK_ESG_versenyzoi_csomag
CEGEK := 01_Kovaszos_Kenyer_Kft 02_Precizfem_Kft 03_Tiszaut_Trans_Kft

.PHONY: install run dev test minta ellenoriz ceg clean tesztcegek tesztcegek-general

install:
	$(PYTHON) -m venv .venv
	$(PY) -m pip install -q -r backend/requirements.txt
	cd frontend && npm ci --no-audit --no-fund && npm run build

run:  ## egy port: http://127.0.0.1:8000 (API + buildelt frontend)
	cd backend && $(PY) -m uvicorn esg.api:app --host 127.0.0.1 --port 8000

dev:  ## backend :8000 (reload) + vite :5173
	cd backend && $(PY) -m uvicorn esg.api:app --reload --port 8000 & \
	cd frontend && npm run dev

test:
	cd backend && $(PY) -m pytest -q -s tests

minta:  ## 01-03 -> kimenet/kimenet_0X.json + .csv
	mkdir -p kimenet
	for c in $(CEGEK); do n=$${c%%_*}; \
	  (cd backend && $(PY) -m esg futtat ../$(CSOMAG)/mintacegek/$$c -o ../kimenet/kimenet_$$n.json \
	    --csv ../kimenet/kimenet_$$n.csv --valaszok ../peldak/valaszok/$$n.json); done

ellenoriz: minta
	for c in $(CEGEK); do n=$${c%%_*}; \
	  python3 -I $(CSOMAG)/kimeneti_formatum/ellenorzo.py kimenet/kimenet_$$n.json $(CSOMAG)/fejlesztesi_referencia/$${c}_referencia.json | head -2; done

# Rejtett cég (21:50): make ceg CEG=<cégmappa> [VALASZOK=<valaszok.json>] [AZON=04]
# -> kimenet/kimenet_$(AZON).json + .csv, reszletes_$(AZON).json, jelentes_$(AZON).html/.json/.pdf, formátum-ellenőrzés
AZON ?= 04
KI ?= kimenet
ceg:
	@test -n "$(CEG)" || { echo "Használat: make ceg CEG=<cégmappa> [VALASZOK=<valaszok.json>] [AZON=04] [KI=kimenet]"; exit 2; }
	@test -d "$(CEG)" || { echo "Nincs ilyen mappa: $(CEG)"; exit 2; }
	@# szóközös/ékezetes út is jó: az abszolút utakat a shell számolja (a make $$(abspath) szóköznél szétvágna)
	C="$$(cd "$(CEG)" && pwd)"; K="$$(mkdir -p "$(KI)" && cd "$(KI)" && pwd)"; V="$(VALASZOK)"; \
	if [ -n "$$V" ]; then V="$$(cd "$$(dirname "$$V")" && pwd)/$$(basename "$$V")"; fi; \
	cd backend && $(PY) -m esg futtat "$$C" --ceg $(AZON) \
	  -o "$$K/kimenet_$(AZON).json" --csv "$$K/kimenet_$(AZON).csv" \
	  --reszletes "$$K/reszletes_$(AZON).json" --jelentes "$$K" \
	  $${V:+--valaszok "$$V"}
	python3 -I $(CSOMAG)/kimeneti_formatum/ellenorzo.py "$(KI)/kimenet_$(AZON).json"
	@ls -l "$(KI)"/*_$(AZON).*

# 40 fiktív tesztcég (tools/tesztcegek): generálás ~15 s, majd mindegyik végigfuttatása és pontozása
# -> kimenet/tesztcegek/EREDMENY.md.  Egy cég részletesen: make tesztcegek CSAK=T07   Másik ág backendje: BACKEND=<mappa>
tesztcegek-general:
	$(PY) -m pip install -q -r tools/tesztcegek/requirements.txt
	$(PY) tools/tesztcegek/general.py

tesztcegek:
	@test -d tesztcegek/referencia || $(MAKE) tesztcegek-general
	$(PY) tools/tesztcegek/futtat.py $(if $(CSAK),--reszlet $(CSAK)) $(if $(BACKEND),--backend "$(BACKEND)")

clean:
	rm -rf kimenet feltoltesek frontend/dist
