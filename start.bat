@echo off
rem Inditas egy paranccsal (Windows): start.bat
rem Ha fut a Docker: docker compose. Ha nem: helyi Python (.venv) + a frontend buildje (ha van npm).
setlocal
cd /d "%~dp0"
if "%PORT%"=="" set PORT=8000
set URL=http://127.0.0.1:%PORT%

docker info >nul 2>&1
if %errorlevel%==0 (
  docker compose up -d --build || exit /b 1
  call :var
  echo Leallitas: docker compose down
  exit /b 0
)

where py >nul 2>&1 && (set PY=py -3) || (set PY=python)
%PY% -c "import sys; sys.exit(sys.version_info < (3, 10))" || (echo Hianyzik: Docker Desktop vagy Python 3.10+ ^(https://www.python.org/downloads/^) & exit /b 1)
if not exist .venv\Scripts\python.exe (
  %PY% -m venv .venv || exit /b 1
  .venv\Scripts\python -m pip install -q --disable-pip-version-check -r backend\requirements.txt || exit /b 1
)
if not exist frontend\dist\index.html (
  where npm >nul 2>&1 && (pushd frontend & call npm ci --no-audit --no-fund --loglevel=error & call npm run build & popd) || echo Nincs npm: csak az API indul ^(%URL%/docs^)
)
start "" /b cmd /c "timeout /t 4 >nul & start "" %URL%"
cd backend
..\.venv\Scripts\python -m uvicorn esg.api:app --host 127.0.0.1 --port %PORT%
exit /b

:var
for /l %%i in (1,1,180) do (
  powershell -NoProfile -Command "try { Invoke-WebRequest -UseBasicParsing %URL%/api/allapot -TimeoutSec 2 | Out-Null; exit 0 } catch { exit 1 }" >nul 2>&1 && (echo Fut: %URL% & start "" %URL% & exit /b 0)
  timeout /t 1 >nul
)
echo Nem indult el: %URL%
exit /b 1