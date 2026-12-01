# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path


root = Path(SPECPATH)
analysis = Analysis(
    [str(root / "deskcal" / "main.py")],
    pathex=[str(root)],
    datas=[(str(root / "deskcal" / "assets"), "deskcal/assets")],
)
pyz = PYZ(analysis.pure)
exe = EXE(
    pyz,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="DeskToDo",
    console=False,
    target_arch="arm64",
    upx=False,
)
collection = COLLECT(exe, analysis.binaries, analysis.datas, name="DeskToDo", upx=False)
app = BUNDLE(
    collection,
    name="DeskToDo.app",
    icon=str(root.parent / ".work" / "DeskToDo.icns"),
    bundle_identifier="io.github.ShawnXu01.DeskToDo",
    version="1.8",
    info_plist={"LSUIElement": True, "LSMinimumSystemVersion": "13.0"},
)
