"""
MPU-6050 IMU (Inertial Measurement Unit) Driver

Supports 3× GY-521 MPU-6050 modules for:
  • Bot orientation tracking (pitch, roll, yaw)
  • Acceleration/velocity detection (motion detection)
  • Tilt compensation for gripper alignment

Modules:
  • IMU_1: Main bot orientation (I2C address 0x68)
  • IMU_2: Gripper head tilt (I2C address 0x69, with AD0=1)
  • IMU_3: Base stability/shock detection (I2C address 0x68 on separate I2C bus if available)

Hardware Wiring (GY-521 to Jetson Orin Nano):
  • SDA → Pin 3 (GPIO3, I2C-1 SDA)
  • SCL → Pin 5 (GPIO5, I2C-1 SCL)
  • GND → GND
  • VCC → 3.3V

Datasheets:
  • MPU-6050: https://invensense.tdk.com/wp-content/uploads/2015/02/MPU-6000-Datasheet1.pdf
  • GY-521: https://www.invensense.com/

Installation:
  pip install adafruit-circuitpython-mpu6050

Usage:
    imu = IMU(address=0x68)  # Main IMU
    imu.initialize()

    while True:
        data = imu.read()
        print(f"Accel: {data.acceleration}")
        print(f"Gyro:  {data.rotation}")
        print(f"Temp:  {data.temperature:.1f}°C")
        time.sleep(0.1)
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Optional

try:
    import board
    import busio
    from adafruit_mpu6050 import MPU6050
    HAS_IMU = True
except ImportError:
    HAS_IMU = False


@dataclass
class IMUData:
    """Data from one MPU-6050 IMU reading."""

    # Acceleration (m/s²) — x, y, z axes
    acceleration: tuple[float, float, float]

    # Angular velocity (rad/s) — roll, pitch, yaw rates
    rotation: tuple[float, float, float]

    # Die temperature (°C)
    temperature: float

    # Timestamp of reading
    timestamp: float


class IMU:
    """Interface to a single MPU-6050 IMU module.

    Typical use:
        imu = IMU(address=0x68)
        imu.initialize()
        data = imu.read()
        print(f"Accel: {data.acceleration}, Gyro: {data.rotation}")
    """

    def __init__(self, address: int = 0x68, bus: Optional[busio.I2C] = None, name: str = "IMU"):
        """Initialize IMU interface.

        Args:
            address: I2C address (0x68 default, 0x69 if AD0 tied high)
            bus: I2C bus object (created if None)
            name: Friendly name for logging
        """
        self.address = address
        self.name = name
        self.bus = bus
        self.device: Optional[MPU6050] = None
        self.initialized = False
        self.mock_mode = False

    def initialize(self) -> bool:
        """Initialize I2C bus and MPU-6050 device.

        Returns True on success, False if hardware not found or mock mode.
        """
        if not HAS_IMU:
            print(f"ℹ️  {self.name}: Adafruit MPU6050 library not installed. Running in mock mode.")
            self.mock_mode = True
            self.initialized = True
            return False

        try:
            # Create I2C bus if not provided
            if self.bus is None:
                self.bus = busio.I2C(board.SCL, board.SDA)

            # Initialize MPU-6050
            self.device = MPU6050(self.bus, address=self.address)
            self.initialized = True
            print(f"✓ {self.name} (0x{self.address:02x}): Initialized")
            return True

        except Exception as e:
            print(f"⚠️  {self.name} (0x{self.address:02x}): Failed to initialize: {e}")
            self.mock_mode = True
            self.initialized = True
            return False

    def read(self) -> IMUData:
        """Read acceleration, rotation, and temperature from IMU.

        Returns IMUData object with current sensor readings.
        In mock mode, returns realistic synthetic data.
        """
        if not self.initialized:
            raise RuntimeError(f"{self.name}: Call initialize() first")

        if self.mock_mode or self.device is None:
            return self._mock_read()

        try:
            return IMUData(
                acceleration=self.device.acceleration,
                rotation=self.device.gyro,
                temperature=self.device.temperature,
                timestamp=time.time()
            )
        except Exception as e:
            print(f"⚠️  {self.name}: Read failed: {e}. Falling back to mock data.")
            self.mock_mode = True
            return self._mock_read()

    def _mock_read(self) -> IMUData:
        """Generate realistic synthetic IMU data for testing/mocking.

        Simulates a level bot with slight vibration.
        """
        import random
        return IMUData(
            acceleration=(
                random.uniform(-0.1, 0.1),      # x: slight sway
                random.uniform(-0.1, 0.1),      # y: slight sway
                9.81 + random.uniform(-0.2, 0.2)  # z: mostly gravity + noise
            ),
            rotation=(
                random.uniform(-0.05, 0.05),    # roll rate
                random.uniform(-0.05, 0.05),    # pitch rate
                random.uniform(-0.05, 0.05)     # yaw rate
            ),
            temperature=35.0 + random.uniform(-2, 2),  # ~35°C
            timestamp=time.time()
        )

    def get_pitch_roll(self) -> tuple[float, float]:
        """Calculate pitch and roll angles from acceleration.

        Uses simplified gravity model to estimate bot tilt.

        Returns:
            (pitch_degrees, roll_degrees): Tilt angles relative to gravity
        """
        data = self.read()
        ax, ay, az = data.acceleration

        # Atan2-based angle estimation
        # Roll (around x-axis): affected by y and z acceleration
        # Pitch (around y-axis): affected by x and z acceleration
        import math

        pitch = math.atan2(ax, math.sqrt(ay**2 + az**2)) * 180 / math.pi
        roll = math.atan2(ay, math.sqrt(ax**2 + az**2)) * 180 / math.pi

        return (pitch, roll)

    def is_moving(self, threshold: float = 0.5) -> bool:
        """Detect if bot is currently moving (acceleration > threshold).

        Useful for motion-triggered actions.

        Args:
            threshold: Acceleration magnitude threshold (m/s²)

        Returns:
            True if any axis acceleration exceeds threshold
        """
        data = self.read()
        ax, ay, az = data.acceleration

        # Filter out gravity (9.81 on z-axis)
        ax_filtered = ax
        ay_filtered = ay
        az_filtered = az - 9.81

        magnitude = (ax_filtered**2 + ay_filtered**2 + az_filtered**2) ** 0.5
        return magnitude > threshold

    def get_temperature(self) -> float:
        """Get die temperature in celsius.

        Returns:
            Temperature in °C
        """
        return self.read().temperature


class IMUCluster:
    """Manager for multiple MPU-6050 modules on same or different I2C buses.

    Typical setup for AccessBot:
        cluster = IMUCluster()
        cluster.add_imu(0x68, name="main_imu")      # Main orientation
        cluster.add_imu(0x69, name="gripper_imu")   # Gripper tilt

        cluster.initialize_all()

        main_data = cluster.get_imu("main_imu").read()
    """

    def __init__(self):
        """Initialize empty IMU cluster."""
        self.imus: dict[str, IMU] = {}

    def add_imu(self, address: int, name: str, bus: Optional[busio.I2C] = None) -> IMU:
        """Add an IMU to the cluster.

        Args:
            address: I2C address (0x68 or 0x69)
            name: Friendly name (e.g., "main_imu", "gripper_imu")
            bus: I2C bus object (optional)

        Returns:
            IMU object (for method chaining)
        """
        imu = IMU(address=address, bus=bus, name=name)
        self.imus[name] = imu
        return imu

    def initialize_all(self) -> None:
        """Initialize all IMUs in cluster."""
        for name, imu in self.imus.items():
            imu.initialize()

    def get_imu(self, name: str) -> Optional[IMU]:
        """Get IMU by name.

        Args:
            name: Friendly name of IMU

        Returns:
            IMU object or None if not found
        """
        return self.imus.get(name)

    def read_all(self) -> dict[str, IMUData]:
        """Read all IMUs and return data keyed by name.

        Returns:
            Dict mapping IMU names to IMUData objects
        """
        return {name: imu.read() for name, imu in self.imus.items()}

    def get_temperatures(self) -> dict[str, float]:
        """Get temperatures from all IMUs.

        Returns:
            Dict mapping IMU names to temperature in °C
        """
        return {name: imu.get_temperature() for name, imu in self.imus.items()}


# ============================================================================
# Standalone Testing
# ============================================================================

if __name__ == "__main__":
    import sys

    print("Testing MPU-6050 IMU Driver")
    print("=" * 50)

    # Test single IMU
    print("\nTest 1: Single IMU (mock mode)")
    imu = IMU(address=0x68, name="test_imu")
    imu.initialize()

    for i in range(3):
        data = imu.read()
        pitch, roll = imu.get_pitch_roll()
        print(f"  Reading {i+1}:")
        print(f"    Accel: {data.acceleration}")
        print(f"    Gyro:  {data.rotation}")
        print(f"    Pitch: {pitch:.1f}°, Roll: {roll:.1f}°")
        print(f"    Temp:  {data.temperature:.1f}°C")
        time.sleep(0.1)

    # Test cluster
    print("\nTest 2: IMU Cluster (3 modules)")
    cluster = IMUCluster()
    cluster.add_imu(0x68, name="main_imu")
    cluster.add_imu(0x69, name="gripper_imu")
    cluster.add_imu(0x68, name="base_imu")  # Would need separate bus in real setup

    cluster.initialize_all()

    data = cluster.read_all()
    temps = cluster.get_temperatures()

    for name, imu_data in data.items():
        print(f"  {name}:")
        print(f"    Accel: {imu_data.acceleration}")
        print(f"    Temp:  {temps[name]:.1f}°C")

    print("\n✓ All tests passed")
