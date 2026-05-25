# AccessBot Autonomy State Machine (Phase B)

Autonomous object retrieval sequence for AccessBot: detect → approach → align → grasp → retreat → drop.

## State Diagram

```
IDLE
  ↓ start()
SCAN (detect AprilTag via inference)
  ↓ success
APPROACH (depth-feedback driven: short motor pulses + immediate sensor verification until 300mm)
  ↓ reached target distance
ALIGN (fine-tune position/angle, ±10°, ±2cm)
  ↓ aligned
GRASP (servo sequence: open → pan → close, verify with depth comparison >50mm)
  ↓ gripper closed + object lifted
RETREAT (depth-feedback driven: short motor pulses backward until 20cm traveled)
  ↓ returned
DROP (open gripper)
  ↓
IDLE (done)

Any state → ERROR (sensor/motor failure)
```

## Implementation Files

### `bot/autonomy.py` — State Machine
Core state machine implementation with 8 states and sensor/motor orchestration.

- `AutonomyState` — Enum of states (IDLE, SCAN, APPROACH, ALIGN, GRASP, RETREAT, DROP, ERROR)
- `AutonomyStateMachine` — Main state machine class
  - `start()` — Transition IDLE → SCAN
  - `step()` — Execute one state logic step (call repeatedly)
  - `read_sensors()` — Snapshot depth, inference, AprilTag data
  - `get_state_dict()` — JSON-serializable state (for web UI)
  - `cleanup()` — Release resources

### `bot/grasp_executor.py` — Grasp Logic
Converts inference outputs to servo commands. Supports both legacy text parsing and MolmoPoint pixel coordinates.

- `parse_approach_angle(semantic)` — String → degrees (lookup table)
- `parse_grasp_point(description, tag_x, tag_y)` — Legacy: String → pixel coordinates (now deprecated; see MolmoPoint)
- `is_grasp_successful(depth_before, depth_after)` — Detect object lift via depth comparison

### `scripts/test_autonomy_mock.py` — Full End-to-End Mock Test
Complete state machine validation without any hardware. Simulates realistic depth progression through all 8 states, verifies state transitions, motor pulse feedback, and grasp success detection.

```bash
python3 scripts/test_autonomy_mock.py
```

Expected output: ✓ SEQUENCE COMPLETED SUCCESSFULLY (exit code 0, ~16 steps, ~2 seconds)

### `scripts/test_autonomy_local.py` — Logic Tests Only
Unit tests for grasp executor functions (angle parsing, grasp point conversion, success detection). Laptop-friendly, no hardware or mocking required.

```bash
python3 scripts/test_autonomy_local.py
```

## MolmoPoint Integration

**Problem Solved**: Molmo2-ER returns text descriptions ("top of the can") instead of pixel coordinates. Text parsing was unreliable and bounding boxes defaulted to full-frame, making servo control imprecise.

**Solution**: MolmoPoint-8B outputs special tokens that decode to pixel coordinates [x, y] directly. No prompt engineering, no text parsing, no defaults.

### How It Works

1. **Inference**: `modal_app/inference.py::dropped_object_endpoint()` runs MolmoPoint with a simple prompt: `"Point to the [OBJECT_TYPE]."`
2. **Token Extraction**: Model generates special pointing tokens with metadata (`token_pooling`, `subpatch_mapping`, `image_sizes`)
3. **Decoding**: `model.extract_image_points()` converts tokens to pixel coordinates [object_id, image_num, x, y]
4. **Servo Control**: First coordinate [x, y] feeds directly into pan/tilt commands; no intermediate parsing

### Key Metric: One Character Bug Fix

Original broken code:
```python
generated_tokens = output[0, ...]  # Wrong: only first batch
```

Fixed code:
```python
generated_tokens = output[:, ...]  # Correct: all batches
```

This single character change fixed the token extraction pipeline.

### Integration Points

- **API Endpoint**: POST `/dropped_object` with `{"image_b64": "...", "object_type": "mug"}`
- **Response**: `{"grasp_point": [x, y], "bounding_box": [x0, y0, x1, y1], "latency_ms": 1800, ...}`
- **Servo Command**: `robot_controller.grasp([x, y], approach_angle)` consumes coordinates directly
- **Depth Sampling**: Astra Pro reads depth at grasp point for lift verification

### Performance

- **Latency**: 1.7–2.0 seconds per inference (Modal A100-40GB)
- **Accuracy**: Grasp points land on actual objects, not image center
- **Robustness**: Works on 4284×5712 images, off-center objects, partially occluded items

### Visualization

The web UI (`templates/robot_control.html`) displays a sniper's reticle (hollow circle + crosshair arms) overlaid on the camera feed:

- Hollow circle diameter = 6% of image width (scales proportionally)
- Invisible on small images (<640px), visible on large images (>1920px)
- Color: semi-transparent white with black outline for contrast

### Testing

