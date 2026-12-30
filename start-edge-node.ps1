# =============================================================================
# START EDGE NODE
# File: start-edge-node.ps1
# =============================================================================

Write-Host "===============================================" -ForegroundColor Cyan
Write-Host " Starting Edge AI Node" -ForegroundColor Cyan
Write-Host "===============================================" -ForegroundColor Cyan
Write-Host ""

Set-Location "edge-node"

# Check if venv exists
if (-not (Test-Path "venv\Scripts\activate.ps1")) {
    Write-Host "ERROR: Virtual environment not found" -ForegroundColor Red
    Read-Host "Press Enter to exit"
    exit 1
}

# Check if model exists
if (-not (Test-Path "models\yolov8n_openvino_int8\yolov8n.xml")) {
    Write-Host "ERROR: YOLOv8 model not found" -ForegroundColor Red
    Write-Host "Run: python scripts\export_model.py" -ForegroundColor Yellow
    Read-Host "Press Enter to exit"
    exit 1
}

Write-Host "Activating virtual environment..." -ForegroundColor Green
& .\venv\Scripts\Activate.ps1

Write-Host "Starting edge node..." -ForegroundColor Green
Write-Host "Config: config\edge_config.yaml" -ForegroundColor Gray
Write-Host ""
Write-Host "Press Ctrl+C to stop" -ForegroundColor Yellow
Write-Host ""

python src\main.py --config config\edge_config.yaml
