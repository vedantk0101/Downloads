# Builds the SENTINEL frontend production bundle (frontend/dist)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Push-Location (Join-Path $Root "frontend")
npm run build
Pop-Location
Write-Host "Production build complete at frontend\dist" -ForegroundColor Green
