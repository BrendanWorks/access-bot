# Motor Control Integration Summary

## Overview
The Arduino Mega motor controller has been fully integrated into the Flask web application. The robot can now be controlled via REST API endpoints with three speed levels (slow, normal, fast) for all directional movements.

## What Was Implemented

### 1. Motor Controller Updates (bot/motor_controller.py)
Enhanced the `MotorController` class with speed-level variants of all movement commands:

**Forward Movement (3 speeds):**
- `move_forward_slow()` - sends "move_forward_slow" to Arduino
- `move_forward_normal()` - sends "move_forward_normal" to Arduino  
- `move_forward()` - alias for move_forward_normal (backward compat)
- `move_forward_fast()` - sends "move_forward_fast" to Arduino

**Backward Movement (3 speeds):**
- `move_backward_slow()` - sends "move_backward_slow" to Arduino
- `move_backward_normal()` - sends "move_backward_normal" to Arduino
- `move_backward()` - alias for move_backward_normal (backward compat)
- `move_backward_fast()` - sends "move_backward_fast" to Arduino

**Turn Left (3 speeds):**
- `turn_left_slow()` - sends "turn_left_slow" to Arduino
- `turn_left_normal()` - sends "turn_left_normal" to Arduino
- `turn_left()` - alias for turn_left_normal (backward compat)
- `turn_left_fast()` - sends "turn_left_fast" to Arduino

**Turn Right (3 speeds):**
- `turn_right_slow()` - sends "turn_right_slow" to Arduino
- `turn_right_normal()` - sends "turn_right_normal" to Arduino
- `turn_right()` - alias for turn_right_normal (backward compat)
- `turn_right_fast()` - sends "turn_right_fast" to Arduino

**Stop:**
- `stop()` - sends "stop" to Arduino to halt all motors

All methods return a `CommandResult` with status (OK, ERROR, TIMEOUT, DISCONNECTED).

### 2. Flask App Integration (app.py)

**Imports Added:**
```python
from bot.motor_controller import MotorController, CommandStatus
```

**Global Motor Controller Initialization:**
```python
def init_motor_controller():
    """Initialize motor controller, log errors but continue if unavailable."""
    global motor_controller
    try:
        motor_controller = MotorController(port="/dev/ttyACM0", baudrate=9600, timeout=5.0)
        logger.info("✓ Motor controller initialized on /dev/ttyACM0")
    except Exception as e:
        logger.warning(f"⚠️  Motor controller not available: {e}")
        motor_controller = None
```

**Flask Endpoints Implemented:**
16 total endpoints, all POST method:

```
/api/motor/move_forward_slow      - Move forward (slow speed)
/api/motor/move_forward_normal    - Move forward (normal speed)
/api/motor/move_forward           - Move forward (normal speed, default)
/api/motor/move_forward_fast      - Move forward (fast speed)

/api/motor/move_backward_slow     - Move backward (slow speed)
/api/motor/move_backward_normal   - Move backward (normal speed)
/api/motor/move_backward          - Move backward (normal speed, default)
/api/motor/move_backward_fast     - Move backward (fast speed)

/api/motor/turn_left_slow         - Turn left (slow speed)
/api/motor/turn_left_normal       - Turn left (normal speed)
/api/motor/turn_left              - Turn left (normal speed, default)
/api/motor/turn_left_fast         - Turn left (fast speed)

/api/motor/turn_right_slow        - Turn right (slow speed)
/api/motor/turn_right_normal      - Turn right (normal speed)
/api/motor/turn_right             - Turn right (normal speed, default)
/api/motor/turn_right_fast        - Turn right (fast speed)

/api/motor/stop                   - Stop all motors
```

**Endpoint Response Format:**
```json
{
  "status": "OK",
  "message": "Moving forward (slow)"
}
```

If motor controller is not available (Arduino disconnected):
```json
{
  "error": "Motor controller not available"
}
```
Status codes: 200 (OK), 500 (ERROR/TIMEOUT), 503 (UNAVAILABLE)

**Startup Integration:**
Motor controller initialization happens at Flask startup:
```python
# In main __name__ == '__main__' block:
init_motor_controller()  # Called after YOLO initialization
```

