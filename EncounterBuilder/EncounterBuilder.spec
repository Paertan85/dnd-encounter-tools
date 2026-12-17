# PyInstaller spec for "Encounter Builder.exe" and "Combat Tracker.exe" (one file each, no console, icons in icons/). Build it with build_exe.bat (in this folder); the exe lands one level up.
# Only code goes into the exe. encounter-builder.html, monsters.json, party.json and template/ stay normal files
# next to it, so they can be edited (and the paid-book stat blocks are never packed into the exe).
import os
from PyInstaller.utils.hooks import collect_all

here = os.path.abspath(SPECPATH)
datas, binaries, hiddenimports = [], [], []
for pkg in ('webview', 'pythonnet', 'clr_loader', 'openpyxl'):  # their data files, DLLs and submodules
    d, b, h = collect_all(pkg)
    datas += d; binaries += b; hiddenimports += h
# encounter.py runs this one with runpy, so it ships as a file; listing it as an import also packs what it imports
datas += [(os.path.join(here, 'build_tracker.py'), '.')]
hiddenimports += ['build_tracker', 'clr']

a = Analysis(
    [os.path.join(here, 'app.py')],
    pathex=[here],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    # lxml and Pillow: openpyxl uses them only if installed (faster XML, pictures); the tracker template has no
    # pictures, so they would only add about 10 MB. Excluded so the exe is the same whatever _buildenv holds.
    excludes=['tkinter', 'unittest', 'pydoc_data', 'lxml', 'PIL'],
    noarchive=False,
)
pyz = PYZ(a.pure)
# Two exes from the same program, each with its own icon: started as "Combat Tracker.exe" it is the Combat Tracker
for name, icon in (('Encounter Builder', 'EncounterBuilder.ico'), ('Combat Tracker', 'CombatTracker.ico')):
    EXE(
        pyz,
        a.scripts,
        a.binaries,
        a.datas,
        [],
        name=name,
        icon=os.path.join(here, 'icons', icon),
        console=False,
        upx=False,
        runtime_tmpdir=None,
    )
