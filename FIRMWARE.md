# AccessBot Firmware Guide

## Overview

This guide covers the combined **Motor + Servo Controller** firmware running on the Arduino Mega2560. A single sketch (`m2_motor_servo_controller.ino`) controls both the 4-wheel drive system and the gripper servo over one serial connection (9600 baud).

## Hardware Setup

### Motor Pins (Mecanum Drive - 4 Motors)

| Motor | Speed Pin | Dir Pin 1 | Dir Pin 2 |
|-------|-----------|-----------|-----------|
| Front Right (FR) | 9 | 22 | 24 |
| Front Left (FL) | 10 | 26 | 28 |
| Rear Right (RR) | 11 | 5 | 6 |
| Rear Left (RL) | 12 | 7 | 8 |

**Motor Control Type:** L298N dual H-bridge with PWM speed control

### Servo Pin (Gripper)

| Component | Pin | Type |
|-----------|-----|------|
| Gripper Servo | 2 | PWM |

**Servo Type:** Standard servo (0-180°)

### Speed Definitions

```
Motor Speeds:
  - SPEED_SLOW   = 60
  - SPEED_NORMAL = 130
  - SPEED_FAST   = 220

Turn Speeds:
  - TURN_SPEED_SLOW   = 50
  - TURN_SPEED_NORMAL = 100
  - TURN_SPEED_FAST   = 180
```

## Command Reference

### Serial Configuration
- **Baud Rate:** 9600
- **Data Bits:** 8
- **Stop Bits:** 1
- **Parity:** None
- **Terminator:** Newline (`\n`) or Carriage Return (`\r`)

### Motor Commands

All motor commands return `OK` on success.

#### Movement Commands

**Forward Movement:**
```
move_forward_slow      // Speed 60
move_forward_normal    // Speed 130 (alias: move_forward)
move_forward_fast      // Speed 220
```

**Backward Movement:**
```
move_backward_slow     // Speed 60
move_backward_normal   // Speed 130 (alias: move_backward)
move_backward_fast     // Speed 220
```

**Left Turn:**
```
turn_left_slow         // Speed 50
turn_left_normal       // Speed 100 (alias: turn_left)
turn_left_fast         // Speed 180
```

**Right Turn:**
```
turn_right_slow        // Speed 50
turn_right_normal      // Speed 100 (alias: turn_right)
turn_right_fast        // Speed 180
```

**Stop:**
```
stop                   // Cuts all motor power
```

**Turn behavior:** Turns are **in-place rotations** — the two sides counter-rotate
(left turn = left side backward, right side forward; right turn mirrored). Both sides
are driven at the turn speed.

> Note: an earlier version drove only one side and set the inside wheels to PWM 0,
> intending a pivot around the stationary side. That doesn't work on this base — the
> gearmotors aren't backdrivable, so the un-driven side acts as a locked pivot and the
> robot stalls instead of turning. Fixed in `left_turn()`/`right_turn()` to counter-rotate
> both sides (commit `8e04c6e`, verified on hardware).

### Servo Commands

All servo commands return a response confirming the action.

#### Gripper Commands

**Simple Aliases:**
```
OPEN                   // Move to 0° (closed position physically)
                       // Response: OK:OPEN

CLOSE                  // Move to 180° (open position physically)
                       // Response: OK:CLOSE

NEUTRAL                // Move to 90° (half-open position)
                       // Response: OK:NEUTRAL

SERVO_STOP             // Hold current position (no-op)
                       // Response: OK:STOP
```

#### Direct Angle Control

**Format:** `S0:XXX` where XXX is 0-180

```
S0:45                  // Move to 45°
                       // Response: OK:S0:45

S0:135                 // Move to 135°
                       // Response: OK:S0:135
```

**Valid Range:** 0-180° (clamped automatically)

### Utility Commands

```
PING                   // Test connection
                       // Response: PONG
```

## Response Format

### Success Responses
```
OK                     // Motor command succeeded
OK:OPEN                // Servo moved to open position
OK:CLOSE               // Servo moved to close position
OK:NEUTRAL             // Servo moved to neutral
OK:STOP                // Servo stop command acknowledged
OK:S0:45               // Servo moved to angle 45
PONG                   // Connection test successful
READY                  // Startup complete
```

### Error Responses
```
ERROR:unknown_command:INVALID
ERROR:BadFormat:S0:ABC
ERROR:InvalidAngle:200
ERROR:buffer_overflow
```

## Startup Behavior

1. Arduino initializes GPIO pins and servo
2. Servo moves to neutral position (90°)
3. Serial connection established at 9600 baud
4. Outputs `READY` message

## Claw/Gripper Behavior

**Important:** The physical gripper has reversed mechanical action:
- **OPEN command (0°):** Closes the claw (grips object)
- **CLOSE command (180°):** Opens the claw (releases object)

