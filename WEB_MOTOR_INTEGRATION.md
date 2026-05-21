# AccessBot Web UI ↔ Motor Controller Integration

**Status**: ✅ COMPLETE  
**Date**: May 20, 2026  
**Modified Files**: `control_ui.py`, `bot/motor_controller.py`

---

## Architecture

```
┌─────────────────────────────────────────────┐
│  Web Browser (http://localhost:5002)        │
│  - Movement buttons (fwd, back, left, right)│
│  - Emergency stop button                    │
└──────────────────┬──────────────────────────┘
                   │
                   ↓ HTTP POST
┌─────────────────────────────────────────────┐
│  Flask Web Server (control_ui.py)           │
│  - /api/command/move                        │
│  - /api/command/emergency-stop              │
│  - /api/command/resume                      │
│  - /api/status                              │
└──────────────────┬──────────────────────────┘
                   │
                   ↓ Motor commands
┌─────────────────────────────────────────────┐
│  Motor Controller (bot/motor_controller.py) │
│  - MotorController class                    │
│  - move_forward(), move_backward()          │
│  - turn_left(), turn_right()                │
│  - stop()                                   │
└──────────────────┬──────────────────────────┘
                   │
                   ↓ Serial (9600 baud)
┌─────────────────────────────────────────────┐
│  Arduino Mega2560 (/dev/ttyUSB0)            │
│  - m2_motor_controller.ino                  │
│  - PWM control to motors                    │
│  - Returns OK/ERROR responses               │
└─────────────────────────────────────────────┘
```

---

## API Endpoints

### POST /api/command/move
Send movement command to robot.

**Request**:
```json
{ "direction": "forward" }
```

**Valid directions**: `forward`, `back`, `left`, `right`, `stop`

**Response (Success)**:
```json
{
  "status": "ok",
  "command": "forward",
  "message": "Moving forward",
  "motor_status": "OK"
}
```

**Response (Motor Error)**:
```json
{
  "status": "error",
  "command": "forward",
  "motor_error": "Timeout after 5.0s"
}
```

**Response (Motor Unavailable)**:
```json
{
  "status": "ok",
  "command": "forward",
  "message": "Moving forward",
  "motor_status": "simulated"
}
```
(Web UI continues to work even if Mega is disconnected)

### POST /api/command/emergency-stop
Cut power to all motors immediately.

**Request**: (no body needed)

**Response**:
```json
{
  "status": "stopped",
  "message": "Emergency stop active - all motors disabled"
}
```

### POST /api/command/resume
Resume operation after emergency stop.

**Request**: (no body needed)

**Response**:
```json
{
  "status": "resumed",
  "message": "Emergency stop cleared"
}
```

### GET /api/status
Get current robot state.

**Response**:
```json
{
  "status": "IDLE",
  "status_message": "Ready to locate your item...",
  "camera_available": false,
  "emergency_stopped": false,
  "last_command": "forward",
  "timestamp": 1715885400.123
}
```

---

## Command Mapping

| Web Button | API direction | Motor Method | Mega Function |
|-----------|---------------|--------------|---------------|
| Forward   | forward       | move_forward() | go_advance()  |
| Backward  | back          | move_backward() | go_back()    |
| Turn Left | left          | turn_left()    | left_turn()   |
| Turn Right | right        | turn_right()   | right_turn()  |
| Stop      | stop          | stop()         | stop_Stop()   |
| E-Stop    | (special)     | stop()         | stop_Stop()   |

---

## Error Handling

### Motor Unavailable
If Mega is disconnected or doesn't respond:
- Web UI logs the error
- Continues to work in simulation mode
- All motor commands are logged to console
- Returns `"motor_status": "simulated"`

**Fix**: Reconnect Mega USB, restart web server

### Motor Command Timeout
If a command doesn't receive "OK" within 5 seconds:
- Returns HTTP 500 error
- Includes timeout message
- Motor controller is marked as unavailable
- Subsequent commands log only (no retry)

**Fix**: Check Mega firmware, verify USB connection, restart

### Emergency Stop
Immediately stops all motors via serial command.
- Sets `emergency_stopped: true` in control state
- All non-stop movement commands rejected
- Returns HTTP 423 (Locked)
- Must call `/api/command/resume` to resume

---

## Integration Points

### In control_ui.py

1. **Startup** (lines 28-37):
   ```python
   motor_controller = MotorController(port="/dev/ttyUSB0", timeout=5.0)
   motor_controller_available = True
   ```
   - Attempts to connect on startup
   - Sets flag if connection fails
   - Web UI still works without connection

2. **Movement Commands** (lines 111-135):
   - Maps direction → MotorController method
   - Checks emergency stop state
   - Returns motor response to client

3. **Emergency Stop** (lines 164-168):
   - Calls `motor_controller.stop()`
   - Sets `emergency_stopped: true`
   - Continues to work if motor unavailable

4. **Shutdown** (lines 233-239):
   - Graceful cleanup via atexit handler
   - Closes serial connection on exit

---

## Testing

### Manual Test (Web UI)
```bash
cd /Users/brendanworks/porch-patrol
python3 control_ui.py
# Open http://localhost:5002 in browser
# Click movement buttons
```

### API Test
```bash
# Test forward movement
curl -X POST http://localhost:5002/api/command/move \
  -H "Content-Type: application/json" \
  -d '{"direction": "forward"}'

# Test emergency stop
curl -X POST http://localhost:5002/api/command/emergency-stop

# Get status
curl http://localhost:5002/api/status
```

### Check Motor Connection
```bash
# On Jetson terminal
ls -l /dev/ttyUSB0

# If missing, check USB:
lsusb | grep Arduino
```

---

## Next Steps (Post-May 22)

1. **Inference Pipeline Integration**: Wire inference results into motion commands
   - Example: Object at center → move_forward
   - Example: Approach from side → turn_left + move_forward

2. **Grasp Command Pipeline**: Add gripper control
   - Currently: Move only (forward, back, turn)
   - Add: grasp_approach, grasp_close, grasp_retract

3. **Status Feedback**: Update control state based on inference
   - Show "LOCATING" while scanning
   - Show "GRASPING" while executing pickup
   - Show "ERROR" if inference fails

4. **Logging**: Log all motor commands to JSON alongside inference results
   ```json
   {
     "timestamp": "2026-05-22T10:30:45Z",
     "inference": {"object": "banana", "confidence": 0.90},
     "commands": [
       {"timestamp": "10:30:46Z", "command": "move_forward", "result": "OK"},
       {"timestamp": "10:30:47Z", "command": "turn_left", "result": "OK"}
     ]
   }
   ```

---

## Files

| File | Role | Status |
|------|------|--------|
| `control_ui.py` | Flask web server | ✅ Integrated |
| `bot/motor_controller.py` | Serial client | ✅ Ready |
| `bot/m2_motor_controller.ino` | Mega firmware | ✅ Ready |
| `MOTOR_INTEGRATION_GUIDE.md` | Assembly guide | ✅ Reference |
| `test_motor_controller.py` | Integration test | ✅ Ready |

---

**Ready to deploy**: May 21 assembly → May 22 integration test → Run `python3 control_ui.py` to launch web interface.
