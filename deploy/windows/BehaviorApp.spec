"""PyInstaller onedir build for the Windows desktop distribution."""

from pathlib import Path
import os
import sys

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules


ROOT = Path(SPECPATH).parents[1]
WEB_DIST = ROOT / "web" / "dist"
ICON = ROOT / "deploy" / "windows" / "assets" / "mousetrack.ico"
qt_dll_root = Path(os.environ.get("BEHAVIORAPP_QT_DLL_ROOT", ""))

datas = [
    (str(WEB_DIST), "web/dist"),
    (str(ROOT / "backend" / "migrations"), "backend/migrations"),
    (str(ROOT / "alembic.ini"), "."),
]
for package in ("PySide6", "matplotlib", "scipy", "cv2"):
    datas += collect_data_files(package)
# Some Conda distributions expose Qt's ICU files as package data rather than
# dynamic libraries.  Do not let those legacy ICU 58 files enter the bundle;
# the Qt 6.11 wheel is deployed with the ICU 73 ABI below.
datas = [
    item for item in datas
    if not Path(item[0]).name.lower().startswith("icu")
    and not any(
        part.lower() in {"test", "tests", "testing", "__pycache__"}
        for part in Path(item[0]).parts
    )
    and not any(
        part.lower() in {"data", "raw"}
        for part in Path(item[0]).parts
        if str(Path(item[0])).lower().startswith(str(ROOT).lower())
    )
]

binaries = []
for package in ("PySide6", "numpy", "scipy", "matplotlib", "cv2"):
    binaries += collect_dynamic_libs(package)
# Never let an unrelated Conda/Matplotlib ICU enter the bundle.  The PySide6
# Windows wheel resolves ICU on demand; shipping a Conda ICU beside Qt6Core
# creates a binary ABI conflict and results in WinError 127 on import.
binaries = [
    item for item in binaries
    if not Path(item[0]).name.lower().startswith("icu")
]
shiboken_dll = Path(sys.prefix) / "Lib" / "site-packages" / "shiboken6" / "shiboken6.abi3.dll"
if shiboken_dll.is_file():
    # PySide6 extension modules resolve this sibling DLL from their own folder.
    binaries.append((str(shiboken_dll), "PySide6"))

# The current Windows build interpreter is a venv layered on Conda.  Python's
# stdlib extension modules (notably pyexpat and ssl) resolve these DLLs at
# runtime, so keep the build reproducible until the CI image is standalone.
for filename in ("libexpat.dll", "libcrypto-3-x64.dll", "libssl-3-x64.dll"):
    candidates = (
        Path(sys.base_prefix) / "DLLs" / filename,
        Path(sys.base_prefix) / "Library" / "bin" / filename,
    )
    candidate = next((item for item in candidates if item.is_file()), None)
    if candidate:
        binaries.append((str(candidate), "."))

# Keep Qt's non-system VC runtime dependencies beside the PySide6 extension
# modules.  ICU is deliberately omitted; see the ABI note above.
for filename in (
    "zlib.dll", "ucrtbase.dll",
    "vcruntime140.dll", "vcruntime140_1.dll", "msvcp140.dll",
    "msvcp140_1.dll", "msvcp140_2.dll",
):
    candidates = (
        Path(sys.prefix) / "Lib" / "site-packages" / "PySide6" / filename,
        qt_dll_root / filename,
        Path(sys.base_prefix) / "Library" / "bin" / filename,
        Path(sys.base_prefix) / filename,
    )
    candidate = next((item for item in candidates if item.is_file()), None)
    if candidate:
        binaries.append((str(candidate), "PySide6"))

hiddenimports = []
for package in (
    "backend",
    "bioplot",
    "sdk",
    "scripts",
    "aiosqlite",
    "asyncpg",
    "alembic",
    "passlib",
    "jose",
    "multipart",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
):
    hiddenimports += collect_submodules(package)


a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "pkg_resources", "setuptools"],
    noarchive=False,
)
# Analysis may rediscover a legacy Conda ICU through a transitive package
# dependency (currently cv2).  Remove it after dependency analysis as well as
# before it; otherwise COLLECT can reintroduce the incompatible DLL.
a.binaries = [
    item for item in a.binaries
    if not Path(item[0]).name.lower().startswith("icu")
]
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="MouseTrack",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon=str(ICON),
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="MouseTrack",
)
