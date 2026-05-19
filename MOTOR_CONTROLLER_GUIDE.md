# Motor Controller for AccessBot Mobile Base

**Status:** ✅ Complete (4-motor controller, mock tested)  
**Date:** May 19, 2026  
**File:** `bot/motor_controller.py` (380 lines)

---

## Overview

Motor controller for AccessBot's mobile base with **four drive motors** (2 left + 2 right).

Provides:
- **Motor class:** Controls individual motor speed/direction via GPIO PWM
- **DriveTrain class:** Coordinates 4 motors for forward, backward, left turn, right turn
- **Mock mode:** Testing on laptop (prints commands)
- **Real GPIO mode:** Jetson Orin Nano with L298N or similar motor driver

---

## Architecture

```
Robot Control UI (robot_control.py)
  ├─ POST /api/command/move?direction=forward
  ├─ POST /api/command/move?direction=left
  └─ POST /api/command/move?direction=right
         ↓
RobotController (bot/robot_controller.py)
  ├─ move_forward(speed=0.5)
  ├─ move_backward(speed=0.5)
  ├─ turn_left(speed=0.5)
  ├─ turn_right(speed=0.5)
  └─ stop()
         ↓
DriveTrain (bot/motor_controller.py)
  ├─ Motor: left_front
  ├─ Motor: left_rear
  ├─ Motor: right_front
  └─ Motor: right_rear
         ↓
GPIO PWM Signals (real) OR Print (mock)
  └─ → Motor Driver (L298N, DRV8833, etc.)
       └─ → Physical Motors
```

---

## Motor Specifications

### Chassis Configuration

- **4 independent motors:** 2 left side, 2 right side
- **Motor type:** Typically TT motors or similar (6V-12V)
- **Motor driver:** L298N, DRV8833, or Jetson onboard motor pins
- **GPIO control:** PWM for speed, direction pins for direction

### Pinout (Jetson Orin Nano)

**Default pins (can be customized):**
```
Left Front Motor:  GPIO 17 (PWM)
Left Rear Motor:   GPIO 27 (PWM)
Right Front Motor: GPIO 22 (PWM)
Right Rear Motor:  GPIO 23 (PWM)

Direction pins optional (for L298N):
- Motor 1: GPIO IN1, IN2
- Motor 2: GPIO IN3, IN4
- Motor 3: GPIO IN5, IN6
- Motor 4: GPIO IN7, IN8
```

**When Will confirms the actual wiring, update the pins in robot_controller.py:**

```python
# robot_controller.py
robot = RobotController(
    left_front_pin=17,      # Update if different
    left_rear_pin=27,       # Update if different
    right_front_pin=22,     # Update if different
    right_rear_pin=23,      # Update if different
    verbose=True
)
```

---

## API Reference

### Motor Class

```python
from bot.motor_controller import Motor, MotorDirection

motor = Motor(
    name="left_front",
    pwm_pin=17,
    direction_pin_a=18,    # Forward control (optional)
    direction_pin_b=19,    # Backward control (optional)
    verbose=True
)

# Set speed and direction
motor.set_speed(MotorDirection.FORWARD, speed=0.5)  # 50% forward
motor.set_speed(MotorDirection.BACKWARD, speed=0.75) # 75% backward
motor.set_speed(MotorDirection.STOPPED, speed=0.0)   # Stop

# Get state
state = motor.get_state()
# MotorState(name='left_front', direction=FORWARD, speed=0.5, pwm_duty=50.0)

# Cleanup
motor.cleanup()
```

### DriveTrain Class

```python
from bot.motor_controller import DriveTrain

drivetrain = DriveTrain(
    left_front_pin=17,
    left_rear_pin=27,
    right_front_pin=22,
    right_rear_pin=23,
    verbose=True
)

# Movement commands
drivetrain.move_forward(speed=0.5)   # All 4 motors forward
drivetrain.move_backward(speed=0.5)  # All 4 motors backward
drivetrain.turn_left(speed=0.5)      # Left slow, right fast
drivetrain.turn_right(speed=0.5)     # Right slow, left fast
drivetrain.stop()                     # All motors stop

# Get state of all motors
state = drivetrain.get_state()
# {
#     'left_front': MotorState(...),
#     'left_rear': MotorState(...),
#     'right_front': MotorState(...),
#     'right_rear': MotorState(...),
# }

# Cleanup
drivetrain.cleanup()
```

