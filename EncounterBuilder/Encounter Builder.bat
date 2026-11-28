@echo off
rem Opens the Encounter Builder as a desktop app (EncounterBuilder\app.py) with an "Excel tracker" button
rem that makes the Excel combat tracker directly.
chcp 65001 >nul
set PYTHONUTF8=1
set PYTHONDONTWRITEBYTECODE=1
set PY=python
where python >nul 2>nul || set PY=py
rem pywebview and openpyxl are kept in _lib next to the scripts (not on C:), installed once
set "LIB=%~dp0_lib"
set "PYTHONPATH=%LIB%;%PYTHONPATH%"
%PY% -c "import webview, openpyxl" >nul 2>nul
if errorlevel 1 (
  echo Installing pywebview and openpyxl into "%LIB%" ^(one time^)...
  %PY% -m pip install --disable-pip-version-check --no-cache-dir --upgrade --target "%LIB%" pywebview openpyxl
  if errorlevel 1 (
    echo Could not install them. Check the internet connection and try again.
    pause
    exit /b 1
  )
)
set PYW=pythonw
where pythonw >nul 2>nul || set PYW=pyw
start "" %PYW% "%~dp0app.py"
