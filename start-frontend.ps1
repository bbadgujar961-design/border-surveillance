# =============================================================================
# START FRONTEND DASHBOARD
# File: start-frontend.ps1
# =============================================================================

Write-Host "===============================================" -ForegroundColor Cyan
Write-Host " Starting Next.js Dashboard" -ForegroundColor Cyan
Write-Host "===============================================" -ForegroundColor Cyan
Write-Host ""

Set-Location "frontend-ui"

# Check if node_modules exists
if (-not (Test-Path "node_modules")) {
    Write-Host "Installing npm packages..." -ForegroundColor Yellow
    npm install
}

# Create .env.local if it doesn't exist
if (-not (Test-Path ".env.local")) {
    Write-Host "Creating .env.local..." -ForegroundColor Green
    @"
NEXT_PUBLIC_API_URL=http://localhost:8000
NEXT_PUBLIC_WS_URL=ws://localhost:8000/ws/alerts
"@ | Out-File -FilePath ".env.local" -Encoding utf8
}

Write-Host "Starting Next.js development server..." -ForegroundColor Green
Write-Host "Dashboard: http://localhost:3000" -ForegroundColor Gray
Write-Host ""
Write-Host "Press Ctrl+C to stop" -ForegroundColor Yellow
Write-Host ""

npm run dev
