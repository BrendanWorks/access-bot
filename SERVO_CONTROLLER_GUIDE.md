# Servo Controller for Molmo2-ER Grasp Execution

**Status:** ✅ Complete (mock mode tested)  
**Date:** May 18, 2026  
**File:** `bot/servo_controller.py`

---

## Overview

Simple GPIO-based servo controller for two MG996R servos on Jetson Orin Nano:
- **Pan servo:** Left-right positioning (controlled by image X pixel)
- **Gripper servo:** Open/close positioning

Converts Molmo2-ER grasp planning output directly to servo commands.

---

## Architecture

```
Molmo2-ER Output
  ├─ grasp_point: {"x": 650, "y": 400}  (pixel coordinates)
  └─ approach_angle: 45.0                (degrees)
         ↓
ServoController.execute_grasp_sequence()
         ↓
State Machine: IDLE → APPROACH → GRASP → RETRACT → IDLE
         ↓
GPIO PWM Signals
  ├─ Pan servo: 0-180° pan angle
  └─ Gripper servo: 0° (closed) to 180° (open)
```

---

## Pixel-to-Angle Mapping

**Pan servo calibration:**

| Pixel X | Pan Angle |
|---------|-----------|
| 0       | 0°        |
| 320     | 45°       |
| 640     | 90° (center) |
| 960     | 135°      |
| 1280    | 180°      |

Linear interpolation: `angle = (x / 1280) * 180`

**Gripper servo:**
- 180° = fully open
- 90° = neutral
- 0° = fully closed

---

## State Machine

```
IDLE (initial state)
  ↓
APPROACH
  • Pan to target X pixel
  • Open gripper fully
  • Wait 200ms for servo movement
  ↓
GRASP
  • Close gripper
  • Wait 300ms with grip closed
  ↓
RETRACT
  • Pan back to center (90°)
  • Open gripper to neutral (90°)
  • Wait 500ms for servo movement
  ↓
IDLE (complete)
```

**Total sequence time:** ~1 second (200ms + 300ms + 500ms + overhead)

---

## API Reference

### Initialization

```python
from bot.servo_controller import ServoController

# Create controller with GPIO pins
controller = ServoController(
    pan_pin=17,        # GPIO pin for pan servo
    gripper_pin=27,    # GPIO pin for gripper servo
    verbose=True       # Print debug output
)
```

### Methods

#### `execute_grasp_sequence(grasp_point, approach_angle)`

Execute full grasp: approach → grasp → retract → idle.

**Input:**
```python
grasp_point = {
    "x": 650,      # Pixel X (0-1280)
    "y": 400,      # Pixel Y (0-720) — not currently used
}
approach_angle = 45.0  # Optional: logged but not used yet
```

**Output:**
```python
GraspResult(
    success=True,
    state=ServoState.IDLE,
    pan_angle=90.0,        # Final pan angle
    gripper_angle=90.0,    # Final gripper angle
    sequence_time_ms=1013.0,
    message="Grasp sequence completed successfully"
)
```

#### `pan_to_pixel(x_pixel)`

Pan to specific X pixel (without full grasp sequence).

```python
angle = controller.pan_to_pixel(640)  # Pan to center
print(angle)  # 90.0
```

#### `gripper_open()`, `gripper_close()`, `gripper_neutral()`

Direct gripper control.

```python
controller.gripper_open()      # 180°
controller.gripper_close()     # 0°
controller.gripper_neutral()   # 90°
```

#### `cleanup()`

Clean up GPIO resources (required).

```python
controller.cleanup()
# or use context manager:
with ServoController(pan_pin=17, gripper_pin=27) as controller:
    controller.execute_grasp_sequence(...)
```

---

## PWM Signal Details

**GPIO PWM Configuration:**
- Frequency: 50 Hz (standard servo)
- Duty cycle range: 5% to 10%
  - 5% = ~1ms pulse = 0°
  - 7.5% = ~1.5ms pulse = 90°
  - 10% = ~2ms pulse = 180°

**MG996R specs:**
- Operating voltage: 6V (max 7.2V)
- Torque: 20kg/cm
- Speed: 0.16s/60° at 6V
- Pulse range: 1000-2000 µs

---

## Calibration Constants

Edit these at the top of `bot/servo_controller.py` after hardware wiring:

```python
# Servo angle ranges
PAN_MIN_ANGLE = 0.0       # Leftmost position
PAN_MAX_ANGLE = 180.0     # Rightmost position
PAN_CENTER_ANGLE = 90.0   # Neutral

GRIPPER_OPEN_ANGLE = 180.0    # Fully open
GRIPPER_CLOSE_ANGLE = 0.0     # Fully closed
GRIPPER_NEUTRAL_ANGLE = 90.0  # Default

# Timing (seconds)
SERVO_MOVE_TIME = 0.5        # Pan servo movement time
GRIPPER_DWELL_TIME = 0.3     # Time holding gripper closed
APPROACH_DWELL_TIME = 0.2    # Wait at approach position
```

