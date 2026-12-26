# Windows 构建与验证

已在 Windows 11 x64、CPython 3.12.0、Node.js 26.13.1、WebView2 和 Inno Setup 6 系列环境构建。安装包脚本要求 Inno Setup 6.7 或更高的兼容版本。预先安装 Python 3.12 x64（含 py 启动器）、Node.js 与 npm、Microsoft Edge 和 WebView2。以下 PowerShell 命令在源码根目录使用。命令只调整当前进程环境。

## 从源码构建

```powershell
$ErrorActionPreference = 'Stop'
$env:PYTHONUTF8 = '1'
py -3.12 -m venv .venv
if ($LASTEXITCODE) { throw '虚拟环境创建失败' }
$env:Path = (Resolve-Path .venv\Scripts).Path + ';' + $env:Path
python -m pip install -r requirements-windows.lock
if ($LASTEXITCODE) { throw 'Python 依赖安装失败' }
python -m pip check
if ($LASTEXITCODE) { throw 'Python 依赖冲突' }
npm.cmd --prefix frontend ci --ignore-scripts --no-audit
if ($LASTEXITCODE) { throw '前端依赖安装失败' }
& .\scripts\build.ps1
```

直接依赖见 requirements.txt，发布使用锁定的 Windows 依赖清单。运行 `dist\PixivStudio.exe` 或先构建前端后运行 `python desktop.py`。请先阅读根目录使用说明的隔离试用部分。软件默认使用真实用户数据目录。

需要安装版时执行 `& .\scripts\build-installer.ps1`，该命令会重建前端、主程序、安装向导图片与安装包。应用的内部数字版本是 1.0.0，发布渠道标记为 RC5。完整输出通过 `& .\scripts\package.ps1` 生成，目录与校验方法见 [发布指南](RELEASING.md)。

## 替换托盘库

保留已安装的 pystray 发行元数据，在 `licenses\pystray\src\pystray` 下编辑兼容的 Python 实现，再从同一构建环境执行以下命令。输出到独立目录。可在 Analysis-00.toc 中检查 pystray 的导入来源，启动新 EXE 后检查托盘菜单和退出行为。

```powershell
$oldPath = $env:PYTHONPATH
try {
    $env:PYTHONPATH = (Resolve-Path .\licenses\pystray\src).Path
    python -m PyInstaller --noconfirm --distpath .\build\relinked --workpath .\build\relink-work PixivStudio.spec
    if ($LASTEXITCODE) { throw '重新组合失败' }
    Select-String -Path .\build\relink-work\PixivStudio\Analysis-00.toc -Pattern 'licenses.+pystray.+src.+pystray'
} finally {
    $env:PYTHONPATH = $oldPath
}
```

## 回归测试

保持发布环境独立。下列测试另建环境，需已构建前端和 EXE，且机器已安装 Edge。原生窗口测试需要交互式桌面。先完全退出日常版。

```powershell
py -3.12 -m venv .venv-test
if ($LASTEXITCODE) { throw '测试环境创建失败' }
$testPy = '.\.venv-test\Scripts\python.exe'
& $testPy -m pip install -r requirements-windows.lock -r requirements-test.txt
if ($LASTEXITCODE) { throw '测试依赖安装失败' }
foreach ($case in 'gallery','queue','feed','backup','migration','rotation','transfer','ux') {
    & $testPy -B "scripts/verify-$case.py"
    if ($LASTEXITCODE) { throw "测试失败 $case" }
}
& $testPy -B scripts/verify-rc4.py --dist w34 w35 w36 w37 w38 w39
if ($LASTEXITCODE) { throw '原生窗口测试失败' }
```

这些测试覆盖模拟数据、回环传输与本机窗口。真实账号、真实平台下载、跨版本安装、回退和多台物理显示器仍需单独验证。旧版历史候选目录不随本仓库发布，使用上述 --dist 模式。
