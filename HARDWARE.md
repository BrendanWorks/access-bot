# AccessBot Hardware — Current Build (July 2026)

**Last Updated:** July 18, 2026  
**Status:** Full autonomous retrieve-and-return verified on real hardware  
**Platform:** Jetson Orin Nano + Orbbec Astra Pro + Arduino Mega + XiaoR Geek 4WD

This is the *working* system. The May 15 BOM included speculative parts (PCA9685 servo multiplexer, MPU-6050 IMU, two separate pan/tilt servos) that were never integrated; they're not listed here.

---

## Bill of Materials (Deployed)

Cost: $647.43, excluding tax and shipping. See [Cost](#cost).

### Compute & Core

| Component | Model/Spec | Qty | Status | Notes |
|-----------|-----------|-----|--------|-------|
| **Development Board** | NVIDIA Jetson Orin Nano | 1 | ✅ Deployed | 8GB LPDDR5, boots from 512GB microSD, JetPack 6.x |
| **Microcontroller** | Arduino Mega 2560 | 1 | ✅ Deployed | Motor and servo control via serial (ttyACM0/ttyACM1) |
| **Serial Connection** | USB-A to micro-USB cable | 1 | ✅ Deployed | Jetson ↔ Arduino Mega communication |

---

### Vision Cameras

| Component | Model/Spec | Qty | Status | Notes |
|-----------|-----------|-----|--------|-------|
| **RGB + Depth Camera** | Orbbec Astra Pro | 1 | ✅ Deployed | Built-in RGB (1280×720) + depth (640×480 @ 10 FPS), USB 3.0, ±3mm depth accuracy, range 150–373mm. Plugs directly into the Jetson; no hub |

**Camera System:**
- Single Orbbec Astra Pro device provides both RGB and depth streams over one USB 3.0 connection, plugged directly into a Jetson USB port
- RGB probed as `/dev/video*` device (concurrent_capture.py finds it automatically)
- Depth extracted via OrbbecSDK C++ wrapper (depth_wrapper.cpp) spawned as subprocess
- RGB/depth intrinsics from Astra factory defaults (~5% reprojection error)
- Depth readings stored at SCAN phase, reused in APPROACH to avoid frame-lag issues
- Depth scaling calibrated to 8.0× multiplier (raw sensor → millimeters)

---

### Motion & Actuation

| Component | Model/Spec | Qty | Status | Notes |
|-----------|-----------|-----|--------|-------|
| **Chassis** | XiaoR Geek 4WD Smart | 1 | ✅ Deployed | 4× TT motors (3–6V, ~1000 RPM), encoder feedback on rear axle |
| **Motor Driver** | Arduino Mega (firmware) | — | ✅ Deployed | Firmware v4.1 controls 4 motors via PWM (pins A8–A11), 0–255 speed range |
| **Encoder** | Dual-shaft encoder on rear axle | 1 | ✅ Deployed | Provides odometry feedback; used for APPROACH distance and RETREAT dead-reckoning |

**Motor Wiring (Arduino pins):**
```
Motor directions (firmware defines):
  FORWARD:   Left motors → pin A8 HIGH, Right motors → pin A9 HIGH
  BACKWARD:  Left motors → pin A10 HIGH, Right motors → pin A11 HIGH
  
Note: Actual pin assignment is counterintuitive (see bot/motors.py for the real mapping).
Encoder: rear axle shaft interrupts on digital pins (read in firmware).
```

### Servo & Gripper

| Component | Model/Spec | Qty | Status | Notes |
|-----------|-----------|-----|--------|-------|
| **Servo (single)** | Generic hobby servo | 1 | ✅ Deployed | Attached to Arduino pin 2 via firmware; controls BOTH pan (via wheel movement) and claw |
| **Gripper Claw** | Swaytail Premium Metal Claw | 1 | ✅ Deployed | Driven by servo; servo at 0° = open, 180° = max grip |

**Critical hardware discovery:** Pan and claw are ONE servo. "Panning" is not servo-driven; instead, the chassis rotates on its wheels using differential motor speeds (PAN_CENTER state). The servo-only controls the claw. Grasp angles are planned on 0–180° range, but the claw bottoms out mechanically near 60°; angles above ~60 change stall force, not position. Do not expect grip-angle tuning in the 100–180 range to have visible effects.

**Servo Wiring:**
```
Arduino pin 2 → Servo signal
Servo GND → common ground
Servo +5V → regulated power rail
```

---

### Power System

| Component | Model/Spec | Qty | Status | Notes |
|-----------|-----------|-----|--------|-------|
| **LiPo Battery (logic)** | Volume Power 14.8V 4S 6500mAh | 1 | ✅ Deployed | XT60 connector. Feeds the LM2596 only; does not power the drive motors. Runtime: TODO, not measured on this pack |
| **Voltage Regulator (5V)** | LM2596 buck converter | 1 | ✅ Deployed | 14.8V → 5V (Jetson, Astra Pro, servo). Not in the motor circuit |
| **Motor Battery Pack** | TODO: model, voltage, capacity | 1 | ✅ Deployed | Powers the 4 drive motors only, separate from the LiPo. Charged with a 2670-2U USB charger |
| **E-Stop Button** | Latching SPDT 22mm | 1 | ✅ Deployed | Hardwired in the LiPo main line; cuts the Jetson and the 5V rail. TODO: confirm whether it also cuts the motor pack |
| **Connectors** | XT60 pigtails, Dupont wires | — | ✅ Deployed | Standard RC connectors |

**Power Distribution:**
```
LiPo 14.8V (4S) → E-Stop → LM2596 buck converter → 5V rail
                    ↓
    Jetson (via USB-C power adapter),
    Arduino Mega, RGB camera, Astra Pro (direct USB from Jetson),
    servo, status LEDs

Motor battery pack (separate, own charger) → motor driver → 4 drive motors
```

The motors share no supply with the Jetson, the LM2596 or the LiPo.

---

### Sensing & Feedback

| Component | Model/Spec | Qty | Status | Notes |
|-----------|-----------|-----|--------|-------|
| **Encoder** | Dual-shaft on rear axle | 1 | ✅ Deployed | Odometry for APPROACH/RETREAT distance measurement |
| **Status LEDs** | RGB LED (addressable) | 1 | ✅ Referenced | Wired; hardware present but not actively used in autonomy |

**Note:** The IMU (GY-521 MPU-6050) from the May BOM was never integrated into the live system. Orientation is inferred from motor/encoder commands, not IMU. The encoder is the only sensor feedback during motion.

---

## Hardware Truths (Non-obvious, Hard-Won)

These explain why the autonomy logic looks the way it does. **Trust these over what GPIO pins or servo identifiers imply.**

### 1. **Pan and claw share ONE servo**
The servo firmware is attached to a single Arduino pin (pin 2). Moving the servo doesn't pan; it only opens/closes the claw. Panning is done by driving the wheels (PAN_CENTER state rotates the chassis on its wheels using differential motor PWM).

This misconception caused the July 18 grasp-retry bug: early code "panned" before every grasp attempt, which opened the claw on retry and dropped the held object.

### 2. **The claw bottoms out mechanically near 60°**
Sweep the servo from 0 (open) to 180 (max squeeze) and you'll see significant position change only up to ~60°. Above that, the servo stalls against the mechanical limit; only the stall force changes, not the position. Grip-angle tuning in the 100–180 range is ineffective.

### 3. **The encoder cannot witness a stop**
Encoder ticks freeze while the robot is still rolling (hardware lag or timing quirk). Never rely on encoder ticks alone to confirm the robot has stopped. **DROP is gated on the camera seeing the world hold still**, not the encoder confirming halt.

### 4. **The motor driver ignores the first stop command**
The Arduino firmware or motor driver IC routinely ignores the initial stop PWM write. Stops are resent (looped in `_stop_verified()`) until the encoder ticks actually stop advancing. This is deterministic, not flaky.

### 5. **cv2.VideoCapture buffers frames**
Sampling the RGB camera slower than ~30 FPS returns seconds-old frames from the buffer. Any motion/stillness check (including the DROP gate) must drain the buffer first via a tight loop before making a decision. This silently broke the first stop-gate prototype.

### 6. **Depth readings drift during motion**
The depth frame timestamp is unreliable. The depth-at-SCAN is stored at APPROACH planning time and reused as the approach distance throughout movement. Re-reading depth during motion invites stale frame data. See `depth_at_scan` in `bot/autonomy.py`.

---

## System Architecture

```
┌─────────────────────────────────────────────────────┐
│                 Jetson Orin Nano                    │
│  ├─ Control UI (Flask, port 5002)                  │
│  ├─ Autonomy State Machine (bot/autonomy.py)       │
│  ├─ Modal inference (MolmoPoint, Molmo2-ER)        │
│  └─ USB/serial to Arduino Mega                     │
└──────────────────┬──────────────────────────────────┘
                   ↓
┌──────────────────────────────────────────────────────┐
│          Arduino Mega (ttyACM0 or ttyACM1)           │
│  Firmware v4.1:                                      │
│  ├─ PWM motor control (pins A8–A11, 0–255)         │
│  ├─ Servo control (pin 2, 0–180°)                  │
│  ├─ Encoder reading (rear axle ticks)              │
│  └─ Responds to serial commands (FORWARD, STOP, etc.)
└──────┬───────────────┬────────────────────┬─────────┘
       ↓               ↓                    ↓
  [4x TT Motors]  [Servo/Claw]        [Encoder]
       ↓               ↓
  [XiaoR Chassis]  [Gripper]
```

**Camera & Sensors (Single USB):**
```
Jetson:
  └─ USB 3.0 → Orbbec Astra Pro (RGB 1280×720 + depth 640×480)
       ↓
    concurrent_capture.py reads both at ~10 FPS
       ↓
    bot/autonomy.py pipes frames to:
    ├─ MolmoPoint (via Modal) → grasp pixel location
    ├─ Molmo2-ER (via Modal) → scene checks (logged, does not gate motion)
    └─ DROP stillness gate (camera motion detection)
```

---

## Jetson Serial & Pin Configuration

### **Serial Ports (Arduino Communication)**

| Jetson | Device | Baud Rate | Purpose | Notes |
|--------|--------|-----------|---------|-------|
| `/dev/ttyACM0` or `/dev/ttyACM1` | Arduino Mega | 9600 | Motor/servo commands | Two USB ports, one gets ACM0, one ACM1 (order varies) |

**Connection Reliability:**
- Jetson has two USB ports; Arduino can appear on either `/dev/ttyACM0` or `/dev/ttyACM1`
- On Jetson, `ls /dev/ttyACM*` to find it
- On Mac (for testing), Arduino appears as `/dev/cu.usbserial-*`
- No DTR reset (not reliable over Jetson SSH); use firmware version checks sparingly

### **Arduino Firmware Commands** (serial protocol)

```
Serial command format: <CMD>:<arg1>:<arg2>...
Examples:
  FORWARD:200        → drive forward at speed 200 (0–255)
  BACKWARD:150       → drive backward at speed 150
  LEFT:180           → turn left at speed 180
  RIGHT:180          → turn right at speed 180
  STOP               → all motors stop (PWM = 0)
  S0:90              → servo to 90° (gripper mid-position)
  S0:0               → servo to 0° (claw open)
  S0:180             → servo to 180° (claw max grip)
  ?ENCODER           → query encoder ticks (returns two integers)
```

**Firmware v4.1 specifics:**
- Motor PWM: 0–255 (0 = stop, 255 = max)
- Servo angle: 0–180 (micros calculated per angle)
- Encoder: raw tick count (approximate distance in mm via calibration)
- Turn PWM: 80/160/240 (v4.1 values that worked after months of trial)

---

## Depth Camera (Orbbec Astra Pro)

### **Physical Specs**
- **Resolution:** 640×480 @ 10 FPS
- **Range:** 150–373mm (hand-measured; sensor spec says 300–1200mm but that's overstated)
- **Accuracy:** ±3mm in the 200–300mm sweet zone
- **Interface:** USB 3.0, plugged directly into the Jetson (no hub); 1–2A draw
- **Output:** depth frames as 16-bit Y16 images (raw millimeters)

### **Integration**
```
depth_wrapper (C++, compiled from depth_wrapper.cpp)
  ↓ (spawned as subprocess by concurrent_capture.py)
  ↓ (outputs depth frames to stdout as hex-encoded strings)
  ↓
concurrent_capture.py (Python, reads from subprocess stdout)
  ↓
bot/autonomy.py (queries depth at grasp pixel via callback)
```

**Key calibration:** raw depth readings are multiplied by **8.0** to convert to millimeters. This factor was empirically determined via the depth_scaling_complete session (July 12 2026).

### **Known Issues**
- **Occasional stalls:** depth_wrapper subprocess freezes during long inference calls (watchdog restarts it after ~24s)
- **No root cause found:** the stall is self-healing but unexplained; `bot/depth_test.py` is a diagnostic for future debugging

---

## Encoder Odometry

The rear axle has a dual-shaft encoder (two-slot disc interrupter). Encoder ticks are read by Arduino firmware and reported to Jetson via serial.

### **Calibration**
- **Distance per tick:** ~X mm (calibrated empirically; see git commits from June)
- **Usage:** 
  - APPROACH drives a fixed encoder distance, stopping short so the claw centers
  - RETREAT drives the same distance backward (encoder dead-reckoning)
- **Limitations:** encoder ignores wheel slip; on carpet with worn wheels, error compounds over ~1m

### **Reading Encoder**
```bash
# On Jetson, query Arduino:
echo "?ENCODER" | screen /dev/ttyACM0 9600
# Returns: left_ticks right_ticks
```

---

## Power Budget & Runtime

| Component | Voltage | Current | Power | Notes |
|-----------|---------|---------|-------|-------|
| **Jetson (idle)** | 5V | 1.5A | 7.5W | No vision/inference load |
| **Jetson (inference)** | 5V | 2.5A | 12.5W | Running MolmoPoint |
| **RGB Camera** | 5V | 0.2A | 1W | Streaming |
| **Astra Pro** | 5V | 1.5A | 7.5W | Depth @ 10 FPS |
| **Servo (idle)** | 5V | 0.1A | 0.5W | Holding position |
| **Servo (grip load)** | 5V | 0.5A | 2.5W | Squeezing object |
| **LEDs, misc** | 5V | 0.2A | 1W | Status indicators |

All rows above are on the LM2596 5V rail, fed by the 4S LiPo. The drive motors are on their own pack and are not part of this budget. The motor current figures previously listed here assumed the motors ran at 11.1V off the LiPo and have been removed. TODO: measure motor draw on the motor pack.

**Battery runtime:** TODO. The old figures (~45 min continuous, ~1% per run) were for a 3S 5200mAh pack that also ran the motors. They do not apply to the 4S 6500mAh logic pack or the separate motor pack.

- LiPo storage: 3.8V per cell, 15.2V for the 4S pack

---

## Assembly Notes

### **Jetson Physical Setup**
- Mount Jetson in a case with heatsink (passive or small fan)
- USB ports: one for the Astra Pro (direct, no hub), one for the Arduino Mega
- Power input: 5V via USB-C (regulated from LM2596 buck converter)

### **Arduino Mounting**
- Mount on the chassis or in a enclosure
- Serial connection to Jetson via micro-USB cable (kept short to minimize noise)
- Motor PWM output to wheels (via transistors or direct GPIO if Mega can source current)
- Servo signal wire to claw servo
- Encoder input from rear axle (usually interrupt-capable pin on Mega)

### **Electrical Assembly**
- Logic power: 4S LiPo XT60 → E-stop button → LM2596 buck converter → 5V rail
- Drive power: separate motor battery pack → motor driver → 4 motors. Not connected to the LiPo or the LM2596
- All grounds soldered to common star point (near battery)
- Servo power: tapped from 5V rail with separate thick wire (servos draw spiky current)
- No separate 3.3V rail needed (Arduino runs on 5V; Jetson has internal regulators)

---

## Cost

Parts total: **$647.43**, excluding tax and shipping.

The motor battery pack has no price. It most likely came with the chassis kit.

Rounded by category, as used in the demo video:

| Category | Rounded cost |
|---|---|
| Compute (Jetson Orin Nano Super dev kit) | $249 |
| Camera (Orbbec Astra Pro) | $80 |
| Microcontroller (Arduino Mega 2560) | $50 |
| Everything else: chassis and motors, motor driver, encoders, claw and servo, LiPo, regulator, e-stop, connectors and wiring, standoffs, 512GB microSD | $268 |
| **Total** | **$647** |

The 512GB microSD is $109.99 of the total; a 64GB card (about $10) would do.

---

## Firmware

**Arduino Firmware v4.1** (`arduino_servo_firmware/` in the repo)
- Motor PWM control (pins A8–A11)
- Servo angle mapping to microseconds
- Encoder tick counting
- Serial command parsing
- Flash with Arduino IDE; baud rate 9600; no DTR reset

See `FIRMWARE.md` for detailed firmware notes and v4.1 changelog.

---

## Testing Checklist (New Hardware Session)

- [ ] Jetson boots, can ssh in, `nvidia-smi` reports GPU
- [ ] Arduino detected: `ls /dev/ttyACM*` shows one or two devices
- [ ] Serial connection: `echo "?ENCODER" | screen /dev/ttyACMX 9600` returns tick counts
- [ ] Motors spin: `echo "FORWARD:100" | screen ...` on safe surface (wheels off ground)
- [ ] Servo moves: `echo "S0:0" | screen ...` (claw opens), `echo "S0:180" | screen ...` (claw closes)
- [ ] Astra Pro RGB + depth: `python3 control_ui.py` and check `http://localhost:5002` for live RGB (1280×720) and depth stream
- [ ] Raw depth stats: `python3 bot/depth_test.py` prints sensor data (no fallbacks, verifies depth_wrapper subprocess)
- [ ] Encoder calibration: drive 1m forward, log tick count, calculate ticks/mm
- [ ] Full autonomy: `python3 run_autonomy.py --object pill_bottle` and watch the state machine

---

## References & Datasheets

- **Jetson Orin Nano:** https://developer.nvidia.com/jetson-orin-nano
- **Astra Pro:** https://www.orbbec.com/products/sensors/astra-pro/
- **Arduino Mega 2560:** https://store.arduino.cc/products/arduino-mega-2560-rev3
- **XiaoR Geek 4WD Chassis:** https://www.xiaor.com (encoder version)
- **LM2596 Buck Converter:** Any reputable electronics vendor (highly commoditized)

---

**Current Status:** Hardware fully functional, all critical components deployed and verified on real robot (July 18 2026). Ready for physical experiments (grip jaw material, encoder re-calibration if needed).
