#!/bin/sh
# Indítás egy paranccsal (macOS/Linux): ./start.sh
# Ha fut a Docker: docker compose. Ha nem: helyi Python (.venv) + a frontend buildje (ha van npm).
# Utána megnyitja a böngészőt. Leállítás: Dockerrel `docker compose down`, anélkül Ctrl+C.
set -eu
cd "$(dirname "$0")"

port_keres() {
  p=${PORT:-8000}
  if command -v python3 >/dev/null 2>&1; then
    while [ "$p" -lt 8100 ]; do
      python3 -c "import socket,sys; s=socket.socket(); sys.exit(s.connect_ex(('127.0.0.1',$p))==0)" && break
      p=$((p + 1))
    done
  fi
  echo "$p"
}
PORT=$(port_keres); export PORT
URL="http://127.0.0.1:$PORT"

megnyit() {
  i=0
  until curl -fsS "$URL/api/allapot" >/dev/null 2>&1; do
    i=$((i + 1)); [ $i -gt 180 ] && { echo "Nem indult el: $URL"; return 1; }; sleep 1
  done
  echo "Fut: $URL"
  [ -n "${NO_BROWSER:-}" ] && return 0
  if command -v open >/dev/null 2>&1; then open "$URL"
  elif command -v xdg-open >/dev/null 2>&1; then xdg-open "$URL" >/dev/null 2>&1 || true; fi
}

if [ -z "${NO_DOCKER:-}" ] && command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
  echo "Docker: build és indítás (port $PORT)"
  docker compose up -d --build
  megnyit
  echo "Leállítás: docker compose down"
  exit 0
fi

PY=""
for c in python3.13 python3.12 python3.11 python3.10 python3; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(sys.version_info < (3, 10))'; then PY=$c; break; fi
done
[ -n "$PY" ] || { echo "Hiányzik: Docker vagy Python 3.10+ (https://www.python.org/downloads/)"; exit 1; }

if [ ! -x .venv/bin/python ] || [ backend/requirements.txt -nt .venv/.telepitve ]; then
  echo "Python-csomagok telepítése (.venv)"
  "$PY" -m venv .venv
  .venv/bin/python -m pip install -q --disable-pip-version-check -r backend/requirements.txt
  touch .venv/.telepitve
fi
if [ ! -f frontend/dist/index.html ]; then
  if command -v npm >/dev/null 2>&1; then
    echo "Felület buildelése (npm)"
    (cd frontend && npm ci --no-audit --no-fund --loglevel=error && npm run build)
  else
    echo "Nincs npm: csak az API indul ($URL/docs). Felülethez: Node.js 18+ (https://nodejs.org)"
  fi
fi
command -v tesseract >/dev/null 2>&1 || echo "Nincs Tesseract: a szkennelt képek kimaradnak (brew install tesseract tesseract-lang)"

megnyit &
cd backend
exec ../.venv/bin/python -m uvicorn esg.api:app --host 127.0.0.1 --port "$PORT"
