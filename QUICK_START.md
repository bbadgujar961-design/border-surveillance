# =============================================================================
# QUICK START - MANUAL INSTRUCTIONS
# Border Surveillance System
# Date: 2026-09-04
# =============================================================================

# ✅ STEP-BY-STEP: RUN THE COMPLETE SYSTEM RIGHT NOW

## 📍 Current Location
You should be in: `C:\Users\Bhavesh Pravin Bad\Desktop\SIH 1\border-surveillance`

## 🚀 FOLLOW THESE 4 STEPS:

### ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
### STEP 1: START MQTT BROKER (Terminal 1)
### ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

**Open PowerShell Terminal 1:**
```powershell
cd "C:\Users\Bhavesh Pravin Bad\Desktop\SIH 1\border-surveillance"
.\start-mosquitto.ps1
```

**OR manually:**
```powershell
cd "C:\Users\Bhavesh Pravin Bad\Desktop\SIH 1\border-surveillance"
& "C:\Program Files\mosquitto\mosquitto.exe" -v -c edge-node\config\mosquitto.conf
```

**✅ SUCCESS CHECK:**
You should see:
```
mosquitto version 2.1.2 starting
Opening ipv4 listen socket on port 1883
mosquitto version 2.1.2 running
```

**⚠️ KEEP THIS TERMINAL OPEN!**

---

### ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
### STEP 2: START BACKEND SERVER (Terminal 2)
### ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

**Open PowerShell Terminal 2 (NEW WINDOW):**
```powershell
cd "C:\Users\Bhavesh Pravin Bad\Desktop\SIH 1\border-surveillance"
.\start-backend.ps1
```

**OR manually:**
```powershell
cd "C:\Users\Bhavesh Pravin Bad\Desktop\SIH 1\border-surveillance\backend-server"
.\venv\Scripts\activate
python app\main.py
```

**✅ SUCCESS CHECK:**
You should see:
```
INFO:     Connected to MQTT broker at localhost:1883
INFO:     MQTT consumer started
INFO:     Uvicorn running on http://0.0.0.0:8000
```

**🌐 TEST IN BROWSER:**
Open: http://localhost:8000/health
Should show: `{"status":"healthy","mqtt_connected":true}`

**⚠️ KEEP THIS TERMINAL OPEN!**

---

### ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
### STEP 3: START FRONTEND DASHBOARD (Terminal 3)
### ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

**Open PowerShell Terminal 3 (NEW WINDOW):**
```powershell
cd "C:\Users\Bhavesh Pravin Bad\Desktop\SIH 1\border-surveillance"
.\start-frontend.ps1
```

**OR manually:**
```powershell
cd "C:\Users\Bhavesh Pravin Bad\Desktop\SIH 1\border-surveillance\frontend-ui"
npm run dev
```

**✅ SUCCESS CHECK:**
You should see:
```
▲ Next.js 16.3.4
- Local:   http://localhost:3000
✓ Ready in Xms
```

**🌐 TEST IN BROWSER:**
Open: http://localhost:3000
Should show: **Dark tactical dashboard**

**⚠️ KEEP THIS TERMINAL OPEN!**

---

### ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
### STEP 4: TEST WITH SIMULATED ALERT (Terminal 4)
### ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Since you don't have a test video yet, let's send a **test MQTT alert** to verify everything works:

**Open PowerShell Terminal 4 (NEW WINDOW):**
```powershell
cd "C:\Users\Bhavesh Pravin Bad\Desktop\SIH 1\border-surveillance\edge-node"
.\venv\Scripts\activate

python -c "import paho.mqtt.client as mqtt; import json; from datetime import datetime; c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2); c.connect('localhost', 1883); c.publish('surveillance/alerts/CAM_01', json.dumps({'alert_id': 'test-001', 'camera_id': 'CAM_01_NORTH_FENCE', 'timestamp': datetime.utcnow().isoformat() + 'Z', 'detected_class': 'Human', 'posture': 'Crawling', 'track_id': 42, 'confidence': 0.89, 'bounding_box': [120, 80, 280, 340]})); print('✅ Test alert sent!'); c.disconnect()"
```

**✅ SUCCESS CHECK:**

1. **Terminal 2 (Backend)** should show:
   ```
   INFO: Received alert from topic surveillance/alerts/CAM_01: test-001
   INFO: Alert test-001: CRITICAL (60) - Class: Human, Posture: Crawling
   INFO: Alert test-001 saved to database
   ```

2. **Browser (http://localhost:3000)** should show:
   - New alert card **slides in** with animation
   - **Red or Orange color** (HIGH/CRITICAL threat)
   - "Human" detected class
   - "Crawling" posture
   - Threat score: ~60-85

---

## 🎯 VERIFICATION CHECKLIST

Run through this checklist:

- [ ] ✅ Terminal 1: Mosquitto shows "running"
- [ ] ✅ Terminal 2: Backend shows "MQTT consumer started"
- [ ] ✅ Browser: http://localhost:8000/health shows `mqtt_connected: true`
- [ ] ✅ Terminal 3: Frontend shows "Ready"
- [ ] ✅ Browser: http://localhost:3000 shows dark dashboard
- [ ] ✅ Test alert appears in dashboard within 1 second
- [ ] ✅ Alert has correct data (Human, Crawling, threat score)

---

## 🐛 TROUBLESHOOTING

### Problem: Mosquitto fails to start
```powershell
# Check if already running
Get-Process mosquitto -ErrorAction SilentlyContinue

# Kill if needed
Stop-Process -Name mosquitto -Force

# Restart
.\start-mosquitto.ps1
```

### Problem: Backend says "Address already in use"
```powershell
# Find what's using port 8000
netstat -ano | findstr :8000

# Kill the process (replace XXXX with PID)
taskkill /PID XXXX /F

# Restart backend
.\start-backend.ps1
```

### Problem: Frontend won't start
```powershell
cd frontend-ui
npm install  # Reinstall dependencies
npm run dev
```

### Problem: No alerts appear
1. Check Terminal 2 for backend errors
2. Check browser console (F12) for WebSocket errors
3. Verify all 3 services are running
4. Re-send test alert

---

## 🛑 STOPPING THE SYSTEM

To stop cleanly, press **Ctrl+C** in each terminal in this order:

1. Terminal 4 (Edge Node or test script)
2. Terminal 3 (Frontend)
3. Terminal 2 (Backend)
4. Terminal 1 (Mosquitto)

---

## 🎬 WHAT'S NEXT?

Once you verify the test alert works:

1. **Add test video:**
   - Download sample surveillance video
   - Place in `edge-node/test_footage/`
   - Start RTSP simulator + edge node

2. **Customize dashboard:**
   - Modify `frontend-ui/src/app/page.tsx`
   - Adjust colors in `tailwind.config.ts`

3. **Deploy to cloud:**
   - Use `docker-compose up` for production
   - Configure PostgreSQL instead of SQLite

---

## 📞 QUICK REFERENCE

**Service URLs:**
- Backend API: http://localhost:8000
- Backend Health: http://localhost:8000/health
- API Docs: http://localhost:8000/docs
- Dashboard: http://localhost:3000
- MQTT Broker: localhost:1883

**Key Files:**
- Backend config: `backend-server/.env`
- Frontend config: `frontend-ui/.env.local`
- Edge config: `edge-node/config/edge_config.yaml`

---

## ✅ SYSTEM IS READY!

All components are installed and configured. Just follow the 4 steps above to start everything!

**Current Time:** 2026-09-04 14:46 IST
**Status:** ✅ Ready to launch
**Next Action:** Execute Step 1 (Start Mosquitto)

🚀 **LET'S GO!**
