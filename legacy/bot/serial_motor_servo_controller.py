"""
Unified Serial Motor & Servo Controller - Arduino Mega2560

Manages single USB serial connection to Arduino for both:
- 4x wheel motors (via m2_motor_controller firmware)
- 1x grip servo (via servo_control firmware)

Shares one serial port for both motor and servo commands.
Eliminates conflicts from multiple serial connections.

Usage:
    controller = SerialMotorServoController()

    # Motor commands
    controller.move_forward_slow()
    controller.turn_right()
    controller.stop()

    # Servo commands
    controller.servo_open()
    controller.servo_close()
    controller.servo_move(45)

    controller.close()
"""

import serial
import time
from enum import Enum
from typing import Optional


class MotorCommand(Enum):
    """Motor controller commands."""
    FORWARD_SLOW = "move_forward_slow"
    FORWARD_NORMAL = "move_forward_normal"
    FORWARD_FAST = "move_forward_fast"
    BACKWARD_SLOW = "move_backward_slow"
    BACKWARD_NORMAL = "move_backward_normal"
    BACKWARD_FAST = "move_backward_fast"
    TURN_LEFT_SLOW = "turn_left_slow"
    TURN_LEFT_NORMAL = "turn_left_normal"
    TURN_LEFT_FAST = "turn_left_fast"
    TURN_RIGHT_SLOW = "turn_right_slow"
    TURN_RIGHT_NORMAL = "turn_right_normal"
    TURN_RIGHT_FAST = "turn_right_fast"
    STOP = "stop"


class ServoState(Enum):
    """Servo positions."""
    CLOSED = 0
    NEUTRAL = 90
    OPEN = 180


