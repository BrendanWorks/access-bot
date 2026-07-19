# Hardware Assembly Guide

Memorial Day weekend build target: **3 days**, with retired ME/EE engineer.

## Bill of Materials

See [PORCH_PATROL_PLAN.md](../PORCH_PATROL_PLAN.md#hardware-bom-locked).

## Tools Required

- Soldering iron + lead-free solder
- Heat shrink tubing + lighter
- Wire strippers, crimpers
- Phillips + hex screwdrivers (M3)
- Multimeter
- Hot glue or double-sided tape (for non-structural mounting)
- Zip ties

## Assembly Order

### Day 1 — Mechanical + Power

1. **Chassis assembly** (Yahboom 4WD)
   - Follow Yahboom's instructions for motor mounting
   - Wire all four motors in **parallel pairs** (left front + left rear together; same for right)
   - Do NOT skip motor noise suppression caps if they came in the kit
2. **Mount the Jetson Orin Nano** on the upper deck of the chassis using M3 standoffs
   - Allow ~1 cm clearance for fan airflow
3. **Mount the L298N motor driver**
   - Wire motor power: chassis battery (+) → L298N VCC, GND → L298N GND
   - Wire motor outputs: OUT1/OUT2 → left motor pair; OUT3/OUT4 → right motor pair
4. **Power distribution**
   - 3S LiPo (11.1V) → main bus
   - Bus → L298N motor power (VCC pin, NOT logic VCC)
   - Bus → Pololu D24V60F5 → 5V/6A → Jetson barrel jack
   - Verify with multimeter: ~5.0V at Jetson input under load
5. **Emergency stop button**
   - Wire as normally-closed between the LiPo and the L298N motor power input
   - Pressing it cuts motor power immediately while leaving Jetson alive

> ⚠️ **Test the e-stop before continuing.** It must kill motor power.

### Day 2 — Electronics + Sensors

6. **Wire the L298N control pins to Jetson 40-pin header**
   | Function | Jetson Pin (BOARD) |
   |----------|--------------------|
   | Left PWM (ENA) | 32 |
   | Left IN1 | 29 |
   | Left IN2 | 31 |
   | Right PWM (ENB) | 33 |
   | Right IN3 | 18 |
   | Right IN4 | 22 |
   | GND (any) | 6, 9, 14, 20, 25, 30, 34, 39 |

7. **PCA9685 servo driver**
   - VCC → Jetson 3.3V (pin 1)
   - GND → Jetson GND
   - SDA → pin 3
   - SCL → pin 5
   - V+ (servo power) → 5V from a separate buck or directly from regulator
   - Connect pan servo to channel 0, tilt servo to channel 1

8. **Mount pan-tilt assembly + camera**
   - Affix pan-tilt to top-front of chassis with hot glue or screws
   - Mount Arducam IMX219 to the tilt platform
   - **Use the 22-pin → 15-pin CSI ribbon cable** (Orin Nano uses 22-pin) — stock IMX219 cable is wrong
   - Run camera ribbon cable through the chassis to Jetson CAM0

9. **WS2812B LED strip**
   - Cut to ~30 LEDs (forward-facing strobe)
   - Data → Jetson SPI MOSI (pin 19)
   - VCC → 5V regulator output
   - GND → common GND
   - Mount strip facing forward, near the camera

10. **USB speaker + USB hub**
    - Plug powered USB hub into Jetson
    - Speaker into hub
    - Test boot the Jetson and verify it sees both

### Day 3 — Software + Integration

11. **Flash Jetson with JetPack 6.x** (if not pre-flashed)
    - See [JETSON_SETUP.md](JETSON_SETUP.md)
12. **Run setup script**: `bash scripts/setup_jetson.sh`
13. **Smoke-test each subsystem in order**:
    - `make bot-test-camera`
    - `make bot-test-servos`
    - `make bot-test-lights`
    - `make bot-test-audio`
    - `make bot-test-motors` (chassis on blocks!)
14. **End-to-end test with Modal**
    - Set `PORCH_ENDPOINT_URL` env var
    - `make bot-test-e2e`
15. **First porch test**
    - Place bot near package
    - Stage delivery / pickup / theft scenarios
    - Review logs in `data/logs/`

## Wiring Schematic Notes

```
LiPo 3S 11.1V
   │
   ├──[E-STOP NC]──> L298N VCC (motor power)
   │                       │
   │                       ├── OUT1/2 → left motor pair
   │                       └── OUT3/4 → right motor pair
   │
   └──> Pololu D24V60F5 ──> 5V bus
                              │
                              ├── Jetson Orin Nano (barrel jack)
                              ├── PCA9685 V+ (servo power)
                              └── WS2812B VCC

Jetson 40-pin header
   ├── pin 32 → L298N ENA (PWM)
   ├── pin 33 → L298N ENB (PWM)
   ├── pin 29 → L298N IN1
   ├── pin 31 → L298N IN2
   ├── pin 18 → L298N IN3
   ├── pin 22 → L298N IN4
   ├── pin 16 → E-stop sense (input, optional)
   ├── pin  3 → PCA9685 SDA (I2C)
   ├── pin  5 → PCA9685 SCL (I2C)
   └── pin 19 → WS2812B DIN (SPI MOSI)

CSI port → Arducam IMX219 (via 22→15 ribbon)
USB → powered hub → speaker
```

## Common Gotchas

- **Don't power servos from the Jetson 5V rail.** They spike and reset the Jetson. Use a separate buck or the regulator output directly.
- **The IMX219 ribbon cable** that ships with the camera is for Raspberry Pi (15-pin). Orin Nano uses 22-pin. Order the right one or a 15→22 adapter.
- **Motor noise suppression caps** matter. Without them, you'll see camera glitches when motors switch.
- **Heat shrink everything.** Vibration breaks bare connections.
- **Common ground.** All grounds (LiPo, regulator, Jetson, motors, sensors) must be tied together.
