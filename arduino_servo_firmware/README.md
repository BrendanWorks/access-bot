# Swaytail Servo Control Firmware

Arduino Mega2560 firmware for controlling the Swaytail gripper servos via serial commands from Jetson Orin Nano.

## Files

### `servo_control.ino` — Main Production Firmware
The primary servo controller. Upload this to the Mega2560 for normal operation.

**Features:**
- Serial protocol at 9600 baud (matches motor controller)
- Two servo control (pan and gripper)
- Full command validation and error handling
- Echo confirmation for all commands

**Hardware Pins:**
- Pan servo: GPIO pin 2 (PWM)
- Gripper servo: GPIO pin 3 (PWM)

**Command Format:**
```
S0:<angle>   — Move pan servo to angle (0-180°)
S1:<angle>   — Move gripper servo to angle (0-180°)
PING         — Test connection (responds PONG)
```

**Responses:**
```
OK:S0:90     — Command executed
ERROR:BadFormat
ERROR:InvalidAngle
ERROR:BadServoID
ERROR:UnknownCommand:<cmd>
PONG         — Response to PING
```

### `servo_test.ino` — Standalone Test Firmware
Runs independent tests without needing Jetson. Upload this to validate hardware.

**Features:**
- Cycles each servo through 0°, 90°, 180° continuously
- Prints status to Serial Monitor at 9600 baud
- No external commands required
- Safe for initial hardware validation

**Test Sequence:**
```
Pan servo:  0° → 90° → 180° → 90° → repeat
Grip servo: 0° → 90° → 180° → 90° → repeat
Each cycle takes ~3.5 seconds
```

---

## Setup Instructions

### Wiring (Arduino Mega2560)

| Component | Pin | Connection |
|-----------|-----|------------|
| Pan Servo | 2 | GPIO PWM pin 2 |
| Grip Servo | 3 | GPIO PWM pin 3 |
| Servo Power | 5V | Arduino 5V rail |
| Servo Ground | GND | Arduino GND rail |
| USB | — | Jetson via USB-A to Micro-B cable |

### Uploading Firmware

**Option 1: Arduino IDE**
1. Open Arduino IDE
2. Install "Servo" library (Sketch → Include Library → Manage Libraries, search "Servo" by Arduino)
3. Load `servo_control.ino`
4. Select Board: Arduino Mega2560
5. Select Port: /dev/ttyACM0 or COM3 (check Device Manager)
6. Click Upload

**Option 2: Command Line**
```bash
# Compile and upload servo_control.ino
arduino-cli compile --fqbn arduino:avr:megaAVR arduino_servo_firmware/
arduino-cli upload -p /dev/ttyACM0 --fqbn arduino:avr:megaAVR arduino_servo_firmware/
```

### Testing Hardware

**Before connecting to Jetson:**

1. Upload `servo_test.ino`
2. Open Serial Monitor (Tools → Serial Monitor at 9600 baud)
3. Watch both servos cycle through positions
4. Verify smooth movement (no jitter, stuttering, or binding)

Expected output:
```
================================================
Swaytail Servo Test - Arduino Mega2560
================================================

Attaching servos...
  ✓ Pan servo attached to pin 2
  ✓ Grip servo attached to pin 3

Initializing to neutral position (90°)...
  ✓ Both servos ready at 90°

Starting continuous test cycle...
Press Ctrl+C to stop, or monitor servo movement below.

=== Cycle 1 ===
Pan servo (pin 2):
  Moving to 0°... ✓
  Moving to 90°... ✓
  Moving to 180°... ✓
  Returning to 90°... ✓

Grip servo (pin 3):
  Moving to 0°... ✓
  Moving to 90°... ✓
  Moving to 180°... ✓
  Returning to 90°... ✓
```

---

## Production Deployment

### Switching from Test to Production

1. Upload `servo_control.ino` to Arduino
2. Verify `SERVO_READY` message on Serial Monitor
3. Connect USB to Jetson Orin Nano
4. Update `bot/servo_controller.py` to communicate with Arduino instead of Jetson GPIO

