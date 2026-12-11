#!/bin/sh
# Indítás Docker nélkül (macOS / Linux):  ./start.sh            -> http://127.0.0.1:8000
#   ./start.sh --ellenoriz     csak a telepítés-ellenőrzés (tools/ellenoriz_telepites.py)
#   ./start.sh --telepit       .venv + csomagok (+ felület, ha van npm), indítás nélkül
# Környezet: PYTHON=python3.12  PORT=8000  ESG_OCR_NELKUL=1 (OCR nélkül is indul – a szkennelt számlák kimaradnak!)
# Lépések: Python 3.10+ keresése -> .venv + backend/requirements.txt (csak ha változott) -> tesseract a PATH-ra
# (Homebrew / MacPorts / Linuxbrew helyről is) -> felület build, ha nincs és van npm -> ellenőrzés -> uvicorn.
# Ha az ellenőrzés hibát talál (pl. nincs magyar OCR-modell), NEM indul el félig működő alkalmazás.
set -eu
cd "$(dirname "$0")"
GYOKER=$(pwd)
MOD=${1:-}

hiba() { printf '\n*** %s\n' "$*" >&2; exit 1; }

# --- Python 3.10+
py_jo() { "$1" -c 'import sys; sys.exit(0 if sys.version_info[:2] >= (3, 10) else 1)' >/dev/null 2>&1; }
PY="$GYOKER/.venv/bin/python"
if [ -x "$PY" ] && ! py_jo "$PY"; then echo "A .venv hibás vagy túl régi Pythonnal készült – újra."; rm -rf .venv; fi

# --- virtuális környezet + csomagok (újratelepítés csak ha a requirements.txt változott)
if [ ! -x "$PY" ]; then
  BOOT=""
  for c in ${PYTHON:-} python3 python3.13 python3.12 python3.11 python3.10 python; do
    if command -v "$c" >/dev/null 2>&1 && py_jo "$c"; then BOOT=$c; break; fi
  done
  [ -n "$BOOT" ] || hiba "Nincs Python 3.10+. Telepítés: macOS: brew install python@3.12 · Debian/Ubuntu: sudo apt install python3 python3-venv · Fedora: sudo dnf install python3"
  echo "Virtuális környezet: .venv ($BOOT)"
  "$BOOT" -m venv .venv || hiba "A venv nem jött létre. Debian/Ubuntu: sudo apt install python3-venv"
fi
if ! cmp -s backend/requirements.txt .venv/.requirements.telepitve 2>/dev/null; then
  echo "Python-csomagok telepítése (backend/requirements.txt)…"
  "$PY" -m pip install -q --disable-pip-version-check -r backend/requirements.txt \
    || hiba "A pip install nem sikerült (hálózat? proxy?). Újra: ./start.sh"
  cp backend/requirements.txt .venv/.requirements.telepitve
fi

# --- tesseract a PATH-ra, ha a szokásos helyen van, de a PATH-on nincs (pl. Homebrew nem a shell PATH-ján)
if ! command -v tesseract >/dev/null 2>&1; then
  TD=$("$PY" tools/ellenoriz_telepites.py --tesseract-mappa 2>/dev/null || true)
  if [ -n "$TD" ]; then PATH="$TD:$PATH"; export PATH; echo "tesseract: $TD (a PATH-hoz adva)"; fi
fi

# --- felület (frontend/dist); Node nélkül az API és a parancssor akkor is megy
if [ ! -f frontend/dist/index.html ]; then
  if command -v npm >/dev/null 2>&1; then
    echo "Felület buildelése (npm ci + npm run build)…"
    (cd frontend && npm ci --no-audit --no-fund --loglevel=error && npm run build >/dev/null) \
      || echo "FIGYELEM: a felület buildje nem sikerült – csak API (/docs) és parancssor." >&2
  else
    echo "FIGYELEM: nincs Node/npm – a felület nem buildelhető; az API (/docs) és a parancssor működik." >&2
  fi
fi
[ "$MOD" = "--telepit" ] && { echo "Telepítve. Ellenőrzés: ./start.sh --ellenoriz · indítás: ./start.sh"; exit 0; }

# --- telepítés-ellenőrzés: hiba esetén nem indul
if ! "$PY" tools/ellenoriz_telepites.py --frontend; then
  hiba "Az alkalmazás NEM indult el (lásd fent a Javítás pontokat). Javítás után: ./start.sh"
fi
[ "$MOD" = "--ellenoriz" ] && exit 0

PORT=${PORT:-8000}
echo "
Indul: http://127.0.0.1:$PORT  (API-leírás: /docs, állapot: /api/allapot) – leállítás: Ctrl+C
Parancssor: cd backend && ../.venv/bin/python -m esg futtat <cégmappa> -o kimenet.json"
cd backend
exec "$PY" -m uvicorn esg.api:app --host 127.0.0.1 --port "$PORT"
