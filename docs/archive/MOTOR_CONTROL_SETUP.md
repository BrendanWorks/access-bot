# AccessBot Motor Control - End-to-End Setup

## Overview

The AccessBot motor control system allows real-time wireless control of the robot's movement via a web UI that works on Mac, iPad, and any device with a browser. The Jetson Orin Nano connects to an Arduino Mega via USB serial to control four independently-driven motors.

## Architecture

```
┌─────────────┐
│  iPad/Mac   │
│  Browser    │
│ (5002 port) │
└──────┬──────┘
       │ WiFi (<jetson-ip>)
       │
┌──────▼──────────────────┐
│  Jetson Orin Nano       │
│  control_ui.py (Flask)  │
│  - /api/command/move    │
│  - /api/status          │
│  - robot_control.html   │
└──────┬──────────────────┘
       │ USB Serial (/dev/ttyACM0)
       │ 9600 baud
       │
┌──────▼──────────────────┐
│  Arduino Mega 2560      │
│  m2_motor_controller.ino│
│  - move_forward_*       │
│  - move_backward_*      │
│  - turn_left_*          │
│  - turn_right_*         │
│  - stop                 │
└──────┬──────────────────┘
       │ PWM + Direction pins
       │
┌──────▼──────────────────┐
│  4x Motor Driver        │
│  (Model-X)             │
│  - Left Front           │
│  - Left Rear            │
│  - Right Front          │
│  - Right Rear           │
└─────────────────────────┘
```

## Problems Fixed

### 1. **Missing pyserial Dependency**
- **Problem**: Motor controller couldn't initialize without pyserial
- **Fix**: Added `pyserial>=3.5` to requirements.txt

### 2. **Crashing on RGB Camera Failure**
- **Problem**: Flask app crashed when RGB camera didn't initialize or returned invalid frames
- **Fixes**:
  - Added frame validation in `camera_feed_generator()`
  - Check frame is numpy array with data before using
  - Wrap cv2.imencode() in try-except
  - Validate frames in `/api/frame` endpoint
  - Skip invalid RGB frames in depth_process.py

### 3. **Arduino Serial Communication Issues**
- **Problem**: "Unexpected response: READY" errors when sending motor commands
- **Fixes**:
  - Improved READY message handling during init with retries
  - Clear stale data from serial buffer before sending commands
  - Skip READY messages in command responses (they can appear anytime)

### 4. **Wrong Serial Port**
- **Problem**: control_ui.py was looking for `/dev/ttyUSB0` but Arduino was on `/dev/ttyACM0`
- **Fix**: Updated port to `/dev/ttyACM0`

### 5. **UnboundLocalError in Motor Commands**
- **Problem**: Functions referenced global variables without declaring them
- **Fix**: Added `global motor_controller, motor_controller_available` declarations

### 6. **Missing Template File**
- **Problem**: control_ui.py tried to load "control.html" which didn't exist
- **Fix**: Changed to use "robot_control.html"

### 7. **No Motor Error Handling**
- **Problem**: Motor endpoints in main app.py could crash on serial communication failures
- **Fix**: Added `execute_motor_command()` helper with try-except wrapping for all 16 endpoints

## Hardware Requirements

- **Jetson Orin Nano** - Running Ubuntu 22.04
- **Arduino Mega 2560** - Connected via USB to Jetson
- **Model-X Motor Driver** - Controls 4 independent motors
- **4x DC Motors** - Left/right, front/rear wheels
- **WiFi Network** - For web UI access

## Setup Instructions

### 1. Install Dependencies

```bash
cd ~/porch-patrol
pip3 install -r requirements.txt
```

This installs:
- Flask (web framework)
- pyserial (Arduino communication)
- numpy, OpenCV (camera/image processing)
- All other dependencies

### 2. Upload Arduino Sketch

1. Connect Arduino Mega to Jetson via USB
2. Use Arduino IDE on a development machine
3. Upload `bot/m2_motor_controller/m2_motor_controller.ino`
4. Verify serial connection works: `ls -la /dev/tty*`

Expected output should show `/dev/ttyACM0`

### 3. Start the Motor Control UI

```bash
cd ~/porch-patrol
python3 control_ui.py
```

You should see:
```
✓ Motor controller connected on /dev/ttyACM0

    ╔═══════════════════════════════════════════════════════════╗
    ║         AccessBot Live Control Interface                 ║
    ║  🎮 Starting control server on http://localhost:5002     ║
    ║  Press Ctrl+C to stop                                    ║
    ╚═══════════════════════════════════════════════════════════╝

 * Running on http://<jetson-ip>:5002
```

