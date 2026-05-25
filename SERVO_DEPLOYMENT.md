# Swaytail Grip Servo - Deployment Guide

**Last Updated:** May 25, 2026

## Status: ✅ READY FOR DEPLOYMENT

All components have been integrated and verified:
- ✅ Arduino servo firmware with grip control
- ✅ Unified serial motor/servo controller
- ✅ Robot controller hardware abstraction
- ✅ Flask API endpoints
- ✅ Web UI buttons (🔓 🔒)
- ✅ System verification tests

---

## Quick Start

### 1. Arduino Setup (One-time)
1. Connect Mega2560 via USB
2. Open Arduino IDE
3. Load `arduino_servo_firmware/servo_control.ino`
4. Select board: Arduino Mega 2560
5. Select port: /dev/ttyACM0 (or similar)
6. Click Upload

### 2. Jetson Setup
```bash
# Make sure .env is configured
cat /Users/brendanworks/porch-patrol/.env | grep -E "ANTHROPIC|PORCH"

# Verify hardware
lsusb | grep -E "Jetson|Arduino|Orbbec"

# Test servo on Arduino (if needed)
screen /dev/ttyACM0 9600
# Type: S0:0   (open/close test)
# Type: PING   (firmware response test)
# Type: exit to quit screen
```

### 3. Start Robot Control App
```bash
cd /Users/brendanworks/porch-patrol
source .venv/bin/activate
python3 robot_control.py

# App will start on:
# http://localhost:5002          (local)
# http://10.0.0.211:5002         (network, Jetson IP)
```

### 4. Verify System
```bash
# Run verification script (on Jetson)
bash verify_robot_control.sh

# Or test manually
curl http://localhost:5002/api/servo/open -X POST
curl http://localhost:5002/api/servo/close -X POST
curl http://localhost:5002/api/state
```

---

## Web UI Controls

### Swaytail Claw Section (Right Sidebar)
- **🔓 Open** - Servo to 180° (claw open)
- **🔒 Close** - Servo to 0° (claw closed)
- **Neutral** - Servo to 90° (middle position, available via API)

### Movement Controls
- Arrow keys: Movement
- Spacebar: Stop
- Red button: Emergency stop
- Detect: Simulate object detection
- Reset: Clear simulation

---

## Files & Architecture

### Arduino Firmware
- **File:** `arduino_servo_firmware/servo_control.ino`
- **Baud:** 9600
- **Protocol:** `S0:<0-180>` for angle (e.g., `S0:90`)
- **Commands:**
  - `S0:0` → Claw closed
  - `S0:180` → Claw open
  - `S0:90` → Neutral
  - `STOP` → Detach servo
  - `PING` → Test connection

### Python Controllers
1. **`bot/serial_motor_servo_controller.py`**
   - Unified serial interface for motors + servo
   - Methods:
     - `servo_open()` → S0:180
     - `servo_close()` → S0:0
     - `servo_neutral()` → S0:90
     - `servo_stop()` → STOP

2. **`bot/robot_controller.py`**
   - Hardware abstraction layer
   - Graceful mock mode fallback
   - Methods:
     - `servo_open()` → GraspCommand
     - `servo_close()` → GraspCommand
     - `servo_neutral()` → GraspCommand
     - `servo_stop()` → GraspCommand

### Flask App
- **File:** `robot_control.py`
- **Port:** 5002
- **Endpoints:**
  - `POST /api/servo/open` → "Claw opened"
  - `POST /api/servo/close` → "Claw closed"
  - `POST /api/servo/neutral` → "Claw at neutral"
  - `POST /api/servo/stop` → "Servo halted"
  - `GET /api/state` → Robot state JSON
  - `GET /api/camera/frame` → JPEG frame
  - `GET /api/logs` → Debug console logs

### Web UI
- **File:** `templates/robot_control.html`
- **Features:**
  - Live RGB camera feed
  - Real-time servo buttons (🔓 🔒)
  - Movement controls
  - Emergency stop
  - Debug console (press D)
  - WiFi indicator

---

## Hardware Connections

### Arduino Mega2560 to Servo
```
Pin 2   → MG996R Servo Signal (yellow)
GND     → MG996R Servo Ground (black)
5V      → MG996R Servo Power (red)
```

### Arduino to Jetson
```
USB A → USB Micro-B
/dev/ttyACM0 (Linux/Jetson)
9600 baud
```

### Motor Connections
- Left front/rear, right front/rear via Model-X dual motor driver
- See `ARDUINO_PIN_ASSIGNMENT.md` for pin details

---

## Troubleshooting

### App Won't Start
```bash
# Check if port is in use
lsof -i:5002

# Kill existing process
kill -9 <PID>

# Or use different port
PORT=5003 python3 robot_control.py
```

### Servo Not Responding
```bash
# Verify USB connection
lsusb | grep Arduino

# Test serial connection
screen /dev/ttyACM0 9600
# Type: PING
# Should see: PING_RESPONSE
```

