@echo off
rem Inditas Docker nelkul (Windows):  start.bat            -> http://127.0.0.1:8000
rem   start.bat --ellenoriz   csak a telepites-ellenorzes (tools\ellenoriz_telepites.py)
rem   start.bat --telepit     .venv + csomagok (+ felulet, ha van npm), inditas nelkul
rem Kornyezet: set PORT=8000 / set ESG_OCR_NELKUL=1 (OCR nelkul is indul - a szkennelt szamlak kimaradnak!)
rem Tesseract: UB-Mannheim telepito (https://github.com/UB-Mannheim/tesseract/wiki), Hungarian nyelvvel.
rem A C:\Program Files\Tesseract-OCR mappat a script magatol a PATH-ra teszi.
setlocal EnableExtensions
chcp 65001 >nul
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
cd /d "%~dp0"
set "MOD=%~1"

rem --- Python 3.10+ (py launcher elonyben: a "python" lehet a Microsoft Store-atiranyito)
set "BOOT="
where py >nul 2>nul && py -3 -c "import sys; sys.exit(0 if sys.version_info[:2] >= (3, 10) else 1)" >nul 2>nul && set "BOOT=py -3"
if not defined BOOT (
  where python >nul 2>nul && python -c "import sys; sys.exit(0 if sys.version_info[:2] >= (3, 10) else 1)" >nul 2>nul && set "BOOT=python"
)
if not defined BOOT (
  echo.
  echo *** Nincs Python 3.10+. Telepites: https://www.python.org/downloads/  ^(a telepitoben: "Add python.exe to PATH"^)
  echo     vagy: winget install Python.Python.3.12
  goto :hiba
)

rem --- virtualis kornyezet + csomagok (csak ha a requirements.txt valtozott)
set "PY=%CD%\.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo Virtualis kornyezet: .venv ^(%BOOT%^)
  %BOOT% -m venv .venv
  if errorlevel 1 ( echo *** A venv nem jott letre. & goto :hiba )
)
fc /b backend\requirements.txt .venv\requirements.telepitve >nul 2>nul
if errorlevel 1 (
  echo Python-csomagok telepitese ^(backend\requirements.txt^)...
  "%PY%" -m pip install -q --disable-pip-version-check -r backend\requirements.txt
  if errorlevel 1 ( echo *** A pip install nem sikerult ^(halozat? proxy?^). Ujra: start.bat & goto :hiba )
  copy /y backend\requirements.txt .venv\requirements.telepitve >nul
)

rem --- tesseract a PATH-ra (a UB-Mannheim telepito alapbol nem teszi oda)
rem (a "Program Files (x86)" zarojele miatt itt nincs zarojeles blokk)
set "TD="
where tesseract >nul 2>nul
if errorlevel 1 for /f "usebackq delims=" %%D in (`""%PY%" tools\ellenoriz_telepites.py --tesseract-mappa 2^>nul"`) do set "TD=%%D"
if defined TD set "PATH=%TD%;%PATH%"
if defined TD echo tesseract: "%TD%" - a PATH-hoz adva

rem --- felulet (frontend\dist); Node nelkul az API es a parancssor akkor is megy
if not exist frontend\dist\index.html (
  where npm >nul 2>nul
  if errorlevel 1 (
    echo FIGYELEM: nincs Node/npm - a felulet nem buildelheto; az API ^(/docs^) es a parancssor mukodik.
  ) else (
    echo Felulet buildelese ^(npm ci + npm run build^)...
    pushd frontend
    call npm ci --no-audit --no-fund --loglevel=error
    if not errorlevel 1 call npm run build >nul
    if errorlevel 1 echo FIGYELEM: a felulet buildje nem sikerult - csak API ^(/docs^) es parancssor.
    popd
  )
)
if /i "%MOD%"=="--telepit" ( echo Telepitve. Ellenorzes: start.bat --ellenoriz  /  inditas: start.bat & goto :vege )

rem --- telepites-ellenorzes: hiba eseten nem indul
"%PY%" tools\ellenoriz_telepites.py --frontend
if errorlevel 1 (
  echo.
  echo *** Az alkalmazas NEM indult el ^(lasd fent a Javitas pontokat^). Javitas utan: start.bat
  goto :hiba
)
if /i "%MOD%"=="--ellenoriz" goto :vege

if not defined PORT set PORT=8000
echo.
echo Indul: http://127.0.0.1:%PORT%  ^(API-leiras: /docs, allapot: /api/allapot^) - leallitas: Ctrl+C
echo Parancssor: cd backend ^&^& ..\.venv\Scripts\python -m esg futtat ^<cegmappa^> -o kimenet.json
cd backend
"%PY%" -m uvicorn esg.api:app --host 127.0.0.1 --port %PORT%
goto :vege

:hiba
echo.
rem dupla kattintasnal ne tunjon el az ablak
if /i not "%MOD%"=="--nincs-szunet" pause
endlocal
exit /b 1

:vege
endlocal
exit /b 0