---

## Movement Modes

### Forward (All motors forward)
```
[LF] → [RF]
[LR] → [RR]

All 4 motors at full speed
```

### Backward (All motors backward)
```
[LF] ← [RF]
[LR] ← [RR]

All 4 motors backward at full speed
```

### Turn Left (Right faster, left slower)
```
[LF] →slow [RF]
[LR] →slow [RR]
            ↓ faster

Left side: 30% speed
Right side: 100% speed
→ Robot pivots left
```

### Turn Right (Left faster, right slower)
```
[LF] ← fast [RF]
[LR] ← fast [RR]
↑ faster
Right side: 30% speed
Left side: 100% speed
→ Robot pivots right
```

---

## Speed Control

Speed parameter: **0.0 to 1.0**

- `0.0` = Motor stopped (0% PWM)
- `0.25` = 25% speed (25% PWM duty cycle)
- `0.5` = 50% speed (50% PWM duty cycle)
- `1.0` = Full speed (100% PWM duty cycle)

**Example:**
```python
drivetrain.move_forward(speed=0.3)  # Slow forward (30% PWM)
drivetrain.move_forward(speed=0.7)  # Fast forward (70% PWM)
drivetrain.move_forward(speed=1.0)  # Full speed forward (100% PWM)
```

---

## PWM Configuration

- **Frequency:** 50 Hz (standard motor control)
- **Duty cycle:** 0-100%
  - 0% = Motor stopped
  - 50% = Half speed
  - 100% = Full speed

**Motor driver:** L298N or similar
- Takes PWM input (0-100%) on enable pin
- Takes direction signals on IN1/IN2 (or equivalent)

---

## Testing

### Unit test (motor_controller.py alone)

```bash
python3 -m bot.motor_controller
# Output:
# Testing Motor Controller (4-Motor Drive Train)
# [drivetrain] Four-motor drive train initialized
# [Test 1] Forward movement
# [motor:left_front:mock] FORWARD speed=50.0% (duty=50.0%)
# [motor:left_rear:mock] FORWARD speed=50.0% (duty=50.0%)
# [motor:right_front:mock] FORWARD speed=50.0% (duty=50.0%)
# [motor:right_rear:mock] FORWARD speed=50.0% (duty=50.0%)
# [Test 2] Backward movement
# ...
# ✓ All tests completed
```

### Integration test (robot_controller.py)

```bash
python3 -m bot.robot_controller
# Output:
# [drivetrain] Four-motor drive train initialized
# [robot] Drive train initialized (4-motor controller)
# [Test 1] Movement commands (mock mode)
# [drivetrain] FORWARD @ 50.0% speed
# [motor:left_front:mock] FORWARD speed=50.0%
# ...
```

### Live test (robot_control.py)

```bash
python3 robot_control.py
# Open browser: http://localhost:5002
# Click movement buttons:
#   - Forward → [drivetrain] FORWARD @ 50.0% speed
#   - Left → [drivetrain] TURN LEFT @ 50.0% speed
#   - Right → [drivetrain] TURN RIGHT @ 50.0% speed
#   - Stop → [drivetrain] STOP
```

---

## Hardware Integration (Phase B)

### When Will provides GPIO pins:

1. **Identify actual motor GPIO pins:**
   ```
   Left front motor:  GPIO XX (PWM)
   Left rear motor:   GPIO XX (PWM)
   Right front motor: GPIO XX (PWM)
   Right rear motor:  GPIO XX (PWM)
   
   Direction pins (if using L298N):
   Left front:  GPIO IN1, IN2
   Left rear:   GPIO IN3, IN4
   Right front: GPIO IN5, IN6
   Right rear:  GPIO IN7, IN8
   ```

2. **Update robot_controller.py:**
   ```python
   # bot/robot_controller.py
   robot = RobotController(
       left_front_pin=XX,      # Update with actual pin
       left_rear_pin=XX,
       right_front_pin=XX,
       right_rear_pin=XX,
       verbose=True
   )
   ```

