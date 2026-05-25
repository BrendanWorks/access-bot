# AccessBot Hardware Integration Guide

Complete guide for integrating all hardware components with the Jetson Orin Nano.

**Status:** Phase A/B hardware arriving May 16-17, 2026

---

## Table of Contents

1. [I2C Bus Configuration](#i2c-bus-configuration)
2. [Wiring Diagrams](#wiring-diagrams)
3. [IMU Integration (MPU-6050)](#imu-integration-mpu-6050)
4. [Servo Controller (PCA9685)](#servo-controller-pca9685)
5. [Motor Control (L298N)](#motor-control-l298n)
6. [Power Management](#power-management)
7. [Software Integration](#software-integration)
8. [Testing Procedures](#testing-procedures)

---

## I2C Bus Configuration

### I2C Devices on Jetson Orin Nano

**I2C-1 (Pins 3, 5)** — Primary sensor/actuator bus:
- `0x68` — IMU #1 (main bot orientation, GY-521)
- `0x69` — IMU #2 (gripper tilt, GY-521 with AD0=HIGH)
- `0x40` — Servo controller (PCA9685)

**I2C-4 (Pins 27, 28)** — Future expansion:
- Available for second servo controller or additional sensors

### Checking I2C Devices

```bash
# List all I2C buses
i2cdetect -l

# Scan I2C-1 for active devices
i2cdetect -y 1

# Expected output (when hardware connected):
# 40  --  --  --  --  --  --  --  --  --  --  --  --  --  --
# 68  69  --  --  --  --  --  --  --  --  --  --  --  --  --
```

### Enabling I2C (if not already enabled)

```bash
# On Jetson, I2C is usually enabled via JetPack
# If not working, check:

# 1. Verify I2C kernel module is loaded
lsmod | grep i2c

# 2. Check I2C pins are not in use by other drivers
grep -r "gpio3\|gpio5" /sys/kernel/config/

# 3. Verify Python can access I2C
python3 -c "import board; print(board.SCL, board.SDA)"
# Should print: SDA=board.GPIO3, SCL=board.GPIO5
```

---

## Wiring Diagrams

### Jetson Orin Nano I2C Pinout

```
Jetson Pin   GPIO      Function
────────────────────────────────
Pin 1        3.3V      Power (for sensors)
Pin 2        5V        Power (for PCA9685, servos)
Pin 3        GPIO3     I2C-1 SDA
Pin 4        GND       Ground
Pin 5        GPIO5     I2C-1 SCL
Pin 6        GND       Ground
```

**All I2C devices share the same SDA (Pin 3) and SCL (Pin 5) lines.**

### I2C Device Connections

#### Option A: Single I2C Chain (Recommended)

```
Jetson Orin Nano
├── Pin 3 (SDA) ──→ Common SDA line
├── Pin 5 (SCL) ──→ Common SCL line
├── Pin 1 (3.3V) ──→ Power for sensors
└── Pin 2 (5V) ──→ Power for servo motors

        ↓

Common SDA/SCL bus:
├─ IMU #1 (0x68) on GY-521 ──→ Address select: AD0=GND
├─ IMU #2 (0x69) on GY-521 ──→ Address select: AD0=3.3V
└─ PCA9685 (0x40) ──→ Address select: A5=A4=A3=A2=A1=A0=GND

Power distribution:
├─ 3.3V → Both GY-521 modules
├─ 5V → PCA9685
└─ GND → All devices (common ground)
```

#### Option B: With Separate Gripper I2C Bus

If using I2C-4 for gripper sensors:

```
I2C-1 (main bot):
├─ IMU #1 (0x68) — main orientation
└─ PCA9685 (0x40) — servo/motor control

I2C-4 (gripper):
├─ IMU #2 (0x69) — gripper tilt
└─ (future expansion)
```

---

## IMU Integration (MPU-6050)

### Hardware: GY-521 MPU-6050 Module

**Specifications:**
- I2C interface (400 kHz recommended)
- 6-axis: 3× accelerometer + 3× gyroscope
- Address: 0x68 (default), 0x69 (with AD0=HIGH)
- Supply: 3.3V or 5V tolerant
- Current: ~3.5 mA typical

### Wiring (GY-521)

```
GY-521 Module    →  Jetson Orin Nano
────────────────────────────────────
VCC              →  Pin 1 (3.3V)
GND              →  Pin 4 or 6 (GND)
SDA              →  Pin 3 (GPIO3, I2C-1 SDA)
SCL              →  Pin 5 (GPIO5, I2C-1 SCL)
AD0              →  GND (for 0x68) or 3.3V (for 0x69)
```

### Multiple IMU Setup

| Module | Purpose | I2C Address | AD0 Pin |
|--------|---------|-------------|---------|
| GY-521 #1 | Main bot orientation | 0x68 | GND |
| GY-521 #2 | Gripper tilt | 0x69 | 3.3V |
| GY-521 #3 | Base stability | 0x68 (Alt bus) | GND |

**Note:** Two devices can't have the same address on the same bus. Options:
- Put one on I2C-4 instead of I2C-1
- Use I2C multiplexer (TCA9548A)

### Software Usage

```python
from bot.imu import IMUCluster

# Create cluster
cluster = IMUCluster()
cluster.add_imu(0x68, name="main_imu")
cluster.add_imu(0x69, name="gripper_imu")
cluster.initialize_all()

# Read orientation
main_data = cluster.get_imu("main_imu").read()
pitch, roll = cluster.get_imu("main_imu").get_pitch_roll()

print(f"Bot tilt: pitch={pitch:.1f}°, roll={roll:.1f}°")
print(f"Acceleration: {main_data.acceleration}")
```

### Verification

```bash
# Check I2C address is visible
i2cdetect -y 1  # Should show 68 and 69

# Test Python import
python3 -c "from bot.imu import IMU; imu = IMU(0x68); imu.initialize(); print(imu.read())"
# Should output: IMUData(...) in mock mode or real data if hardware present
```

---

## Servo Controller (PCA9685)

### Hardware: Adafruit PCA9685 16-Channel PWM Driver

**Specifications:**
- I2C address: 0x40 (default, configurable)
- 16 PWM outputs (channels 0-15)
- Frequency: 24 Hz - 1.6 kHz (50 Hz for servos)
- Pulse resolution: 4096 steps per 20 ms
- Supply: 5V recommended for servo power

### Wiring

```
PCA9685          →  Jetson Orin Nano
─────────────────────────────────────
GND              →  Pin 4 or 6 (GND)
SCL              →  Pin 5 (GPIO5, I2C-1 SCL)
SDA              →  Pin 3 (GPIO3, I2C-1 SDA)
VCC (logic)      →  Pin 2 (5V)
V+ (motor power) →  External 5-6V power supply
```

### Channel Assignments

| Channel | Device | Function | Min (µs) | Center (µs) | Max (µs) |
|---------|--------|----------|----------|-------------|----------|
| 0 | Gripper | Open/close | 1000 | 1500 | 2000 |
| 1 | Wrist | Rotate | 1000 | 1500 | 2000 |
| 2 | Wrist | Tilt | 1000 | 1500 | 2000 |
| 3 | Shoulder | Rotate | 1000 | 1500 | 2000 |
| 4-15 | — | Reserved | — | — | — |

### Software Usage

```python
from bot.servo_controller import ServoController, ServoConfig

# Create controller
controller = ServoController(address=0x40)
controller.initialize(frequency=50)

# Add servos
controller.add_servo(ServoConfig(
    channel=0,
    name="gripper_open",
    min_pulse_us=1000,
    center_pulse_us=1500,
    max_pulse_us=2000
))

# Move servo to angle (0-180°)
controller.move_to_angle(0, angle=90)  # Center position

# Or move by name
controller.move_by_name("gripper_open", 180)  # Fully open

# Direct pulse control (for continuous rotation or precise PWM)
controller.set_pulse(channel=0, pulse_us=1800)
```

### Verification

```bash
# Check I2C address
i2cdetect -y 1  # Should show 40

# Test Python import
python3 -c "from bot.servo_controller import ServoController; sc = ServoController(); sc.initialize(); print('OK')"
```

---

## Motor Control (L298N)

### Hardware: L298N Motor Driver Module

**Specifications:**
- 2-channel motor control (4× TT motors = 2 pairs)
- Supply: 5-35V (use 6V for TT motors)
- Logic: 5V or 3.3V logic tolerant
- Current: Up to 2A per channel

### Wiring

```
L298N Module     →  Jetson Orin Nano / Power
──────────────────────────────────────────────
GND              →  Common ground
+5V              →  5V logic power (pin 2)
IN1              →  Motor control GPIO (TBD)
IN2              →  Motor control GPIO (TBD)
IN3              →  Motor control GPIO (TBD)
IN4              →  Motor control GPIO (TBD)
OUT1, OUT2       →  Motor #1 (left pair TT motors)
OUT3, OUT4       →  Motor #2 (right pair TT motors)

Power supply:
GND              →  -6V (return)
+6V              →  +6V through USB hub or external supply
```

### GPIO Pin Assignment (TBD - Update When Finalized)

```
TBD - Pending finalized GPIO pinout documentation
```

### Software Usage

```python
from bot.motors import MotorController

# Create controller
motors = MotorController()
motors.initialize()

# Move forward at half speed
motors.set_speed("left", 0.5)
motors.set_speed("right", 0.5)

# Stop all motors
motors.stop()
```

---

## Power Management

### Power Budget

| Component | Voltage | Max Current | Source |
|-----------|---------|-------------|--------|
| Jetson Orin Nano | 5V | 5A | USB-C or barrel jack |
| 3× GY-521 IMU | 3.3V | 10 mA | Jetson 3.3V rail |
| PCA9685 logic | 5V | 50 mA | Jetson 5V rail |
| PCA9685 servos | 5-6V | 3A per servo (2A continuous) | External supply |
| 4× TT motors | 6V | 0.5A per motor | External supply |
| Lights/LEDs | 5V | 500 mA | Jetson 5V or external |

**Total system current:** ~10-15A at 6V (depending on activity)

### Recommended Power Distribution

1. **Main Jetson Power:** USB-C PD (5V/3A minimum)
2. **Motor/Servo Power:** External 6V supply (2500 mAh battery or power bank)
3. **All grounds connected together** (Jetson ↔ external supply)

---

## Software Integration

### Installation

```bash
# 1. Install Python hardware libraries
source ~/porch-patrol/.venv/bin/activate
pip install adafruit-circuitpython-mpu6050 adafruit-circuitpython-pca9685

# 2. Verify imports work
python3 -c "from bot.imu import IMU; from bot.servo_controller import ServoController; print('OK')"

# 3. Run hardware detection
python3 bot/imu.py         # Tests IMU driver
python3 bot/servo_controller.py  # Tests servo driver
```

### Example: Full Hardware Integration

```python
from bot.imu import IMUCluster
from bot.servo_controller import ServoController, ServoConfig

# Initialize IMUs
imu_cluster = IMUCluster()
imu_cluster.add_imu(0x68, name="main_imu")
imu_cluster.add_imu(0x69, name="gripper_imu")
imu_cluster.initialize_all()

# Initialize servo controller
servo_ctrl = ServoController()
servo_ctrl.initialize()

servo_ctrl.add_servo(ServoConfig(
    channel=0,
    name="gripper",
    min_pulse_us=1000,
    center_pulse_us=1500,
    max_pulse_us=2000
))

# Main control loop
while True:
    # Read sensor data
    main_imu = imu_cluster.get_imu("main_imu").read()
    pitch, roll = imu_cluster.get_imu("main_imu").get_pitch_roll()

    print(f"Bot tilt: {pitch:.1f}°/{roll:.1f}°")
    print(f"Accel: {main_imu.acceleration}")

    # Control gripper based on tilt
    if abs(pitch) > 5:
        print("Bot tilted! Adjusting gripper...")
        servo_ctrl.move_to_angle(0, angle=90)  # Center grip

    time.sleep(0.1)
```

---

## Testing Procedures

### Pre-Hardware Checklist (Before May 16)

- [ ] All code syntax verified (`python3 -m py_compile bot/imu.py bot/servo_controller.py`)
- [ ] Mock mode tested and working
- [ ] Jetson I2C bus enabled and verified
- [ ] 3.3V and 5V power rails tested with multimeter

### Post-Hardware Checklist (After May 16)

1. **IMU Testing**
   ```bash
   # Connect one GY-521 to I2C-1
   i2cdetect -y 1  # Should show 68
   
   # Run IMU test
   python3 bot/imu.py
   
   # Expected output: real acceleration/gyro data (not all mock values)
   ```

2. **Servo Controller Testing**
   ```bash
   # Connect PCA9685
   i2cdetect -y 1  # Should show 40
   
   # Run servo test
   python3 bot/servo_controller.py
   
   # Connect servo to channel 0, verify movement at 0°, 90°, 180°
   ```

3. **Full Hardware Test**
   ```bash
   # Run integrated test script (to be created)
   python3 bot/test_hardware_integration.py
   
   # Should report:
   # - All I2C devices detected
   # - IMUs reporting realistic data
   # - Servos responding to angle commands
   # - Power consumption within limits
   ```

### Troubleshooting

#### I2C Not Detected

```bash
# Check if I2C kernel module is loaded
lsmod | grep i2c_

# Check pin usage
cat /sys/kernel/debug/gpio | grep -E "gpio[35]"

# Force I2C enable (if needed)
sudo modprobe i2c_tegra
```

#### IMU Not Responding

```bash
# Check voltage with multimeter (should be 3.3V on VCC)
# Check I2C communication
i2cget -y 1 0x68 0x75  # Should return 0x68 (who am I register)

# Test Python library
python3 -m adafruit_circuitpython_mpu6050
```

#### Servo Not Moving

```bash
# Check voltage on PCA9685 V+ (should be 5-6V)
# Check servo control signal with oscilloscope or PWM checker
# Verify channel configured correctly and pulse width in range

# Test with direct pulse
python3 -c "from bot.servo_controller import ServoController; \
            sc = ServoController(); \
            sc.initialize(); \
            sc.set_pulse(0, 1500)"  # Should move servo to center
```

---

## Next Steps

- [ ] **May 16:** Hardware arrives (IMU modules, PCA9685, E-stop buttons)
- [ ] **May 17:** Assemble and test all I2C devices
- [ ] **May 18:** Integrate with main `bot/main.py` control loop
- [ ] **May 19:** Test gripper movement and orientation tracking
- [ ] **May 20:** Full system integration and calibration

---

## References

- [MPU-6050 Datasheet](https://invensense.tdk.com/wp-content/uploads/2015/02/MPU-6000-Datasheet1.pdf)
- [Adafruit PCA9685 Guide](https://learn.adafruit.com/16-channel-pwm-servo-driver?view=all)
- [Jetson I2C Documentation](https://docs.nvidia.com/jetson/archives/jetson-orin-nano-devkit/reference/useful-tools-and-commands.html#i2c-bus)
- [Servo Pulse Width Reference](https://www.electronicshub.org/servo-motor-interfacing-with-raspberry-pi/)
