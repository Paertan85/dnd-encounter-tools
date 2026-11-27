@echo off
rem Drag an encounter .json (exported from encounter-builder.html) onto this file.
rem Writes "<session> - CombatTracker.xlsx" next to the .json.
chcp 65001 >nul
set PYTHONUTF8=1
set PYTHONDONTWRITEBYTECODE=1
if "%~1"=="" (
  echo Drag an encounter .json file onto make_tracker.bat
  pause
  exit /b 1
)
set PY=python
where python >nul 2>nul || set PY=py
rem openpyxl is kept in _lib next to the scripts (not on C:), installed once
set "PYTHONPATH=%~dp0_lib;%PYTHONPATH%"
%PY% -c "import openpyxl" >nul 2>nul
if errorlevel 1 (
  echo Installing openpyxl into "%~dp0_lib" ^(one time^)...
  %PY% -m pip install --disable-pip-version-check --no-cache-dir --target "%~dp0_lib" openpyxl
  if errorlevel 1 (
    echo Could not install openpyxl. Check the internet connection, or run: %PY% -m pip install openpyxl
    pause
    exit /b 1
  )
)
%PY% "%~dp0encounter.py" tracker "%~1"
pause
