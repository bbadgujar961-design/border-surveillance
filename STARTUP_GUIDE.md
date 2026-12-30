"""
=============================================================================
STEP-BY-STEP STARTUP GUIDE
Complete Border Surveillance System
Date: 2026-09-04
=============================================================================

Follow these steps EXACTLY in order. Each step must complete successfully
before moving to the next.

IMPORTANT: You will need 4 separate PowerShell/Terminal windows.
"""

# =============================================================================
# STEP 0: INITIAL SETUP (ONE-TIME ONLY)
# =============================================================================

## This step only needs to be done ONCE when you first set up the project.

### 0.1 - Verify Project Structure
```powershell
cd "C:\Users\Bhavesh Pravin Bad\Desktop\SIH 1\border-surveillance"
Get-ChildItem
```
**Expected output:** You should see folders: `edge-node`, `backend-server`, `frontend-ui`, and `docker-compose.yml`

### 0.2 - Check Python Virtual Environments
```powershell
# Edge node venv should already exist
Test-Path "edge-node\venv\Scripts\activate.ps1"

# Backend server venv should already exist
Test-Path "backend-server\venv\Scripts\activate.ps1"
```
**Expected output:** Both should return `True`

### 0.3 - Verify YOLOv8 Model is Exported
```powershell
Test-Path "edge-node\models\yolov8n_openvino_int8\yolov8n.xml"
```
**Expected output:** `True`

If it returns `False`, run:
```powershell
cd edge-node
.\venv\Scripts\activate
python scripts\export_model.py
```

---

# =============================================================================
# STEP 1: START MQTT BROKER (Terminal 1)
# =============================================================================

### 1.1 - Open PowerShell Terminal 1
Press `Windows + X`, select "Terminal" or "PowerShell"

### 1.2 - Start Mosquitto MQTT Broker
```powershell
cd "C:\Users\Bhavesh Pravin Bad\Desktop\SIH 1\border-surveillance"
& "C:\Program Files\mosquitto\mosquitto.exe" -v -c edge-node\config\mosquitto.conf
```

### 1.3 - Verify Mosquitto Started Successfully
**Expected output:**
```
1788XXXXXX: mosquitto version 2.1.2 starting
1788XXXXXX: Config loaded from edge-node\config\mosquitto.conf
1788XXXXXX: Opening ipv4 listen socket on port 1883.
1788XXXXXX: mosquitto version 2.1.2 running
```

**Status:** ✅ Mosquitto is running
**Action:** Leave this terminal open and running. Do NOT close it.

---

# =============================================================================
# STEP 2: START BACKEND SERVER (Terminal 2)
# =============================================================================

### 2.1 - Open PowerShell Terminal 2
Press `Windows + X`, select "Terminal" or "PowerShell" (new window)

### 2.2 - Navigate to Backend Directory
```powershell
cd "C:\Users\Bhavesh Pravin Bad\Desktop\SIH 1\border-surveillance\backend-server"
```

### 2.3 - Activate Python Virtual Environment
```powershell
.\venv\Scripts\activate
```
**Expected:** You should see `(venv)` prefix in your prompt

### 2.4 - Verify Backend Dependencies
```powershell
python -c "import fastapi; import sqlalchemy; import paho.mqtt; print('All dependencies OK')"
```
**Expected output:** `All dependencies OK`

### 2.5 - Start FastAPI Backend Server
```powershell
python app\main.py
```

### 2.6 - Verify Backend Started Successfully
**Expected output:**
```
INFO:     Started server process
INFO:     Waiting for application startup.
INFO:     Starting Border Surveillance Command Center...
INFO:     Database initialized
INFO:     Connected to MQTT broker at localhost:1883
INFO:     Subscribed to topic: surveillance/alerts/#
INFO:     MQTT consumer started
INFO:     Application startup complete.
INFO:     Uvicorn running on http://0.0.0.0:8000
```

**Status:** ✅ Backend is running
**Action:** Leave this terminal open and running.

### 2.7 - Test Backend in Browser
Open browser: http://localhost:8000
**Expected:** JSON response with `{"service": "Border Surveillance Command Center", ...}`

Open: http://localhost:8000/health
**Expected:** `{"status": "healthy", "mqtt_connected": true, ...}`

---

# =============================================================================
# STEP 3: START FRONTEND DASHBOARD (Terminal 3)
# =============================================================================

### 3.1 - Open PowerShell Terminal 3
Press `Windows + X`, select "Terminal" or "PowerShell" (new window)

### 3.2 - Navigate to Frontend Directory
```powershell
cd "C:\Users\Bhavesh Pravin Bad\Desktop\SIH 1\border-surveillance\frontend-ui"
```