**Shutdown Integration:**
Motor controller cleanup on app exit:
```python
def cleanup_processes():
    # Stop motors and close serial connection
    if motor_controller:
        logger.info("🛑 Stopping motors...")
        try:
            motor_controller.stop()
            motor_controller.close()
            logger.info("✓ Motor controller closed")
        except Exception as e:
            logger.warning(f"⚠️  Error closing motor controller: {e}")
```

## Arduino Communication Protocol

Each Flask endpoint sends a command over USB serial to the Arduino Mega at 9600 baud:

1. Flask endpoint receives POST request
2. Calls corresponding MotorController method
3. MotorController._send_command() sends command string + newline
4. Arduino Mega processes command and executes motor control
5. Arduino sends "OK" or "ERROR:..." response
6. MotorController parses response and returns CommandResult
7. Flask endpoint returns JSON response to client

**Example Flow:**
```
POST /api/motor/move_forward_slow
  → MotorController.move_forward_slow()
  → Sends "move_forward_slow\n" to Arduino via serial
  → Arduino receives command, executes go_advance(SPEED_SLOW)
  → Arduino sends "OK\n"
  → MotorController returns CommandResult(status=OK)
  → Flask returns {"status": "OK", "message": "Moving forward (slow)"}
```

## Serial Connection Details

- Port: `/dev/ttyACM0` (the actual Arduino Mega USB connection on Jetson)
- Baud rate: 9600 (matches Arduino configuration)
- Timeout: 5.0 seconds (waits for Arduino response)
- Connection established at Flask startup
- Connection closed cleanly at Flask shutdown

## Testing

### Option 1: Using curl from command line
```bash
# Test an endpoint
curl -X POST http://localhost:5000/api/motor/move_forward_slow

# All endpoints can be tested similarly:
curl -X POST http://localhost:5000/api/motor/move_forward_normal
curl -X POST http://localhost:5000/api/motor/move_forward_fast
curl -X POST http://localhost:5000/api/motor/move_backward_slow
curl -X POST http://localhost:5000/api/motor/turn_left_slow
curl -X POST http://localhost:5000/api/motor/turn_right_slow
curl -X POST http://localhost:5000/api/motor/stop
```

### Option 2: Using provided test script
```bash
# On Jetson (after Flask is running):
cd ~/porch-patrol
./test_motor_endpoints.sh
```

### Option 3: From web UI
Once a web UI is built with buttons for motor control, it can make POST requests to these endpoints to control the robot.

## Architecture Diagram

```
Web Browser / UI
      ↓
Flask App (app.py)
      ↓
MotorController (motor_controller.py)
      ↓
Serial Connection (/dev/ttyACM0)
      ↓
Arduino Mega (m2_motor_controller.ino)
      ↓
L298N Motor Driver
      ↓
4x DC Motors (front-left, front-right, rear-left, rear-right)
```

## Status Summary

✅ Motor controller class updated with speed levels
✅ Flask endpoints all implemented (16 total)
✅ Initialization and cleanup integrated
✅ Syntax verification passed
✅ Test script created
✅ Serial port configured (/dev/ttyACM0)
✅ Error handling in place (graceful degradation if Arduino disconnected)

## Next Steps

1. Start Flask on Jetson:
   ```bash
   export LD_LIBRARY_PATH=$HOME/OrbbecSDK/lib/arm64:$LD_LIBRARY_PATH
   python3 app.py
   ```

2. Test endpoints:
   ```bash
   ./test_motor_endpoints.sh
   ```

3. Verify motor responses in Flask logs:
   ```
   ✓ Motor controller initialized on /dev/ttyACM0
   ```

4. Build web UI with motor control buttons (future)

5. Integrate autonomous control logic (future)

## Files Modified

- `bot/motor_controller.py` - Added speed-level methods to MotorController
- `app.py` - Added MotorController import, initialization, endpoints, and cleanup
- `test_motor_endpoints.sh` - New test script for endpoint verification

## Known Limitations

1. Motor controller returns only basic OK/ERROR status (no motor feedback)
2. Speed levels are pre-defined on Arduino (can't dynamically set PWM values from Flask)
3. No sensor feedback (distance, obstacles, battery level)
4. Serial timeout is 5 seconds (might need tuning for real-world use)

## Future Enhancements

- Add encoder feedback for odometry tracking
- Implement speed ramping (gradual acceleration/deceleration)
- Add battery voltage monitoring
- Integrate with obstacle avoidance (depth camera data)
- Build web UI with joystick/button controls
- Add telemetry logging for motor diagnostics
