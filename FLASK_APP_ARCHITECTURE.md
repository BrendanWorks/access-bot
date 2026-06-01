# Flask Web Control UI — Architecture & Code Guide

## Overview

The Flask app (`control_ui.py`) is the **real-time web interface** for controlling AccessBot. It streams live camera feeds, captures user input, triggers inference pipelines, and executes robot movements.

**Live on Jetson**: http://10.0.0.193:5002 (after `python3 control_ui.py`)

---

## What It Does

### 1. **Live Camera Streaming**
- RGB video feed from Astra Pro (480×640 resolution)
- Depth visualization from OrbbecSDK wrapper
- Frame-by-frame capture for inference

### 2. **Inference Control**
- **Search Button** → Triggers `/api/inference/search` (SCAN state only, object detection)
- **Retrieve Button** → Triggers `/api/inference/retrieve` (full autonomy sequence: SCAN → APPROACH → ALIGN → GRASP → RETREAT → DROP)
- Three-layer pipeline:
  - Molmo-7B-D: RGB classification
  - MolmoPoint: Pixel coordinate extraction
  - Molmo2-ER: Grasp planning

### 3. **Movement Control**
- Arrow buttons: forward, back, left, right, stop
- Direct motor commands to Arduino via `/api/command/move`
- Emergency stop button

### 4. **Gripper Control**
- Open/close claw buttons
- Individual servo commands

### 5. **Real-Time State Monitoring**
- Robot position, mode, emergency stop status
- Inference results (object type, confidence, grasp coordinates)
- Depth data and AprilTag detection status

---

## File Locations

```
/Users/brendanworks/porch-patrol/
├── control_ui.py                 ← Main Flask app (953 lines)
├── templates/
│   ├── robot_control.html        ← Frontend UI with inline CSS/JS (60KB)
│   ├── index.html                ← Legacy UI (55KB)
│   ├── demo_ui.html              ← Demo interface (21KB)
│   └── servo_control.html        ← Servo calibration UI (10KB)
├── static/
│   └── logo.jpeg                 ← Brand logo
├── bot/
│   ├── motor_controller.py       ← Serial interface to Arduino motors
│   ├── robot_controller.py       ← Hardware abstraction layer
│   ├── autonomy.py               ← State machine (SCAN, APPROACH, GRASP, etc.)
│   ├── inference_client.py       ← Modal API calls (Molmo-7B, Molmo2-ER, MolmoPoint)
│   ├── depth_camera_orbbecsdk.py ← OrbbecSDK depth camera interface
│   └── servo_controller.py       ← Pan servo angle calculations
├── concurrent_capture.py         ← RGB+Depth frame polling
└── depth_wrapper                 ← C++ binary for depth streaming
```

---

## Core Architecture

### Flask App Structure (control_ui.py)

#### **Global State (Lines 38-122)**
```python
# Hardware
motor_controller = None              # Serial interface to Arduino
concurrent_capture = None            # RGB+Depth camera (ConcurrentCapture instance)
latest_frame = None                  # Latest RGB frame
latest_depth_frame = None            # Latest depth frame

# UI State
control_state = ControlState(...)    # Current robot status, mode, messages
```

**Key Decision**: Global `concurrent_capture` owns the camera. All route handlers reuse this instance (do NOT create new DepthCamera()).

#### **Route Handlers (Lines 138-680)**

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/` | GET | Serve frontend HTML (robot_control.html) |
| `/api/status` | GET | Get current control state (status, message, camera, e-stop) |
| `/api/camera/frame` | GET | Stream RGB frames as JPEG (for `<img>` refresh, ~100ms) |
| `/api/depth/frame` | GET | Stream depth visualization as JPEG |
| `/api/depth/data` | GET | Raw depth array (JSON) for analysis |
| `/api/command/move` | POST | Execute movement (forward, back, left, right, stop) |
| `/api/command/claw` | POST | Gripper control (open/close/neutral) |
| `/api/command/emergency-stop` | POST | Cut motor power immediately |
| `/api/command/resume` | POST | Resume after e-stop |
| `/api/inference/search` | POST | Run SCAN-only detection (object detection without retrieval) |
| `/api/inference/retrieve` | POST | Full retrieval sequence (SCAN → APPROACH → ALIGN → GRASP → RETREAT → DROP) |
| `/api/inference/reset` | POST | Abort current inference operation |
| `/api/inference/state` | GET | Get AI state machine state + last inference results |
| `/api/state` | GET | Get robot state (position, mode, e-stop status, last command) |
| `/api/autonomy/start` | POST | Initialize and start autonomy state machine |
| `/api/record/start` | POST | Start video recording |
| `/api/record/stop` | POST | Stop video recording |
| `/api/record/status` | GET | Get recording status (is_recording, filename) |
| `/api/record/download/<filename>` | GET | Download recorded video file |
| `/video_feed` | GET | Legacy streaming endpoint (may be deprecated) |

---

## Key Functions

### Inference Search Handler (Lines 492-600)

```python
@app.route("/api/inference/search", methods=["POST"])
def inference_search():
    """Run SCAN state only to detect object without full retrieval."""
