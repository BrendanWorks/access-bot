# AccessBot Porch Patrol - Project Context

**Last Updated:** May 25, 2026

---

## Project Overview

AccessBot is a low-cost robot (~$1,000) that picks up dropped objects for people with disabilities. It uses three AI2 models (Molmo-7B-D, Molmo2-ER, MolmoPoint) running on a Jetson Orin Nano for object detection and grasp planning.

**Key Files:**
- `robot_control.py` - Flask web UI for testing and control
- `bot/robot_controller.py` - Hardware abstraction layer
- `bot/camera.py` - Camera streaming (CSI on Jetson, mock on laptop)
- `bot/motor_controller.py` - 4-motor drivetrain control
- `bot/servo_controller.py` - Pan/tilt and gripper servo control
- `bot/inference_client.py` - Two-stage inference pipeline (Claude vision + Molmo2-ER)

---

## Robot Control Flask App (LATEST)

**Status:** ✅ Live camera feed + debug console implemented (May 25, 2026)

### What It Is
A real-time web interface for manual robot testing with live RGB camera feed and event logging.

**URL:** `http://localhost:5002`

**Command to Run:**
```bash
# Kill any existing process and start fresh
kill $(lsof -t -i:5002) 2>/dev/null; cd /Users/brendanworks/porch-patrol && source .venv/bin/activate && python3 robot_control.py
```

**Or use this alias in macOS terminal:**
```bash
alias robot='kill $(lsof -t -i:5002) 2>/dev/null; cd /Users/brendanworks/porch-patrol && source .venv/bin/activate && python3 robot_control.py'
# Then: robot
```

### Features

1. **Live RGB Camera Feed**
   - Streams frames via `/api/camera/frame` endpoint (~10 FPS)
   - On Jetson: real CSI camera (IMX219) via GStreamer
   - On laptop: mock gray test frame
   - Canvas overlay shows robot position and detected objects

2. **Movement Controls** (right sidebar)
   - Arrow buttons: ▲ (forward), ▼ (backward), ◄ (left), ► (right)
   - Stop button (⊘)
   - Emergency stop (red button, top right)
   - Detect button (simulates object detection)
   - Reset button

3. **Real-time Debug Console** (press D to toggle)
   - Color-coded event logs: INPUT (green), STATE (cyan), OUTPUT (orange), ERROR (red)
   - Terminal-style font (Monaco/Courier)
   - Shows user actions, robot state, command results
   - Updates every 100ms

4. **Status Display** (top left)
   - Current robot state (IDLE, MOVING, GRASPING, STOPPED)
   - Status message
   - WiFi indicator (75% simulated in mock mode)

5. **Keyboard Shortcuts**
   - Arrow keys: movement
   - Spacebar: stop
   - D: toggle debug console
   - Click buttons with mouse

### API Endpoints

```
GET  /                          → Serve robot_control.html
GET  /api/state                 → Current robot state JSON
GET  /api/camera/frame          → JPEG frame from camera
GET  /api/logs                  → Last 100 event log entries
POST /api/command/move          → Move robot (direction=forward/back/left/right/stop)
POST /api/command/emergency-stop → Cut all power
POST /api/command/resume        → Resume after e-stop
POST /api/simulate/detect       → Trigger object detection simulation
POST /api/simulate/grasp        → Execute grasp sequence
POST /api/simulate/reset        → Reset simulation state
```

### Example Event Log Output

```
[08:32:53.343] INPUT  │ User pressed: FORWARD
[08:32:53.343] STATE  │ Robot position: (0.50, 0.78)
[08:32:53.343] OUTPUT │ FORWARD: Moving forward at 50.0% speed
```

### Mock Mode vs Real Mode

**On Laptop (Mock Mode):**
- Camera: Generated gray test frame (pillow)
- Motors: Print movement commands (no GPIO)
- Servos: Print servo commands (no GPIO)
- Excellent for testing UI and logic

