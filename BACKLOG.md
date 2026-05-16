# AccessBot Development Backlog

**Last Updated:** May 15, 2026 (Updated to move emergency stop + indicator lights to V1)  
**Next Major Demo:** June 4, 2026  
**Hardware Delivery:** May 16-17, 2026 (Emergency stop, indicator lights, IMU modules, servo controller)

---

## V1 Demo (June 4) — LOCKED

Final deliverable for AI2 demo. Features locked as of May 15. Use checkboxes to track completion toward demo.

### Phase A: Perception Pipeline ✅ COMPLETE

> Real-time object detection with visual feedback and 3D measurement

- [x] RGB camera capture (1280x720, 30 FPS)
- [x] YOLO object detection in video stream
- [x] Live bounding box drawing on video feed (green rectangle)
- [x] Astra Pro depth camera integration (63.5 FPS, USB)
- [x] Distance measurement (mm precision)
- [x] 3D coordinate calculation (X, Y, Z relative to camera)
- [x] Two-stage inference pipeline
  - [x] Claude Opus vision classification (object type + confidence)
  - [x] Molmo2-ER grasp planning (grasp point, approach angle, surface texture, obstacles)
- [x] Flask web UI (http://192.168.0.174:5000)
  - [x] Live RGB video with bounding box
  - [x] "Locate Object" button to trigger inference
  - [x] Results panel (object type, confidence, grasp plan, location)
  - [x] Precision data panel (bbox coords, distance, 3D position)
  - [x] Depth visualization heatmap
- [x] Error handling and graceful degradation
- [x] Comprehensive logging and diagnostics

**Status:** Production-ready. All components tested on hardware.

---

### Phase B: Action Pipeline ⏳ IN PROGRESS

> Motor control, navigation, and gripper actuation. Target: June 2-4.

#### Safety Systems (MOVED TO V1 — Hardware Ordered May 15)

- [x] **Emergency stop button** (Hardware ordered)
  - [ ] GPIO wiring to Jetson
  - [ ] Hardwired cutoff circuit (no software latency)
  - [ ] Integration with bot/main.py state machine
  - [ ] Testing on hardware

- [x] **Indicator light system** (Hardware ordered)
  - [ ] LED status indicators
  - [ ] "Thinking" blink pattern during inference
  - [ ] Solid green when idle
  - [ ] Red flash on error
  - [ ] GPIO PWM control
  - [ ] Integration with state machine

#### Motor & Motion Control

- [ ] Motor control module (bot/motor_control.py)
  - [ ] Jetson GPIO PWM for motor pins
  - [ ] Speed control (0-255 PWM duty cycle)
  - [ ] Direction control (forward, backward, stop)
  - [ ] Acceleration/deceleration ramps
  
- [ ] IMU integration (bot/imu.py)
  - [x] Driver created (bot/imu.py) — ready for 3× GY-521 modules arriving May 16
  - [ ] Gyroscope reading (3-axis angular velocity)
  - [ ] Accelerometer reading (3-axis linear acceleration)
  - [ ] Orientation estimation (roll, pitch, yaw)
  
- [ ] Odometry system (bot/odometry.py)
  - [ ] Encoder readings from motor drivers
  - [ ] Dead reckoning (position estimate from motor commands)
  - [ ] Encoder synchronization (left/right motor speed matching)
  - [ ] Odometry error correction from depth camera
  
- [ ] Navigation module (bot/navigation.py)
  - [ ] Goal-seeking using distance measurement
  - [ ] Drive toward detected object (distance-based control loop)
  - [ ] Obstacle avoidance via depth map
  - [ ] Stopping distance calibration (avoid overshooting)
  - [ ] Heading correction using IMU
  
- [ ] Gripper control (bot/gripper.py)
  - [x] Servo controller driver created (bot/servo_controller.py) — ready for PCA9685
  - [ ] Servo PWM control (open/close/grip)
  - [ ] Position sensing (finger position feedback)
  - [ ] Force estimation (grip strength)
  - [ ] Grasp verification (object held?)
  
- [ ] Bot orchestrator (bot/main.py)
  - [ ] State machine (idle → navigate → grasp → return)
  - [ ] Inference triggering on schedule
  - [ ] Motor command sequencing
  - [ ] Watchdog timer (safety shutdown after N seconds)
  - [ ] Emergency stop handler (now integrated with hardware)
  
- [ ] Integration testing
  - [ ] Motor responds to commands
  - [ ] Bot drives toward objects
  - [ ] Gripper opens/closes on command
  - [ ] Emergency stop works (hardware + software)
  - [ ] Indicator lights respond to state changes
  - [ ] End-to-end flow: detect → navigate → grasp

**Target:** Phase B complete by June 3 for final demo day testing.
**Hardware arriving:** May 16-17 (IMU modules, servo controller, emergency stop, indicator lights)

---

### Phase C: Hardware Assembly ⏳ SCHEDULED

> Physical bot construction. Dates: May 23-26.

- [ ] Chassis assembly (Jetson, batteries, motor drivers)
- [ ] Motor mounting and wheel attachment
- [ ] Camera mount (RGB + depth sensor alignment)
- [ ] Gripper mechanical assembly
- [ ] Servo mounting for pan-tilt
- [ ] IMU mounting (minimize vibration)
- [ ] Encoder wiring and testing
- [ ] Cabling and connector management
- [ ] Power distribution (5V/12V rails)
- [ ] Safety testing (all systems operational)

**Target:** Complete and tested May 26 for Phase B integration.

---

## V2 Backlog

Post-demo enhancements, optimizations, and new capabilities.

### Safety & Reliability
- ~~[ ] **Emergency kill switch**~~ — **MOVED TO V1** (hardware ordered May 15)
- ~~[ ] **"Thinking" indicator light**~~ — **MOVED TO V1** (hardware ordered May 15)
- [ ] **Watchdog timer** — Automatic shutdown if main loop hangs > 30 seconds
- [ ] **Motor timeout** — Halt motors if command > N seconds (stuck detection)
- [ ] **Thermal monitoring** — Jetson CPU/GPU temp; reduce load if overheating
- [ ] **Battery voltage monitoring** — Alert when < 20%, shutdown at 10%
- [ ] **Gripper force limits** — Prevent crushing objects or jamming mechanism

### User Experience
- [ ] **Voice commands & audio feedback** (Higher Priority)
  - [ ] Voice command recognition (SpeechRecognition library)
    - [ ] "Find [object]" — trigger detection for specific item
    - [ ] "Come back" — return to base
    - [ ] "Drop it" — release gripper
    - [ ] "Stop" — emergency halt
  - [ ] Text-to-speech feedback (pyttsx3)
    - [ ] "Found mug 3 feet away" — report findings
    - [ ] "Approaching object" — action status
    - [ ] "Grasp successful" — completion feedback
  - [ ] Audio alerts
    - [ ] Beep on successful grasp
    - [ ] Alert tone on error/obstacle
    - [ ] Confirmation chime on command received

- [ ] **Mobile app dashboard** — Real-time stats, manual override controls, video streaming
- [ ] **Demo UI narrative sequencing** — "Stage 1: Perception" → "Stage 2: Planning" → "Stage 3: Action"

### Perception Improvements
- [ ] **Multi-scenario testing** — 15 objects × 3 distances (validation set)
- [ ] **Lighting robustness** — Test in shadows, glare, artificial lighting
- [ ] **Occlusion handling** — Detect objects partially hidden behind obstacles
- [ ] **Multiple object detection** — Prioritize by size/proximity/confidence
- [ ] **Real-time YOLO optimization** — Quantization or TensorRT for faster inference
- [ ] **Depth refinement** — Post-process depth map (median filtering, hole filling)

### Action Improvements
- [ ] **Trajectory planning** — Smooth paths, avoid obstacles, minimize jerk
- [ ] **Grasp force learning** — Adjust gripper force by object material
- [ ] **Return-to-base** — Memorize starting position, autonomously return
- [ ] **Multi-arm exploration** — RoArm-M3 desktop arm for tabletop manipulation (Phase 3)
- [ ] **Parallel gripper tuning** — Optimize finger spacing for 15-object test set

### Inference Optimization
- [ ] **Molmo2-ER prompt upgrade** — JSON output format (faster parsing, lower latency)
- [ ] **Grok template integration** — Use Grok's prompt structure for consistency
- [ ] **Latency reduction target** — 13.5s → 8s (batch + prompt optimization)
- [ ] **Fallback classification** — If Modal times out, use Claude fallback
- [ ] **Caching** — Memoize repeated objects (don't re-infer "is this still a mug?")

#### Local Model Option (NEW — For Offline/Edge Deployment)
- [ ] **Evaluate local vision models** (alternative to cloud-only current setup)
  - [ ] Llava-1.6 (open-source vision LLM, ~7B params)
  - [ ] MobileVLM (lightweight, quantized)
  - [ ] Ollama integration (easy local LLM serving)
  - [ ] Benchmark: accuracy vs. latency vs. VRAM on Jetson
  - [ ] Compare to current cloud pipeline (Claude + Modal)

- [ ] **Local grasp planning model** (fallback if Modal unavailable)
  - [ ] Fine-tune smaller model on synthetic grasp data
  - [ ] Target latency: < 3s on Jetson (vs. 10s+ for Molmo2-ER)
  - [ ] Acceptable accuracy tradeoff?

- [ ] **Hybrid deployment strategy**
  - [ ] Primary: Cloud (best accuracy, internet available)
  - [ ] Fallback: Local models (degraded but functional, no internet)
  - [ ] Configuration: Choose at startup based on connectivity

### Hardware Exploration
- [ ] **RoArm-M3 integration** (V2/V3 consideration — Higher priority)
  - [ ] Research articulated arm for tabletop manipulation
  - [ ] Evaluate cost, integration complexity, learning curve
  - [ ] Design mounting on AccessBot base
  - [ ] Compare to: parallel gripper + mobile base (V1 approach)
  - [ ] Use case: handling multiple objects, articulated grasping, shelving
  
- [ ] **Advanced gripper** — Soft gripper or adaptive fingers for delicate objects
- [ ] **LiDAR upgrade** — 360° obstacle detection (vs. depth camera FOV)
- [ ] **IMU calibration** — Gyro bias, accelerometer offsets
- [ ] **USB hub expansion** — Support 4+ cameras for 360° coverage

### Localization & Mapping

#### AirTag-Based Localization (NEW RESEARCH TRACK)
- [ ] **AirTag evaluation for dropped object detection**
  - [ ] Mount AirTag on test object (e.g., prescription bottle)
  - [ ] Measure BLE signal strength (RSSI) vs. distance
  - [ ] Compare accuracy: AirTag triangulation vs. depth map vs. Molmo estimates
  - [ ] Test in clutter scenarios (hidden/partially obscured objects)
  - [ ] Benchmark: detection reliability, latency, false positive rate
  - [ ] Decision point: Does AirTag provide better accuracy than CV + depth?

- [ ] **SLAM** — Simultaneous localization and mapping for room navigation
- [ ] **Odometry calibration** — Measure wheel base, encoder resolution
- [ ] **Loop closure detection** — Recognize when returning to start location

### Testing & Validation
- [ ] **Regression test suite** — Automated checks for all V1 features
- [ ] **Stress testing** — 1-hour continuous operation, thermal/power monitoring
- [ ] **Adversarial objects** — Reflective, transparent, tiny, oversized
- [ ] **Weather robustness** — Rain, wind, temperature extremes (outdoor prep)
- [ ] **Latency benchmarking** — Frame-to-motor response time measurement

### Documentation & Developer Experience
- [ ] **API documentation** — Sphinx docs for bot package
- [ ] **Deployment runbook** — Copy-paste commands for new Jetson setup
- [ ] **Troubleshooting guide** — Common errors and fixes
- [ ] **Contribution guidelines** — Code style, testing, PR process
- [ ] **Video tutorial** — 5-minute overview of architecture and usage

---

## Known Limitations

### Perception
- **Image size:** Manual JPEG compression required for images > 5 MB (Claude vision limit)
- **Depth resolution:** 160x120 is coarse; objects < 10cm may not be distinguished
- **Lighting sensitivity:** Works in controlled indoor lighting; poor performance in bright sunlight
- **Single view:** No stereoscopic depth; relies on single camera for 3D
- **Latency:** 13.5s inference (acceptable for demo, too slow for real-time reactive control)

### Action
- **Single gripper:** Parallel fingers only; can't handle articulated grasping
- **No force feedback:** Gripper force is open-loop; can't detect slip or contact pressure
- **Odometry drift:** Dead reckoning accumulates error; ~5% per meter
- **No return path:** Bot doesn't memorize route; can't autonomously return to base
- **Limited speed:** Max 1 m/s (safety); real-time obstacle response limited

### Inference
- **Single image processing:** No batching; can't process multiple objects in parallel
- **Prompt sensitivity:** Small wording changes can affect grasp quality predictions
- **Modal dependency:** No offline fallback; requires internet connectivity
- **Consistent style:** All detected objects use same Molmo2-ER prompt (no specialization)

### Hardware
- **Power budget:** 5+ hours per charge; battery swaps needed for long sessions
- **Weatherproofing:** Not waterproof; indoor use only
- **Noise:** Motors audible; unsuitable for quiet environments
- **Size:** ~30cm base; limited access to cramped spaces

---

## How to Update

### After completing a task:
1. Check the corresponding checkbox: `- [x]` instead of `- [ ]`
2. Optionally add a commit note with date: `(✅ May 15)`
3. Commit: `git add BACKLOG.md && git commit -m "Update backlog: [Task name] complete"`

### Example workflow:
```bash
# Edit BACKLOG.md locally
# Change: - [ ] "Motor control module" 
# To:     - [x] "Motor control module" (✅ May 16)

git add BACKLOG.md
git commit -m "Update backlog: Motor control module integrated and tested"
git push origin main
```

### Weekly review:
- Every Monday, scan V1 Demo section (6 weeks to June 4)
- Move any at-risk items to Slack #accessbot-blockers
- Update "Last Updated" timestamp
- Sync with team on Phase B progress

---

## Timeline

| Phase | Target | Status |
|-------|--------|--------|
| **Phase A: Perception** | May 15, 2026 | ✅ Complete |
| **Phase B: Action** | June 3, 2026 | ⏳ In progress |
| **Phase C: Hardware** | May 26, 2026 | ⏳ Scheduled |
| **V1 Demo Day** | June 4, 2026 | 📅 Locked |
| **V2 Planning** | June 5, 2026 | 📅 Planned |

---

## Critical Path to Demo (6 weeks)

```
May 15 ────────────────────────────────────────── June 4
 ▼
 ✅ Perception ready (demo video/screenshots)
           ▼
           ⏳ Phase B: Action pipeline (May 23-June 2)
                     ▼
                     ⏳ Hardware assembly (May 23-26)
                              ▼
                              ⏳ Integration testing (May 27-June 2)
                                        ▼
                                        ⏳ Demo rehearsal (June 3-4)
                                                   ▼
                                                   🎉 Live Demo (June 4)
```

---

## Questions & Decisions Pending

- [ ] RoArm-M3 acquisition budget approval?
- [ ] LiDAR upgrade worth the weight penalty?
- [ ] Voice commands or stick with web UI buttons?
- [ ] Outdoor durability requirements for Phase 2?

---

**Maintainer:** Brendan  
**Last Review:** May 15, 2026  
**Next Review:** May 19, 2026 (weekly check-in)
