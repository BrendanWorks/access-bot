# AccessBot Hardware BOM & Integration Guide

**Last Updated:** May 15, 2026  
**Status:** All components ordered and delivered (except IMU arriving May 16)  
**Target Platform:** Jetson Orin Nano + Dual-Camera + IMU + Mobile Chassis

---

## Bill of Materials (BOM)

### Compute & Core
| Component | Model/Spec | Qty | Status | Notes |
|-----------|-----------|-----|--------|-------|
| **Development Board** | NVIDIA Jetson Orin Nano Super | 1 | ✅ Delivered | 8GB LPDDR5, 128GB eMMC, JetPack 5.x |
| **Power Supply (dev)** | 5V 3A USB-C Adapter | 1 | ✅ Delivered | For charging/development only |

---

### Vision Cameras

#### **Primary RGB Camera**
| Component | Model/Spec | Qty | Status | Notes |
|-----------|-----------|-----|--------|-------|
| **RGB Camera** | IMX219-160 (8MP) | 1 | ✅ Delivered | 160° wide angle, 3280×2464 native resolution, CSI connected |
| **Camera Ribbon** | 15cm, 15-pin to 22-pin | 2 | ✅ Delivered | CSI cable adapters |

#### **Depth Camera**
| Component | Model/Spec | Qty | Status | Notes |
|-----------|-----------|-----|--------|-------|
| **Depth Sensor** | Orbbec Astra Pro | 1 | ✅ Delivered | 640×480 @ 10 FPS, USB 3.0, ±3mm accuracy |
| **USB Hub (powered)** | External 2A+ | 1 | ⚠️ Required | NOT YET PURCHASED - needed for Astra power |

---

### Motion & Actuation

#### **Chassis & Motors**
| Component | Model/Spec | Qty | Status | Notes |
|-----------|-----------|-----|--------|-------|
| **Robot Chassis** | XiaoR Geek 4WD Smart | 1 | ✅ Delivered | 4× TT motors included, encoder-ready |
| **Motor Driver** | L298N Dual H-Bridge | 1 | ✅ Delivered | Controls 4× TT motors, 2A per channel |
| **DC Motors** | TT Motor (included in chassis) | 4 | ✅ Delivered | 3-6V, ~1000 RPM unloaded |

#### **Servo Control & Actuators**
| Component | Model/Spec | Qty | Status | Notes |
|-----------|-----------|-----|--------|-------|
| **PWM Servo Driver** | PCA9685 (16-channel) | 1 | 🟡 Arriving Tue | I2C control, 40-1000 Hz frequency |
| **Servo Motors (small)** | MG90S (9g micro) | 2 | ✅ Delivered | Metal geared, 2.5kg torque, camera pan/tilt |
| **Robot Gripper** | Swaytail Premium Metal Claw | 1 | ✅ Delivered | High-torque servo included, ~1kg grip force |

---

### Sensing & Inertial Measurement

#### **IMU (Inertial Measurement Unit)**
| Component | Model/Spec | Qty | Status | Notes |
|-----------|-----------|-----|--------|-------|
| **IMU Module** | GY-521 MPU-6050 | 3 | 🟢 Arriving Tomorrow | 6-DOF: 3-axis accel + 3-axis gyro, I2C interface |
| **Integration** | `bot/imu.py` | — | ❌ Not yet written | Software wrapper needed |
| **Calibration** | Gyro bias, accel offset | — | 📋 Planned | Factory defaults acceptable for now |

**MPU-6050 Specs:**
- Accelerometer: ±2g, ±4g, ±8g, ±16g selectable
- Gyroscope: ±250°/s, ±500°/s, ±1000°/s, ±2000°/s selectable
- I2C address: 0x68 (default) or 0x69 (with AD0 high)
- Supply voltage: 3.3V or 5V tolerant
- Temperature range: -40°C to +85°C

---

### Power System

#### **Primary Power (Robot)**
| Component | Model/Spec | Qty | Status | Notes |
|-----------|-----------|-----|--------|-------|
| **LiPo Battery** | OVONIC 5200mAh 3S 11.1V 50C | 1 | ✅ Delivered | XT60 connector, for robot operation |
| **Connector (pigtails)** | XT60 male/female pairs | 5 | ✅ Delivered | RC-standard battery connectors |
| **Upgraded Connector** | XT60H upgraded | 10 | ✅ Delivered | Better contacts than standard XT60 |