Run end-to-end with real objects:

```bash
# Test grasp point accuracy on prescription bottle
python3 bot/test_dual_frame_fetch.py

# Visualize reticle and points on saved image
python3 test_molmopoint_visualization.py
```

Expected output: Reticle centers on actual object surface, not frame center or tag center.

### Known Limitations

- Complex objects (tape dispenser, multi-part items) default to geometric center, not most graspable point
- Requires good lighting and contrast; dim/backlit scenes reduce accuracy
- Trained on household items; novel objects may default to center
- Works best with objects larger than 50px in image

### Future Work

- Fine-tune prompt to request specific grasp points (handle vs. body vs. edge)
- Test on novel objects outside training distribution
- Integrate with AprilTag homing for full navigation + grasping pipeline

## Parameters (Tunable)

Edit `bot/autonomy.py` for scenario-specific tuning:

```python
APPROACH_TARGET_MM = 300          # Stop distance (mm) — must be ≥300mm (Astra Pro minimum range)
APPROACH_STEP_CM = 5              # Drive step size before re-detection (cm)

ALIGN_ANGLE_TOLERANCE = 10.0      # ±degrees
ALIGN_POSITION_TOLERANCE_CM = 2.0 # ±cm

GRASP_SUCCESS_THRESHOLD_MM = 50   # Depth increase to call success (mm) — >50mm indicates object lifted
GRASP_RETRY_ATTEMPTS = 1          # Retry grasp once if first attempt fails

RETREAT_DISTANCE_CM = 20          # Back-up distance (cm)

# Timing & Sensor Range
MOTOR_STOP_TIME = 0.5             # Time for motor to settle (s)
SERVO_SETTLE_TIME = 0.3           # Time for servo to reach position (s)
DEPTH_MIN_MM = 300                # Astra Pro minimum range (mm)
DEPTH_MAX_MM = 10000              # Astra Pro maximum range (mm)
```

**Hardware Constraint Note:** APPROACH_TARGET_MM must be ≥300mm because the Astra Pro depth camera has a physical minimum sensing range of 300mm. Setting a closer target makes the approach impossible.

## Usage

### Demo Script (Full Hardware)

```python
from bot.robot_controller import RobotController
from bot.inference_client import DroppedObjectClient
from bot.depth_camera_orbbecsdk import DepthCamera
from bot.autonomy import AutonomyStateMachine, AutonomyState

# Initialize
robot = RobotController(verbose=True)
inference = DroppedObjectClient()
depth_cam = DepthCamera()

sm = AutonomyStateMachine(
    robot_controller=robot,
    inference_client=inference,
    depth_camera=depth_cam,
    verbose=True,
)

# Run sequence
sm.start()  # IDLE → SCAN

while sm.state not in (AutonomyState.IDLE, AutonomyState.ERROR):
    sm.step()
    time.sleep(0.1)

print(f"Done. Final state: {sm.state.value}")
sm.cleanup()
```

### Mock Mode (No Hardware)

```python
# Same initialization, but components auto-fall-back to mock mode

sm = AutonomyStateMachine(...)
sm.start()

while sm.state not in (AutonomyState.IDLE, AutonomyState.ERROR):
    sm.step()  # Prints mock commands, no hardware involved
```

## Expected Behavior by State

### SCAN
- Calls inference pipeline (AprilTag detection + MolmoPoint grasp point extraction)
- Expects AprilTag detection with `image_center_pixel_x`, `image_center_pixel_y`, `apriltag_id`
- Calls MolmoPoint to extract precise grasp coordinates via special tokens
- **Success**: AprilTag detected and grasp point extracted (confidence > 0.5)
- **Failure**: No AprilTag detected, inference error, or invalid grasp point
- **Next state**: APPROACH

### APPROACH
Depth-feedback driven motor control: Short motor pulses (0.2s) followed by immediate depth verification. Ensures movement actually occurs (depth decreases) before continuing. Aborts if motor runs but depth doesn't change (stall/collision detection).

- **While** depth > 300mm:
  - Pulse motor forward 0.2s at fixed speed
  - Stop and read depth immediately
  - Verify depth decreased (movement occurred)
  - If no movement detected: abort to ERROR (motor stalled or collision)
  - Repeat until depth ≤ 300mm
  - Max 30 steps (~150cm travel), 60s timeout
- **Movement Verification**: `(depth_before - depth_after) > 0` required to continue
- **Success**: Depth ≤ 300mm with verified movement
- **Failure**: Depth data invalid, motor error, no movement detected, timeout
- **Next state**: ALIGN

### ALIGN
- Parse approach angle from Molmo result (semantic → degrees)
- Verify alignment is within ±10° (IMU not yet available, so skipped in demo)
- Capture depth at grasp point (stored for success detection)
- **Success**: Always (demo assumes roughly aligned from APPROACH)
- **Failure**: Never
- **Next state**: GRASP

