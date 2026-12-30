# =============================================================================
# START EDGE NODE WITH REAL VIDEO FILE
# File: start-real-video-test.ps1
#
# Usage:
#   .\start-real-video-test.ps1 "edge-node\test_footage\your_video.mp4"
#   .\start-real-video-test.ps1 -Webcam
# =============================================================================

param(
    [string]$VideoPath,
    [switch]$Webcam,
    [switch]$NoPreview,
    [switch]$Loop
)

Write-Host "===============================================" -ForegroundColor Cyan
Write-Host " Starting Edge AI Real Video Test" -ForegroundColor Cyan
Write-Host "===============================================" -ForegroundColor Cyan
Write-Host ""

Set-Location "edge-node"

if (-not (Test-Path "venv\Scripts\activate.ps1")) {
    Write-Host "ERROR: edge-node virtual environment not found." -ForegroundColor Red
    Read-Host "Press Enter to exit"
    exit 1
}

if (-not (Test-Path "models\yolov8n_openvino_int8\yolov8n.xml")) {
    Write-Host "ERROR: OpenVINO YOLO model not found." -ForegroundColor Red
    Write-Host "Run this first:" -ForegroundColor Yellow
    Write-Host "  cd edge-node"
    Write-Host "  .\venv\Scripts\activate"
    Write-Host "  python scripts\export_model.py"
    Read-Host "Press Enter to exit"
    exit 1
}

& .\venv\Scripts\Activate.ps1

$argsList = @("src\run_video.py", "--config", "config\edge_config.yaml")

if ($Webcam) {
    $argsList += "--webcam"
} else {
    if ([string]::IsNullOrWhiteSpace($VideoPath)) {
        Write-Host "ERROR: Provide a video path or use -Webcam." -ForegroundColor Red
        Write-Host "Examples:" -ForegroundColor Yellow
        Write-Host "  .\start-real-video-test.ps1 ""edge-node\test_footage\test_video.mp4"""
        Write-Host "  .\start-real-video-test.ps1 -Webcam"
        Read-Host "Press Enter to exit"
        exit 1
    }

    $fullVideoPath = Resolve-Path -LiteralPath "..\$VideoPath" -ErrorAction SilentlyContinue
    if (-not $fullVideoPath) {
        Write-Host "ERROR: Video file not found: $VideoPath" -ForegroundColor Red
        Write-Host "Put your MP4 file in: edge-node\test_footage\" -ForegroundColor Yellow
        Read-Host "Press Enter to exit"
        exit 1
    }

    $argsList += "--video"
    $argsList += $fullVideoPath.Path
}

if ($NoPreview) { $argsList += "--no-preview" }
if ($Loop) { $argsList += "--loop" }

Write-Host "Running:" -ForegroundColor Green
Write-Host "python $($argsList -join ' ')" -ForegroundColor Gray
Write-Host ""
Write-Host "Press q in the preview window to stop, or Ctrl+C in this terminal." -ForegroundColor Yellow
Write-Host ""

python @argsList
