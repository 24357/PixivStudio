$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $projectRoot

$isccCandidates = @(
    (Get-Command iscc -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source -ErrorAction SilentlyContinue),
    "C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
    "C:\Program Files\Inno Setup 6\ISCC.exe",
    (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe")
) | Where-Object { $_ -and (Test-Path -LiteralPath $_) }

$iscc = $isccCandidates | Select-Object -First 1
if (-not $iscc) {
    throw "Inno Setup 6.7+ was not found. Install it with: winget install --id JRSoftware.InnoSetup --exact"
}

Write-Host "Building frontend..."
npm.cmd --prefix frontend run build
if ($LASTEXITCODE -ne 0) {
    throw "Frontend build failed"
}

Write-Host "Building PixivStudio.exe..."
python -m PyInstaller --noconfirm PixivStudio.spec
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller build failed"
}

Write-Host "Generating installer artwork..."
python installer\make_assets.py
if ($LASTEXITCODE -ne 0) {
    throw "Installer artwork generation failed"
}

Write-Host "Compiling installer with $iscc..."
& $iscc "installer\setup.iss"
if ($LASTEXITCODE -ne 0) {
    throw "Inno Setup compile failed"
}

$installer = Join-Path $projectRoot "dist\PixivStudio-Setup-1.0.0.exe"
if (-not (Test-Path -LiteralPath $installer)) {
    throw "Installer was not created: $installer"
}

$hash = (Get-FileHash -LiteralPath $installer -Algorithm SHA256).Hash
Write-Host "Installer ready: $installer"
Write-Host "SHA256: $hash"