**Jetson Integration Example:**
```python
import serial
import time

# Connect to Arduino
arduino = serial.Serial('/dev/ttyACM0', 9600, timeout=1)
time.sleep(2)  # Wait for Arduino to reset

# Read SERVO_READY message
if arduino.in_waiting > 0:
    msg = arduino.readline().decode().strip()
    print(f"Arduino: {msg}")

# Command examples
arduino.write(b"S0:45\n")       # Pan to 45°
time.sleep(0.5)
response = arduino.readline().decode().strip()
print(f"Response: {response}")  # Should print: OK:S0:45

arduino.write(b"S1:180\n")      # Open gripper
time.sleep(0.5)
response = arduino.readline().decode().strip()
print(f"Response: {response}")  # Should print: OK:S1:180
```

### Verification Checklist

- [ ] Both servos move smoothly (0° → 180°)
- [ ] No grinding or buzzing sounds
- [ ] Serial communication confirmed (SERVO_READY on startup)
- [ ] Commands echo back correctly (OK:S0:90)
- [ ] Error handling works (bad angles rejected)
- [ ] USB connection stable to Jetson

---

## Troubleshooting

### Servo doesn't move
- Check power: 5V on servo red/brown wire
- Check ground: GND on servo black wire
- Verify Arduino pin assignment (pins 2 & 3)
- Test with `servo_test.ino` to isolate hardware issue

### Servo jittering/stuttering
- Ensure stable 5V power supply (servos draw 500mA+ under load)
- Check USB cable (bad cables cause brownouts)
- Move USB cable away from motor wires (EMI)

### Serial communication fails
- Check baud rate: 9600 baud (not 115200)
- Verify USB port: `ls /dev/ttyACM*` on Linux
- Test with `servo_test.ino` (no serial dependency)
- Restart Arduino IDE or IDE if stuck

### Wrong servo moves
- Double-check S0 vs S1 (0=pan, 1=grip)
- Verify pin assignments in code match physical wiring

---

## API Reference

### Commands Accepted

| Command | Response | Notes |
|---------|----------|-------|
| `S0:0` | `OK:S0:0` | Pan to minimum (leftmost) |
| `S0:90` | `OK:S0:90` | Pan to center (straight) |
| `S0:180` | `OK:S0:180` | Pan to maximum (rightmost) |
| `S1:0` | `OK:S1:0` | Gripper closed |
| `S1:90` | `OK:S1:90` | Gripper neutral |
| `S1:180` | `OK:S1:180` | Gripper open |
| `PING` | `PONG` | Test connection |

### Error Responses

| Error | Cause | Fix |
|-------|-------|-----|
| `ERROR:BadFormat:...` | Command syntax wrong | Use format `S{0-1}:{0-180}` |
| `ERROR:InvalidAngle:...` | Angle outside 0-180 range | Clamp angle to 0-180 |
| `ERROR:BadServoID:...` | Servo ID not 0 or 1 | Use S0 (pan) or S1 (grip) |
| `ERROR:UnknownCommand:...` | Unknown command | Check command spelling |
| `ERROR:BufferOverflow` | Command too long | Keep under 32 characters |

---

## Specifications

**Servo Hardware:** MG996R (or equivalent)
- Operating voltage: 4.8–6V
- Operating speed: 0.17 sec/60° @ 4.8V
- Stall torque: 10 kg·cm
- Angle range: 0–180° (typical)

**Arduino PWM Configuration:**
- Frequency: 50 Hz (servo standard)
- Pulse range: 1.0–2.0 ms
- Duty cycle: 5–10% @ 50 Hz

**Serial:**
- Baud rate: 9600
- Data bits: 8
- Parity: None
- Stop bits: 1
- Line ending: LF or CR (\\n or \\r)

---

## Notes for Will

This firmware is production-ready for tomorrow's upload. Key points:

1. **Before uploading**: Verify both servo connectors and 5V power
2. **Test first**: Run `servo_test.ino` to validate hardware
3. **Production**: Upload `servo_control.ino` and verify `SERVO_READY` message
4. **Jetson integration**: Update `servo_controller.py` to use serial protocol if needed
5. **Troubleshooting**: Start with `servo_test.ino` if anything fails

USB connection will be auto-detected by Jetson at `/dev/ttyACM0` (or check `dmesg`).
