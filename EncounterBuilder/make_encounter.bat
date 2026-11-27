@echo off
rem Drag an encounter .json (exported from encounter-builder.html) onto this file.
rem Writes "<session> - Encounters.pptx" and "<session> - CombatTracker.xlsx" next to the .json.
chcp 65001 >nul
set PYTHONUTF8=1
set PYTHONDONTWRITEBYTECODE=1
if "%~1"=="" (
  echo Drag an encounter .json file onto make_encounter.bat
  pause
  exit /b 1
)
set PY=python
where python >nul 2>nul || set PY=py
%PY% "%~dp0encounter.py" build "%~1"
pause