**On Jetson (Real Mode):**
- Camera: Real CSI camera feed via GStreamer
- Motors: Real GPIO PWM via Jetson.GPIO
- Servos: Real GPIO PWM via adafruit-circuitpython-servokit
- Auto-detects on startup; gracefully falls back to mock if GPIO unavailable

---

## Hardware Architecture

### Robot Base
- **Jetson Orin Nano** (8GB RAM, ~$100)
- **4x DC Motors** (TT motors on drivetrain)
- **Orbec Astra Pro** (depth camera for distance measurement)
- **IMX219 CSI Camera** (RGB feed)

### Motor Control
- **Motor Controller:** `bot/motor_controller.py` (DriveTrain class)
- **GPIO Pins:** Default = 17 (LF), 27 (LR), 22 (RF), 23 (RR) — update if different
- **Movement:** Forward, backward, turn left, turn right, stop
- **Speed Control:** 0.0–1.0 (0% to 100% PWM duty cycle)

### Servo Control
- **Pan Servo:** Line-of-sight orientation (GPIO 17, default)
- **Gripper Servo:** Finger open/close (GPIO 27, default)
- **Controller:** `bot/servo_controller.py` (real GPIO on Jetson, mock on laptop)
- **Grasp Sequence:** Approach → Grasp → Retract → Idle

### Camera
- **Module:** `bot/camera.py` (Camera class)
- **Jetson:** GStreamer + nvarguscamerasrc + hardware accel
- **Laptop:** OpenCV or PIL mock (generates test frames)
- **Output:** JPEG bytes, downscaled to fit 5MB limit for Claude API

---

## Inference Pipeline

**File:** `bot/inference_client.py`

**Three-Stage Pipeline:**
1. **Stage 0: AprilTag Detection** (<100ms)
   - Fast barcode detection for labeled objects (prescriptions, packages)
   - Returns immediate pose if tag detected
   - Fallback: continue to Stage 1 if no tag

2. **Stage 1: Claude Opus** (2–3 seconds)
   - Vision classification: "Is this a mug, keys, phone, etc?"
   - Provides object_type and confidence

3. **Stage 2: Molmo2-ER** (10–11 seconds)
   - Grasp planning: "How should I grab this object?"
   - Returns grasp_point, approach_angle, confidence

**Latency:**
- With AprilTag: ~100ms (218× faster)
- Without AprilTag: ~13.5s (full pipeline)

---

## Project Structure

```
porch-patrol/
├── robot_control.py              ← Flask app (run this!)
├── templates/
│   └── robot_control.html        ← Web UI with camera feed
├── static/                        ← CSS/JS assets
├── bot/
│   ├── robot_controller.py       ← Hardware abstraction layer
│   ├── camera.py                 ← Camera streaming
│   ├── motor_controller.py       ← 4-motor drivetrain
│   ├── servo_controller.py       ← Servo control (pan/tilt/gripper)
│   ├── inference_client.py       ← Claude + Molmo2-ER pipeline
│   ├── config.py                 ← Configuration (pins, hardware settings)
│   ├── depth_camera.py           ← Orbec Astra Pro wrapper
│   ├── test_inference.py         ← Standalone inference test
│   └── __init__.py
├── .env.example                  ← Environment variables template
├── requirements.txt              ← Python dependencies
└── docs/
    ├── JETSON_SETUP.md          ← Jetson deployment guide
    ├── DEPLOYMENT.md            ← SCP + systemd setup
    └── ...
```

---

## Configuration

**Hardware Pins** (`bot/config.py`):
```python
# Servo pins (pan, gripper)
PAN_PIN = 17
GRIPPER_PIN = 27

# Motor pins (left front, left rear, right front, right rear)
LEFT_FRONT_PIN = 17
LEFT_REAR_PIN = 27
RIGHT_FRONT_PIN = 22
RIGHT_REAR_PIN = 23

# Camera
CAMERA_WIDTH = 1280
CAMERA_HEIGHT = 720
CAMERA_FRAMERATE = 30

# Inference
ANTHROPIC_API_KEY = <from .env>
PORCH_ENDPOINT_URL = <from .env>
```

