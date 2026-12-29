# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for standalone dist/TutorialIsland.exe."""
from pathlib import Path

spec_dir = Path(SPECPATH).resolve()  # tutorialisland/
project_root = spec_dir.parent
data_root = project_root / "experiments" / "tutorial_island"

a = Analysis(
    [str(spec_dir / "app_entry.py")],
    pathex=[str(project_root)],
    binaries=[],
    datas=[
        (str(data_root), "experiments/tutorial_island"),
        (str(project_root / "opencvbot" / "assets" / "chat"), "opencvbot/assets/chat"),
        (
            str(project_root / "opencvbot" / "assets" / "chat_ocr"),
            "opencvbot/assets/chat_ocr",
        ),
    ],
    hiddenimports=[
        "experiments.quest_harness.contracts",
        "experiments.quest_harness.dataset",
        "experiments.quest_harness.dialogue",
        "experiments.quest_harness.evaluation",
        "experiments.quest_harness.interpreter",
        "experiments.quest_harness.objectives",
        "experiments.quest_harness.predicates",
        "experiments.quest_harness.runner",
        "experiments.quest_harness.session",
        "experiments.quest_grounding.adapter",
        "experiments.quest_grounding.contracts",
        "experiments.quest_grounding.dataset",
        "experiments.quest_grounding.dialogue",
        "experiments.quest_grounding.entities",
        "experiments.quest_grounding.inventory",
        "experiments.quest_grounding.spatial",
        "opencvbot.antiban",
        "opencvbot.background",
        "opencvbot.chat",
        "opencvbot.chat_ocr",
        "opencvbot.layout",
        "opencvbot.login",
        "opencvbot.minimap",
        "opencvbot.plugin_feed",
        "opencvbot.session",
        "opencvbot.win32",
        "tutorialisland.benchmark",
        "tutorialisland.capture",
        "tutorialisland.curriculum",
        "tutorialisland.execution",
        "tutorialisland.gui",
        "tutorialisland.observations",
        "tutorialisland.paths",
        "tutorialisland.reasoning",
        "tutorialisland.reference",
        "tutorialisland.run",
        "tutorialisland.storage",
        "tutorialisland.ti002",
        "tutorialisland.ti003",
        "tutorialisland.ti004",
        "tutorialisland.ti005",
    ],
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
    name="TutorialIsland",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    icon=str(project_root / "opencvbot" / "assets" / "icon.ico"),
)
