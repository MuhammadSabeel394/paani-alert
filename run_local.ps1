# PAANI ALERT — One-Command Local Startup (Windows PowerShell)
Write-Host "Starting PAANI ALERT on http://localhost:8000 ..." -ForegroundColor Cyan

# Ensure Node.js is visible if freshly installed
if (Test-Path "C:\Program Files\nodejs") {
    $env:PATH = "C:\Program Files\nodejs;$env:PATH"
}

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$backendDir = Join-Path $root "backend"
$frontendDir = Join-Path $root "frontend"

# Build frontend bundle if dist/ does not exist
if (-not (Test-Path (Join-Path $frontendDir "dist\index.html"))) {
    Write-Host "Building React frontend..." -ForegroundColor Yellow
    Push-Location $frontendDir
    if (-not (Test-Path "node_modules")) { npm install }
    npm run build
    Pop-Location
}

Push-Location $backendDir
Write-Host "Launching FastAPI server (serving API + React UI + /docs)..." -ForegroundColor Green
Write-Host "  App UI:   http://localhost:8000" -ForegroundColor White
Write-Host "  API Docs: http://localhost:8000/docs" -ForegroundColor White
Write-Host "  Admin:    admin@paanialert.pk / AdminPaani2026!" -ForegroundColor DarkGray
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
Pop-Location
