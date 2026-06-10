# AccessBot Backlog

## Hardware & Audio Integration

### MP3 Voice Prompter Module
- **Description**: MP3 music playback chip with integrated speaker for audio feedback and voice prompts
- **Specs**: 
  - 16MB memory capacity
  - 30mm×11mm form factor
  - 5V power supply, 1W output
  - 4Ω speaker impedance
  - Serial communication (9600 baud, TTL-level)
  - Supports MP3/WAV playback
  - Pin controls: play/pause, next track, previous track
- **Use Case**: Voice prompts for accessibility (e.g., object confirmation, error alerts, user instructions)
- **Integration Points**:
  - UART serial interface to main controller
  - Audio output via onboard speaker or external amplifier
  - Command set via serial: play files, control volume, playback modes
- **Status**: Backlog - awaiting integration planning post-June 4 demo
- **Priority**: Medium (enhances accessibility, not blocking current demo)
- **Manual**: `/Users/brendanworks/Downloads/MP3 Voice prompter User Manual V1.0.pdf`

---

## Inference & Deployment

### Hardware Calibration & Integration (IMMEDIATE — May 30, 2026)
**Critical path items before hardware test. Pinhole camera model + pixel coordinate fixes just deployed.**

#### 1. Verify Astra Pro RGB horizontal FOV (HIGHEST PRIORITY)
- **Task**: Measure actual horizontal FOV of RGB camera
- **Method**: Point camera at known-width object at known distance (e.g., 1m away, measure object angle span)
- **Acceptance**: FOV_HORIZONTAL_DEG in `bot/servo_controller.py` line 68 is verified or updated
- **Risk**: If FOV is wrong, pinhole model will mis-pan by 5-15° per pixel, causing grasps to miss
- **Status**: Pending physical measurement
- **Owner**: Jetson operator

#### 2. Verify pixel coordinate space alignment (CRITICAL)
- **Task**: Confirm grasp_point['x'] from MolmoPoint is in CAMERA_WIDTH=1280 pixel space
- **Check**: If images are resized before sending to Modal, pixel coordinates must be scaled back to 1280-wide
- **Location**: Review `modal_app/inference.py::dropped_object_endpoint()` and MolmoPoint output
- **Acceptance**: grasp_point['x'] values are directly usable in `_pixel_x_to_pan_angle(1280 space)`
- **Risk**: If pixels are from resized images (e.g., 640-wide), all pan angles will be 2x off
- **Status**: Pending code review
- **Owner**: Code review (highest-risk item)

#### 3. Verify pan servo 90° is mechanically straight ahead
- **Task**: Command move_servo(90) and visually confirm servo is pointing forward
- **Acceptance**: Servo visually points straight ahead
- **Fix if needed**: Add PAN_ZERO_OFFSET constant in `servo_controller.py` if offset exists
- **Status**: Pending hardware test
- **Owner**: Jetson operator

#### 4. Verify depth registration (OrbbecSDK wrapper)
- **Task**: Confirm depth at RGB pixel [x, y] returns depth at correct physical point (not baseline-offset)
- **Check**: `bot/depth_camera_orbbecsdk.py` has depth registration enabled
- **Acceptance**: Depth sampling matches optical axis (no lateral offset)
- **Status**: Pending verification
- **Owner**: Jetson operator

#### 5. Verify camera mount does not self-occlude gripper
- **Task**: As robot approaches within 300mm, verify gripper does not block camera view of AprilTag
- **Test**: Approach object, observe camera feed and AprilTag detection
- **Acceptance**: AprilTag visible and detectable throughout approach
- **Status**: Pending hardware test
- **Owner**: Jetson operator

#### 6. Measure camera-to-robot physical offset
- **Task**: Measure X (forward), Y (lateral), Z (height) in mm from camera optical center to robot base center
- **Acceptance**: Values recorded in `bot/constants.py` as CAMERA_TO_ROBOT_OFFSET_MM
- **Use**: For future AprilTag-based odometry and gripper positioning
- **Status**: Pending measurement
- **Owner**: Jetson operator

---

### Stage 2 Grasp Planning Timeout Resolution
- **Issue**: Molmo2-ER endpoint intermittently times out (RX_Bottle test)
- **Status**: Documented, needs investigation
- **Priority**: High (production reliability)

### Servo & Grasp Optimization (PRE-FILMING — May 30, 2026)
**After basic hardware calibration passes, optimize grasp reliability and confidence.**