```

**Flow**:
1. Checks MOLMO_CLASSIFIER_ENDPOINT is configured
2. Initializes: RobotController (mock if unavailable), DroppedObjectClient, **reuses global concurrent_capture**
3. Creates AutonomyStateMachine with these components
4. Runs up to 50 state machine steps while in SCAN state
5. Returns detection result: `{object_type, confidence, grasp_pixel_x, grasp_pixel_y, approach_angle_degrees, source}`

**Critical**: Uses `concurrent_capture` (not new DepthCamera instance) — fixed May 31, 2026.

### Camera Frame Polling (Lines 77-91)

```python
def poll_camera_frames():
    """Non-blocking poll of RGB and depth frames from ConcurrentCapture."""
    if concurrent_capture is None:
        return
    rgb_frame, depth_frame = concurrent_capture.get_frames()
    # Update global latest_frame, latest_depth_frame
```

Called continuously in background thread to keep frames fresh for streaming.

### Movement Command (Lines 216-280)

```python
@app.route("/api/command/move", methods=["POST"])
def move_command():
    """Execute movement command via motor controller."""
    direction = request.json.get("direction")
    if motor_controller and motor_controller_available:
        result = motor_controller.move_forward()  # or other directions
    else:
        result = CommandStatus.SIMULATED  # Mock mode if no hardware
    return jsonify({"status": result.value})
```

### Full Retrieval Sequence (Lines 623-760)

```python
@app.route("/api/inference/retrieve", methods=["POST"])
def inference_retrieve():
    """Execute full autonomy loop: SCAN → APPROACH → ALIGN → GRASP → RETREAT → DROP."""
```

**Flow**:
1. Initializes RobotController, InferenceClient, AutonomyStateMachine
2. Runs state machine for up to 100 steps through full retrieval sequence
3. Each step: sense depth, compute next action, execute movement/grasp
4. Returns grasp point, approach angle, final object location

**Critical**: Blocks for ~30-60s (full pipeline with movements). Requires `threaded=True` to avoid UI freeze.

### Gripper Control (Lines 330-360)

```python
@app.route("/api/command/claw", methods=["POST"])
def command_claw():
    """Control gripper: open, close, or neutral position."""
    action = request.json.get("action")  # "open", "close", "neutral"
    if motor_controller_available:
        motor_controller.claw_open()   # or claw_close()
    return jsonify({"action": action, "status": "executed"})
```

### Video Recording (Lines 160-185)

```python
@app.route("/api/record/start", methods=["POST"])
def start_recording():
    """Start video recording to disk."""
    video_recorder.start()
    return jsonify({"status": "recording", "filename": "..."})

@app.route("/api/record/stop", methods=["POST"])
def stop_recording():
    """Stop recording and save video file."""
    filename = video_recorder.stop()
    return jsonify({"status": "stopped", "filename": filename})
```

Records full robot camera feed + depth stream. Files saved to `data/videos/`.

---

## Frontend Integration (robot_control.html)

**Note**: All HTML, CSS, and JavaScript are inline in `robot_control.html` (~60KB single file). No external dependencies except Flask.

### Key JavaScript Functions

| Function | Purpose | Polling Interval |
|----------|---------|-----------------|
| `pollCameraFrame()` | Fetch latest RGB frame via GET `/api/camera/frame?t=<timestamp>` | 100ms |
| `pollDepthFrame()` | Fetch latest depth visualization as colormap | 200ms |
| `pollRobotState()` | Fetch robot position, mode, e-stop status | 500ms |
| `onSearchClick()` | POST `/api/inference/search`, display detection + confidence | ~instant |
| `onRetrieveClick()` | POST `/api/inference/retrieve`, monitor state changes | blocks 30-60s |
| `onMoveClick(direction)` | POST `/api/command/move` with direction (forward/back/left/right/stop) | ~instant |
| `onClawClick(action)` | POST `/api/command/claw` with action (open/close/neutral) | ~instant |
| `onEmergencyStop()` | POST `/api/command/emergency-stop` | ~instant |
| `onRecordStart()` | POST `/api/record/start` | ~instant |
| `onRecordStop()` | POST `/api/record/stop` | ~instant |

### Camera Feed Display
```html
<img id="camera-feed" src="" alt="Robot Camera" />
<script>
  setInterval(pollCameraFrame, 100);     // RGB: 10 FPS for smooth view
  setInterval(pollDepthFrame, 200);      // Depth: 5 FPS (less critical)
  setInterval(pollRobotState, 500);      // State: 2 FPS (UI responsiveness)