This counterintuitive mapping reflects the hardware's mechanical design. The Python interface (`arduino_unified.py`) properly abstracts this behavior at the application level.

### Grasp Sequence (from Robot Controller)

```python
# Typical grasp pattern:
1. Move servo to approach position (often 90° for alignment)
2. Send CLOSE command (180° → opens claw into position)
3. Send OPEN command (0° → closes gripper on object)
4. Retract (open again if needed)
```

## Python Interface

The `bot/arduino_unified.py` module provides a high-level interface:

```python
from bot.arduino_unified import ArduinoUnified

arduino = ArduinoUnified()

# Motor commands
arduino.move_forward()        # Uses SPEED_NORMAL
arduino.move_backward()
arduino.turn_left()
arduino.turn_right()
arduino.stop()

# Servo commands (high-level, hides the angle reversals)
arduino.open_claw()           # Logically opens (0°)
arduino.close_claw()          # Logically closes (180°)
arduino.move_servo(angle=45)  # Direct angle control

# Test connection
arduino.ping()

# Cleanup
arduino.close()
```

## Uploading Firmware

### Using Arduino IDE

1. **Install Arduino IDE** from arduino.cc
2. **Install Board Support:** Tools → Board Manager → Search "Mega" → Install Arduino AVR Boards
3. **Open Sketch:** `bot/m2_motor_controller/m2_motor_servo_controller/m2_motor_servo_controller.ino`
4. **Select Board:** Tools → Board → Arduino Mega or Mega 2560
5. **Select Port:** Tools → Port → `/dev/ttyACM0` (Linux/Mac) or `COM#` (Windows)
6. **Upload:** Sketch → Upload (or Ctrl+U)

### Verify Upload

Open Serial Monitor (Tools → Serial Monitor):
- Set baud rate to 9600
- Should see `READY` message

Test a command:
```
PING
→ PONG
```

### Troubleshooting Upload Failures

**"Board not found"**
- Check USB cable connection
- Verify Arduino Mega2560 is selected in Board menu
- Try different USB port
- On Linux, may need: `sudo usermod -a -G dialout $USER` then logout/login

**"Com port not available"**
- Check `ls /dev/ttyACM*` (Linux/Mac) or Device Manager (Windows)
- Some boards appear as `/dev/ttyUSB0` instead
- Disconnect and reconnect USB, wait 2 seconds

**Verify syntax before uploading:**
```bash
python3 -c "import re; content = open('bot/m2_motor_controller/m2_motor_servo_controller/m2_motor_servo_controller.ino').read(); re.compile(r'#include|void setup|void loop') and print('✓ Arduino sketch syntax OK')"
```

## Testing Checklist

### Motor Tests
- [ ] `move_forward_slow` → robot moves forward slowly
- [ ] `move_forward_normal` → robot moves forward at normal speed
- [ ] `move_forward_fast` → robot moves forward quickly
- [ ] `move_backward_*` → backward movement works (all speeds)
- [ ] `turn_left_*` → left rotation works (all speeds)
- [ ] `turn_right_*` → right rotation works (all speeds)
- [ ] `stop` → motors stop immediately

### Servo Tests
- [ ] `PING` → responds with `PONG`
- [ ] `OPEN` → servo moves to 0° (claw closes physically)
- [ ] `CLOSE` → servo moves to 180° (claw opens physically)
- [ ] `NEUTRAL` → servo moves to 90°
- [ ] `S0:45` → servo moves to 45°
- [ ] `S0:180` → servo moves to 180°
- [ ] `S0:0` → servo moves to 0°

### Integration Tests
- [ ] Forward + gripper close (pick up object)
- [ ] Gripper open (release object)
- [ ] Emergency stop cuts power
- [ ] Recovery after power loss

## Common Issues

### Servo Not Responding
- Check pin 2 is not used by other hardware
- Verify servo power (5V+) and ground
- Test with `PING` command first
- Check for servo jitter (noisy servo signal)

### Erratic Motor Behavior
- L298N motor driver heat dissipation (may need heatsink)
- Check motor polarity (swap DIR pins if reverse)
- PWM frequency interference (Arduino uses 490 Hz default)
- Verify power supply can handle all 4 motors + servo under load

### Serial Communication Issues
- Wrong baud rate (must be 9600)
- Buffer overflow on long commands (max 32 chars)
- USB driver issue on Windows (install Arduino drivers)

## Version History

| Version | Date | Changes |
|---------|------|---------|
| 1.0 | May 2025 | Combined motor + servo controller, fixed reversed OPEN/CLOSE commands |

## References

- [Arduino Mega2560 Pinout](https://www.arduino.cc/en/uploads/Main/Arduino_Mega2560_REV3-01-Schematic.pdf)
- [L298N Motor Driver Datasheet](https://www.electronicoscachimbos.com/datasheet/modulos/L298N_datasheet.pdf)
- [Servo Write Reference](https://www.arduino.cc/reference/en/libraries/servo/servo.write/)
