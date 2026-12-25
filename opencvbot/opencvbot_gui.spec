# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for the Windows one-file GUI executable.

Build from the repository root after installing PyInstaller into the project
venv (see build_exe.ps1)::

    .venv\\Scripts\\python.exe -m PyInstaller --noconfirm opencvbot\\opencvbot_gui.spec
    # or just: powershell -ExecutionPolicy Bypass -File opencvbot\\build_exe.ps1

Output: ``dist\\OSRS OpenCV Bot.exe`` (one file, windowed, no console).
"""

from pathlib import Path

spec_dir = Path(SPECPATH).resolve()  # opencvbot/
project_root = spec_dir.parent  # repository root

a = Analysis(
    [str(spec_dir / "tools" / "run_ui.py")],
    pathex=[str(project_root)],
    binaries=[],
    datas=[(str(spec_dir / "assets"), "opencvbot/assets")],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="OSRS OpenCV Bot",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    icon=str(spec_dir / "assets" / "icon.ico"),
)
