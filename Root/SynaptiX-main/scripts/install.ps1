# SENTINEL Windows Installer Script
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

Write-Host "=== SENTINEL Installer ===" -ForegroundColor DarkYellow

# Locate Python
$Python = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $Python -or $Python -like "*WindowsApps*") {
    $Candidate = Join-Path $env:LOCALAPPDATA "Python\bin\python.exe"
    if (Test-Path $Candidate) { $Python = $Candidate }
}
if (-not $Python) {
    throw "Python 3.11+ was not found. Install Python from https://www.python.org/downloads/."
}
Write-Host "Using Python: $Python"

# Create venv if missing
$VenvPython = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
    Write-Host "Creating Python virtual environment (.venv)..."
    & $Python -m venv (Join-Path $Root ".venv")
}

Write-Host "Installing Python dependencies..."
& $VenvPython -m pip install --upgrade pip
& $VenvPython -m pip install -r (Join-Path $Root "requirements.txt")

# Frontend dependencies
Write-Host "Installing frontend dependencies..."
Push-Location (Join-Path $Root "frontend")
npm install
Pop-Location

# Ensure .env exists
$EnvPath = Join-Path $Root ".env"
if (-not (Test-Path $EnvPath)) {
    Copy-Item (Join-Path $Root ".env.example") $EnvPath
    Write-Host "Created .env from .env.example — add your GROQ_API_KEY before using AI features." -ForegroundColor Yellow
}

Write-Host "`nInstallation complete. Run scripts\start_sentinel.bat or scripts\start_sentinel.ps1 to launch SENTINEL." -ForegroundColor Green
