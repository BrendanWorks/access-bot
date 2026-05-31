# AccessBot Assembly & Bringup Guide

**Target**: Assemble AccessBot hardware and bring up the control stack on Jetson Orin Nano. This guide prevents 2+ hours of "which wire goes where" confusion.

**Estimated Time**: 45 minutes (assembly + wiring + basic tests)

---

## Hardware Checklist

Before starting, verify you have:

### Jetson & Core
- [ ] Jetson Orin Nano (4GB) with heatsink
- [ ] 5V/4A USB-C power supply
- [ ] microSD card (64GB+ recommended)
- [ ] HDMI monitor (for initial setup)
- [ ] USB keyboard + mouse

### Motors & Drive
- [ ] 4× 120RPM yellow 3-6V DC motors
- [ ] L298N motor driver (2 channels, 4-motor capable)
- [ ] Motor mounting hardware (bracket + bolts)
- [ ] Breadboard + jumper wires (for motor testing)

### Servos & Gripper
- [ ] 2× MG996R servo (pan + gripper, 5-6V)
- [ ] PCA9685 16-channel PWM driver (I2C)
- [ ] Servo connectors (3-pin, male/female)
- [ ] 5V BEC (Battery Elimination Circuit) or voltage regulator

### Communication
- [ ] Arduino Uno or compatible (optional, for motor control via UART)
- [ ] USB-to-TTL UART module (5V, CH340 or FT232RL)
- [ ] Micro-USB cable for Arduino programming

### Sensors
- [ ] Astra Pro depth camera (USB)
- [ ] AprilTag (printed, 36h11, ~10cm square, high contrast)

### Wiring & Power
- [ ] Jumper wires (22AWG, male/female, breadboard compatible)
- [ ] Servo power distribution rail (or breadboard section dedicated to 5V)
- [ ] Motor power cable (14AWG or thicker)
- [ ] 4-6S LiPo battery (14.8-22.2V) OR 6× AA battery holder (9V)
- [ ] XT60 connector (battery side) → Barrel jack (motor driver side)
- [ ] Inline 20A fuse + holder (safety)
- [ ] Thermal heatshrink or electrical tape

### Tools
- [ ] Soldering iron + solder (for XT60 connections)
- [ ] Wire stripper
- [ ] Crimper (for servo connector pins, optional but recommended)
- [ ] Multimeter (for continuity checks)
- [ ] Small Phillips & hex key screwdrivers

---

## Jetson GPIO Pinout

Jetson Orin Nano uses Broadcom (BCM) pin numbering. Here's the wiring diagram:

### I2C (PCA9685 servos)
```
Jetson Pin 3 (GPIO2/SDA) → PCA9685 SDA
Jetson Pin 5 (GPIO3/SCL) → PCA9685 SCL
Jetson GND               → PCA9685 GND
Jetson 3V3               → PCA9685 VCC (I2C logic, NOT servo power)
```

**Note**: PCA9685 servo power comes from separate 5V BEC, NOT from Jetson 3V3.

### UART (Arduino motor control - optional)
```
Jetson Pin 8 (GPIO14/TXD) → Arduino RX (via 1kΩ resistor for level shift 3.3V→5V)
Jetson Pin 10 (GPIO15/RXD) ← Arduino TX (via 1kΩ resistor for level shift 5V→3.3V)
Jetson GND                 → Arduino GND (common ground CRITICAL)
```

**Note**: Jetson is 3.3V, Arduino is 5V. Use voltage dividers or a logic level shifter on RX line.

### Motor Driver (L298N)
```
Jetson GPIO17 (Pin 11)  → L298N IN1 (left motor forward)
Jetson GPIO27 (Pin 13)  → L298N IN2 (left motor backward)
Jetson GPIO22 (Pin 15)  → L298N IN3 (right motor forward)
Jetson GPIO23 (Pin 16)  → L298N IN4 (right motor backward)
Jetson GND              → L298N GND (common ground CRITICAL)
```

**Motor Control Mode**: PWM on control pins for speed, digital logic for direction.

