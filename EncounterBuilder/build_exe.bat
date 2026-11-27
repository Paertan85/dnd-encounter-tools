@echo off
rem Builds "Encounter Builder.exe" and "Combat Tracker.exe" (the same program: started under that name it is the
rem Combat Tracker) in the tools folder one level up. Needs Python; PyInstaller and the libraries are
rem installed once into _buildenv here (not into your normal Python).
rem Rebuild after changing the Python scripts. Changes to the .html pages, monsters.json,
rem party.json or the tracker template need no rebuild: the exe reads those files from the tools folder.
chcp 65001 >nul
setlocal
set "EB=%~dp0."
for %%I in ("%~dp0..") do set "TOOLS=%%~fI"
set "VENV=%EB%\_buildenv"
set PY=python
where python >nul 2>nul || set PY=py
if not exist "%VENV%\Scripts\python.exe" (
  echo Creating the build environment in "%VENV%" ^(one time^)...
  %PY% -m venv "%VENV%"
  if errorlevel 1 goto fail
)
echo Installing / updating PyInstaller, pywebview, python-pptx and openpyxl...
"%VENV%\Scripts\python.exe" -m pip install --disable-pip-version-check -q --upgrade pyinstaller pywebview python-pptx openpyxl
if errorlevel 1 goto fail
echo Building "Encounter Builder.exe" (takes a minute or two)...
"%VENV%\Scripts\python.exe" -m PyInstaller --noconfirm --clean --log-level WARN --distpath "%TOOLS%" --workpath "%EB%\_work\pyinstaller" "%EB%\EncounterBuilder.spec"
if errorlevel 1 goto fail
rem The same program under another name: started as "Combat Tracker.exe" it is the Combat Tracker
copy /y "%TOOLS%\Encounter Builder.exe" "%TOOLS%\Combat Tracker.exe" >nul
if errorlevel 1 goto fail
echo.
echo Done: "%TOOLS%\Encounter Builder.exe" and "%TOOLS%\Combat Tracker.exe"
pause
exit /b 0
:fail
echo.
echo The build failed, see the messages above. Is "Encounter Builder.exe" or "Combat Tracker.exe" still open? Close it and try again.
pause
exit /b 1
