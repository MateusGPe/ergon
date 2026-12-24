# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for Ergon (onedir build with PyQt6 WebEngine + scraperpy)."""

from PyInstaller.utils.hooks import collect_data_files

datas = [
    ("src/ergon/web", "ergon/web"),
    *collect_data_files("webview"),
]

hiddenimports = [
    "webview",
    "webview.platforms.qt",
    "qtpy",
    "PyQt6.QtWebEngineWidgets",
    "PyQt6.QtWebEngineCore",
    "PyQt6.QtWebChannel",
    "scraperpy",
    "scraperpy._scraperpy",
]

excludes = [
    "tkinter",
    "PySide6",
    "PySide2",
    "PyQt5",
    "wx",
    "webview.platforms.android",
    "webview.platforms.cef",
    "webview.platforms.cocoa",
    "webview.platforms.edgechromium",
    "webview.platforms.gtk",
    "webview.platforms.mshtml",
    "webview.platforms.win32",
    "webview.platforms.winforms",
]

a = Analysis(
    ["src/ergon/__main__.py"],
    pathex=["src"],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="ergon",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="ergon",
)
