# =============================================================================
# START MOSQUITTO MQTT BROKER
# File: start-mosquitto.ps1
# =============================================================================

Write-Host "===============================================" -ForegroundColor Cyan
Write-Host " Starting Mosquitto MQTT Broker" -ForegroundColor Cyan
Write-Host "===============================================" -ForegroundColor Cyan
Write-Host ""

$mosquittoPath = "C:\Program Files\mosquitto\mosquitto.exe"
$configPath = "edge-node\config\mosquitto.conf"

if (-not (Test-Path $mosquittoPath)) {
    Write-Host "ERROR: Mosquitto not found at $mosquittoPath" -ForegroundColor Red
    Write-Host "Install with: winget install EclipseFoundation.Mosquitto" -ForegroundColor Yellow
    Read-Host "Press Enter to exit"
    exit 1
}

if (-not (Test-Path $configPath)) {
    Write-Host "ERROR: Config not found at $configPath" -ForegroundColor Red
    Write-Host "Are you running from the correct directory?" -ForegroundColor Yellow
    Read-Host "Press Enter to exit"
    exit 1
}

Write-Host "Starting Mosquitto..." -ForegroundColor Green
Write-Host "Port: 1883" -ForegroundColor Gray
Write-Host "Config: $configPath" -ForegroundColor Gray
Write-Host ""
Write-Host "Press Ctrl+C to stop" -ForegroundColor Yellow
Write-Host ""

& $mosquittoPath -v -c $configPath