**Battery Characteristics:**
- Voltage: 11.1V nominal (3S = 3 cells × 3.7V)
- Capacity: 5200 mAh (5.2 Ah)
- Discharge: 50C continuous (260A max), good for motors
- Connector: XT60 (RC standard)
- **Charging:** Use proper LiPo charger (not included)
- **Storage:** Keep at 11.4V (75% charge) when not in use

#### **Voltage Regulation**
| Component | Model/Spec | Qty | Status | Notes |
|-----------|-----------|-----|--------|-------|
| **Buck Converter** | LM2596 (3.0-40V → 1.5-35V) | 5 | ✅ Delivered | Adjustable, ~91% efficiency |
| **Typical Config** | 11.1V LiPo → 5V (for Jetson/sensors) | — | 📋 To be set | One converter per rail |

**Recommended Voltage Rails:**
- 11.1V: LiPo direct (to L298N motors)
- 5V: LM2596 output (to Jetson, cameras, servos, PCA9685)
- 3.3V: Optional second LM2596 (for IMU if needed)

---

### Safety & Control

#### **Emergency Stop (E-Stop)**
| Component | Model/Spec | Qty | Status | Notes |
|-----------|-----------|-----|--------|-------|
| **E-Stop Button (large)** | 22mm aluminum, IP65, 10A 440V | 1 | 🟡 Arriving Tomorrow | Latching, self-locking, high-current rated |
| **E-Stop Button (small)** | 16mm stainless SPDT, 120V-220V | 1 | ✅ Delivered | Compact, 1NO/1NC contacts |
| **Integration** | Wired in main power circuit | — | 📋 To be wired | Cuts LiPo to L298N/PCA9685 |

**E-Stop Wiring Strategy:**
```
LiPo (+) → E-Stop → Power Distribution → L298N, PCA9685, regulated 5V
           ↑
        When pressed: Breaks main power
```

---

### Lighting & Feedback

| Component | Model/Spec | Qty | Status | Notes |
|-----------|-----------|-----|--------|-------|
| **LED Strip** | WS2812B RGB addressable | 1 | ✅ (referenced in code) | Not yet integrated in BOM |
| **LED Kit** | Gikfun 30× LEDs + 220Ω resistors | 1 | 🟡 Arriving Tomorrow | For discrete status indicators |
| **Audio** | Speaker (passive) | 1 | ✅ (referenced in code) | For audio feedback |

---

### Connectors, Cables & Accessories

| Component | Model/Spec | Qty | Status | Notes |
|-----------|-----------|-----|--------|-------|
| **Dupont Wires** | 120 piece assortment (M-F, M-M, F-F) | 1 | ✅ Delivered | For prototyping and connections |
| **Brass Standoffs** | M3 × 10mm female thread | 50 | ✅ Delivered | PCB/plate mounting |
| **Electronics Kit** | REXQualis component kit | 1 | ✅ Delivered | Breadboard, potentiometers, resistors |
| **Display Adapter** | DP to HDMI 6.6ft cable | 1 | ✅ Delivered | For dev environment monitor |
| **Keyboard/Mouse** | Logitech MK270 wireless | 1 | ✅ Delivered | For dev/debugging |

---

## System Architecture

```
┌─────────────────────────────────────────────────────────┐
│                    Power Distribution                     │
│  LiPo 11.1V (XT60) → E-Stop → LM2596 buck converters   │
│                              ├→ 5V rail (Jetson, sensors)
│                              ├→ 5V rail (motors via L298N)
│                              └→ 3.3V rail (optional IMU)
└─────────────────────────────────────────────────────────┘
         ↓
┌─────────────────────────────────────────────────────────┐
│              Jetson Orin Nano Super                      │
│  ├─ GPIO pins (for motor control via L298N)            │
│  ├─ I2C bus (for PCA9685 servo driver, MPU-6050 IMU)  │
│  └─ CSI (RGB camera), USB (Astra depth camera)         │
└─────────────────────────────────────────────────────────┘
         ↓
   ┌─────┴─────┐
   ↓           ↓
[RGB Camera] [Depth Camera]
   ↓           ↓
[Vision/YOLO] [Distance/3D]
   ↓           ↓
┌──────────────────────────────────────────────────────────┐
│                 Inference Pipeline                        │
│  ├─ Claude Opus (vision classification)                 │
│  ├─ Molmo2-ER (grasp planning)                          │
│  └─ Results → Web UI + motor commands                   │
└──────────────────────────────────────────────────────────┘
         ↓
┌──────────────────────────────────────────────────────────┐
│                 Motion Control                           │
│  ├─ L298N: Controls 4× TT motors (chassis movement)     │
│  ├─ PCA9685: Controls 2× MG90S + gripper servo         │
│  └─ MPU-6050: IMU feedback (orientation, accel)        │
└──────────────────────────────────────────────────────────┘
```

