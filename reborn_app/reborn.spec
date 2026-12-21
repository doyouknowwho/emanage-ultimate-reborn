# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for E-Manage Ultimate Reborn (run from the reborn_app/ directory):
#   & ..\.venv\Scripts\python.exe -m PyInstaller --noconfirm reborn.spec
# Produces dist/EManageReborn/ (onedir). pywebview/WebView2 is handled by the contrib hook.
from PyInstaller.utils.hooks import collect_submodules

hiddenimports = (
    collect_submodules("backend")
    + collect_submodules("shell")
    + ["webview"]
    # pyusb is imported lazily inside the hardware link / emu_client; force-bundle it
    # (a real box also needs a libusb-1.0 / WinUSB backend present at runtime).
    + ["usb", "usb.core", "usb.util", "usb.backend", "usb.backend.libusb1", "usb.backend.libusb0"]
)

a = Analysis(
    ["run_app.py"],
    pathex=["."],
    binaries=[],
    datas=[("frontend/dist", "frontend/dist")],
    hiddenimports=hiddenimports,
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
    [],
    exclude_binaries=True,
    name="EManageReborn",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon="assets/icon.ico",
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="EManageReborn",
)
