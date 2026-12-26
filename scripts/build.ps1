$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $projectRoot

Write-Host "Building frontend..."
npm.cmd --prefix frontend run build
if ($LASTEXITCODE -ne 0) {
    throw "Frontend build failed"
}

Write-Host "Building PixivStudio.exe..."
python -m PyInstaller --noconfirm --clean PixivStudio.spec
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller build failed"
}

Write-Host "Build finished: $projectRoot\dist\PixivStudio.exe"

