# Arduino Pin Assignment Documentation

## Motor Driver Hardware

**Board**: Arduino Mega2560  
**Motor Driver**: Two Model-X Dual Motor Drivers  
**Controlled Motors**: 4x TT motors (Mecanum wheels)  
**Interface**: Serial communication (9600 baud) via USB from Jetson Orin Nano  

---

## Current Motor Pin Assignments

### Front Motor Controller (Right Model-X Driver)

Controls front-left and front-right wheels:

| Motor | Function | Pin | Type |
|-------|----------|-----|------|
| Front Right (FR) | PWM Speed | **9** | PWM Output |
| Front Right (FR) | Direction A | **22** | Digital I/O |
| Front Right (FR) | Direction B | **24** | Digital I/O |
| Front Left (FL) | PWM Speed | **10** | PWM Output |
| Front Left (FL) | Direction A | **26** | Digital I/O |
| Front Left (FL) | Direction B | **28** | Digital I/O |

### Rear Motor Controller (Left Model-X Driver)

Controls rear-left and rear-right wheels:

| Motor | Function | Pin | Type |
|-------|----------|-----|------|
| Rear Right (RR) | PWM Speed | **11** | PWM Output |
| Rear Right (RR) | Direction A | **5** | PWM Output (dual-use) |
| Rear Right (RR) | Direction B | **6** | PWM Output (dual-use) |
| Rear Left (RL) | PWM Speed | **12** | Digital I/O |
| Rear Left (RL) | Direction A | **7** | PWM Output (dual-use) |
| Rear Left (RL) | Direction B | **8** | PWM Output (dual-use) |

### Motor Pin Usage Summary

**Occupied GPIO Pins**: 5, 6, 7, 8, 9, 10, 11, 12, 22, 24, 26, 28  
**Total Pins Used**: 12

---

## Available Pins for Servos (Gripper/Swaytail Control)

### PWM-Capable Pins on Arduino Mega2560

The Mega2560 has PWM available on these pins: 2–13, 44–46

**Available (Free) PWM Pins for Servos**:
- **Pin 2** — Available ✓
- **Pin 3** — Available ✓
- **Pin 4** — Available ✓
- **Pin 13** — Available ✓ (usually LED; check if needed)
- **Pin 44** — Available ✓
- **Pin 45** — Available ✓
- **Pin 46** — Available ✓

### Recommended Servo Pin Assignment

For the Swaytail gripper control servos (pan and grip):

| Servo | Purpose | Recommended Pin | Alternative |
|-------|---------|-----------------|-------------|
| Pan Servo | Pan/left-right movement | **Pin 3** | Pin 2, 4, 44 |
| Grip Servo | Gripper open/close | **Pin 2** | Pin 3, 4, 44 |

**Rationale for Pin 2 & 3**:
- Centrally located on pin headers
- Standard servo control pins (PWM output confirmed)
- Avoid pin 13 (LED pin; may cause interference with debugging)
- Pins 44–46 are edge pins and less convenient

---

## Servo Configuration (if Arduino-controlled)

### Servo Pulse Timing (Standard)
- **PWM Frequency**: 50 Hz
- **Minimum Pulse**: 1.0 ms (0°)
- **Neutral Pulse**: 1.5 ms (90°)
- **Maximum Pulse**: 2.0 ms (180°)
- **Duty Cycle Range**: 5–10% at 50 Hz

### Current Servo Implementation (Jetson-based)

**Note**: The current codebase controls servos via **Jetson Orin Nano GPIO pins** (not Arduino):
- **Pan Servo**: GPIO pin 17 (Jetson)
- **Gripper Servo**: GPIO pin 27 (Jetson)

These are controlled via `bot/servo_controller.py` using Jetson.GPIO library.

**To migrate servo control to Arduino**:
1. Add servo control code to `m2_motor_controller.ino` (using `Servo.h` library)
2. Update `servo_controller.py` to send Arduino servo commands via serial
3. Use pins 2 & 3 (or alternatives from available list)
4. Maintain serial protocol consistency with motor commands

---

## Pin Layout Diagram (Arduino Mega2560)

```
Digital Pins (top row, left to right):
0  1  2* 3* 4* 5✓ 6✓ 7✓ 8✓ 9✓ 10✓ 11✓ 12✓ 13

Additional PWM Pins (port J):
44 45 46

Legend:
✓  = Currently used by motors
*  = Recommended for servos
✗  = Not available

Serial Connection: USB (TX=1, RX=0)
Power: 5V (for all servo/motor pins)
```

---

## Speed Control Constants (from firmware)

The motor controller firmware uses three speed levels:

```c
#define SPEED_SLOW      60
#define SPEED_NORMAL    130
#define SPEED_FAST      220

#define TURN_SPEED_SLOW   50
#define TURN_SPEED_NORMAL 100
#define TURN_SPEED_FAST   180
```

These values are PWM duty cycle (0–255).

---

## Servo Implementation Notes

If servo control is migrated to Arduino, add this to `m2_motor_controller.ino`:

```cpp
#include <Servo.h>

#define panServoPin 3
#define gripServoPin 2

Servo panServo;
Servo gripServo;

void setup() {
  // Existing motor setup...
  panServo.attach(panServoPin);
  gripServo.attach(gripServoPin);
  
  // Initialize to neutral
  panServo.write(90);
  gripServo.write(90);
}

// Command examples:
// "pan:45" → Set pan to 45°
// "grip:0" → Close gripper
// "grip:180" → Open gripper
```

---

## Summary

| Item | Status |
|------|--------|
| Motor Driver Board | ✓ Model-X (2x) |
| Motor Pins Used | 5, 6, 7, 8, 9, 10, 11, 12, 22, 24, 26, 28 |
| Available PWM Pins | 2, 3, 4, 13, 44, 45, 46 |
| Recommended Pan Servo Pin | **2** or **3** |
| Recommended Grip Servo Pin | **3** or **2** |
| Current Servo Platform | Jetson Orin Nano (GPIO 17, 27) |
| Servo Control Library | `Servo.h` (if migrating to Arduino) |

**Status**: Motor driver fully operational. Servo pins are free and ready for integration when needed.
