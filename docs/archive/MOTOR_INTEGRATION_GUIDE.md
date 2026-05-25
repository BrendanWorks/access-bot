# AccessBot Motor Control Integration Guide

**Timeline**: May 21 (Assembly) → May 22 (Integration Test)  
**Hardware**: Arduino Mega2560 (ELEGOO Mega R3) + Model Y Driver + Jetson Orin Nano

---

## Quick Start (May 21 Assembly)

### Step 1: Upload Firmware to Mega

1. Connect Arduino Mega via USB to your development computer
2. Open Arduino IDE and load: `bot/m2_motor_controller.ino`
3. Select: Board = "Arduino Mega2560", Port = your USB port
4. Click Upload
5. Open Serial Monitor (9600 baud) — you should see "READY"

### Step 2: Connect to Jetson

1. Disconnect Mega from development computer
2. Connect Mega USB to Jetson Orin Nano
3. On Jetson, verify connection:
   ```bash
   lsusb | grep Arduino
   ls /dev/ttyUSB*
   ```
   Should show `/dev/ttyUSB0` or similar

### Step 3: Verify Motor Power

- Motor driver receives power (battery or bench supply)
- All four motor connectors seated
- No loose wires

---

## Integration Test (May 22)

### Before Running Tests

1. **CRITICAL**: Robot is on flat, open surface (no obstacles)
2. Jetson has Python `serial` module installed:
   ```bash
   pip install pyserial
   ```
3. Make sure `/dev/ttyUSB0` is readable:
   ```bash
   ls -l /dev/ttyUSB0
   sudo usermod -a -G dialout $USER  # if permission denied
   ```

### Run Full Integration Test

```bash
cd /Users/brendanworks/porch-patrol
python3 bot/test_motor_controller.py
```

**Expected Output**:
```
============================================================
MOTOR CONTROLLER TEST
============================================================
✓ Serial connection established

[1] Testing STOP...
    Result: OK
[2] Testing MOVE_FORWARD...
    Result: OK
[3] Testing MOVE_BACKWARD...
    Result: OK
[4] Testing TURN_LEFT...
    Result: OK
[5] Testing TURN_RIGHT...
    Result: OK
[6] Testing final STOP...
    Result: OK

============================================================
✓ ALL TESTS PASSED
============================================================
```

**If test fails**:
- Check USB connection: `ls /dev/ttyUSB*`
- Check motor power: LED on Model Y driver should be lit
- Verify firmware upload: Open Serial Monitor on Mega, should see "READY"
- Check serial permissions: `sudo ls -l /dev/ttyUSB0`

---

## Manual Testing (If Automated Test Fails)

### Test 1: Serial Connection

```python
from serial import Serial
import time

ser = Serial('/dev/ttyUSB0', 9600, timeout=1)
time.sleep(0.5)
print(ser.readline())  # Should print: b'READY\r\n'
ser.write(b'move_forward\n')
print(ser.readline())  # Should print: b'OK\r\n'
ser.close()
```

### Test 2: Individual Motor Commands

```python
from bot.motor_controller import MotorController

controller = MotorController()
print(controller.move_forward())   # Should print: CommandResult(status=CommandStatus.OK, message='')
controller.close()
```

### Test 3: Graceful Failure

```python
from bot.motor_controller import MotorController

controller = MotorController()
result = controller._send_command("invalid_command")
print(result)  # Should print: ERROR response from Mega
controller.close()
```

---

## Command Protocol Reference

### Commands Sent by Jetson

| Command | Function | Motor Behavior |
|---------|----------|---|
| `move_forward` | `go_advance(SPEED)` | All wheels forward |
| `move_backward` | `go_back(SPEED)` | All wheels backward |
| `turn_left` | `left_turn(TURN_SPEED)` | Left pivot |
| `turn_right` | `right_turn(TURN_SPEED)` | Right pivot |
| `stop` | `stop_Stop()` | All wheels stop |

### Responses from Mega

| Response | Meaning |
|----------|---------|
| `OK` | Command executed successfully |
| `ERROR:unknown_command:xxx` | Invalid command (Mega doesn't recognize it) |
| `ERROR:buffer_overflow` | Command string too long (max 31 chars) |
| _(timeout after 5s)_ | Mega not responding or crashed |

---

## Next Steps (Post-Integration)

### Wire Into Inference Pipeline

After `test_motor_controller.py` passes:

1. **In `bot/inference_client.py`**: After `classify_and_grasp()` returns a `DroppedObjectResult`, extract:
   - `object_type` → determines approach strategy
   - `location` → determines movement (forward/backward)
   - `approach_angle` → determines rotation (left/right)
   - `grasp_point` → determines gripper actions

2. **Create motion sequence** (example):
   ```python
   result = client.classify_and_grasp(jpeg_bytes)
   
   # Move to object location (naive example)
   if "center" in result.location:
       controller.move_forward()
       time.sleep(1)
   
   # Approach from correct angle
   if "front" in result.approach_angle:
       pass  # already facing forward
   elif "side" in result.approach_angle:
       controller.turn_left()
       time.sleep(0.5)
   
   # Grasp (stub for now)
   # await gripper_close()
   
   # Retract
   controller.move_backward()
   time.sleep(1)
   controller.stop()
   ```

3. **Error handling**: If inference fails, immediately call `controller.stop()`

4. **Logging**: Log all motor commands and responses to JSON alongside inference results

### Add Grasp Commands (Post-Demo)

Currently `motor_controller.py` only has movement commands. After May 22 integration, add:

```python
def grasp_approach(self) -> CommandResult:
    """Move gripper to approach position."""
    return self._send_command("grasp_approach")

def grasp_close(self) -> CommandResult:
    """Close gripper."""
    return self._send_command("grasp_close")

def grasp_retract(self) -> CommandResult:
    """Retract gripper to safe position."""
    return self._send_command("grasp_retract")
```

Update Mega sketch to handle these commands and execute gripper PWM.

---

## Troubleshooting

### Motor doesn't move despite OK response
- Check motor power supply is connected and switch is ON
- Verify Model Y driver is receiving power (LED lit)
- Check motor connector polarity (may need to swap leads)
- Test individual motors with Arduino IDE Serial Monitor while holding

### Serial connection timeout
- Check Mega is powered (Tx/Rx LEDs blinking when commands sent)
- Check USB cable (try different port/cable)
- Reset Mega: press hardware reset button, should see "READY" in Serial Monitor

### Buffer overflow error
- Command string too long — commands are limited to 31 characters

### Test passes but inference integration fails
- Check imports in main inference file
- Verify motor_controller.py is in same directory or in Python path
- Check inference results are being passed to motor controller correctly

---

## Performance Notes

- **Command latency**: ~50-100ms per command (serial + Mega processing)
- **Motor response time**: ~100ms after command received
- **Timeout**: Default 5 seconds per command (adjustable in MotorController)
- **Safety**: Robot always stops if command times out or returns error

---

## Files

| File | Purpose | Status |
|------|---------|--------|
| `bot/m2_motor_controller.ino` | Mega firmware | ✅ Ready for upload |
| `bot/motor_controller.py` | Jetson serial client | ✅ Ready to use |
| `bot/test_motor_controller.py` | Integration test | ✅ Ready to run |
| `MOTOR_INTEGRATION_GUIDE.md` | This file | Reference |

---

**Contact**: If Mega doesn't respond, check firmware upload and motor power before troubleshooting software.
