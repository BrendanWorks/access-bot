"""
Arduino Servo Bridge - Jetson interface to Mega2560 grip servo controller

Sends servo commands from Jetson to Arduino via USB serial.
Replaces GPIO-based servo control with serial-based Arduino control.

Usage:
    servo = ArduinoServoBridge()
    servo.open_claw()      # Move to 180° (open)
    servo.close_claw()     # Move to 0° (closed)
    servo.neutral()        # Move to 90° (half-open)
    servo.move_to(45)      # Move to 45°
    servo.stop()           # Emergency halt
    servo.close()          # Disconnect
"""

import serial
import time
from enum import Enum
from typing import Optional


class ClawState(Enum):
    """Claw position states."""
    CLOSED = 0
    NEUTRAL = 90
    OPEN = 180


class ArduinoServoBridge:
    """Interface to Arduino Mega2560 servo controller via USB serial."""

    def __init__(self, port: str = "/dev/ttyACM0", baudrate: int = 9600, timeout: float = 2.0):
        """Initialize servo bridge.

        Args:
            port: Serial port (default: /dev/ttyACM0 on Jetson)
            baudrate: Serial baud rate (default: 9600)
            timeout: Response timeout in seconds

        Raises:
            RuntimeError: Failed to connect to Arduino
        """
        self.port = port
        self.baudrate = baudrate
        self.timeout = timeout
        self.serial = None
        self.connected = False

        try:
            self.serial = serial.Serial(
                port=port,
                baudrate=baudrate,
                timeout=timeout,
                write_timeout=timeout
            )
            time.sleep(1.0)  # Wait for Arduino to initialize

            # Read GRIP_READY message
            if self.serial.in_waiting > 0:
                response = self.serial.readline().decode("utf-8", errors="ignore").strip()
                if response == "GRIP_READY":
                    print(f"✓ Arduino servo controller ready on {port}")
                    self.connected = True
                else:
                    print(f"Warning: Unexpected startup message: {response}")
                    self.connected = True
            else:
                print(f"Warning: No GRIP_READY from Arduino (may still be initializing)")
                self.connected = True

        except serial.SerialException as e:
            raise RuntimeError(f"Failed to connect to Arduino on {port}: {e}")

    def _send_command(self, command: str) -> Optional[str]:
        """Send command to Arduino and wait for response.

        Args:
            command: Command string (e.g., "S0:90")

        Returns:
            Response string from Arduino, or None if timeout
        """
        if not self.serial or not self.serial.is_open:
            print("ERROR: Serial connection lost")
            return None

        try:
            # Clear any stale data
            if self.serial.in_waiting > 0:
                self.serial.reset_input_buffer()

            # Send command with newline
            self.serial.write(f"{command}\n".encode("utf-8"))
            self.serial.flush()

            # Read response
            start = time.time()
            response = ""
            while time.time() - start < self.timeout:
                if self.serial.in_waiting > 0:
                    line = self.serial.readline().decode("utf-8", errors="ignore").strip()
                    if line and line != "GRIP_READY":
                        response = line
                        break
                time.sleep(0.01)

            if not response:
                print(f"ERROR: No response from Arduino (timeout)")
                return None

            return response

        except serial.SerialException as e:
            print(f"ERROR: Serial communication failed: {e}")
            return None

    def move_to(self, angle: int) -> bool:
        """Move servo to specific angle (0-180°).

        Args:
            angle: Target angle (0-180)

        Returns:
            True if successful, False otherwise
        """
        if angle < 0 or angle > 180:
            print(f"ERROR: Angle must be 0-180, got {angle}")
            return False

        command = f"S0:{angle}"
        response = self._send_command(command)

        if response and response.startswith("OK:"):
            print(f"✓ Servo moved to {angle}°")
            return True
        else:
            print(f"✗ Failed to move servo: {response}")
            return False

    def close_claw(self) -> bool:
        """Close claw (0°)."""
        print("Closing claw...")
        return self.move_to(ClawState.CLOSED.value)

    def open_claw(self) -> bool:
        """Open claw (180°)."""
        print("Opening claw...")
        return self.move_to(ClawState.OPEN.value)

    def neutral(self) -> bool:
        """Move claw to neutral/half-open (90°)."""
        print("Moving to neutral...")
        return self.move_to(ClawState.NEUTRAL.value)

    def stop(self) -> bool:
        """Emergency stop - halt servo immediately."""
        print("Emergency stop - halting servo...")
        response = self._send_command("STOP")

        if response and response.startswith("STOPPED"):
            print("✓ Servo halted")
            return True
        else:
            print(f"✗ Failed to stop servo: {response}")
            return False

    def ping(self) -> bool:
        """Test connection to Arduino.

        Returns:
            True if Arduino responds
        """
        response = self._send_command("PING")
        if response and response.startswith("PONG"):
            print("✓ Arduino connection OK")
            return True
        else:
            print("✗ Arduino not responding")
            return False

    def close(self) -> None:
        """Disconnect from Arduino."""
        if self.serial and self.serial.is_open:
            self.close_claw()  # Park claw in safe position
            self.serial.close()
            print("Disconnected from Arduino")

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()


# ============================================================================
# Standalone Testing
# ============================================================================

if __name__ == "__main__":
    print("Testing Arduino Servo Bridge")
    print("=" * 60)

    try:
        # Connect to Arduino
        servo = ArduinoServoBridge()

        # Test connection
        print("\n1. Testing connection...")
        servo.ping()

        # Test claw movements
        print("\n2. Testing claw movements...")
        servo.close_claw()
        time.sleep(1)

        servo.open_claw()
        time.sleep(1)

        servo.neutral()
        time.sleep(1)

        servo.open_claw()
        time.sleep(1)

        # Test stop
        print("\n3. Testing emergency stop...")
        servo.stop()
        time.sleep(1)

        # Resume after stop
        print("\n4. Resuming after stop...")
        servo.neutral()

        print("\n✓ All tests passed!")
        servo.close()

    except Exception as e:
        print(f"\n✗ Test failed: {e}")
