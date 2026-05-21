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

### Stage 2 Grasp Planning Timeout Resolution
- **Issue**: Molmo2-ER endpoint intermittently times out (RX_Bottle test)
- **Status**: Documented, needs investigation
- **Priority**: High (production reliability)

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