---

## Jetson GPIO & I2C Pinout

### **GPIO Usage (L298N Motor Control)**

| Jetson Pin | Function | L298N Pin | Notes |
|-----------|----------|-----------|-------|
| GPIO 18 (BCM) | Motor A direction | IN1 | Left motor forward |
| GPIO 23 (BCM) | Motor A direction | IN2 | Left motor backward |
| GPIO 17 (BCM) | Motor B direction | IN3 | Right motor forward |
| GPIO 27 (BCM) | Motor B direction | IN4 | Right motor backward |
| GPIO 12 (BCM) | Motor A speed (PWM) | ENA | ~1000 Hz PWM |
| GPIO 13 (BCM) | Motor B speed (PWM) | ENB | ~1000 Hz PWM |

**Motor Wiring:**
```
L298N:
  OUT1, OUT2 → Left motor (TT motor)
  OUT3, OUT4 → Right motor (TT motor)
  GND → Jetson GND
  +12V → LiPo 11.1V
```

### **I2C Bus (PCA9685 & IMU)**

| Jetson I2C Pin | Function | Devices |
|----------------|----------|---------|
| SDA (Pin 3) | I2C Data | PCA9685 (0x40), MPU-6050 (0x68) |
| SCL (Pin 5) | I2C Clock | PCA9685, MPU-6050 |
| GND | Ground | All devices |

**I2C Addresses:**
- **PCA9685:** 0x40 (default, changeable via A0-A5 address pins)
- **MPU-6050:** 0x68 (default) or 0x69 (with AD0 pulled high)

**Servo Wiring (via PCA9685):**
```
PCA9685 Channel 0: MG90S servo #1 (pan)
PCA9685 Channel 1: MG90S servo #2 (tilt)
PCA9685 Channel 2: Swaytail gripper servo
PCA9685 GND → Jetson GND
PCA9685 VCC → 5V regulated
```

---

## Software Integration Status

### **Completed ✅**
- RGB camera capture (GStreamer + OpenCV YOLO)
- Depth camera capture (Orbbec Astra Pro)
- Vision inference (Claude Opus + Molmo2-ER)
- Web UI with live video and results
- L298N motor driver control (app.py has stub)
- Flask API endpoints (/api/state, /api/frame, /api/depth)

### **In Progress 🟡**
- PCA9685 servo control (`bot/servo_controller.py` needed)
- Gripper integration (servo control via PCA9685)
- E-stop wiring (hardware present, software integration pending)

### **Not Yet Started ❌**
- **IMU integration** (`bot/imu.py`)
  - Read MPU-6050 via I2C
  - Parse accel/gyro values
  - Estimate orientation (roll, pitch, yaw)
  - Sensor fusion with motor odometry
- **Motor speed control** (PWM via GPIO)
  - Fine-tune motor acceleration/deceleration
  - Encoder-based feedback (if encoders added)
- **Odometry system** (`bot/odometry.py`)
  - Dead reckoning from motor commands
  - Sensor fusion with IMU
- **Autonomous navigation** (Phase B)
  - Drive toward detected objects using distance
  - Obstacle avoidance using depth map
  - Path planning

---

## Electrical Specifications

### **Jetson Orin Nano Super**
- **Voltage:** 5V nominal (USB-C power input)
- **Power consumption:** 5-15W typical
- **GPIO logic levels:** 3.3V
- **I2C:** 3.3V logic, internally pulled up
- **Current budget:** ~3A @ 5V for Jetson + cameras + sensors

### **L298N Motor Driver**
- **Motor supply:** 5V - 35V (using 11.1V LiPo)
- **Max current per channel:** 2A continuous
- **Logic supply:** 5V (from buck converter)
- **Logic levels:** 5V TTL

### **PCA9685 Servo Driver**
- **Supply voltage:** 5V - 6V (use regulated 5V)
- **Servo supply:** External (from same 5V rail)
- **I2C logic:** 5V tolerant
- **Frequency range:** 40 Hz - 1000 Hz (default 50 Hz for servos)

### **MPU-6050 IMU**
- **Supply voltage:** 3.3V or 5V (with internal regulator)
- **I2C logic:** 3.3V (internally pulled up)
- **Address lines:** AD0 pin for selecting 0x68 vs 0x69
- **Data rate:** 8 kHz internal, configurable output

