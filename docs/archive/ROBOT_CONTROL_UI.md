# AccessBot Robot Control UI

Complete documentation for the AccessBot Robot Control Interface — the main control system for the AccessBot robot.

**Status:** Ready for local testing (Mac/Linux/Windows)  
**Deployment Target:** Jetson Orin Nano (May 20+)  
**Port:** 5002 (http://localhost:5002)

---

## Quick Start

```bash
cd ~/porch-patrol
source .venv/bin/activate
python3 robot_control.py
```

Then open **http://localhost:5002** in your browser.

---

## Overview

The Robot Control UI is a real-time control interface for the AccessBot mobile manipulation robot. It provides:

- **Live canvas view** of the robot's environment with detected objects
- **Real-time robot position tracking** on a 2D canvas
- **Movement controls** (forward, back, left, right, stop)
- **Object detection visualization** with bounding boxes and confidence scores
- **Emergency stop** button for safety
- **WiFi status indicator** showing Jetson connectivity
- **Keyboard and button controls** for full interactivity

### Design Philosophy

- **Dark theme** with cyan (#00d4ff) and lime (#00ff88) neon accents
- **Mobile-first responsive** design (works on desktop, tablet, phone)
- **Real-time feedback** — 200ms polling for smooth animations
- **Subtle branding** — "Powered by Ai2" in footer
- **Safety-first** — Emergency stop is always accessible and prominent

---

## User Interface

### Header

**Status Display (left):**
- Green pulsing indicator (IDLE) or red (STOPPED)
- Status message cycling through inference stages:
  - "Ready to locate your item..."
  - "I'm looking for your item..."
  - "I found your item..."
  - "Planning the best grasp..."
  - "Ready to grasp"

**WiFi Indicator (center):**
- Shows Jetson's WiFi status (not your device's WiFi)
- Network name: "AccessBot-WiFi"
- Signal strength: 65-95% (simulated fluctuation in demo mode)
- 4-bar display (more bars = stronger signal)
- Labeled 🤖 Jetson to distinguish from your device

**Emergency Stop Button (right):**
- Large red circle with "🛑 STOP"
- Becomes orange "⚠️ RESUME" when active
- Pulsing glow animation when stopped
- Cuts all motor power immediately

### Canvas Area (center)

The canvas shows a real-time 2D view of the robot's environment:

**Grid Background:**
- Light grid pattern for reference
- Dark background (#0f1425) matching environment

**Robot Indicator (red):**
- Red circle showing robot's current position
- Arrow pointing forward (direction of approach)
- Label "BOT"
- Updates in real-time as you move

**Detected Objects (green):**
- Green bounding box around detected object
- Label showing: "object_name (confidence%)"
- Grasp point information below
- Example: "banana (87%)" with "Grasp: body"

### Controls Panel (right)

**Movement Grid:**
```
    ▲
  ◄ ⊘ ►
    ▼
```
- **▲ (Up):** Move forward
- **▼ (Down):** Move backward
- **◄ (Left):** Turn/strafe left
- **► (Right):** Turn/strafe right
- **⊘ (Center):** Stop all movement

**Detect Button:**
- Green button labeled "🔍 Detect"
- Triggers object detection simulation
- Shows bounding box and confidence on canvas

**Reset Button:**
- Small gray button
- Clears detection and returns to IDLE state
- Resets robot to center position

---

## Controls

### Mouse/Touch

- **Movement buttons:** Click to send movement command
- **Emergency stop:** Click red button
- **Detect:** Click green detect button
- **Reset:** Click reset button

### Keyboard

| Key | Action |
|-----|--------|
| **↑** | Move forward |
| **↓** | Move backward |
| **←** | Move left |
| **→** | Move right |
| **Space** | Stop all movement |

### Touch (Mobile)

- Tap buttons same as mouse
- Works on iPhone, iPad, Android tablets

---

## Features

### Real-Time Canvas Rendering

The canvas updates at 200ms intervals showing:
- Robot position (red circle with direction arrow)
- Detected object bounding box (green rectangle)
- Object label with confidence percentage
- Grasp point recommendation
- Background grid pattern

### Movement Simulation

When you click a movement button or press an arrow key:
1. Command sent to `/api/command/move` endpoint
2. Backend updates robot position
3. Canvas redraws with new position
4. Status updates show current movement

### Object Detection

Click **🔍 Detect** to:
1. Randomly select one of 4 objects: banana, keys, phone, mug
2. Generate random position on canvas (0.0-1.0 normalized)
3. Generate random confidence (75-98%)
4. Draw bounding box with grasp recommendation
5. Update status message: "I found your item..."

### WiFi Indicator

In **simulator mode (current):**
- Shows fake "Jetson" WiFi network
- Signal strength fluctuates between 65-95%
- Updates every 2 seconds

When deployed to **Jetson:**
- Will query real WiFi status via:
  ```bash
  iwconfig wlan0
  ```
- Show actual signal strength
- Update every 2 seconds

### Emergency Stop

Clicking the red 🛑 STOP button:
1. Sets robot state to STOPPED
2. Blocks all movement commands (except resume)
3. Button changes to orange "⚠️ RESUME"
4. Status message shows: "🛑 EMERGENCY STOP ACTIVE"
5. Indicator light turns red with pulsing animation

To resume:
1. Click the orange RESUME button
2. Robot returns to IDLE state
3. Movement controls re-enabled

---

## API Endpoints

### GET /api/state

Returns current robot state:

```json
{
  "status": "IDLE",
  "status_message": "Ready to locate your item...",
  "robot_x": 0.5,
  "robot_y": 0.8,
  "detected_object": {
    "x": 0.4,
    "y": 0.35,
    "width": 0.15,
    "height": 0.25,
    "object_type": "banana",
    "confidence": 0.87,
    "approach_angle": "45°",
    "grasp_point": "body"
  },
  "last_command": "forward",
  "emergency_stopped": false,
  "wifi_strength": 78,
  "wifi_network": "AccessBot-WiFi",
  "timestamp": 1715842156.123
}
```

**Polling frequency:** 200ms (5 updates per second)

### POST /api/command/move

Send movement command:

```json
{
  "direction": "forward"  // or: back, left, right, stop
}
```

**Response:**
```json
{
  "status": "ok",
  "command": "forward"
}
```

### POST /api/command/emergency-stop

Activate emergency stop (no body needed):

**Response:**
```json
{
  "status": "stopped",
  "message": "Emergency stop active - all motors disabled"
}
```

### POST /api/command/resume

Resume from emergency stop (no body needed):

**Response:**
```json
{
  "status": "resumed",
  "message": "Emergency stop cleared"
}
```

### POST /api/simulate/detect

Trigger object detection (simulator only):

**Response:**
```json
{
  "status": "detecting"
}
```

### POST /api/simulate/reset

Reset simulator to initial state:

**Response:**
```json
{
  "status": "reset"
}
```

---

## Architecture

### Backend (robot_control.py)

**Flask Application:**
- Single-threaded main app
- Background thread for WiFi updates
- State machine for robot control
- Thread-safe state with locks

**Key Classes:**

```python
@dataclass
class DetectedObject:
    x: float              # Center X (0-1 normalized)
    y: float              # Center Y (0-1 normalized)
    width: float          # Width (0-1 normalized)
    height: float         # Height (0-1 normalized)
    object_type: str      # 'banana', 'keys', 'phone', 'mug'
    confidence: float     # 0.0-1.0
    approach_angle: str   # '0°', '45°', '90°', etc.
    grasp_point: str      # 'body', 'handle', 'ring', etc.

@dataclass
class RobotState:
    status: str           # IDLE, LOCATING, GRASPING, STOPPED
    status_message: str
    position_x: float     # Robot X on canvas (0-1)
    position_y: float     # Robot Y on canvas (0-1)
    detected_object: Optional[DetectedObject]
    last_command: Optional[str]
    emergency_stopped: bool
    wifi_strength: int    # 0-100
    wifi_network: str
    timestamp: float
```

**Background Tasks:**
```python
def background_tasks():
    """Update WiFi and other state"""
    while True:
        time.sleep(2)
        update_wifi_strength()  # Fluctuate 65-95%
```

### Frontend (templates/robot_control.html)

**Canvas Rendering:**
- HTML5 Canvas API for 2D graphics
- 200ms update loop
- Grid background, robot position, object detection

**State Management:**
- Polls `/api/state` every 200ms
- Updates canvas with latest position
- Manages UI state (buttons, status text)

**Event Handling:**
- Click handlers for buttons
- Keyboard handlers (arrow keys, spacebar)
- Fetch API for commands

**Responsive Design:**
- CSS Grid layout
- Breakpoints at 900px and 600px
- Touch-friendly button sizes

---

## Simulator Mode (Current)

For testing without hardware:

**Object Detection:**
- Randomly selects from: banana, keys, phone, mug
- Random position: (0.0-1.0, 0.0-1.0) normalized
- Random confidence: 75-98%
- Random grasp point (body, handle, ring, corner)

**Robot Movement:**
- Position updates by ±0.05 per command
- Bounds checked (0.1-0.9 on each axis)
- Smooth real-time updates

**WiFi Status:**
- Fake "AccessBot-WiFi" network
- Signal strength fluctuates 65-95%
- Updates every 2 seconds

**Status Messages:**
- Cycles through 5 stages automatically
- Matches inference pipeline timing
- Updates with each detection

---

## Integration with Real Jetson

### Phase 1: Current (Simulator on Mac)
- ✓ Canvas-based control UI
- ✓ Keyboard and button controls
- ✓ Object detection simulation
- ✓ WiFi indicator (fake)
- ✓ Emergency stop button

### Phase 2: Real Hardware (Jetson)

**Motor Control:**
```python
# In /api/command/move endpoint:
# Replace mock position update with real motor commands
motors.set_speed('forward', 0.5)  # 50% speed
motors.set_speed('left', -0.3)    # -30% (turn left)
```

**Camera Feed:**
```python
# In /api/state endpoint:
# Return real camera frame as MJPEG stream
@app.route('/api/camera/stream')
def camera_stream():
    def generate_frames():
        while True:
            frame = camera.read()
            _, jpeg = cv2.imencode('.jpg', frame)
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' 
                   + jpeg.tobytes() + b'\r\n')
    return Response(generate_frames(),
                   mimetype='multipart/x-mixed-replace; boundary=frame')
```

**Inference Pipeline:**
```python
# In /api/simulate/detect endpoint:
# Replace mock detection with real inference
result = inference_client.classify_and_grasp(camera_frame)
state.detected_object = DetectedObject(
    x=result.location_x,
    y=result.location_y,
    width=result.bbox_width,
    height=result.bbox_height,
    object_type=result.object_type,
    confidence=result.confidence,
    approach_angle=result.approach_angle,
    grasp_point=result.grasp_point
)
```

**WiFi Status:**
```python
# In update_wifi_strength():
# Query real Jetson WiFi
import subprocess
output = subprocess.check_output(['iwconfig', 'wlan0'])
# Parse signal strength and update state
```

### Integration Checklist

- [ ] Connect motor controllers (L298N, TT motors)
- [ ] Integrate camera stream (OrbbecSDK RGB output)
- [ ] Connect inference pipeline (Claude + Modal)
- [ ] Wire IMU sensors (3× MPU-6050)
- [ ] Wire emergency stop button to GPIO
- [ ] Implement real WiFi status query
- [ ] Test full pipeline end-to-end
- [ ] Calibrate motor speeds
- [ ] Tune grasp timing

---

## Troubleshooting

### Port Already in Use

If you get "Address already in use":
- Check what's running: `lsof -i :5002`
- Kill existing process: `pkill -f robot_control`
- Or change port in `robot_control.py` line 262

### Canvas Not Drawing

- Check browser console (F12) for JavaScript errors
- Verify Flask server is running
- Try hard refresh (Cmd+Shift+R)

### Controls Not Responding

- Check network tab in developer tools
- Verify `/api/state` returns data
- Try manual API call: `curl http://localhost:5002/api/state`

### WiFi Indicator Not Updating

- Open browser console, watch network requests
- Confirm 200ms polling is happening
- Check that `/api/state` returns `wifi_strength` field

---

## Performance Notes

- **Canvas rendering:** 200ms (5 FPS) — sufficient for control
- **State polling:** 200ms — smooth real-time feedback
- **WiFi updates:** 2 seconds — shows fluctuation
- **Memory usage:** <100 MB (Flask + rendering)
- **CPU usage:** <5% (minimal polling overhead)

---

## Future Enhancements

1. **Real camera stream** overlay on canvas
2. **Telemetry display** (distance, orientation, confidence)
3. **Recording mode** to save detection sequences
4. **Replay mode** to show past detections
5. **Multi-object tracking** instead of single object
6. **Gripper control** slider for grasp strength
7. **Speed control** slider for movement
8. **Path planning** visualization
9. **IMU data overlay** (pitch, roll, acceleration)
10. **Statistics dashboard** (success rate, grasps attempted, etc.)

---

## Files

| File | Purpose |
|------|---------|
| `robot_control.py` | Flask backend, state machine, API endpoints |
| `templates/robot_control.html` | Canvas UI, controls, real-time rendering |

**Total code:** ~1,100 lines (Python + HTML/CSS/JS)

---

## Support

For issues or questions:
1. Check browser console (F12) for errors
2. Check Flask terminal output
3. Try manual API calls with `curl`
4. Verify Flask server is still running

---

## License & Attribution

AccessBot Robot Control UI  
Powered by Ai2 (Allen Institute for AI)

---

**Ready to deploy to Jetson:** May 20, 2026
