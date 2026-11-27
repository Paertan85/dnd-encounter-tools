# PyInstaller spec for "Encounter Builder.exe" (one file, no console). Build it with build_exe.bat (in this folder); the exe lands one level up.
# Only code goes into the exe. encounter-builder.html, monsters.json, party.json and template/ stay normal files
# next to it, so they can be edited (and the paid-book stat blocks are never packed into the exe).
import os
from PyInstaller.utils.hooks import collect_all

here = os.path.abspath(SPECPATH)
datas, binaries, hiddenimports = [], [], []
for pkg in ('webview', 'pythonnet', 'clr_loader', 'pptx', 'openpyxl'):  # their data files, DLLs and submodules
    d, b, h = collect_all(pkg)
    datas += d; binaries += b; hiddenimports += h
# encounter.py runs these two with runpy, so they ship as files; listing them as imports also packs what they import
datas += [(os.path.join(here, 'build_deck.py'), '.'), (os.path.join(here, 'build_tracker.py'), '.')]
hiddenimports += ['build_deck', 'build_tracker', 'clr']

a = Analysis(
    [os.path.join(here, 'app.py')],
    pathex=[here],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=['tkinter', 'unittest', 'pydoc_data'],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='Encounter Builder',
    console=False,
    upx=False,
    runtime_tmpdir=None,
)