**Environment Variables** (`.env`):
```bash
ANTHROPIC_API_KEY=sk-ant-...
PORCH_ENDPOINT_URL=https://your-modal-endpoint.run
DROPPED_OBJECT_ENDPOINT=https://your-modal-endpoint.run
```

---

## Recent Work (May 24–25, 2026)

### Completed
- ✅ Dual-frame RGB+depth inference integration
- ✅ Depth camera wrapper with proper STREAM_TYPE handling
- ✅ Robot control Flask app with live RGB feed
- ✅ Event logging system (INPUT, STATE, OUTPUT, ERROR)
- ✅ Debug console with real-time log display
- ✅ Motor controller (4-motor drivetrain, mock + GPIO modes)
- ✅ AprilTag Stage 0 detection (optional, graceful fallback)

### Pending
- ⏳ Jetson hardware testing (GPIO pins, real camera, motor control)
- ⏳ End-to-end retrieval testing with real objects
- ⏳ Odometry calibration and position tracking refinement

---

## Testing the Robot Control App

**Local (Laptop):**
```bash
cd /Users/brendanworks/porch-patrol
source .venv/bin/activate
python3 robot_control.py

# Open http://localhost:5002 in browser
# Click buttons, press D for debug console
```

**On Jetson:**
1. SCP files to Jetson
2. Set up venv and install requirements
3. Update GPIO pin config if different
4. Fill in `.env` with API keys
5. Run: `python3 robot_control.py`

**Test Endpoints with curl:**
```bash
# Get state
curl http://localhost:5002/api/state | jq

# Move forward
curl -X POST http://localhost:5002/api/command/move \
  -H "Content-Type: application/json" \
  -d '{"direction": "forward"}'

# Get logs
curl http://localhost:5002/api/logs | jq
```

---

## Known Issues & Workarounds

| Issue | Cause | Workaround |
|-------|-------|-----------|
| Page unresponsive after heavy polling | Too many simultaneous requests (camera frames + logs + state) | Refresh browser, reduce polling frequency |
| Motor pins not responding on Jetson | GPIO numbers mismatch | Update LEFT_FRONT_PIN, LEFT_REAR_PIN, etc. in config.py |
| Camera returns mock frame | GStreamer not available | Install JetPack with CV2 support; Camera class auto-detects |
| Inference hangs | Modal endpoint down or API key missing | Check `.env`, verify ANTHROPIC_API_KEY is set |

---

## Key Dependencies

- **Flask** – Web framework
- **OpenCV (cv2)** – Camera handling
- **Pillow** – Image processing
- **anthropic** – Claude API
- **Jetson.GPIO** – Jetson GPIO control (optional, auto-detected)
- **adafruit-blinka** + **adafruit-circuitpython-servokit** – Servo control
- **python-dotenv** – Environment variables

---

## For Other Claude Windows

This document covers:
- ✅ How to run the robot control Flask app
- ✅ What the UI shows and how to use it
- ✅ Hardware architecture and pinout
- ✅ Inference pipeline design
- ✅ Testing procedures
- ✅ Troubleshooting

For detailed hardware assembly, see `HARDWARE.md` and `ASSEMBLY_AND_BRINGUP.md`.
For deployment to Jetson, see `docs/JETSON_SETUP.md` and `docs/DEPLOYMENT.md`.

---

## Quick Start Commands

```bash
# Start the app (laptop or Jetson)
alias robot='kill $(lsof -t -i:5002) 2>/dev/null; cd /Users/brendanworks/porch-patrol && source .venv/bin/activate && python3 robot_control.py'
robot

# Test a movement
curl -X POST http://localhost:5002/api/command/move \
  -H "Content-Type: application/json" \
  -d '{"direction": "forward"}'

# View logs
curl http://localhost:5002/api/logs | jq '.logs[] | "\(.timestamp) [\(.level)] \(.message)"'
```