### **MG90S Servo Motor**
- **Operating voltage:** 3.0V - 7.2V (use 5V regulated)
- **Speed (no load):** 0.1s/60°
- **Torque:** 2.5 kg·cm
- **Connector:** Standard 3-pin (signal, GND, +5V)

### **TT Motor (Chassis)**
- **Operating voltage:** 3V - 6V (via L298N)
- **Speed:** ~1000 RPM @ 5V unloaded
- **Torque:** ~0.5 kg·cm (mechanical advantage via chassis gearing)

---

## Known Issues & Workarounds

### **Issue 1: OpenCV Drawing Fails on Jetson**
**Problem:** `cv2.rectangle()`, `cv2.line()`, `cv2.putText()` silently fail (no error, no output)  
**Workaround:** Use numpy direct pixel manipulation instead  
**Files affected:** `app.py` lines 212-268 (`draw_line_direct()` function)  
**Status:** ✅ FIXED (using slice assignment)

### **Issue 2: Astra Pro Requires External USB Power**
**Problem:** Astra Pro draws 1-2A; Jetson USB can't supply that  
**Workaround:** Use externally powered USB 3.0 hub (≥2A capacity)  
**Status:** ⚠️ HUB NOT YET PURCHASED (critical blocker)

### **Issue 3: Camera Calibration**
**Problem:** Pinhole camera model uses approximate intrinsics  
**Workaround:** Use factory defaults (~5% error in 3D coordinates)  
**Better solution:** Run calibration with checkerboard pattern (not yet implemented)

---

## Assembly & Wiring Checklist

- [ ] Mount IMX219 camera to Jetson CSI connector
- [ ] Connect Astra Pro to external USB 3.0 hub
- [ ] Connect USB hub to Jetson via USB 3.0 port
- [ ] Mount XiaoR chassis to base frame
- [ ] Wire 4× TT motors to L298N outputs (OUT1-OUT4)
- [ ] Connect L298N GPIO pins to Jetson (control 6 pins + GND)
- [ ] Connect PCA9685 I2C (SDA, SCL, GND) to Jetson
- [ ] Mount MG90S servos to PCA9685 channels 0-1 (pan/tilt)
- [ ] Mount Swaytail gripper servo to PCA9685 channel 2
- [ ] Connect E-stop button in main 11.1V LiPo circuit
- [ ] Route LM2596 buck converter output (5V) to power rail
- [ ] Connect all grounds (star grounding at battery)
- [ ] Install MPU-6050 IMU on I2C bus (channel 0x68)
- [ ] Test GPIO output (`gpio readall`, `gpio mode`)
- [ ] Test I2C devices (`i2cdetect -y 1`, should see 0x40 and 0x68)
- [ ] Verify motor direction (spin up on safe surface)
- [ ] Calibrate servo center positions

---

## Power Budget

| Component | Voltage | Current | Power | Notes |
|-----------|---------|---------|-------|-------|
| **Jetson** | 5V | 1.5A | 7.5W | Idle with no load |
| **RGB Camera** | 5V | 0.2A | 1W | Streaming active |
| **Astra Depth** | 5V | 1.5A | 7.5W | Capturing @ 10 FPS |
| **L298N (idle)** | 5V | 0.1A | 0.5W | Logic only |
| **L298N (2× motors)** | 11.1V | 2.0A | 22.2W | Both motors @ half speed |
| **PCA9685 + 2 servos** | 5V | 0.5A | 2.5W | Idle position |
| **Gripper servo** | 5V | 1.0A | 5W | Under load (gripping) |
| **MPU-6050** | 3.3V | 0.01A | 0.03W | Sampling @ 100 Hz |
| **LED strip** | 5V | varies | ~2W | Per 10 LEDs |
| **E-Stop & wiring** | — | — | <0.1W | Negligible |
| **TOTAL (all active)** | — | **6.8A avg** | **49W** | Peak during gripper grip |

**Battery runtime:** 5200 mAh @ 6.8A avg = ~46 minutes continuous  
**Safe limit:** 30 minutes (for motor control margin)

---

## Calibration & Setup

### **1. Jetson JetPack Setup**
```bash
# Verify OS and dependencies
jetpack_release
nvpmodel -q  # Should show MAXN mode
jetson_clocks  # Enable high-performance mode
```

### **2. GPIO Access (L298N)**
```bash
# Install RPi.GPIO or Jetson.GPIO
pip install Jetson.GPIO

# Verify GPIO output
python3 << 'EOF'
import Jetson.GPIO as GPIO
GPIO.setmode(GPIO.BCM)
GPIO.setup(18, GPIO.OUT)
GPIO.output(18, GPIO.HIGH)
print("✓ GPIO 18 working")
GPIO.cleanup()
EOF
```

