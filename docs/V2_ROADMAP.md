# Porch Patrol V2 Roadmap

## Localization: Replacing AprilTags

**Vision:** Move from fixed AprilTag markers to vision-language model-driven spatial reasoning. This is the core V2 navigation story and the strongest AI2 alignment.

### Phase 1: Encoder Odometry (Jetson + Motor Feedback)
- Install quadrature encoders on drive motors (Hall effect sensors, 20 PPR minimum)
- Implement dead-reckoning odometry in `bot/autonomy.py`:
  - Track cumulative wheel rotations → X/Y position in local frame
  - Reset to origin (0, 0) at startup
  - Drift naturally accumulates but provides 10-30m baseline accuracy
- **Acceptance:** Robot can navigate 5m forward and return within 0.3m of origin

### Phase 2: AprilTag Apparent-Size Ranging (Immediate → Pre-Filming)
- Replace depth sensor distance with pixel-width estimation
- Use formula: `distance_mm = (tag_real_width_mm * focal_length_px) / tag_apparent_width_px`
- Eliminates 300mm depth blind spot, works up to 3m
- **Acceptance:** Continuous distance estimates inside current blind spot without additional hardware

### Phase 3: Depth-Only Object Localization (Post-Demo)
- Feed RGB + depth frames to Molmo-7B-D with prompt: "Describe the spatial relationships of objects in this scene (near, far, left, right)"
- Extract relative positions without AprilTags
- Build 3D object map from multiple viewpoints as robot moves
- **Acceptance:** Robot identifies object location (X/Y) from two sequential frames with 95% confidence

### Phase 4: Zone-Based Visual Place Recognition (V2.5+)
- Divide environment into named zones (hallway, living room, kitchen, bedroom)
- Zone identification uses a direct Molmo prompt ('What room is this?') — no training pipeline required.
- At startup, identify current zone from RGB frame
- Use zone + odometry drift correction as navigation anchor
- **Acceptance:** Robot correctly identifies zone from camera alone, resets odometry drift when entering known zone

---

## Voice Input

**Motivation:** Enable hands-free zone selection and object requests from humans in the environment.

### Local Speech Recognition (Vosk on Jetson)
- Run Vosk offline speech engine on Jetson (NVIDIA-optimized, ~50MB model)
- Dedicated USB microphone input (NOT Astra Pro built-in mic — too noisy, too far from user)
- Grammar: `["go to <zone>", "retrieve <object> from <zone>", "home", "stop"]`
- **Acceptance:** Recognizes 10 test utterances with 95%+ accuracy in normal living room noise

### Molmo-Based Spatial Reasoning Integration
- When user says "bring me the coffee mug," supplement with:
  - Molmo vision-language query: "Where is the coffee mug in this scene?"
  - Robot explores if not found in current zone
  - Returns with confidence score: 0.8 = "probably the right object," 0.5 = "guessed, ask human"
- Fallback to textual MolmoPoint if confidence < 0.6
- **Acceptance:** End-to-end voice request → visual search → retrieval (human narrates success/failure)

### Zone Queue Reordering
- Voice commands can interrupt current zone and add to front of queue
- Example: Robot is retrieving item from bedroom, human says "go to kitchen first"
- Replans path, adds kitchen before bedroom, executes new order
- **Acceptance:** Voice interrupt accepted, path updated, human confirms with satisfied response

---

## Hardware Upgrades

### SO-ARM101 6DOF Collaborative Arm
- **Target:** Replace gripper servo with 6DOF arm for complex grasping
- **Form Factor:** 520mm reach, payload 1kg, cobot-safe (force-limited)
- **Integration:**
  - Mount on Mecanum chassis (replace current gripper bracket)
  - Joint control via ModbusRTU (existing serial interface)
  - ROS interface for trajectory planning (future: Molmo2-ER joint angle output)
- **Timeline:** Post-demo procurement, Aug-Sep testing
- **Expected Benefit:** Handle non-cylindrical objects (bottles at arbitrary angles, boxes)

