# Motor Control API - Quick Reference

## Starting the Flask App on Jetson

```bash
# SSH to Jetson
ssh jetson@<jetson-ip>

# Navigate to project
cd ~/porch-patrol

# Set up environment
export LD_LIBRARY_PATH=$HOME/OrbbecSDK/lib/arm64:$LD_LIBRARY_PATH

# Start Flask (runs on http://0.0.0.0:5000)
python3 app.py
```

## Testing Motor Endpoints

### Quick Test (all endpoints)
```bash
cd ~/porch-patrol
./test_motor_endpoints.sh
```

### Individual Endpoint Tests (curl)
```bash
# Move forward (slow)
curl -X POST http://localhost:5000/api/motor/move_forward_slow

# Move forward (normal)
curl -X POST http://localhost:5000/api/motor/move_forward_normal

# Move forward (fast)
curl -X POST http://localhost:5000/api/motor/move_forward_fast

# Move backward (slow)
curl -X POST http://localhost:5000/api/motor/move_backward_slow

# Move backward (normal)
curl -X POST http://localhost:5000/api/motor/move_backward_normal

# Move backward (fast)
curl -X POST http://localhost:5000/api/motor/move_backward_fast

# Turn left (slow)
curl -X POST http://localhost:5000/api/motor/turn_left_slow

# Turn left (normal)
curl -X POST http://localhost:5000/api/motor/turn_left_normal

# Turn left (fast)
curl -X POST http://localhost:5000/api/motor/turn_left_fast

# Turn right (slow)
curl -X POST http://localhost:5000/api/motor/turn_right_slow

# Turn right (normal)
curl -X POST http://localhost:5000/api/motor/turn_right_normal

# Turn right (fast)
curl -X POST http://localhost:5000/api/motor/turn_right_fast

# Stop all motors
curl -X POST http://localhost:5000/api/motor/stop
```

## API Response Examples

### Successful Command
```json
{
  "status": "OK",
  "message": "Moving forward (slow)"
}
```

### Motor Controller Not Available
```json
{
  "error": "Motor controller not available"
}
```

### Command Error
```json
{
  "status": "ERROR",
  "message": "ERROR:unknown_command:invalid_cmd"
}
```

## URL Patterns

All endpoints follow this pattern:
```
POST /api/motor/{direction}_{speed}

direction: move_forward | move_backward | turn_left | turn_right | stop
speed:     slow | normal | fast (omitted for stop)
```

### Examples
- `/api/motor/move_forward_slow` - Move forward slowly
- `/api/motor/move_backward_fast` - Move backward quickly
- `/api/motor/turn_left_normal` - Turn left at normal speed
- `/api/motor/stop` - Stop (no speed parameter)

## Python Client Example

```python
import requests

BASE_URL = "http://localhost:5000"

def move_forward_slow():
    response = requests.post(f"{BASE_URL}/api/motor/move_forward_slow")
    return response.json()

def move_backward_fast():
    response = requests.post(f"{BASE_URL}/api/motor/move_backward_fast")
    return response.json()

def turn_left_normal():
    response = requests.post(f"{BASE_URL}/api/motor/turn_left_normal")
    return response.json()

def stop():
    response = requests.post(f"{BASE_URL}/api/motor/stop")
    return response.json()

# Usage
print("Moving forward slowly...")
result = move_forward_slow()
print(result)

print("Turning left at normal speed...")
result = turn_left_normal()
print(result)

print("Stopping...")
result = stop()
print(result)
```

## JavaScript/Fetch Example

```javascript
const baseUrl = "http://localhost:5000";

async function moveForwardSlow() {
  const response = await fetch(`${baseUrl}/api/motor/move_forward_slow`, {
    method: "POST",
    headers: { "Content-Type": "application/json" }
  });
  return await response.json();
}

async function moveBackwardFast() {
  const response = await fetch(`${baseUrl}/api/motor/move_backward_fast`, {
    method: "POST",
    headers: { "Content-Type": "application/json" }
  });
  return await response.json();
}

async function turnLeftNormal() {
  const response = await fetch(`${baseUrl}/api/motor/turn_left_normal`, {
    method: "POST",
    headers: { "Content-Type": "application/json" }
  });
  return await response.json();
}

async function stop() {
  const response = await fetch(`${baseUrl}/api/motor/stop`, {
    method: "POST",
    headers: { "Content-Type": "application/json" }
  });
  return await response.json();
}

// Usage
(async () => {
  console.log("Moving forward slowly...");
  console.log(await moveForwardSlow());

  console.log("Turning left...");
  console.log(await turnLeftNormal());

  console.log("Stopping...");
  console.log(await stop());
})();
```

## Motor Speed Levels

The three speed levels correspond to PWM duty cycles on the Arduino:

| Level  | Arduino Definition | Use Case                |
|--------|-------------------|------------------------|
| slow   | `SPEED_SLOW 60`   | Precision movement     |
| normal | `SPEED_NORMAL 130`| Standard operation     |
| fast   | `SPEED_FAST 220`  | Quick movement/turns   |

*Note: These values are defined in m2_motor_controller.ino and can be adjusted there*

## Troubleshooting

### Motor controller not available
```
Error: Motor controller not available
```
**Solution:** 
- Check Arduino is connected via USB to Jetson
- Verify `/dev/ttyACM0` exists: `ls -la /dev/ttyACM0`
- Check Flask logs for detailed error message
- Ensure `pyserial` is installed: `pip3 install pyserial`

### No response from endpoints
```
Connection refused or timeout
```
**Solution:**
- Make sure Flask is running: `ps aux | grep python3`
- Check Flask is listening on port 5000
- Test from Jetson first: `curl -X POST http://localhost:5000/api/motor/stop`
- Check network connectivity if accessing from another machine

### Motors don't move
```
Status: OK but motors don't respond
```
**Solution:**
- Check Arduino is flashed with m2_motor_controller.ino
- Verify motor power connections
- Test Arduino directly via Serial Monitor
- Check L298N motor driver connections
- Verify motor power supply is adequate

## Configuration

**Serial Port:** `/dev/ttyACM0`
**Baud Rate:** 9600
**Timeout:** 5.0 seconds

To change these, modify in `app.py`:
```python
motor_controller = MotorController(
    port="/dev/ttyACM0",      # Change port here
    baudrate=9600,             # Change baud rate here
    timeout=5.0                # Change timeout here
)
```

## Architecture

```
Flask Web App
├── /api/motor/move_forward_slow
├── /api/motor/move_forward_normal
├── /api/motor/move_forward_fast
├── /api/motor/move_backward_slow
├── /api/motor/move_backward_normal
├── /api/motor/move_backward_fast
├── /api/motor/turn_left_slow
├── /api/motor/turn_left_normal
├── /api/motor/turn_left_fast
├── /api/motor/turn_right_slow
├── /api/motor/turn_right_normal
├── /api/motor/turn_right_fast
└── /api/motor/stop
        ↓
    MotorController
        ↓
    Serial /dev/ttyACM0 (9600 baud)
        ↓
    Arduino Mega 2560
        ↓
    L298N Motor Driver
        ↓
    4x DC Motors
```
