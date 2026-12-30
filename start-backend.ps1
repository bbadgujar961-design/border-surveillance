# =============================================================================
# START BACKEND SERVER (FIXED VERSION)
# File: start-backend.ps1
# =============================================================================

Write-Host "===============================================" -ForegroundColor Cyan
Write-Host " Starting FastAPI Backend Server" -ForegroundColor Cyan
Write-Host "===============================================" -ForegroundColor Cyan
Write-Host ""

Set-Location "backend-server"

# Check if venv exists
if (-not (Test-Path "venv\Scripts\activate.ps1")) {
    Write-Host "ERROR: Virtual environment not found" -ForegroundColor Red
    Write-Host "Run: python -m venv venv" -ForegroundColor Yellow
    Read-Host "Press Enter to exit"
    exit 1
}

Write-Host "Activating virtual environment..." -ForegroundColor Green
& .\venv\Scripts\Activate.ps1

Write-Host "Setting Python path..." -ForegroundColor Green
$env:PYTHONPATH = $PWD.Path

Write-Host "Starting backend server..." -ForegroundColor Green
Write-Host "API: http://localhost:8000" -ForegroundColor Gray
Write-Host "Health: http://localhost:8000/health" -ForegroundColor Gray
Write-Host "Docs: http://localhost:8000/docs" -ForegroundColor Gray
Write-Host ""
Write-Host "Press Ctrl+C to stop" -ForegroundColor Yellow
Write-Host ""

# Start with uvicorn directly
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
