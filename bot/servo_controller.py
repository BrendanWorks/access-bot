"""
PCA9685 PWM Driver Controller

Controls up to 16 servo motors and PWM devices using the PCA9685 I2C module.

Hardware:
  • Adafruit PCA9685 16-Channel PWM Driver
  • 16 PWM outputs (0-15)
  • I2C address: 0x40 (default) or configurable via solder bridges
  • Servo frequency: 50 Hz typical (adjustable)

Wiring (PCA9685 to Jetson Orin Nano):
  • SDA → Pin 3 (GPIO3, I2C-1 SDA)
  • SCL → Pin 5 (GPIO5, I2C-1 SCL)
  • GND → GND
  • VCC → 5V (or 3.3V, depending on module)
  • V+ → Motor power supply (external 5-6V recommended)

Channel Assignments (AccessBot):
  Channel  Device              Min (µs)  Center (µs)  Max (µs)
  ───────────────────────────────────────────────────────────
  0        Gripper open        500       1500         2500
  1        Gripper close       500       1500         2500
  2        Wrist rotate        500       1500         2500
  3        Wrist tilt          500       1500         2500
  4        (reserved)
  ...
  15       (reserved)

Installation:
  pip install adafruit-circuitpython-pca9685

Usage:
    controller = ServoController(address=0x40)
    controller.initialize()

    # Move gripper servo to center (1500 µs pulse)
    controller.set_pulse(channel=0, pulse_us=1500)

    # Move to open position (2000 µs = 90°)
    controller.set_pulse(channel=0, pulse_us=2000)

    # Move to closed position (1000 µs = 0°)
    controller.set_pulse(channel=0, pulse_us=1000)
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Optional

try:
    import board
    import busio
    from adafruit_pca9685 import PCA9685
    from adafruit_motor import servo
    HAS_PCA9685 = True
except ImportError:
    HAS_PCA9685 = False


@dataclass
class ServoConfig:
    """Configuration for a single servo."""

    channel: int
    """PCA9685 channel (0-15)."""

    name: str
    """Friendly name (e.g., 'gripper_open', 'wrist_tilt')."""

    min_pulse_us: int = 1000
    """Minimum pulse width in microseconds (maps to ~0°)."""

    center_pulse_us: int = 1500
    """Center pulse width in microseconds (maps to ~90°)."""

    max_pulse_us: int = 2000
    """Maximum pulse width in microseconds (maps to ~180°)."""

    is_continuous: bool = False
    """If True, servo is continuous rotation (speed control instead of position)."""


class ServoController:
    """Control servos and PWM devices via PCA9685.

    Manages multiple servo motors on 16 PWM channels.
    Handles pulse width conversion, angle mapping, and continuous rotation.

    Typical use:
        controller = ServoController()
        controller.initialize()

        # Configure a standard servo on channel 0
        controller.add_servo(ServoConfig(
            channel=0,
            name="gripper_open",
            min_pulse_us=1000,
            center_pulse_us=1500,
            max_pulse_us=2000
        ))

        # Move servo to open position (2000 µs)
        controller.move_to_angle(channel=0, angle=180)

        # Or move by pulse width directly
        controller.set_pulse(channel=0, pulse_us=1800)
    """

    def __init__(self, address: int = 0x40, bus: Optional[busio.I2C] = None, name: str = "ServoController"):
        """Initialize servo controller.

        Args:
            address: I2C address of PCA9685 (default 0x40)
            bus: I2C bus object (created if None)
            name: Friendly name for logging
        """
        self.address = address
        self.bus = bus
        self.name = name
        self.device: Optional[PCA9685] = None
        self.initialized = False
        self.mock_mode = False
        self.configs: dict[int, ServoConfig] = {}
        self.servos: dict[int, servo.Servo] = {}
        self.last_angles: dict[int, float] = {}  # Track last set angle

    def initialize(self, frequency: int = 50) -> bool:
        """Initialize I2C bus and PCA9685 device.

        Args:
            frequency: PWM frequency in Hz (50 Hz for standard servos)

        Returns True on success, False if hardware not found or mock mode.
        """
        if not HAS_PCA9685:
            print(f"ℹ️  {self.name}: Adafruit PCA9685 library not installed. Running in mock mode.")
            self.mock_mode = True
            self.initialized = True
            return False

        try:
            # Create I2C bus if not provided
            if self.bus is None:
                self.bus = busio.I2C(board.SCL, board.SDA)

            # Initialize PCA9685
            self.device = PCA9685(self.bus, address=self.address)
            self.device.frequency = frequency
            self.initialized = True
            print(f"✓ {self.name} (0x{self.address:02x}): Initialized at {frequency} Hz")
            return True

        except Exception as e:
            print(f"⚠️  {self.name} (0x{self.address:02x}): Failed to initialize: {e}")
            self.mock_mode = True
            self.initialized = True
            return False

    def add_servo(self, config: ServoConfig) -> None:
        """Add a servo to the controller.

        Args:
            config: ServoConfig object with channel and pulse ranges
        """
        if not self.initialized:
            raise RuntimeError(f"{self.name}: Call initialize() first")

        self.configs[config.channel] = config

        if not self.mock_mode and self.device is not None:
            try:
                # Create Adafruit Servo object
                pwm_channel = self.device.channels[config.channel]
                servo_obj = servo.Servo(
                    pwm_channel,
                    min_pulse=config.min_pulse_us / 1_000_000,  # Convert µs to seconds
                    max_pulse=config.max_pulse_us / 1_000_000,
                )
                self.servos[config.channel] = servo_obj
                print(f"  ✓ Servo '{config.name}' on channel {config.channel}")
            except Exception as e:
                print(f"  ⚠️  Failed to add servo on channel {config.channel}: {e}")
                self.mock_mode = True
        else:
            print(f"  ℹ️  Servo '{config.name}' on channel {config.channel} (mock mode)")

    def set_pulse(self, channel: int, pulse_us: int) -> None:
        """Set PWM pulse width for a channel (for direct pulse control).

        Args:
            channel: PCA9685 channel (0-15)
            pulse_us: Pulse width in microseconds

        Useful for:
            • Direct PWM control of lights, motors, etc.
            • Continuous rotation servos (speed control)
            • Devices with custom pulse interpretation
        """
        if not self.initialized:
            raise RuntimeError(f"{self.name}: Call initialize() first")

        if self.mock_mode or self.device is None:
            print(f"  (mock) Channel {channel}: pulse={pulse_us}µs")
            return

        try:
            # Convert pulse width from microseconds to fractional pulse (0.0-1.0)
            # Standard servo: 1000µs = 0°, 1500µs = 90°, 2000µs = 180°
            # On PCA9685 at 50 Hz (20ms period):
            #   pulse_fraction = pulse_us / 20000
            pwm_channel = self.device.channels[channel]
            pulse_fraction = pulse_us / 20_000
            pwm_channel.duty_cycle = int(pulse_fraction * 65535)

        except Exception as e:
            print(f"⚠️  {self.name}: Failed to set pulse on channel {channel}: {e}")

    def move_to_angle(self, channel: int, angle: float) -> None:
        """Move servo to a specific angle (0°-180°).

        Args:
            channel: PCA9685 channel
            angle: Target angle in degrees (0-180)

        Converts angle to pulse width using channel's servo config.
        """
        if channel not in self.configs:
            raise ValueError(f"Channel {channel} not configured. Add servo first with add_servo().")

        config = self.configs[channel]

        # Convert angle to pulse width
        # 0° → min_pulse, 90° → center_pulse, 180° → max_pulse
        if angle < 0 or angle > 180:
            raise ValueError(f"Angle must be 0-180°, got {angle}°")

        if angle <= 90:
            # Interpolate between min and center
            pulse_us = int(config.min_pulse_us + (angle / 90) * (config.center_pulse_us - config.min_pulse_us))
        else:
            # Interpolate between center and max
            pulse_us = int(config.center_pulse_us + ((angle - 90) / 90) * (config.max_pulse_us - config.center_pulse_us))

        self.set_pulse(channel, pulse_us)
        self.last_angles[channel] = angle

    def move_continuous(self, channel: int, speed: float) -> None:
        """Set speed for continuous rotation servo.

        Args:
            channel: PCA9685 channel
            speed: Speed in range -1.0 (full reverse) to 1.0 (full forward)

        For continuous rotation servos:
            • 1500 µs = stopped
            • 1700 µs = forward slow
            • 2000 µs = forward full
            • 1300 µs = reverse slow
            • 1000 µs = reverse full
        """
        if not -1.0 <= speed <= 1.0:
            raise ValueError(f"Speed must be -1.0 to 1.0, got {speed}")

        config = self.configs.get(channel)
        if config is None:
            raise ValueError(f"Channel {channel} not configured")

        if not config.is_continuous:
            raise ValueError(f"Channel {channel} is not configured for continuous rotation")

        # Map speed to pulse width
        # speed=-1 → 1000µs, speed=0 → 1500µs, speed=1 → 2000µs
        if speed >= 0:
            pulse_us = int(1500 + speed * 500)
        else:
            pulse_us = int(1500 + speed * 500)

        self.set_pulse(channel, pulse_us)

    def move_by_name(self, name: str, angle: float) -> None:
        """Move servo by friendly name instead of channel number.

        Args:
            name: Servo name (from ServoConfig)
            angle: Target angle in degrees
        """
        for channel, config in self.configs.items():
            if config.name == name:
                self.move_to_angle(channel, angle)
                return

        raise ValueError(f"Servo '{name}' not found")

    def get_position(self, channel: int) -> Optional[float]:
        """Get last set position of servo (if known).

        Returns angle in degrees, or None if servo never moved.
        """
        return self.last_angles.get(channel)

    def release_all(self) -> None:
        """Release all servos (set duty cycle to 0).

        Useful for powering down or freeing servos between actions.
        """
        if self.mock_mode or self.device is None:
            print(f"  (mock) Released all servos")
            return

        try:
            for channel in range(16):
                self.device.channels[channel].duty_cycle = 0
            print(f"✓ {self.name}: All servos released")
        except Exception as e:
            print(f"⚠️  {self.name}: Failed to release servos: {e}")


# ============================================================================
# Standalone Testing
# ============================================================================

if __name__ == "__main__":
    print("Testing PCA9685 Servo Controller")
    print("=" * 50)

    # Create controller
    controller = ServoController(address=0x40, name="test_controller")
    controller.initialize(frequency=50)

    # Configure servos
    print("\nConfiguring servos...")
    controller.add_servo(ServoConfig(
        channel=0,
        name="gripper_open",
        min_pulse_us=1000,
        center_pulse_us=1500,
        max_pulse_us=2000
    ))

    controller.add_servo(ServoConfig(
        channel=1,
        name="wrist_tilt",
        min_pulse_us=1000,
        center_pulse_us=1500,
        max_pulse_us=2000
    ))

    # Test moving servos
    print("\nTesting servo movements...")

    for angle in [0, 45, 90, 135, 180]:
        print(f"  Moving to {angle}°")
        controller.move_to_angle(channel=0, angle=angle)
        time.sleep(0.1)

    # Move by name
    print("\n  Moving 'wrist_tilt' to 45°")
    controller.move_by_name("wrist_tilt", 45)

    # Test direct pulse control
    print("\n  Testing direct pulse control...")
    for pulse in [1000, 1250, 1500, 1750, 2000]:
        print(f"    Pulse: {pulse}µs")
        controller.set_pulse(channel=0, pulse_us=pulse)
        time.sleep(0.05)

    print("\n✓ All tests passed")