#### 1. Wire approach angle offset into pan command
- **Task**: parse_approach_angle() returns degrees from Molmo2-ER but is currently logged and discarded
- **Fix**: Add approach_angle as offset to pan_angle in `robot_controller.grasp()` before move_servo()
- **Location**: `bot/robot_controller.py::grasp()` line 375, after computing pan_angle
- **Implementation**: `pan_angle = pan_angle + approach_angle` if approach_angle is provided
- **Acceptance**: Gripper approaches at Molmo2-ER's computed angle, not perpendicular
- **Status**: Pending implementation after hardware test
- **Priority**: High (grasp success rate)

#### 2. Add AprilTag-based drive distance computation
- **Task**: Currently APPROACH state uses pure depth feedback. Add AprilTag Z pose as primary signal.
- **Implementation**: `compute_drive_distance(tag_z_mm, standoff_mm=300)` using AprilTag Z position
- **Reconciliation**: If depth and AprilTag distance differ by >100mm, log warning
- **Location**: New function in `bot/autonomy.py`, called in `_step_approach()`
- **Acceptance**: Drive stops at target distance confirmed by both depth and tag
- **Status**: Pending implementation after calibration
- **Priority**: High (approach reliability)

#### 3. Add depth cache before 300mm blind spot
- **Task**: APPROACH state loses valid depth below 300mm (sensor minimum range)
- **Fix**: Cache last valid depth reading before distance drops below 350mm
- **Use**: If live depth returns 0/invalid, use cached value for grasp verification
- **Location**: `bot/autonomy.py::_step_grasp()` line 486-490 (is_grasp_successful check)
- **Acceptance**: Grasp verification succeeds even if final depth is out-of-range
- **Status**: Pending implementation
- **Priority**: Medium (safety, avoids false failures)

#### 4. Add AprilTag pose averaging
- **Task**: Single-frame AprilTag detection is jittery. Average over 3 consecutive frames.
- **Implementation**: SCAN state collects 3 frames before APPROACH
- **Location**: `bot/autonomy.py::_step_scan()` line 282-313
- **Acceptance**: Drive commands use smoothed AprilTag pose
- **Status**: Pending implementation
- **Priority**: Medium (jitter reduction)

#### 5. Add pan angle abort condition
- **Task**: If _pixel_x_to_pan_angle() returns a clamped value (computed angle was outside 0-180 before clamping), abort
- **Fix**: Check if `computed_angle != final_angle` after clamping in `robot_controller.grasp()`
- **Action**: Abort to ERROR and log "object out of pan reach"
- **Location**: `bot/robot_controller.py::grasp()` after line 375
- **Acceptance**: Impossible grasps are rejected early with clear error message
- **Status**: Pending implementation
- **Priority**: Medium (safety, prevents wasted servo moves)

#### 6. Warm Molmo2-ER container before filming
- **Task**: Cold start is 88 seconds. Pre-warm container before demo.
- **Implementation**: Send dummy inference request to Modal endpoint at startup
- **Location**: New startup code in `bot/autonomy.py` or demo script
- **Documentation**: Add to `DEMO_QUICK_REFERENCE.md`
- **Acceptance**: Endpoint is warm (<10s latency) when demo starts
- **Status**: Pending implementation before filming
- **Priority**: Medium (demo timing/reliability)

#### 7. Implement AprilTag apparent-size ranging as depth fallback
- **Task**: Inside 300mm depth blind spot, estimate distance from AprilTag pixel width
- **Math**: `distance_mm = (tag_real_width_mm * focal_length_px) / tag_apparent_width_px`
  - `focal_length_px` already computed in `servo_controller.py` (FOV-based)
  - `tag_real_width_mm` = physical size of demo AprilTag (measure and record)
  - `tag_apparent_width_px` = `corner_right_x - corner_left_x` from detector
- **Implementation**:
  1. Measure AprilTag physical width, record as constant in `bot/constants.py`
  2. Add function `apriltag_apparent_distance_mm(corner_left_x, corner_right_x, tag_real_width_mm)` in `bot/grasp_executor.py`
  3. Call in APPROACH state when depth returns 0 or invalid (line 334 of `autonomy.py`)
- **Acceptance**: Continuous distance estimates inside blind spot without additional hardware
- **Status**: Pending implementation after basic calibration
- **Priority**: High (enables grasp verification at <300mm)

---