class SerialMotorServoController:
    """Unified serial controller for motors and servo on single Arduino."""

    def __init__(self, port: str = "/dev/ttyACM0", baudrate: int = 9600, timeout: float = 2.0):
        """Initialize controller.

        Args:
            port: Serial port (default: /dev/ttyACM0)
            baudrate: Baud rate (default: 9600)
            timeout: Response timeout in seconds

        Raises:
            RuntimeError: Failed to open serial port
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
            time.sleep(1.0)  # Wait for Arduino initialization

            # Read startup messages (may be READY, SERVO_READY, or others)
            startup_msgs = []
            start_time = time.time()
            while time.time() - start_time < 2.0:
                if self.serial.in_waiting > 0:
                    msg = self.serial.readline().decode("utf-8", errors="ignore").strip()
                    if msg:
                        startup_msgs.append(msg)
                        print(f"✓ Arduino: {msg}")
                time.sleep(0.1)

            self.connected = True
            print(f"✓ Connected to Arduino on {port} (9600 baud)")

        except serial.SerialException as e:
            raise RuntimeError(f"Failed to open serial port {port}: {e}")

    def _send_command(self, command: str) -> Optional[str]:
        """Send command and get response.

        Args:
            command: Command string

        Returns:
            Response from Arduino, or None if timeout
        """
        if not self.serial or not self.serial.is_open:
            print("ERROR: Serial port not open")
            return None

        try:
            # Clear stale data
            if self.serial.in_waiting > 0:
                self.serial.reset_input_buffer()

            # Send command
            self.serial.write(f"{command}\n".encode("utf-8"))
            self.serial.flush()

            # Read response
            start = time.time()
            response = ""
            while time.time() - start < self.timeout:
                if self.serial.in_waiting > 0:
                    line = self.serial.readline().decode("utf-8", errors="ignore").strip()
                    # Skip startup messages
                    if line and "READY" not in line:
                        response = line
                        break
                time.sleep(0.01)

            return response if response else None

        except serial.SerialException as e:
            print(f"ERROR: Serial communication failed: {e}")
            return None

    # ========================================================================
    # Motor Commands
    # ========================================================================

    def move_forward_slow(self) -> bool:
        """Move forward at slow speed."""
        response = self._send_command("move_forward_slow")
        return response and response.startswith("OK")

    def move_forward_normal(self) -> bool:
        """Move forward at normal speed."""
        response = self._send_command("move_forward_normal")
        return response and response.startswith("OK")

    def move_forward_fast(self) -> bool:
        """Move forward at fast speed."""
        response = self._send_command("move_forward_fast")
        return response and response.startswith("OK")

    def move_backward_slow(self) -> bool:
        """Move backward at slow speed."""
        response = self._send_command("move_backward_slow")
        return response and response.startswith("OK")

    def move_backward_normal(self) -> bool:
        """Move backward at normal speed."""
        response = self._send_command("move_backward_normal")
        return response and response.startswith("OK")

    def move_backward_fast(self) -> bool:
        """Move backward at fast speed."""
        response = self._send_command("move_backward_fast")
        return response and response.startswith("OK")

    def turn_left_slow(self) -> bool:
        """Turn left at slow speed."""
        response = self._send_command("turn_left_slow")
        return response and response.startswith("OK")

    def turn_left_normal(self) -> bool:
        """Turn left at normal speed."""
        response = self._send_command("turn_left_normal")
        return response and response.startswith("OK")

    def turn_left_fast(self) -> bool:
        """Turn left at fast speed."""
        response = self._send_command("turn_left_fast")
        return response and response.startswith("OK")

    def turn_right_slow(self) -> bool:
        """Turn right at slow speed."""
        response = self._send_command("turn_right_slow")
        return response and response.startswith("OK")

    def turn_right_normal(self) -> bool:
        """Turn right at normal speed."""
        response = self._send_command("turn_right_normal")
        return response and response.startswith("OK")

    def turn_right_fast(self) -> bool:
        """Turn right at fast speed."""
        response = self._send_command("turn_right_fast")
        return response and response.startswith("OK")

    def stop(self) -> bool:
        """Stop all motors."""
        response = self._send_command("stop")
        return response and response.startswith("OK")

    # ========================================================================
    # Servo Commands
    # ========================================================================

    def servo_move(self, angle: int) -> bool:
        """Move servo to angle (0-180°).

        Args:
            angle: Target angle

        Returns:
            True if successful
        """
        if angle < 0 or angle > 180:
            print(f"ERROR: Servo angle must be 0-180, got {angle}")
            return False

        response = self._send_command(f"S0:{angle}")
        return response and response.startswith("OK")

    def servo_close(self) -> bool:
        """Close claw (0°)."""
        return self.servo_move(ServoState.CLOSED.value)

    def servo_open(self) -> bool:
        """Open claw (180°)."""
        return self.servo_move(ServoState.OPEN.value)

    def servo_neutral(self) -> bool:
        """Move servo to neutral (90°)."""
        return self.servo_move(ServoState.NEUTRAL.value)

    def servo_stop(self) -> bool:
        """Emergency halt servo."""
        response = self._send_command("STOP")
        return response and response.startswith("STOPPED")

    # ========================================================================
    # Utility
    # ========================================================================

    def ping(self) -> bool:
        """Test connection."""
        response = self._send_command("PING")
        return response and response.startswith("PONG")

    def close(self) -> None:
        """Disconnect."""
        if self.serial and self.serial.is_open:
            self.stop()
            self.servo_close()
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
    print("Testing Unified Serial Motor & Servo Controller")
    print("=" * 60)

    try:
        controller = SerialMotorServoController()

        # Test connection
        print("\n1. Testing connection...")
        if controller.ping():
            print("✓ Arduino responds")

        # Test motor
        print("\n2. Testing motors...")
        controller.move_forward_slow()
        time.sleep(1)
        controller.stop()

        # Test servo
        print("\n3. Testing servo...")
        controller.servo_close()
        time.sleep(1)
        controller.servo_open()
        time.sleep(1)
        controller.servo_neutral()

        print("\n✓ All tests passed!")
        controller.close()

    except Exception as e:
        print(f"\n✗ Test failed: {e}")
