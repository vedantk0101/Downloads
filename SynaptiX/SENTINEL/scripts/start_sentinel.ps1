# Starts SENTINEL Companion (8765), Backend (8000), and Frontend (5173)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$VenvPython = Join-Path $Root ".venv\Scripts\python.exe"
$ParentVenvPython = Join-Path (Split-Path -Parent $Root) "venv\Scripts\python.exe"
$Python = if (Test-Path $VenvPython) { $VenvPython } elseif (Test-Path $ParentVenvPython) {
    $ParentVenvPython
} else {
    $alt = Join-Path $env:LOCALAPPDATA "Python\bin\python.exe"
    if (Test-Path $alt) { $alt } else { "python" }
}

if (-not (Test-Path (Join-Path $Root ".env"))) {
    Copy-Item (Join-Path $Root ".env.example") (Join-Path $Root ".env")
    Write-Host "Created .env from .env.example. Configure GROQ_API_KEY inside .env or the Settings page." -ForegroundColor Yellow
}

Write-Host "Starting SENTINEL Windows Companion on http://127.0.0.1:8765 ..." -ForegroundColor DarkYellow
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$Root'; & '$Python' -m uvicorn companion.main:app --host 127.0.0.1 --port 8765"

Start-Sleep -Seconds 2

Write-Host "Starting SENTINEL Backend on http://127.0.0.1:8000 ..." -ForegroundColor DarkYellow
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$Root'; & '$Python' -m uvicorn backend.main:app --host 127.0.0.1 --port 8000"

Start-Sleep -Seconds 2

if (Test-Path (Join-Path $Root "frontend\node_modules")) {
    Write-Host "Starting SENTINEL Frontend on http://localhost:5173 ..." -ForegroundColor DarkYellow
    Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$Root\frontend'; npm run dev"
    Start-Sleep -Seconds 2
    Start-Process "http://localhost:5173"
} elseif (Test-Path (Join-Path $Root "frontend\dist\index.html")) {
    Write-Host "Serving production frontend from Backend on http://127.0.0.1:8000" -ForegroundColor Green
    Start-Process "http://127.0.0.1:8000"
} else {
    Write-Host "Frontend dependencies not installed yet. Run scripts\install.ps1 first." -ForegroundColor Yellow
}