### Retry Logic & Exponential Backoff
- **Scope**: Add retry logic for transient failures in polling and Modal requests
- **Status**: Planned post-demo
- **Priority**: Medium

### Orin Nano Edge Deployment
- **Scope**: Deploy Molmo-7B-D int4 + TensorRT on Jetson Orin Nano
- **Timeline**: Post-demo, Aug-Sep
- **Specs**: 15-30s latency target, $249 hardware
- **Documentation**: Complete in `ORIN_NANO_DEPLOYMENT.md`
- **Status**: Ready to implement, awaiting hardware decision

---

## Demo Preparation (June 4, 2026 AI2)

### June 4 Demo Checklist
- ✅ Phase A (security detection) - proven and running
- ✅ Phase B (object retrieval with Claude) - fast, 2-3s latency
- ✅ Molmo-7B-D alternative - documented, pre-recorded results on slides
- ⏳ Final integration test - both classifiers on same image
- ⏳ Demo script and talking points prepared
- ⏳ Backup: pre-analyzed object images if cloud fails

---

## Web UI/UX Polish & Accessibility (Pre-Ship — May 31+)

### High Impact: AI Reasoning Display Pipeline
- **Description**: Add live "AI Thinking" panel showing the full inference pipeline output
- **Components**:
  1. **Molmo-7B-D Detection**: "Detected: [object type] on [surface]"
  2. **Molmo2-ER Grasp Plan**: "Recommended grasp: [grasp location], [approach angle]°, [confidence]% confidence"
  3. **MolmoPoint Coordinates**: Display raw pixel coordinates (x, y) for grasp point in 1280×720 space
- **Location**: Right sidebar, below status bar, above movement controls
- **Benefit**: **Visually demonstrates the three-layer inference pipeline in real-time during demo video**
- **Priority**: HIGHEST (critical for Ai2 demo impact)
- **Status**: Backlog - awaiting inference endpoint completion

### High Impact: Grasp Point Visualization on Camera Feed
- **Description**: Draw interactive overlay on live camera showing:
  - Green circle at computed grasp point (from MolmoPoint)
  - Arrow showing approach angle (from Molmo2-ER)
  - Distance/confidence badge
- **Implementation**: Canvas overlay on `<video>` element in robot_control.html
- **Coordinates**: Convert pixel space (1280×720) to viewport coords
- **Update Rate**: Each inference result (currently 60s+ but will speed up)
- **Priority**: HIGH (essential for video walkthrough)
- **Status**: Backlog - design pending

### Medium: Error States & User Guidance
- **Current Issue**: Big red "X" on failed detection is discouraging
- **Improvements**:
  1. Replace hard failure with softer warning state
  2. Add contextual hints ("Object too far", "Move camera closer", "Lighting too dark")
  3. Show partial success when detection confidence is 40-60% (suggest retry)
  4. Add retry counter and exponential backoff UI
- **Location**: Detection results panel
- **Priority**: MEDIUM (improves UX during dev/testing)
- **Status**: Backlog

### Medium: Button Hierarchy & Keyboard Shortcuts
- **Changes**:
  1. Make SEARCH/DETECT button largest and most prominent (glowing state when ready)
  2. Add keyboard shortcut display (Space = Search, R = Retrieve, S = Stop)
  3. Group Movement + Gripper into collapsible "Manual Control" section
  4. Duplicate EMERGENCY STOP at bottom bar for quick access
- **Benefit**: Faster demo operation, clearer visual priority
- **Priority**: MEDIUM
- **Status**: Backlog