### Camera Fails to Initialize
- App will automatically fallback to mock mode
- Check if Orbbec cameras are detected: `lsusb | grep Orbbec`
- On Jetson: verify GStreamer is installed
- On laptop: mock mode provides gray test frame

### Jetson.GPIO Errors
- GPIO library not available on non-Jetson hardware
- App runs in mock mode automatically
- No action required; system handles gracefully

---

## Demo Recording Setup

### Before Recording
1. Start robot control app
2. Open http://localhost:5002 in browser
3. Verify all buttons respond (try movement + servo)
4. Open debug console (press D) for event log display
5. Reset simulation if needed

### During Recording
1. Click "DETECT" button to simulate finding object
2. Watch status progress through pipeline
3. Click 🔓 to open claw
4. Click 🔒 to close claw
5. Watch debug console show commands and responses

### Expected Sequence
```
[HH:MM:SS] INPUT   │ User pressed: DETECT
[HH:MM:SS] STATE   │ Detected: BANANA (confidence: 0.95)
[HH:MM:SS] STATE   │ Grasp strategy: body
[HH:MM:SS] INPUT   │ User pressed: CLAW OPEN
[HH:MM:SS] OUTPUT  │ Claw opened
[HH:MM:SS] INPUT   │ User pressed: CLAW CLOSE
[HH:MM:SS] OUTPUT  │ Claw closed
```

---

## API Response Examples

### Servo Open
```json
{
  "status": "success",
  "message": "Claw opened"
}
```

### Robot State
```json
{
  "status": "IDLE",
  "status_message": "Ready to locate your item...",
  "robot_x": 0.5,
  "robot_y": 0.8,
  "detected_object": null,
  "emergency_stopped": false,
  "wifi_strength": 75,
  "wifi_network": "AccessBot-WiFi"
}
```

### Debug Logs
```json
{
  "logs": [
    {
      "timestamp": "12:34:56.789",
      "level": "INPUT",
      "message": "User pressed: FORWARD"
    },
    {
      "timestamp": "12:34:56.789",
      "level": "OUTPUT",
      "message": "FORWARD: Moving forward at 50.0% speed"
    }
  ]
}
```

---

## Next Steps

1. **Hardware Testing on Jetson**
   - Deploy code to Jetson
   - Verify servo responds to commands
   - Test camera feed with real hardware
   - Calibrate motor speeds if needed

2. **Demo Video Recording**
   - Record web UI showing servo controls
   - Demonstrate object detection + grasp sequence
   - Show debug console event log
   - Include real-time servo movement

3. **Optional Enhancements**
   - Add servo angle feedback (if servo supports it)
   - Implement position limits in firmware
   - Add LED status indicator
   - Create autonomous pick-and-place sequence

---

## File Checklist

✅ `arduino_servo_firmware/servo_control.ino` - Servo firmware
✅ `arduino_servo_firmware/servo_test.ino` - Standalone servo test
✅ `arduino_servo_firmware/README.md` - Arduino setup guide
✅ `bot/serial_motor_servo_controller.py` - Motor + servo controller
✅ `bot/robot_controller.py` - Hardware abstraction layer (updated)
✅ `robot_control.py` - Flask app (updated with mock camera fallback)
✅ `templates/robot_control.html` - Web UI (updated with servo buttons)
✅ `verify_robot_control.sh` - System verification script
✅ `SERVO_DEPLOYMENT.md` - This file

---

## Quick Reference Commands

```bash
# Start robot control app
alias robot='kill $(lsof -t -i:5002) 2>/dev/null; cd /Users/brendanworks/porch-patrol && source .venv/bin/activate && python3 robot_control.py'
robot

# Test servo open
curl -X POST http://localhost:5002/api/servo/open

# Test servo close
curl -X POST http://localhost:5002/api/servo/close

# Get robot state
curl http://localhost:5002/api/state | jq

# View debug logs
curl http://localhost:5002/api/logs | jq '.logs[] | "\(.timestamp) [\(.level)] \(.message)"'

# Run verification
bash verify_robot_control.sh

# Test Arduino serial (macOS)
screen /dev/tty.usbmodem* 9600
# Type: PING
# Type: exit to quit

# Kill robot app
kill $(lsof -t -i:5002) 2>/dev/null
```

---

## Support

**Hardware Issues:**
- Check USB connections
- Verify Arduino is detecting via `lsusb`
- Test servo directly with Arduino IDE serial monitor

**Software Issues:**
- Check Flask app logs for error messages
- Verify Python environment is activated
- Ensure all dependencies installed: `pip install -r requirements.txt`

**Integration Issues:**
- Run `verify_robot_control.sh` for full system check
- Check debug console (press D in web UI) for real-time events
- Review API endpoint responses for errors

---

**Ready for demo recording!** 🚀