### Depth Camera
```
Jetson USB 3.0 Port 1 → Astra Pro USB (white connector)
Jetson GND            → Astra Pro GND (for stable image capture)
```

### Power Distribution
```
Battery+ (XT60 male) → Fuse (20A) → L298N +12V (or +5V depending on motor voltage)
Battery GND          → L298N GND (CRITICAL: all components share ground)
L298N OUT1/OUT2      → Left motor (yellow)
L298N OUT3/OUT4      → Right motor (yellow)
5V BEC +5V           → PCA9685 VCC (servo power rail)
5V BEC GND           → PCA9685 GND (common with battery GND)
Jetson USB-C +5V     → PCA9685 GND only (isolated power domain, no backfeed)
```

---

## PCA9685 Channel Assignments

PCA9685 has 16 PWM channels. Channel numbering is 0-15 in software.

### Servo Mapping
| Channel | Function | Servo | PWM Range | Notes |
|---------|----------|-------|-----------|-------|
| 0 | Pan (horizontal) | MG996R | 1.0-2.0ms | ±90° rotation |
| 1 | Gripper (open/close) | MG996R | 0.9-2.1ms | 0°=open, 180°=close |
| 2-15 | *Reserved* | - | - | Unused |

### Servo Connector Pinout
```
MG996R connector (standard):
  [1] Red   → 5V (from BEC)
  [2] Brown → GND
  [3] Orange → PWM signal (from PCA9685 channel)
```

### Typical PWM Angles (MG996R)
```
Channel 0 (Pan):
  90° left  → 1.0ms
  0° center → 1.5ms
  90° right → 2.0ms

Channel 1 (Gripper):
  0° (open)   → 0.9ms
  90° (mid)   → 1.5ms
  180° (close)→ 2.1ms
```

---

## Cable & Connector Specs

### Servo Connectors
- **Type**: JR (3-pin, 2.54mm pitch) — standard for RC servos
- **Pin Order**: Signal (yellow/orange) | Ground (black/brown) | Power (red)
- **Soldering**: Tin both servo leads and connectors, solder with iron, apply heatshrink

### Motor Connectors
- **Type**: XT30 or bullet connectors (3.5mm), or direct solder
- **Power Cable**: 14AWG or thicker for high-current (motors + BEC total ~10A peak)
- **Battery Connector**: XT60 (standard LiPo, rated 60A continuous)

### I2C Cable (PCA9685)
- **Type**: Any 22AWG wire pair, ~10cm
- **Distance**: Keep <30cm (I2C degrades with cable length)
- **Termination**: 4.7kΩ pull-up resistors on SDA and SCL (often on PCA9685 board already)

### UART Cable (Jetson ↔ Arduino)
- **Type**: 22AWG, 3 wires (TX, RX, GND)
- **Length**: <1m recommended
- **Voltage Shift**: 1kΩ resistors on both TX and RX lines (Jetson 3.3V, Arduino 5V)

---

## Step-by-Step Assembly

### Step 1: Mechanical Assembly (No Power)

1. **Mount Jetson on chassis**
   - Use spacers to prevent short circuits
   - Leave USB ports accessible
   - Mount with heatsink facing upward (airflow)

2. **Mount motor driver (L298N)**
   - Place on breadboard or secure with double-sided tape
   - Ensure no metal contacts touch chassis (electrical isolation)

3. **Mount PCA9685**
   - Solder I2C pull-up resistors (4.7kΩ each on SDA/SCL) if not on board
   - Secure to breadboard or small prototype board
   - Keep I2C wires short (<30cm) and parallel

4. **Mount motors**
   - Bolt motors to chassis corners (4× yellow motors)
   - Connect motor shafts to wheels/tracks
   - Ensure all 4 motors rotate freely (no binding)

5. **Mount servos**
   - Pan servo: horizontal axis above gripper, mounted to servo bracket
   - Gripper servo: vertical axis, direct-drive to gripper mechanism
   - Secure with servo horns and bolts (not too tight, allow slight play)

---