### Medium: Pipeline Status Indicator
- **Description**: Small indicator at top showing current operation (idle, detecting, grasping, retrieving)
- **Display**: "🔵 Idle" → "🟡 Molmo-7B Classifying..." → "🟢 Ready to Retrieve" → "🔴 Grasp Failed"
- **Location**: Status bar next to camera title
- **Colors**: 
  - Green (#22c55e) for success/ready
  - Amber (#eab308) for in-progress
  - Red (softer) for errors
- **Priority**: MEDIUM (adds visual feedback)
- **Status**: Backlog

### Medium: Progress Indicators During Inference
- **Issue**: Jetson inference can take 60s+. User doesn't know if system is working.
- **Solution**: Add spinner + estimated time ("Classifying... ~45s remaining")
- **Implementation**: Display in AI Thinking panel during inference
- **Priority**: MEDIUM (improves perceived responsiveness)
- **Status**: Backlog

### Low: Mobile/Tablet Responsiveness
- **Scope**: Ensure core functions work on iPad/tablet (large touch targets for accessibility)
- **Targets**:
  - SEARCH button: min 60px × 60px
  - Movement arrows: min 50px × 50px
  - Emergency Stop: min 60px × 60px
- **Testing**: iPhone 14 (375px), iPad Air (768px), portrait + landscape
- **Priority**: LOW (future accessibility enhancement)
- **Status**: Backlog

### Low: Color Scheme Polish
- **Current**: Dark theme, functional
- **Suggestions**:
  - AI output text: Light cyan/blue for tech feel
  - Success states: #22c55e (green)
  - Warning states: #eab308 (amber)
  - Error states: Softer red (not bright red)
  - Confidence badges: Gradient from red (0%) → yellow (50%) → green (100%)
- **Priority**: LOW (cosmetic)
- **Status**: Backlog

---

## Production Roadmap

### Immediate (June-July)
- Molmo-7B-D Modal deployment (✅ done)
- Finalize demo configuration

### Short-term (July-Aug)
- Resolve Stage 2 timeout issues
- Implement retry logic with exponential backoff
- Add more granular exception types for error handling

### Medium-term (Aug-Sep)
- Prepare Orin Nano deployment
- Hardware procurement and testing
- Integration with hybrid cloud+edge architecture

### Long-term (Sep+)
- Migrate to hybrid cloud+edge for autonomous fallback
- Continuous monitoring and optimization
- Cost analysis (cloud vs hybrid vs edge-only)

---

## Motor Control Integration (May 21-22)

### ✅ COMPLETED: Serial Motor Controller Architecture

**Arduino Mega Sketch** (`bot/m2_motor_controller.ino`)
- ✅ Modified OSOYOO Mecanum chassis firmware
- ✅ Preserved all original motor control functions (go_advance, go_back, left_turn, right_turn, etc.)
- ✅ Added serial command listener (9600 baud, USB)
- ✅ Command parser for: move_forward, move_backward, turn_left, turn_right, stop
- ✅ Returns "OK" on successful execution
- ✅ Returns "ERROR:xxx" on invalid commands
- ✅ Sends "READY" on startup

**Python Motor Controller** (`bot/motor_controller.py`)
- ✅ Serial interface to Mega via /dev/ttyUSB0
- ✅ MotorController class with methods: move_forward(), move_backward(), turn_left(), turn_right(), stop()
- ✅ Response handling: CommandStatus enum (OK, ERROR, TIMEOUT, DISCONNECTED)
- ✅ Timeout handling (default 5s per command)
- ✅ Context manager support for safe serial cleanup
- ✅ Full error handling and logging

**Test Harness** (`bot/test_motor_controller.py`)
- ✅ Integration test script for May 22
- ✅ Tests all movement commands in sequence
- ✅ Tests context manager functionality
- ✅ Safety: stops motors before each test

### TODO: Integration with Inference Pipeline

**Scope**: Wire motor_controller.py into bot/inference_client.py output
- Map inference results to motor commands
  - `object_type` → approach path
  - `grasp_point` → gripper position
  - `location` → move_forward/backward amounts
  - `approach_angle` → turn_left/turn_right adjustments
- Add grasp command pipeline (approach → grasp → retract)
- Error handling: inference failure → stop_robot()

**Status**: Ready for implementation after May 22 assembly test
**Priority**: High (critical path for demo)

### Hardware Checklist (May 21)

- [ ] Mega USB connection to Jetson
- [ ] Motor driver power (battery or bench supply)
- [ ] Verify Mega receives correct pin signals for motors
- [ ] Upload m2_motor_controller.ino to Mega via Arduino IDE
- [ ] Check serial port assignment (`lsusb`, `ls /dev/ttyUSB*`)
- [ ] Run test_motor_controller.py to verify all motors respond

### Integration Day Checklist (May 22)

- [ ] Run `python3 bot/test_motor_controller.py` → all tests pass
- [ ] Test inference pipeline outputs motion commands
- [ ] Test graceful shutdown (stop all motors on error)
- [ ] Log all motor commands to inference output file
- [ ] Prepare fallback: manual motor control if inference fails


---

## Web UI Integration (May 20)

### ✅ COMPLETED: Flask Web ↔ Motor Controller Integration

**Modified Files**:
- `control_ui.py` — Flask web server
- `WEB_MOTOR_INTEGRATION.md` — Complete API documentation

**Changes to control_ui.py**:
- ✅ Import MotorController from bot/motor_controller.py
- ✅ Initialize motor controller on startup with fallback (continues working if Mega unavailable)
- ✅ Map web directions (forward, back, left, right) to motor methods
- ✅ Execute actual motor commands instead of logging
- ✅ Return motor status to client (OK, ERROR, simulated)
- ✅ Emergency stop sends command to motor controller
- ✅ Graceful shutdown via atexit handler

**API Integration**:
- `POST /api/command/move` — Send movement commands (forward, back, left, right, stop)
- `POST /api/command/emergency-stop` — Cut all motor power
- `POST /api/command/resume` — Resume after e-stop
- `GET /api/status` — Get robot state

**Error Handling**:
- Motor unavailable on startup → Web UI works in simulation mode
- Motor timeout → Returns HTTP 500 with error message
- Emergency stop → Blocks non-stop commands, returns HTTP 423

**Deployment**:
```bash
python3 control_ui.py
# Open http://localhost:5002 in browser
```

### Documentation
- ✅ `WEB_MOTOR_INTEGRATION.md` — Complete architecture & API reference
- ✅ Command mapping table
- ✅ Error handling guide
- ✅ Testing procedures

---

## Post-Launch Evaluation

### LeRobot Hardware Adapter Compatibility
**Status**: Backlog — Post-launch evaluation  
**Priority**: Low (nice-to-have, not blocking launch)

**Context**: LeRobot's Bring Your Own Hardware interface (`integrate_hardware`) accepts a thin adapter that reads observations and receives actions. AccessBot's inference architecture (RGB+depth camera → Modal endpoints → grasp/movement actions) aligns cleanly with this interface.

**Objective**: Evaluate whether publishing an AccessBot LeRobot adapter is worthwhile and feasible without retooling existing code.

**Specific Questions**:
1. **Remote Inference**: Can the LeRobot rollout path call our Modal inference endpoints (Molmo-7B, Molmo2-ER, MolmoPoint) instead of running locally?
2. **Observation Format**: What would a LeRobot-compatible observation format look like given our Astra Pro RGB camera + OrbbecSDK depth setup? What resolution/format does LeRobot expect?
3. **Ecosystem Value**: Is it worth publishing our chassis as a named robot in the LeRobot hub? (e.g., `huggingface.co/lerobot/robot_accessbot_...`)

**Approach**: Add compatibility as a thin adapter layer on top of existing `control_ui.py` and inference client. Do NOT refactor existing code to fit LeRobot conventions.

**Reference**: https://huggingface.co/docs/lerobot/main/en/integrate_hardware

**Acceptance Criteria**:
- Documented adapter interface (observations → actions)
- Proof-of-concept that Modal endpoints are callable from LeRobot rollout
- Decision: publish to hub or keep internal

---

## Control UI

### Remove dummy-data fallback flash for WiFi (June 10, 2026)
- **Description**: The header and footer WiFi SSID and signal now fetch live from `/api/wifi-ssid`, but `dummy_data.py` still serves `wifi_ssid: "Impala64"` and `wifi_strength: 78` for the initial server render. The stale values flash for a fraction of a second before the first fetch lands.
- **Options**: Render a neutral placeholder (empty or "..."), or wire `get_system_status()` to call the SSID helper server-side so the first paint is already correct.
- **Status**: Backlog. Live fetch works; this is cosmetic polish.
- **Priority**: Low

### Threaded / production WSGI server for control_ui (June 10, 2026)
- **Description**: The single-threaded Flask dev server briefly stops answering new connections during the roughly two-minute MolmoPoint plus Molmo2-ER inference. The API recovers afterward, but the page can time out mid-inference.
- **Approach**: Run with a threaded server (e.g., `app.run(threaded=True)`) or a production WSGI server (gunicorn/waitress).
- **Status**: Backlog. Intermittent, recovers on its own.
- **Priority**: Medium

### Normalize VQA field values server-side (June 10, 2026)
- **Description**: The model emits trailing punctuation (e.g., "Low.") and a Low/Medium/High complexity scale. The control UI now strips punctuation and accepts both vocabularies, but the values would be cleaner if normalized at the source.
- **Approach**: Tighten the prompt or parse in `control_ui.py` so the inference state stores clean tokens.
- **Status**: Backlog. Frontend already compensates.
- **Priority**: Low
