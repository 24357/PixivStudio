[CmdletBinding()]
param(
    [ValidatePattern('^\d+\.\d+\.\d+(-[A-Za-z0-9]+(\.[A-Za-z0-9]+)*)?$')]
    [string]$Version = '1.0.0-rc.4',
    [string]$OutputDir = '',
    [switch]$SourceOnly
)
$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
if (!$OutputDir) { $OutputDir = Join-Path $project "artifacts\v$Version" }
$OutputDir = [System.IO.Path]::GetFullPath($OutputDir)
$settings = Get-Content -LiteralPath (Join-Path $project 'backend\config.py') -Raw -Encoding UTF8
if ($settings -notmatch '(?m)^APP_VERSION = "([0-9.]+)"') { throw 'Cannot find APP_VERSION' }
$numeric = $Matches[1]
if (($Version -split '-')[0] -ne $numeric) { throw 'APP_VERSION mismatch' }
$resource = Get-Content -LiteralPath (Join-Path $project 'assets\version_info.txt') -Raw -Encoding UTF8
if (!$resource.Contains('StringStruct("ProductVersion", "' + $Version + '")')) { throw 'File product version mismatch' }
$prefix = "PixivStudio-v$Version"
$source = Join-Path $OutputDir "$prefix-source.zip"
$binary = Join-Path $OutputDir "$prefix-win-x64.zip"
$setup = Join-Path $OutputDir "PixivStudio-Setup-v$Version-win-x64.exe"
$sum = Join-Path $OutputDir 'SHA256SUMS.txt'
if (Test-Path -LiteralPath $OutputDir) { throw "Use a NEW output folder: $OutputDir" }
Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem
$manifest = Join-Path $project 'scripts\source-files.txt'
$entries = @(Get-Content -LiteralPath $manifest -Encoding UTF8)
if ($entries.Count -ne @($entries | Sort-Object -Unique).Count) { throw 'Duplicate manifest paths' }
$denyDir = '(^|/)(\.git|\.venv[^/]*|node_modules|build|dist|release|artifacts|temp|tmp|cache|logs|__pycache__|updates|backups|migration-backups|edge_profiles|installer/assets)(/|$)'
$denyFile = '(^|/)(\.env[^/]*|\.npmrc|\.pypirc|\.netrc|PixivStudio-.*\.json|cookies\.dat|settings\.json|window_state\.json|update_state\.json|[^/]*\.(exe|dll|log|bak|key|pem|pfx|p12|dmp|db[^/]*|sqlite[^/]*|pyc|zip|har|lnk|map))$'
function Confirm-ProjectFile([string]$rel) {
    if (!$rel -or $rel -match '(^/|\\|:|(^|/)\.{1,2}(/|$)|//|[\x00-\x1f])') { throw "Invalid path $rel" }
    $current = $project
    foreach($part in ($rel -split '/')) {
        $current = Join-Path $current $part
        if ((Get-Item -LiteralPath $current -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "Link rejected: $rel" }
    }
    if (!(Test-Path -LiteralPath $current -PathType Leaf)) { throw "Missing file $rel" }
}
foreach ($rel in $entries) {
    if ($rel -match $denyDir -or $rel -match $denyFile) { throw "Rejected: $rel" }
    Confirm-ProjectFile $rel
    if ($rel -notmatch '\.(ico|png)$') {
        $text = [IO.File]::ReadAllText((Join-Path $project $rel))
        if ($text -match '(?i)-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----|[a-z]:[\\/]+users[\\/]+|github_pat_[A-Za-z0-9_]{35,}|gh[pousr]_[A-Za-z0-9]{32,}|(?:AKIA|ASIA)[A-Z0-9]{16}|https?://[^/\s:@]+:[^/\s@]+@') { throw "Review sensitive content in $rel" }
    }
}
$docs = @('LICENSE','NOTICE','PRIVACY.md','使用说明.md','docs/USER_GUIDE.md','THIRD_PARTY_NOTICES.md')
foreach($f in ($docs + @('licenses/pystray/COPYING','licenses/pystray/COPYING.LGPL','scripts/source-files.txt','README.md'))) {
    if ($entries -notcontains $f) { throw "Required file missing from manifest: $f" }
}
$setupRel = "dist/PixivStudio-Setup-$numeric.exe"
if (!$SourceOnly) {
    Confirm-ProjectFile 'dist/PixivStudio.exe'
    Confirm-ProjectFile $setupRel
    $exe = Get-Item -LiteralPath (Join-Path $project 'dist/PixivStudio.exe')
    if ($exe.VersionInfo.ProductVersion -ne $Version) { throw 'Rebuild the executable for this version' }
    if ((Get-Item -LiteralPath (Join-Path $project $setupRel)).LastWriteTimeUtc -lt $exe.LastWriteTimeUtc) { throw 'Installer predates executable' }
}
function Write-ProjectArchive([string]$target,[string]$folder,[string[]]$paths) {
    $zip = [IO.Compression.ZipFile]::Open($target,[IO.Compression.ZipArchiveMode]::Create)
    try {
        foreach ($rel in $paths) {
            $leaf = if ($rel -eq 'dist/PixivStudio.exe') {'PixivStudio.exe'} else {$rel}
            [void][IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip,(Join-Path $project $rel),"$folder/$leaf",[IO.Compression.CompressionLevel]::Optimal)
        }
    } finally { $zip.Dispose() }
    $check = [IO.Compression.ZipFile]::OpenRead($target)
    try { if ($check.Entries.Count -ne $paths.Count) { throw 'Invalid ZIP entry count' } } finally { $check.Dispose() }
}
New-Item -ItemType Directory -Path $OutputDir -ErrorAction Stop | Out-Null
Write-ProjectArchive $source "$prefix-source" $entries
$products = @($source)
if (!$SourceOnly) {
    $portable = @('dist/PixivStudio.exe') + $docs + @($entries | Where-Object { $_ -like 'licenses/*' })
    Write-ProjectArchive $binary "$prefix-win-x64" $portable
    Copy-Item -LiteralPath (Join-Path $project $setupRel) -Destination $setup
    $products += @($binary,$setup)
}
$lines = foreach ($item in $products) {
    (Get-FileHash -LiteralPath $item -Algorithm SHA256).Hash.ToLowerInvariant() + '  ' + [IO.Path]::GetFileName($item)
}
[IO.File]::WriteAllLines($sum,[string[]]$lines,[Text.Encoding]::ASCII)
Get-ChildItem -LiteralPath $OutputDir | Select-Object Name,Length