### 3.3 - Verify Node Modules are Installed
```powershell
Test-Path "node_modules"
```
**Expected output:** `True`

If `False`, run:
```powershell
npm install
```

### 3.4 - Create Environment Variables File
```powershell
@"
NEXT_PUBLIC_API_URL=http://localhost:8000
NEXT_PUBLIC_WS_URL=ws://localhost:8000/ws/alerts
"@ | Out-File -FilePath ".env.local" -Encoding utf8
```

### 3.5 - Start Next.js Development Server
```powershell
npm run dev
```

### 3.6 - Verify Frontend Started Successfully
**Expected output:**
```
  ▲ Next.js 16.3.4
  - Local:        http://localhost:3000
  - Network:      http://192.168.x.x:3000

 ✓ Starting...
 ✓ Ready in Xms
```

**Status:** ✅ Frontend is running
**Action:** Leave this terminal open and running.

### 3.7 - Test Dashboard in Browser
Open browser: http://localhost:3000
**Expected:** Dark tactical dashboard interface

---

# =============================================================================
# STEP 4: START EDGE NODE (Terminal 4)
# =============================================================================

### 4.1 - Prepare Test Video (ONE-TIME SETUP)
You need a test video file. Options:

**Option A: Use Sample Video (Recommended)**
Download a sample surveillance video:
```powershell
# Create test_footage directory if it doesn't exist
New-Item -ItemType Directory -Path "edge-node\test_footage" -Force

# You need to manually download a test video and place it here
# Suggested sources:
# - VIRAT dataset: https://viratdata.org/
# - MOT Challenge: https://motchallenge.net/
# - Or use any MP4 video file with people/vehicles
```

**Option B: Use Webcam (Quick Test)**
If you don't have a test video, you can modify the config to use your webcam (we'll do this if needed).

### 4.2 - Open PowerShell Terminal 4
Press `Windows + X`, select "Terminal" or "PowerShell" (new window)

### 4.3 - Option 1: Start with RTSP Simulator (If you have test video)

**Terminal 4a - Start RTSP Simulator:**
```powershell
cd "C:\Users\Bhavesh Pravin Bad\Desktop\SIH 1\border-surveillance\edge-node"

# Replace test_video.mp4 with your actual video filename
ffmpeg -re -stream_loop -1 -i "test_footage\test_video.mp4" -c copy -f rtsp rtsp://localhost:8554/stream
```

**If FFmpeg is not installed:**
```powershell
winget install Gyan.FFmpeg
```
Then restart PowerShell and try again.

**Terminal 4b - Start Edge Node (Open a 5th terminal):**
```powershell
cd "C:\Users\Bhavesh Pravin Bad\Desktop\SIH 1\border-surveillance\edge-node"
.\venv\Scripts\activate
python src\main.py --config config\edge_config.yaml
```

### 4.4 - Option 2: Quick Test WITHOUT Video (Simulate alerts)

If you don't have a video yet, we can test the system by simulating MQTT alerts:

**Terminal 4 - Send Test Alert:**
```powershell
cd "C:\Users\Bhavesh Pravin Bad\Desktop\SIH 1\border-surveillance\edge-node"
.\venv\Scripts\activate

python -c @"
import paho.mqtt.client as mqtt
import json
import time
from datetime import datetime

client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
client.connect('localhost', 1883)

alert = {
    'alert_id': 'test-alert-001',
    'camera_id': 'CAM_01_NORTH_FENCE',
    'timestamp': datetime.utcnow().isoformat() + 'Z',
    'detected_class': 'Human',
    'posture': 'Crawling',
    'track_id': 42,
    'confidence': 0.89,
    'bounding_box': [120, 80, 280, 340],
    'crop_image_base64': '/9j/4AAQSkZJRgABAQEAYABgAAD/2wBD...',  # Truncated for brevity
}

client.publish('surveillance/alerts/CAM_01', json.dumps(alert))
print('Test alert sent!')
client.disconnect()
"@
```

### 4.5 - Verify Edge Node is Running
**Expected output:**
```
INFO: Connecting to RTSP stream: rtsp://localhost:8554/stream
INFO: Stream opened: 1280x720 @ 30.0 FPS
INFO: Waiting for first frame...
INFO: First frame received. Pipeline running.
INFO: Press 'q' to quit (if preview is enabled).
INFO: Pipeline: 15.2 FPS | Inference: 42.3 ms | Buffer: 150 frames
```

**Status:** ✅ Edge node is running

---

# =============================================================================
# STEP 5: VERIFY END-TO-END INTEGRATION
# =============================================================================