### Low-Mounted RGB Camera
- **Rationale:** Current camera at gripper height misses small objects on floor, self-occludes gripper
- **Placement:** 50mm above floor, forward-facing on chassis front
- **Purpose:** AprilTag detection for navigation, obstacle avoidance, ground-plane object detection
- **Timeline:** Mechanical redesign (2-3 days), integrate by July demo
- **Expected Benefit:** 360° zone mapping, gripper-free object detection, true obstacle avoidance

### AirTag on Prescription Bottle
- **Rationale:** Molmo often struggles with small/reflective pharmacy bottles at distance
- **Integration:**
  - Attach passive AirTag holder to bottle (non-invasive)
  - Use Bluetooth RSSI signal from the AirTag for proximity detection. Note: Apple does not expose Find My location data via API — AirTag provides proximity signal only, not precise coordinates.
  - Fallback to Molmo if AirTag unavailable or dead battery
- **Timeline:** After low-mounted camera integration (Aug)
- **Expected Benefit:** 100% success rate for prescription bottle (highest-value use case per AI2)

---

## AI2 Narrative for V2

**Core Story:** Porch Patrol V2 is not a traditional robotics project (SLAM, classical planning, hand-crafted skills). Instead, it's a case study in replacing classical robotics with vision-language models as the primary knowledge source.

### Classical vs. V2 Framing

| Component | V1 (Classical) | V2 (VLM-Driven) |
|-----------|---|---|
| **Localization** | AprilTag markers | Molmo spatial reasoning + encoder odometry |
| **Grasp Planning** | Hardcoded geometry (pixel → servo) | Molmo2-ER embodied reasoning (image → approach angle + confidence) |
| **Object Understanding** | YOLO detection (category + box) | Molmo visual grounding (semantic description + spatial context) |
| **Task Planning** | Hand-crafted state machine | Molmo task decomposition (future) |
| **Voice Commands** | Keyword spotting | Vosk + Molmo spatial reasoning integration |
| **Navigation** | AprilTag markers + depth | Molmo zone identification + vision-based place recognition |

### Key Insight
Each component progression demonstrates that **vision-language models can replace specialized classical algorithms** with better generalization and lower engineering overhead:

1. **Phase 1 (V1):** AprilTag markers work perfectly *if markers are present*. Fragile, non-generalizable.
2. **Phase 2 (V2):** Molmo spatial reasoning works *anywhere* (camera → semantic understanding → coordinates). Generalizable.
3. **Phase 3 (V2.5):** Molmo-driven zone recognition replaces SLAM. Single forward pass instead of 3D reconstruction pipeline.

### AI2 Alignment
Porch Patrol V2 is a direct demonstration of **embodied AI via vision-language models**—the 2026 paradigm shift in robotics. Perfect narrative for:
- AI2 open-house demo (June)
- Academic publication (leveraging Molmo2-ER + MolmoPoint architecture)
- Industry impact (proof that VLMs can handle real-world robot tasks without classical robotics frameworks)

### Specific Talking Points
- "We replaced AprilTags (rigid marker-based localization) with Molmo spatial reasoning (flexible, generalizable, vision-first)."
- "Grasp reasoning comes from Molmo2-ER (semantic understanding of surface, obstacles, approach angle) not hardcoded geometry."
- "Voice input is integrated via Molmo's spatial reasoning—the robot understands *why* it should pick up an object, not just *what* to pick."
- "The entire system is trained zero-shot on off-the-shelf models. No custom robotics code, no SLAM, no hand-crafted skills."

---

**Timeline Summary**
- **Pre-June Demo:** Phases 1-2 complete, voice input proof-of-concept
- **Jun-Jul:** Low-mounted camera integration, zone-based PR baseline
- **Aug-Sep:** SO-ARM101 procurement + testing, AirTag integration, Vosk fine-tuning
- **Sep+:** Molmo task planning, full hybrid cloud+edge deployment
