param([Parameter(Mandatory=$true)][string]$Version,[string]$Exe,[string]$LabProfile)
$ErrorActionPreference="Stop"
$source = Split-Path $PSScriptRoot -Parent
if (-not $Exe) {$Exe = Join-Path $source "release\$Version\PixivStudio.exe"}
if (Get-Process -Name PixivStudio -ErrorAction SilentlyContinue) {throw "Close existing app before isolated smoke test"}
if ($LabProfile) {
    $root=(Resolve-Path -LiteralPath $LabProfile).Path
    $lab=Split-Path $root -Parent
    if ((Split-Path $lab -Parent) -ne (Join-Path $source 'build') -or !(Test-Path -LiteralPath (Join-Path $lab '.lab')) -or !(Test-Path -LiteralPath (Join-Path $root 'settings.json'))) {throw "Not a temporary test profile"}
    if (Test-Path -LiteralPath (Join-Path $root 'logs\app.log')) {throw "Old lab log"}
} else {
$root = Join-Path $source ("build\smoke-"+$Version+"-"+[Guid]::NewGuid().ToString("N"))
$gallery = Join-Path $root '测试图库'
New-Item -ItemType Directory -Path $gallery | Out-Null
$config = @{library_root=$gallery;close_behavior='exit';auto_check_updates=$false;proxy_mode='direct'}
[IO.File]::WriteAllText((Join-Path $root 'settings.json'),($config | ConvertTo-Json))
}
$prior = $env:PIXIVSTUDIO_DATA_DIR
try {
    $env:PIXIVSTUDIO_DATA_DIR = $root
    $proc = Start-Process -FilePath $Exe -WindowStyle Hidden -PassThru
    $log = Join-Path $root "logs\app.log"
    $url = $null
    for ($i=0; $i -lt 100; $i++) {
        Start-Sleep -Milliseconds 300
        if ($proc.HasExited) {throw "Unexpected exit"}
        if ((Test-Path -LiteralPath $log) -and ((Get-Content -LiteralPath $log -Raw -Encoding UTF8) -match 'Local UI is available at (http://127.0.0.1:\d+/)')) {
            $url=$Matches[1]
            break
        }
    }
    if (!$url) {throw "Server did not start"}
    $health = Invoke-RestMethod ($url+"api/v1/system/health")
    if ($health.version -ne $Version -or $health.status -ne "ok") {throw "Health or version mismatch"}
    if ($LabProfile) {
        $overview = Invoke-RestMethod ($url+"api/v1/wallpaper/overview?refresh=true")
        if ($overview.total_count -ne 1) {throw "Fixture image missing"}
    } else {
    $dashboard = Invoke-RestMethod ($url+"api/v1/media/dashboard") -Method Post -ContentType 'application/json' -Body '{}'
    if ($health.version -ne $Version -or $health.status -ne "ok" -or !$dashboard.online -or $dashboard.images -ne 0) {throw "Unexpected version or gallery state"}
    if ([version]$Version -ge [version]"0.8.9") {
        $overview = Invoke-RestMethod ($url+"api/v1/wallpaper/overview")
        $sources = Invoke-RestMethod ($url+"api/v1/media/sources")
        $dups = Invoke-RestMethod ($url+"api/v1/media/duplicates") -Method Post -ContentType 'application/json' -Body '{}'
        if ($overview.total_count -ne 0 -or $sources.sources.Count -ne 0 -or $dups.total -ne 0) {throw "Gallery smoke failed"}
    }
    }
    if ([version]$Version -ge [version]"0.9.2") {
        $rotation = Invoke-RestMethod ($url+"api/v1/wallpaper/rotation")
        if (!$rotation.paused -or $rotation.restore -or $rotation.history.Count) {throw "Unexpected rotation state"}
    }
    Start-Sleep -Seconds 3
    if ($proc.HasExited) {throw "Early exit"}
    Write-Output "PASS isolated desktop $Version health and empty dashboard"
} finally {
    $env:PIXIVSTUDIO_DATA_DIR = $prior
    if ($proc -and !$proc.HasExited) {
        # Only close windows belonging to the isolated process tree we started.
        @'
import sys, psutil, win32con, win32gui, win32process
from pathlib import Path
parent=psutil.Process(int(sys.argv[1]))
profile=Path(sys.argv[2]).resolve()
exe=Path(sys.argv[3]).resolve()
def close_window(hwnd, _):
    if not win32gui.IsWindowVisible(hwnd) or win32gui.GetWindowText(hwnd)!="Pixiv Studio":
        return
    pid=win32process.GetWindowThreadProcessId(hwnd)[1]
    if pid not in allowed:
        return
    child=psutil.Process(pid)
    if Path(child.exe()).resolve()==exe and Path(child.environ().get("PIXIVSTUDIO_DATA_DIR","")).resolve()==profile:
        win32gui.PostMessage(hwnd,win32con.WM_CLOSE,0,0)
try:
    allowed={p.pid for p in [parent,*parent.children(recursive=True)]}
    win32gui.EnumWindows(close_window,None)
except psutil.NoSuchProcess:
    pass
'@ | python -X utf8 - $proc.Id $root $Exe
        if (!$proc.WaitForExit(12000)) {throw "Test instance still running. PID $($proc.Id)"}
    }
}