### 4. Access the Web UI

From any device on the WiFi network, open:

```
http://<jetson-ip>:5002
```

(Replace <jetson-ip> with your Jetson's actual IP if different)

## Using the Control UI

The web interface has:

- **Movement Controls** (arrow buttons or keyboard):
  - ⬆️ Forward
  - ⬇️ Backward
  - ⬅️ Turn Left
  - ➡️ Turn Right
  - 🛑 STOP (emergency button)

- **Status Display**:
  - Current state (IDLE, STOPPED, etc.)
  - WiFi signal strength
  - Last command executed

- **Camera Feed** (when integrated):
  - Real-time video from Jetson RGB camera

## Testing Motor Commands via curl

```bash
# Move forward
curl -X POST http://<jetson-ip>:5002/api/command/move \
  -H "Content-Type: application/json" \
  -d '{"direction":"forward"}'

# Response: {"status":"ok","command":"forward","message":"Moving forward","motor_status":"OK"}

# Other directions: "back", "left", "right", "stop"
```

## Arduino Commands

The Arduino firmware accepts these serial commands (9600 baud, newline-terminated):

```
move_forward_slow      # Slow speed forward
move_forward_normal    # Normal speed forward (default)
move_forward_fast      # Fast speed forward

move_backward_slow     # Slow speed backward
move_backward_normal   # Normal speed backward
move_backward_fast     # Fast speed backward

turn_left_slow         # Slow left turn
turn_left_normal       # Normal left turn
turn_left_fast         # Fast left turn

turn_right_slow        # Slow right turn
turn_right_normal      # Normal right turn
turn_right_fast        # Fast right turn

stop                   # Stop all motors
```

Arduino responds with:
- `OK` - Command executed successfully
- `ERROR:...` - Command failed
- `READY` - Arduino initialized

## Troubleshooting

### Motors Not Moving

1. **Check Arduino Connection**:
   ```bash
   ls -la /dev/ttyACM0
   ```

2. **Check Motor Controller Initialization**:
   ```bash
   python3 control_ui.py
   # Look for "✓ Motor controller connected on /dev/ttyACM0"
   ```

3. **Test Serial Communication**:
   ```bash
   curl -X POST http://<jetson-ip>:5002/api/command/move \
     -H "Content-Type: application/json" \
     -d '{"direction":"forward"}'
   ```

4. **Check Jetson Console Output**:
   - If you see `⚠ Motor error...`, the Arduino responded with an error
   - If you see `⚠ Exception...`, there's a Python error

### Web UI Not Loading

1. **Check Flask is Running**:
   ```bash
   ps aux | grep control_ui.py
   ```

2. **Check Port 5002 is Open**:
   ```bash
   netstat -tulpn | grep 5002
   ```

3. **Check WiFi Connection**:
   ```bash
   nmcli device wifi list
   ```

### Arduino Not Responding

1. **Check USB Connection**: Physical cable connection
2. **Reset Arduino**: Power cycle or press reset button
3. **Check Baud Rate**: Must be 9600
4. **Check Firmware**: Ensure `m2_motor_controller.ino` is uploaded

## Performance Notes

- **Latency**: ~100ms from button press to motor movement
- **Frame Rate**: Web UI updates at ~1 FPS (non-critical)
- **Motor Response**: Immediate on "READY" message receipt
- **Works On**: iPad, Mac, Chrome, Firefox, Safari

## Files Modified

- `requirements.txt` - Added pyserial dependency
- `control_ui.py` - Fixed template name, serial port, global declarations
- `app.py` - Added frame validation, error handling for motor/RGB
- `bot/motor_controller.py` - Improved READY message handling
- `bot/depth_process.py` - Added RGB frame validation
- `templates/robot_control.html` - Existing UI template

## Code Changes Summary

| File | Change | Impact |
|------|--------|--------|
| requirements.txt | +pyserial | Motors can now initialize |
| control_ui.py | Fixed template, port, globals | Web UI now loads and works |
| app.py | Frame validation, error handling | Won't crash on RGB camera failure |
| motor_controller.py | Buffer management, READY handling | Reliable serial communication |
| depth_process.py | RGB validation | Skips invalid frames gracefully |

## Next Steps

- [ ] Integrate actual RGB camera feed (currently placeholder)
- [ ] Add inference pipeline integration
- [ ] Add motion logging/playback
- [ ] Add speed adjustment sliders
- [ ] Add autonomous navigation

## Support

For issues:
1. Check console output for error messages
2. Test with curl command to isolate UI vs backend
3. Verify Arduino firmware is latest version
4. Check `/dev/ttyACM0` exists and is readable
