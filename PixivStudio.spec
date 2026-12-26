# Windows x64. Keep build hooks out of the application.
from pathlib import Path
from PyInstaller.utils.hooks import collect_submodules, collect_data_files, collect_dynamic_libs, copy_metadata

root = Path(SPECPATH)
web = root / "frontend" / "dist"
if not (web / "index.html").is_file():
    raise FileNotFoundError("Run npm.cmd --prefix frontend run build")
datas = [(str(web), "web_dist")] + [(str(root / "assets" / f), "assets") for f in ("icon.ico", "icon.png", "version_info.txt")]
binaries = []
imports = ["websocket", "webview.platforms.edgechromium", "webview.platforms.winforms",
           "webview.platforms.win32", "pystray._win32", "clr", "pythonnet", "clr_loader"]
imports += collect_submodules("uvicorn")
for package in ("pythonnet", "clr_loader"):
    datas += collect_data_files(package)
    binaries += collect_dynamic_libs(package)
for package in ("pywebview", "pystray", "pythonnet", "uvicorn"):
    datas += copy_metadata(package)

a = Analysis([str(root / "desktop.py")], pathex=[str(root)], binaries=binaries,
    datas=datas, hiddenimports=imports, excludes=["PyInstaller", "webview.__pyinstaller",
    "webview.platforms.android", "webview.platforms.qt", "webview.platforms.cocoa",
    "webview.platforms.gtk", "webview.platforms.cef", "numpy", "setuptools", "pip", "wheel", "pytest"])
# pywebview resolves all three WebView2Loader paths even on x64.
def wanted(item):
    name = item[0].replace(chr(92), "/").lower()
    return not (name.endswith((".jar", ".x86.dll")) or any(s in name for s in ("/dlls/x86/",)))
a.datas = list(filter(wanted, a.datas))
a.binaries = list(filter(wanted, a.binaries))
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name="PixivStudio",
          console=False, icon=str(root / "assets/icon.ico"), version=str(root / "assets/version_info.txt"))