### 5.1 - Check All Services are Running
Open browser tabs:
1. **Backend Health:** http://localhost:8000/health
   - Should show: `"mqtt_connected": true`
   
2. **Backend API:** http://localhost:8000/api/alerts/
   - Should show: Alert list (may be empty initially)
   
3. **Dashboard:** http://localhost:3000
   - Should show: Dark tactical dashboard

### 5.2 - Generate Test Alert
If you're running the edge node with video:
- Walk in front of the camera (or video shows people)
- Cross a virtual tripwire
- Alert should appear in dashboard within 1 second

If you're using the MQTT test script:
- Run the test alert command from Step 4.4
- Alert should appear in dashboard immediately

### 5.3 - Verify Alert Flow
Watch the terminals:

**Terminal 2 (Backend):** Should show:
```
INFO: Received alert from topic surveillance/alerts/CAM_01: test-alert-001
INFO: Alert test-alert-001: CRITICAL (85) - Class: Human, Posture: Crawling
INFO: Alert test-alert-001 saved to database (ID: 1)
```

**Terminal 3 (Frontend):** May show WebSocket connection messages

**Browser (Dashboard):** Should show:
- New alert card slides in (Framer Motion animation)
- Red/Orange/Yellow/Green color based on threat level
- Cropped image preview
- Threat score gauge
- Acknowledge button

### 5.4 - Test Dashboard Features
1. Click "Acknowledge" on an alert
2. Check statistics update in real-time
3. Verify WebSocket connection indicator (green)
4. Check browser console (F12) for any errors

---

# =============================================================================
# TROUBLESHOOTING
# =============================================================================

## Problem: Mosquitto fails to start
**Error:** `Error: Address already in use`
**Solution:**
```powershell
# Find process using port 1883
netstat -ano | findstr :1883

# Kill the process (replace PID)
taskkill /PID <PID> /F

# Restart Mosquitto
```

## Problem: Backend can't connect to MQTT
**Error:** `MQTT connection failed`
**Solution:**
1. Verify Mosquitto is running (Terminal 1)
2. Check firewall isn't blocking port 1883
3. Restart backend server

## Problem: Frontend WebSocket fails
**Error:** `WebSocket connection failed`
**Solution:**
1. Verify backend is running (Terminal 2)
2. Check `.env.local` has correct URLs
3. Restart frontend: Ctrl+C, then `npm run dev`

## Problem: Edge node can't find model
**Error:** `Model not found`
**Solution:**
```powershell
cd edge-node
.\venv\Scripts\activate
python scripts\export_model.py
```

## Problem: No video stream
**Error:** `FAILED to open RTSP stream`
**Solution:**
1. Verify RTSP simulator is running (Terminal 4a)
2. Check video file exists in `test_footage/`
3. Try using webcam instead (modify config)

---

# =============================================================================
# STOPPING THE SYSTEM
# =============================================================================

To stop all services cleanly:

1. **Terminal 4 (Edge Node):** Press `Ctrl+C`
2. **Terminal 3 (Frontend):** Press `Ctrl+C`
3. **Terminal 2 (Backend):** Press `Ctrl+C`
4. **Terminal 1 (Mosquitto):** Press `Ctrl+C`

---

# =============================================================================
# QUICK START SUMMARY
# =============================================================================

**Terminal 1:**
```powershell
cd "C:\Users\Bhavesh Pravin Bad\Desktop\SIH 1\border-surveillance"
& "C:\Program Files\mosquitto\mosquitto.exe" -v -c edge-node\config\mosquitto.conf
```

**Terminal 2:**
```powershell
cd "C:\Users\Bhavesh Pravin Bad\Desktop\SIH 1\border-surveillance\backend-server"
.\venv\Scripts\activate
python app\main.py
```

**Terminal 3:**
```powershell
cd "C:\Users\Bhavesh Pravin Bad\Desktop\SIH 1\border-surveillance\frontend-ui"
npm run dev
```

**Terminal 4:**
```powershell
cd "C:\Users\Bhavesh Pravin Bad\Desktop\SIH 1\border-surveillance\edge-node"
.\venv\Scripts\activate
python src\main.py --config config\edge_config.yaml
```

**Browser:** http://localhost:3000

---

# =============================================================================
# SUCCESS CHECKLIST
# =============================================================================

✅ Mosquitto running on port 1883
✅ Backend API responding on http://localhost:8000
✅ Backend connected to MQTT (check /health endpoint)
✅ Frontend dashboard loaded at http://localhost:3000
✅ WebSocket connection established (green indicator)
✅ Edge node processing video (if using RTSP)
✅ Alerts flowing: Edge → MQTT → Backend → WebSocket → Dashboard

**Status:** System is fully operational! 🎉