### GRASP
- Get grasp point from MolmoPoint inference endpoint (returns pixel coordinates [x, y] directly)
- Execute servo sequence via `robot_controller.grasp(grasp_point, approach_angle)`
  - Pan to pixel X
  - Open gripper
  - Close gripper
  - Retract to neutral
- Wait 0.5s for gripper to settle
- Compare depth: if `depth_after > depth_before + 50mm`, object was lifted
- **Success**: Servo sequence completes (object lift verification is best-effort)
- **Failure**: Servo error or invalid grasp point
- **Next state**: RETREAT

### RETREAT
Depth-feedback driven motor control: Short motor pulses backward (0.3s) followed by immediate depth verification. Ensures backward movement actually occurs (depth increases) before continuing. Aborts if motor runs but depth doesn't change (stall/collision detection).

- **While** total distance backed up < 20cm:
  - Pulse motor backward 0.3s at fixed speed
  - Stop and read depth immediately
  - Verify depth increased (backward movement occurred)
  - If no movement detected: abort to ERROR (motor stalled or obstacle)
  - Track total distance via depth change accumulation
  - Repeat until 20cm backed up
  - Max 30 steps, 60s timeout
- **Movement Verification**: `(depth_after - depth_before) > 0` required to continue
- **Success**: Retreated 20cm with verified backward movement
- **Failure**: Depth data invalid, motor error, no movement detected, timeout
- **Next state**: DROP

### DROP
- Execute open gripper (no servo sequence, just open)
- **Success**: Gripper command succeeds
- **Failure**: Servo error
- **Next state**: IDLE (sequence complete)

### ERROR
- Terminal state (requires manual reset)
- Logs the failure reason
- **Recovery**: Create new AutonomyStateMachine instance

## Testing Checklist

### Mock Validation (No Hardware)
- [x] **End-to-end mock test**: `python3 scripts/test_autonomy_mock.py` ✓ SEQUENCE COMPLETED SUCCESSFULLY
  - [x] SCAN detects AprilTag
  - [x] APPROACH reaches 300mm with verified depth decreasing
  - [x] ALIGN parses angle correctly
  - [x] GRASP detects successful lift (depth increase >50mm)
  - [x] RETREAT backs up with verified depth increasing
  - [x] DROP opens gripper and returns to IDLE
- [x] **Logic tests**: `python3 scripts/test_autonomy_local.py` (5/5 angle parsing, 1/1 grasp point, 5/5 success detection)

### Real Hardware Validation (On Jetson)
- [ ] **SCAN**: AprilTag detected in <200ms, pixel coordinates returned
- [ ] **APPROACH**: Robot drives forward, depth decreasing confirmed, stops at 300±20mm
- [ ] **ALIGN**: Angle parsed from inference result, logged
- [ ] **GRASP**: Servo sequence executes, gripper closes, depth increases >50mm
- [ ] **RETREAT**: Robot backs up, depth increasing confirmed, travels ~20cm
- [ ] **DROP**: Gripper opens, object released, state returns to IDLE
- [ ] **Success Rate**: 8/10 successful grasps (80% success target)

## Known Limitations (Demo)

1. **IMU not available**: ALIGN state skips angle verification (assumes roughly aligned from APPROACH)
2. **Encoders in transit**: No precise odometry. Relies on AprilTag re-detection for drift correction
3. **Single demo object**: Tuned for prescription bottle + AprilTag. May not generalize to other objects
4. **Depth camera limited range**: Astra Pro depth may be noisy at >2m. Ensure demo object within 1.5m
5. **AprilTag lighting dependent**: Poor lighting or glare may prevent detection. Use indirect overhead lighting

## Debugging

### State Machine Stuck
- Check verbose output: `AutonomyStateMachine(..., verbose=True)`
- Verify sensor availability:
  - `robot.get_state()` for motor/servo status
  - `depth_camera._backend` for camera status
  - Inference client needs ANTHROPIC_API_KEY + DROPPED_OBJECT_ENDPOINT

### Approach Too Slow
- Increase `APPROACH_STEP_CM` (but risk overshoot)
- Increase motor speed in `_step_approach` (change 0.3 to 0.5)

### Grasp Fails
- Verify grasp_point pixel is centered on object
- Check depth is being captured (not None)
- Increase GRASP_SUCCESS_THRESHOLD_MM if depth is noisy

### Retreat Overshoots
- Reduce `RETREAT_DISTANCE_CM` or increase `MOTOR_STOP_TIME`

## Future Work

1. **IMU integration**: Real angle verification in ALIGN state
2. **Encoder odometry**: Replace AprilTag re-detection with precise wheel encoders
3. **Multi-object support**: Generalize to various objects (boxes, cylinders, irregular shapes)
4. **Collision detection**: IR or lidar to avoid obstacles during APPROACH
5. **Grasp retry logic**: If initial grasp fails, adjust angle and retry before aborting