### **3. I2C Device Detection**
```bash
# Install i2c-tools
sudo apt-get install i2c-tools

# Scan I2C bus 1
i2cdetect -y 1

# Expected output (should show 0x40 and 0x68):
#      0  1  2  3  4  5  6  7  8  9  a  b  c  d  e  f
# 00:           -- -- -- -- -- -- -- -- -- -- -- -- --
# 10: -- -- -- -- -- -- -- -- -- -- -- -- -- -- -- --
# 20: -- -- -- -- -- -- -- -- -- -- -- -- -- -- -- --
# 30: -- -- -- -- -- -- -- -- -- -- -- -- -- -- -- --
# 40: 40 -- -- -- -- -- -- -- -- -- -- -- -- -- -- --
# 50: -- -- -- -- -- -- -- -- -- -- -- -- -- -- -- --
# 60: -- -- -- -- -- -- -- -- 68 -- -- -- -- -- -- --
```

### **4. Motor Direction Test**
```bash
# Run motor test (with chassis on blocks)
python3 -m bot.test_motors

# Expected: All 4 wheels spin forward, then backward
```

### **5. Servo Centering**
```bash
# Set all PCA9685 servos to center position (90°)
python3 << 'EOF'
from adafruit_pca9685 import PCA9685
import busio
i2c = busio.I2C(3, 2)  # Jetson I2C pins
pca = PCA9685(i2c)
pca.frequency = 50  # Standard servo frequency
for ch in range(3):
    pca.channels[ch].duty_cycle = 0.075  # Center: 1.5ms / 20ms
EOF
```

### **6. IMU Calibration**
```bash
# Read raw IMU values
python3 << 'EOF'
import smbus
bus = smbus.SMBus(1)  # I2C bus 1
addr = 0x68  # MPU-6050 address

# Read WHO_AM_I register (should return 0x68)
whoami = bus.read_byte_data(addr, 0x75)
print(f"MPU-6050 detected: {hex(whoami)}")

# TODO: Implement calibration routine (gyro bias, accel offset)
EOF
```

---

## Next Steps (Phases)

### **Phase A (Current - Vision & Inference)** ✅ COMPLETE
- [x] Dual camera capture (RGB + Depth)
- [x] Object detection (YOLO)
- [x] Vision inference (Claude Opus)
- [x] Grasp planning (Molmo2-ER)
- [x] Web UI live video and results

### **Phase B (Motor Control & Navigation)** 🟡 IN PROGRESS
- [ ] Motor driver integration (L298N GPIO control)
- [ ] Servo controller integration (PCA9685 I2C)
- [ ] Gripper control (close/open via servo)
- [ ] Drive toward detected object
- [ ] Obstacle avoidance (depth map)
- [ ] IMU feedback for heading correction

### **Phase C (Autonomous Navigation)** 📋 PLANNED
- [ ] Odometry system (dead reckoning)
- [ ] SLAM with depth camera
- [ ] Room mapping
- [ ] Multi-object pickup sequences
- [ ] Teleoperation interface
- [ ] Advanced gripper (force feedback)

---

## References & Datasheets

- **Jetson Orin Nano:** https://developer.nvidia.com/jetson-orin-nano
- **Astra Pro:** https://www.orbbec.com/products/sensors/astra-pro/
- **L298N:** https://components101.com/modules/l298n-motor-driver-module
- **PCA9685:** https://www.nxp.com/products/interface-and-connectivity/i2c-bus/ic-bus-to-parallel-io-expanders/16-channel-pwm-fm-plus-i2c-bus-led-controller:PCA9685
- **MPU-6050:** https://invensense.tdk.com/products/motion-tracking/6-axis/mpu-6050/
- **MG90S Servo:** https://www.towerpro.com.tw/product/mg90s-3/

---

## Vendor Information

All components sourced from Amazon (May 9-15, 2026):

| Vendor | Component | Order Date | Status |
|--------|-----------|-----------|--------|
| Amazon | Most components | May 9-14 | ✅ Delivered |
| Amazon | IMU (3×), E-stops, LEDs | May 15 | 🟡 Arriving May 16 |

---

**Status:** Hardware inventory complete. All critical path items on hand. Ready for Phase B motor integration.  
**Blockers:** External USB 3.0 hub needed for Astra Pro power (order before testing depth camera).  
**Estimated completion:** Phase B (motor control) by May 20, 2026.