</script>
```

**Design**: Polling intervals tuned to balance responsiveness (100ms RGB feels smooth on 60Hz monitor) and backend load. Timestamps in URLs prevent browser caching.

---

## Important Design Decisions

### 1. **Threaded Flask Server** (May 31, 2026)
```python
app.run(host="0.0.0.0", port=5002, debug=False, threaded=True)
```
- **Why**: Long inference requests (up to 60s) were blocking UI frame updates
- **Effect**: Multiple simultaneous requests now work (camera polling + inference)

### 2. **Global Camera Instance**
- `concurrent_capture` initialized at startup (line 72)
- All route handlers **reuse this instance**, never create new DepthCamera()
- Prevents conflicts with depth reader thread
- Interface: `.get_frames()` → returns `(rgb_frame, depth_frame)`

### 3. **Mock Mode Fallback**
```python
motor_controller_available = False  # True if hardware detected
# In handlers:
if motor_controller_available:
    result = motor_controller.move_forward()
else:
    # Mock: log command, return simulated success
```
- App works without Arduino, Jetson, or motors attached
- Enables testing on laptop

### 4. **Non-Blocking Frame Polling**
- `poll_camera_frames()` is called in background, not blocking route handlers
- UI never waits for camera frame fetch (worst case: stale frame shown)

---

## Environment Variables (Required for Modal)

```bash
export MOLMO_CLASSIFIER_ENDPOINT="https://brendanworks--molmo-7b-d-api-api.modal.run"
export DROPPED_OBJECT_ENDPOINT="https://brendanworks--molmo2-er-grasp-reasoning-fastapi-app.modal.run"
```

Set in `~/.bashrc` on Jetson. If not set:
- Search endpoint returns error: "No classifiers available"
- Falls back to Claude API if ANTHROPIC_API_KEY is set (not used for AccessBot)

---

## How to Run

### On Jetson (Production)
```bash
cd /home/jetson/porch-patrol
source ~/.bashrc  # Load MOLMO_CLASSIFIER_ENDPOINT
nohup python3 control_ui.py > /tmp/control_ui.log 2>&1 &
# Access at http://10.0.0.193:5002
```

### On Laptop (Development)
```bash
cd /Users/brendanworks/porch-patrol
python3 control_ui.py
# Access at http://localhost:5002
# Runs in mock mode (no motors, simulated frames)
```

---

## Common Operations

### Start the Server
```bash
python3 control_ui.py
```

### Monitor Logs (Jetson)
```bash
tail -f /tmp/control_ui.log | grep -i "inference\|error"
```

### Restart After Code Changes
```bash
pkill -f "python3 control_ui"
sleep 2
source ~/.bashrc && nohup python3 control_ui.py > /tmp/control_ui.log 2>&1 &
```

### Test Search Endpoint
```bash
curl -X POST http://10.0.0.193:5002/api/inference/search
# Returns: {"status": "success", "object_type": "...", ...} or 
#          {"status": "failed", "message": "No object detected"}
```

---

## Current Issues & Fixes (May 31, 2026)

| Issue | Status | Fix |
|-------|--------|-----|
| Flask blocking on long inference | FIXED | Added `threaded=True` |
| Double DepthCamera crashes | FIXED | Use global `concurrent_capture` |
| Environment vars not inherited | FIXED | Export in ~/.bashrc before nohup |
| 404 on Search endpoint | RESOLVED | Route is registered (timing issue during restart) |

---

## Dependencies

### Python
```
flask
opencv-python (cv2)
bot/motor_controller.py  → serial communication to Arduino
bot/autonomy.py          → state machine
bot/inference_client.py  → Modal API calls
bot/depth_camera_orbbecsdk.py  → OrbbecSDK SDK
```

### Hardware
- Arduino Mega with motor controller on /dev/ttyACM0
- Astra Pro RGB-D camera on /dev/video0
- depth_wrapper binary (C++ for OrbbecSDK streaming)

---

## Next Steps for New Claude

1. **Understand the state machine**: Read `bot/autonomy.py` to see SCAN → APPROACH → GRASP flow
2. **Review inference pipeline**: `bot/inference_client.py` shows Molmo-7B → Molmo2-ER → MolmoPoint calls
3. **Check servo calibration**: `bot/servo_controller.py` has pinhole camera model for pan angle calculation
4. **Test Search endpoint**: See if three-layer pipeline executes end-to-end
5. **UI polish**: Refer to BACKLOG.md for AI Reasoning Display and Grasp visualization tasks

---

**Last Updated**: May 31, 2026  
**Status**: Production-ready, inference testing pending  
**Related Docs**: HANDOFF_05312026_INFERENCE_SEARCH_FIX.md, BACKLOG.md