---

## Integration with Molmo2-ER

### Example: Convert Molmo output to servo commands

```python
from bot.servo_controller import ServoController
from bot.inference_client import DroppedObjectClient

# Initialize
client = DroppedObjectClient()
controller = ServoController(pan_pin=17, gripper_pin=27)

# Get Molmo2-ER grasp output
image_bytes = ... # Load image
molmo_result = client.classify_and_grasp(image_bytes)
print(f"Object: {molmo_result.object_type}")
print(f"Grasp: {molmo_result.grasp_point}")

# Execute grasp
# Note: grasp_point from Molmo is a string description, not pixel coordinates
# For now, use center of image or implement visual localization separately
result = controller.execute_grasp_sequence(
    grasp_point={"x": 640, "y": 360},
    approach_angle=None
)

print(f"Sequence success: {result.success}")
print(f"Time: {result.sequence_time_ms:.0f}ms")

controller.cleanup()
```

### Future: Visual Localization

The current servo controller expects pixel coordinates (x, y). The Molmo2-ER output currently includes a text description of the grasp point (e.g., "center, 1 foot from camera").

To fully automate this, you'll need one of:

1. **Molmo-Act 2** (future) — outputs joint angles directly
2. **Separate vision module** — detect object bounding box, extract center point
3. **Manual mapping** — user selects target point, servo executes
4. **Modify Molmo prompt** — ask Molmo to output pixel coordinates

For now, the controller is designed to work with pixel coordinates if you provide them manually or via a separate localization system.

---

## Testing

### Unit test (mock mode)

```bash
python3 -m bot.servo_controller
```

Output:
```
Testing Servo Controller (Molmo2-ER Grasp)
============================================================
Test 1: Pan mapping (pixel → angle)
  x_pixel=   0 → pan_angle=   0.0°
  x_pixel= 640 → pan_angle=  90.0°
  x_pixel=1280 → pan_angle= 180.0°

Test 2: Grasp sequence (centered target)
  [servo] Starting grasp sequence
  [servo] State: APPROACH
  [servo] State: GRASP
  [servo] State: RETRACT
  [servo] State: IDLE (sequence complete)

✓ All tests completed
```

### Integration test

```bash
python3 test_servo_grasp_integration.py
```

Tests:
1. Mock Molmo output → servo commands
2. Real Molmo output (if endpoints are deployed)

---

## GPIO Pin Configuration

**Jetson Orin Nano pinout (40-pin header):**

| Function | GPIO | Physical Pin |
|----------|------|--------------|
| Pan servo | BCM 17 | 11 |
| Gripper servo | BCM 27 | 13 |
| GND | — | 6, 9, 14, 20, 25, 30, 34, 39 |
| 5V power | — | 2, 4 |

**Will confirms the actual pinout after wiring.**

---

## Error Handling

The servo controller is robust:

- **GPIO not available:** Falls back to mock mode (prints commands instead of driving GPIO)
- **Invalid angles:** Clamped to valid ranges [0, 180]
- **Invalid pixels:** Clamped to valid ranges [0, 1280]
- **Exceptions during sequence:** Returns `GraspResult(success=False)` with error message

---

## Hardware Swapping

**Current implementation:** Mock GPIO (prints commands)

**To enable real hardware:**

1. Ensure `Jetson.GPIO` is installed:
   ```bash
   pip install Jetson.GPIO
   ```

2. Run with real GPIO pins:
   ```python
   controller = ServoController(pan_pin=17, gripper_pin=27)
   ```

3. The library auto-detects GPIO availability — if missing, runs in mock mode

**No code changes needed!** The module detects GPIO at runtime.

---

## Next Steps

1. **Will:** Wire up the two MG996R servos to GPIO pins
2. **Confirm pin numbers:** Update `pan_pin` and `gripper_pin` parameters
3. **Test on hardware:** Run `test_servo_grasp_integration.py` with real GPIO
4. **Calibrate:** Adjust `PAN_MIN_ANGLE`, `PAN_MAX_ANGLE`, etc. if servo ranges differ
5. **Integrate into main loop:** Add servo execution to `bot/main.py` Phase B

---

## Files

- **Module:** `bot/servo_controller.py` (340 lines, fully documented)
- **Test:** `test_servo_grasp_integration.py` (integration example)
- **Docs:** This file

---

## Summary

✅ **What's ready:**
- Servo controller module (GPIO PWM abstraction)
- State machine (APPROACH → GRASP → RETRACT)
- Pixel-to-angle conversion (image coords → servo angles)
- Mock mode testing (no GPIO hardware required yet)
- Comprehensive documentation

⏳ **Waiting on:**
- GPIO pins from Will (hardware wiring)
- Calibration values (servo ranges)
- Integration into main.py (Phase B execution)

🎯 **Next:** Once pins are wired, run `test_servo_grasp_integration.py` on Jetson Orin Nano to verify real GPIO control works.