### Step 2: Battery & Power Distribution

1. **Connect battery to motor driver**
   ```
   Battery XT60+ → 20A Fuse → L298N +Vin
   Battery XT60- → L298N GND
   ```
   - **CRITICAL**: Insert fuse BEFORE applying power (protection against shorts)
   - **CRITICAL**: Verify polarity with multimeter before power-on
   - Voltage: 12V (2S LiPo) or 9V (6× AA) for motors; more is fine (up to 35V for L298N)

2. **Connect 5V BEC to servo rail**
   ```
   5V BEC +5V → PCA9685 VCC, servo power rail
   5V BEC GND → PCA9685 GND, servo GND, battery GND (common ground)
   ```
   - Verify BEC output is exactly 5V (multimeter)
   - Connect GND FIRST, then power (reverse order when disconnecting)

3. **Connect Jetson power**
   ```
   Jetson USB-C → 5V/4A power supply (separate from battery!)
   Jetson GND → PCA9685 GND, L298N GND (common ground across all systems)
   ```
   - **CRITICAL**: Use separate USB-C power supply for Jetson (don't draw from BEC or battery)
   - Jetson draws ~5A steady, would overload 5V BEC meant for servos

4. **Test continuity**
   - Multimeter: battery+ to L298N +Vin (should be ~0Ω, fused)
   - Multimeter: battery- to all GND points (should be ~0Ω)
   - Multimeter: 5V BEC output to all servo power lines (should be ~0Ω)

---

### Step 3: Motor Control Wiring

1. **L298N → Jetson GPIO**
   ```
   L298N IN1 → Jetson GPIO17 (Pin 11)
   L298N IN2 → Jetson GPIO27 (Pin 13)
   L298N IN3 → Jetson GPIO22 (Pin 15)
   L298N IN4 → Jetson GPIO23 (Pin 16)
   L298N GND → Jetson GND (common ground)
   ```

2. **L298N → Motors**
   ```
   L298N OUT1, OUT2 → Left motor (14AWG or thicker)
   L298N OUT3, OUT4 → Right motor (14AWG or thicker)
   ```
   - Use crimp connectors or solder connections (no breadboard for motor power)
   - Cable routing: keep away from servo signal lines to avoid EMI

3. **Test motor continuity**
   - Multimeter (resistance mode): L298N OUT1 to motor red/black should be ~0Ω when connected
   - No continuity yet from OUT to GND (motors are DC, not shorted)

---

### Step 4: Servo Wiring

1. **PCA9685 I2C → Jetson**
   ```
   PCA9685 SDA → Jetson Pin 3 (GPIO2)
   PCA9685 SCL → Jetson Pin 5 (GPIO3)
   PCA9685 GND → Jetson GND
   ```
   - Keep I2C wires together, <30cm total length
   - No resistors needed if PCA9685 board already has 4.7kΩ pull-ups

2. **PCA9685 Servo Channels**
   ```
   PCA9685 Channel 0 (pin 0 PWM) → Pan servo signal (orange)
   PCA9685 Channel 1 (pin 1 PWM) → Gripper servo signal (orange)
   ```
   - Solder servo connectors or use pin headers
   - GND and +5V daisy-chain across all servo connectors on power rail

3. **Servo Power**
   ```
   5V BEC +5V → All servo red wires (via distribution rail)
   5V BEC GND → All servo brown wires (via distribution rail)
   ```
   - Use a small breadboard section as power rail if needed
   - Solder for high current or use breadboard with thick wire

4. **Test servo continuity**
   - Multimeter: servo signal pin (orange) to PCA9685 channel (should be ~0Ω when soldered)
   - Multimeter: servo power (red/brown) to BEC output (should be ~0Ω)

---

### Step 5: Depth Camera & Jetson USB

1. **Astra Pro → Jetson USB**
   ```
   Astra Pro USB (white 4-pin) → Jetson USB 3.0 Port 1
   ```
   - USB 3.0 provides enough bandwidth for RGB (30fps) + depth (30fps)
   - Camera draws <500mA

2. **Test USB detection**
   ```bash
   lsusb | grep Orbbec
   # Should show: Orbbec Technology Co., Ltd. Astra Pro Depth Camera
   ```

---

### Step 6: Safety Checks (Before Power-On)

**🛑 DO NOT power the system yet.** Follow this checklist:

- [ ] **Verify all GND connections are soldered or bridged**
  - Multimeter (continuity mode): Battery GND, Jetson GND, L298N GND, PCA9685 GND should all beep together
  - If not connected: motors will run unpredictably or servos won't respond

- [ ] **Verify battery polarity**
  - Multimeter (DC V mode): XT60 female connector should read +12V (red probe on +, black on -)
  - If reversed: fuse will blow immediately (it's the only protection)

- [ ] **Verify 5V BEC output**
  - Multimeter (DC V mode): BEC output should be exactly 5.0V ±0.2V
  - If <4.8V or >5.2V: servo signal may be unstable, adjust BEC or check battery voltage

- [ ] **Verify no shorts on motor power**
  - Multimeter (resistance mode, probes on battery leads with battery disconnected): should be >1kΩ (not shorted)
  - If <100Ω: trace the short before powering (usually reversed motor connector)

- [ ] **Verify no shorts on servo power**
  - Multimeter (resistance mode): 5V BEC output to GND should be >1kΩ (not shorted)
  - If <100Ω: find the short in servo connectors (check polarity)

- [ ] **Verify motor connectors are secure**
  - Wiggle each motor connector: should not budge
  - If loose: solder or crimp properly before power-on

- [ ] **Verify servo connectors are secure**
  - Wiggle each servo connector: should not budge
  - If loose: re-solder or use crimp connectors

---

## Testing & Bringup

### Test 1: Power-On with Battery (No Jetson Yet)

1. **Connect battery to motor driver (via fuse)**
   - LED on L298N should light up
   - No smoke, no burning smell
   - If fuse blows: stop, find short, replace fuse, try again

2. **With battery still connected, test servos manually**
   - **Gripper servo first**: Connect signal wire from any GPIO pin to servo (to test power)
   - Use a 1.5ms PWM signal (center position, no movement)
   - Servo should not twitch (center position is safest)
   - If servo twitches wildly: check GND connection or servo power polarity

3. **Disconnect battery**

---

### Test 2: Jetson Bringup

1. **Connect Jetson USB-C power (only)**
   - Jetson should boot, showing NVIDIA logo on HDMI
   - Wait ~2 minutes for first boot (expands filesystem)

2. **SSH or connect terminal**
   ```bash
   ssh jetson@192.168.x.x  # or use HDMI + USB keyboard
   ```

3. **Test I2C (PCA9685 detection)**
   ```bash
   sudo apt install i2c-tools
   sudo i2cdetect -y 1
   # Should show: 40 (0x40 is PCA9685 default address)
   ```

4. **If no PCA9685 detected:**
   - Check Jetson pins 3 & 5 for voltage (should be 3.3V on both)
   - Check PCA9685 SDA/SCL wires for continuity (multimeter)
   - Check 4.7kΩ pull-up resistors are installed

---

### Test 3: Motor Driver Test

1. **Connect battery to motor driver (with fuse)**

2. **From Jetson, test GPIO pins**
   ```bash
   python3 << 'EOF'
   import Jetson.GPIO as GPIO
   import time
   
   GPIO.setmode(GPIO.BCM)
   GPIO.setup(17, GPIO.OUT)  # IN1
   
   # Pulse motor for 0.2 seconds
   GPIO.output(17, GPIO.HIGH)
   time.sleep(0.2)
   GPIO.output(17, GPIO.LOW)
   
   GPIO.cleanup()
   print("✓ Motor pulse sent (left motor should have twitched)")
   EOF
   ```

3. **Verify motor twitches**
   - If motor doesn't move: check L298N power, check GPIO output
   - If motor spins continuously: check IN2 pin (should be LOW for forward-only)

4. **Test all 4 motors individually**
   - GPIO17 (IN1) → left motor forward
   - GPIO27 (IN2) → left motor backward
   - GPIO22 (IN3) → right motor forward
   - GPIO23 (IN4) → right motor backward

---

### Test 3b: Arduino Motor Controller (Serial UART)

**Overview**: Motor control via Arduino Mega2560 over USB serial (instead of GPIO). This is the current production setup.

1. **Upload firmware to Arduino Mega2560**
   - See `FIRMWARE.md` for complete upload instructions
   - Firmware: `bot/m2_motor_controller/m2_motor_servo_controller/m2_motor_servo_controller.ino`
   - IDE: Arduino IDE 2.x
   - Board: Arduino Mega 2560
   - Speed: 9600 baud

2. **Connect Arduino to Jetson via USB**
   ```bash
   # Identify serial port
   ls -la /dev/ttyACM* /dev/ttyUSB*
   # Should show: /dev/ttyACM0 or /dev/ttyUSB0
   
   # Verify Arduino appears
   dmesg | tail -5
   # Should show: "Arduino Mega 2560" or "USB to UART"
   ```

3. **Test serial communication**
   ```bash
   python3 << 'EOF'
   import serial
   import time
   
   # Try both common ports
   for port in ['/dev/ttyACM0', '/dev/ttyACM1', '/dev/ttyUSB0']:
       try:
           ser = serial.Serial(port, 9600, timeout=1)
           time.sleep(1)
           
           # Send PING command
           ser.write(b'PING\n')
           response = ser.readline().decode().strip()
           
           if response == 'PONG':
               print(f"✓ Arduino detected on {port}")
               ser.close()
               break
           ser.close()
       except:
           pass
   else:
       print("❌ Arduino not detected on any port")
   EOF
   ```

4. **Test motor command via serial**
   ```bash
   python3 << 'EOF'
   import serial
   import time
   
   ser = serial.Serial('/dev/ttyACM0', 9600, timeout=2)
   time.sleep(1)
   
   # Send move_forward command
   ser.write(b'move_forward_normal\n')
   response = ser.readline().decode().strip()
   print(f"Response: {response}")  # Should print: OK
   
   time.sleep(1)
   ser.write(b'stop\n')
   response = ser.readline().decode().strip()
   print(f"Response: {response}")  # Should print: OK
   
   ser.close()
   EOF
   ```

5. **If Arduino not detected:**
   - Check USB cable (try different USB port on Jetson)
   - Verify Arduino IDE upload succeeded (no errors in output)
   - Try: `python3 -c "import serial.tools.list_ports; print(list(serial.tools.list_ports.comports()))"` to list all ports
   - Check device permissions: `ls -la /dev/ttyACM*` (should be readable by user)

---

### ⚠️ CRITICAL: Serial Port Configuration

**Both Flask apps MUST use the same serial port:**

- **app.py** (line 114): `MotorController(port="/dev/ttyACM0", ...)`
- **control_ui.py** (line 39): `MotorController(port="/dev/ttyACM0", ...)`

If ports differ, one app will be in "simulated" mode and won't control motors.

**To verify correct port on Jetson:**
```bash
# Check what port Arduino appears on
ls -la /dev/ttyACM*

# Update both files if needed
sed -i 's|/dev/ttyACM1|/dev/ttyACM0|g' ~/porch-patrol/app.py
sed -i 's|/dev/ttyACM1|/dev/ttyACM0|g' ~/porch-patrol/control_ui.py

# Restart Flask apps
pkill -f "python3 app.py"
pkill -f "python3 control_ui.py"
cd ~/porch-patrol && python3 app.py &
cd ~/porch-patrol && python3 control_ui.py &
```

---

### Test 4: Servo Test (Gripper First!)

1. **From Jetson, test PCA9685 I2C**
   ```bash
   python3 << 'EOF'
   from board import SCL, SDA
   import busio
   from adafruit_pca9685 import PCA9685
   
   i2c = busio.I2C(SCL, SDA)
   pca = PCA9685(i2c)
   
   # Test gripper servo (channel 1) at center position (1.5ms → ~380 out of 4096)
   pca.channels[1].duty_cycle = int(380 / 4096 * 65535)
   print("✓ Gripper servo set to center (safe position)")
   
   time.sleep(1)
   pca.channels[1].duty_cycle = 0  # Release
   EOF
   ```

2. **Verify gripper servo responds**
   - Should center (no grip or push)
   - If servo buzzes: power may be unstable, check BEC voltage and servo connections

3. **Test pan servo (channel 0)**
   - Set to 1.5ms (center) first, verify movement
   - Then test 1.0ms (left) and 2.0ms (right)

---

### Test 5: Depth Camera Test

1. **Verify USB detection**
   ```bash
   lsusb | grep Orbbec
   ```

2. **Test depth capture**
   ```bash
   python3 << 'EOF'
   from bot.depth_camera_orbbecsdk import DepthCamera
   
   cam = DepthCamera()
   frame = cam.capture_depth()
   if frame:
       print(f"✓ Depth frame captured: {frame.depth_map.shape}")
       print(f"  Center depth: {frame.depth_map[360, 640]}mm")
   else:
       print("❌ Depth frame failed")
   EOF
   ```

3. **If depth capture fails:**
   - Check USB cable (try different USB 3.0 port)
   - Check camera is plugged in securely
   - Check lighting (camera needs visible light to work)

---

## Safety Reminders

### Before Every Power-On
1. ✅ Check GND continuity (multimeter)
2. ✅ Verify battery polarity
3. ✅ Verify no wet components (liquids short servos)
4. ✅ Ensure gripper servo is set to OPEN before testing (won't grip anything accidentally)

### During Operation
1. 🛑 Never touch gripper when powered (can pinch)
2. 🛑 Keep hands away from spinning wheels (even low speeds can catch)
3. 🛑 Always keep battery XT60 connector in reach (for emergency disconnect)
4. 🛑 Stop immediately if motors draw too much current (battery gets hot, fuse should blow)

### Battery Safety
1. ✅ Use proper LiPo charger (XT60 compatible)
2. ✅ Never discharge LiPo below 3V per cell (2S LiPo → 6V minimum)
3. ✅ Charge in fireproof bag (in case of thermal runaway)
4. ✅ Never leave battery unattended while charging

---

## Troubleshooting Quick Reference

| Symptom | Likely Cause | Fix |
|---------|--------------|-----|
| Fuse blows immediately | Reversed motor/servo connector | Check polarity with multimeter |
| Motors don't spin | GPIO pin not outputting | Check `GPIO.output()` command |
| Motors spin but erratic | L298N GND not connected to Jetson GND | Solder GND bridge between L298N and Jetson |
| Servo buzzes/vibrates | Servo power unstable | Check BEC voltage (should be 5.0V) |
| Servo doesn't respond | I2C not working | Run `i2cdetect -y 1`, look for 0x40 |
| Depth camera not detected | USB cable loose | Try different USB 3.0 port, reseat cable |
| Gripper won't close | Servo signal inverted | Check channel PWM range (0.9-2.1ms) |
| Web UI shows "simulated" motor status | Arduino on wrong serial port | Check `ls -la /dev/ttyACM*`, update port in app.py & control_ui.py |
| Motor commands return OK but nothing happens | Arduino serial port misconfigured in Flask apps | Verify Arduino is on `/dev/ttyACM0`, update both Python files (see Test 3b) |
| Arduino not detected (No READY message) | Serial handshake timing issue | Harmless warning; motor control still works if endpoint returns OK |

---

## Checksum Before Autonomous Testing

Once all hardware tests pass, run the autonomous mock test:

```bash
python3 scripts/test_autonomy_mock.py
```

Expected output: `✓ SEQUENCE COMPLETED SUCCESSFULLY`

If mock test fails: review the verbose output to identify which state is failing, then re-check that state's hardware.

---

**Assembly complete!** Robot is now ready for autonomous retrieval testing. Good luck! 🤖

