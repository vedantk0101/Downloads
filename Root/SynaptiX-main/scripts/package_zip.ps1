# Creates a clean deliverable ZIP without secrets, node_modules, caches, or user data
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$Root = Split-Path -Parent $PSScriptRoot
$ZipPath = Join-Path (Split-Path -Parent $Root) "SENTINEL.zip"
$Stage = Join-Path $env:TEMP "SENTINEL_package_stage"

if (Test-Path $Stage) { Remove-Item $Stage -Recurse -Force }
if (Test-Path $ZipPath) { Remove-Item $ZipPath -Force }
New-Item -ItemType Directory -Path $Stage | Out-Null

$ExcludeDirs = @("node_modules", ".venv", "venv", "__pycache__", ".pytest_cache", ".git", ".vite")
$ExcludeFiles = @(".env", "auth_token.txt", "companion_token.txt", "sentinel.db", "audit_log.jsonl")

Get-ChildItem -Path $Root -Recurse | ForEach-Object {
    $rel = $_.FullName.Substring($Root.Length + 1)
    $parts = $rel -split "[\\/]"
    foreach ($p in $parts) {
        if ($ExcludeDirs -contains $p) { return }
    }
    if ($_.PSIsContainer) { return }
    if ($ExcludeFiles -contains $_.Name) { return }
    if ($_.Name -like "*.pyc" -or $_.Name -like "*.zip" -or $_.Name -like "*.db-*") { return }
    if ($rel -like "storage\screenshots\*" -or $rel -like "storage\uploads\*" -or $rel -like "storage\conversions\*") { return }

    $dest = Join-Path $Stage $rel
    $destDir = Split-Path -Parent $dest
    if (-not (Test-Path $destDir)) { New-Item -ItemType Directory -Path $destDir -Force | Out-Null }
    Copy-Item $_.FullName $dest -Force
}

Compress-Archive -Path (Join-Path $Stage "*") -DestinationPath $ZipPath -Force
Remove-Item $Stage -Recurse -Force
Write-Host "Clean deliverable created at: $ZipPath" -ForegroundColor Green