3. **Optional: Add direction pin support:**
   ```python
   drivetrain = DriveTrain(
       left_front_pin=XX,
       left_rear_pin=XX,
       right_front_pin=XX,
       right_rear_pin=XX,
       left_front_dir_a=XX,    # Add if using L298N
       left_front_dir_b=XX,
       left_rear_dir_a=XX,
       left_rear_dir_b=XX,
       right_front_dir_a=XX,
       right_front_dir_b=XX,
       right_rear_dir_a=XX,
       right_rear_dir_b=XX,
       verbose=True
   )
   ```

4. **Test on Jetson:**
   ```bash
   python3 robot_control.py
   # Output will show:
   # [robot] Motor controller initialized (real GPIO)
   # [Test 1] Movement commands
   # [motor:left_front:pwm] FORWARD speed=50.0%
   ```

---

## On Laptop (Mock Mode)

All movement commands print to terminal:

```
python3 robot_control.py
# Open browser, click Forward button
# Terminal output:
# [drivetrain] FORWARD @ 50.0% speed
# [motor:left_front:mock] FORWARD speed=50.0% (duty=50.0%)
# [motor:left_rear:mock] FORWARD speed=50.0% (duty=50.0%)
# [motor:right_front:mock] FORWARD speed=50.0% (duty=50.0%)
# [motor:right_rear:mock] FORWARD speed=50.0% (duty=50.0%)
```

No actual hardware needed for testing logic.

---

## On Jetson (Real Mode)

All movement commands send GPIO PWM signals:

```
python3 robot_control.py
# Output:
# [drivetrain] Four-motor drive train initialized
# [robot] Drive train initialized (4-motor controller)
# 
# Click Forward button:
# [drivetrain] FORWARD @ 50.0% speed
# [motor:left_front:pwm] FORWARD speed=50.0% (duty=50.0%)
# [motor:left_rear:pwm] FORWARD speed=50.0% (duty=50.0%)
# [motor:right_front:pwm] FORWARD speed=50.0% (duty=50.0%)
# [motor:right_rear:pwm] FORWARD speed=50.0% (duty=50.0%)
#
# → Motors start moving
# → Canvas updates with position estimate
```

---

## Deployment Timeline

| Date | Action | Hardware |
|------|--------|----------|
| May 20-23 | Test on Mac (mock mode) | No GPIO needed |
| May 23-26 | Physical assembly | Motor GPIO pins wired |
| May 27 | Deploy to Jetson | Real GPIO mode |
| May 27-June 2 | Integration testing | Motors respond to UI |
| June 4 | Demo day | Full robot control |

---

## Error Handling

- **Invalid speed:** Clamped to 0.0-1.0 range
- **GPIO unavailable:** Falls back to mock mode (prints)
- **Motor initialization fails:** Continues with mock mode
- **Emergency stop active:** Movement commands blocked until resume

---

## Future Enhancements

1. **Ramp acceleration:** Smooth speed increases (avoid jerky starts)
2. **Speed feedback:** Read encoder values for actual wheel speed
3. **Wheel odometry:** Calculate position from wheel rotations
4. **PID speed control:** Maintain constant speed despite load changes
5. **Differential drive:** Calculate motor speeds for arbitrary paths
6. **Obstacle avoidance:** Stop if depth map detects obstacle ahead

---

## Files

| File | Purpose |
|------|---------|
| `bot/motor_controller.py` | Motor and DriveTrain classes (380 lines) |
| `bot/robot_controller.py` | Integrated with DriveTrain (updated) |
| `robot_control.py` | Flask UI (calls robot_controller) |

---

## Summary

✅ **What you get:**
- 4-motor drive train controller
- Mock mode for laptop testing
- Real GPIO PWM on Jetson
- Integrated with simulator UI
- Automatic hardware detection

⏳ **What's next:**
- GPIO pin wiring (Will)
- Pin configuration update
- Integration testing on Jetson
- Odometry calibration (Phase B)

🎯 **Result:** Same UI works on laptop (mock) and Jetson (real) without code changes except pin numbers.
