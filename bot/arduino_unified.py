"""
Unified Arduino Controller - Single serial connection for motors + servo

Connects to Arduino Mega2560 via USB and sends both motor and servo commands
on the same serial port (/dev/ttyACM0).

Usage:
    arduino = ArduinoUnified()

    # Motor commands
    arduino.move_forward()
    arduino.turn_left()
    arduino.stop()

    # Servo commands
    arduino.open_claw()
    arduino.close_claw()
    arduino.move_servo(angle=90)

    arduino.close()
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


class ArduinoUnified:
    """Single serial interface to Arduino Mega for motors + servo."""

    def __init__(self, port: str = "/dev/ttyACM0", baudrate: int = 9600, timeout: float = 2.0):
        """Initialize unified Arduino controller.

        Args:
            port: Serial port (default: /dev/ttyACM0)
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

            # Read startup messages (READY or SERVO_READY)
            startup_ok = False
            for attempt in range(10):
                if self.serial.in_waiting > 0:
                    response = self.serial.readline().decode("utf-8", errors="ignore").strip()
                    if response in ("READY", "SERVO_READY"):
                        print(f"✓ Arduino ready on {port}: {response}")
                        startup_ok = True
                        break
                    else:
                        print(f"  [Arduino] {response}")
                time.sleep(0.1)

            self.connected = True
            if not startup_ok:
                print(f"Warning: No startup message from Arduino (may still be initializing)")

        except serial.SerialException as e:
            raise RuntimeError(f"Failed to connect to Arduino on {port}: {e}")

    def _send_command(self, command: str) -> Optional[str]:
        """Send command to Arduino and wait for response.

        Args:
            command: Command string (e.g., "move_forward", "S0:90")

        Returns:
            Response string, or None if timeout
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
                    if line and line not in ("READY", "SERVO_READY"):
                        response = line
                        break
                time.sleep(0.01)

            if not response:
                print(f"ERROR: No response from Arduino for '{command}' (timeout)")
                return None

            return response

        except serial.SerialException as e:
            print(f"ERROR: Serial communication failed: {e}")
            return None

    # ========== MOTOR COMMANDS ==========

    def move_forward(self) -> bool:
        """Move robot forward at normal speed."""
        response = self._send_command("move_forward_normal")
        success = response and response.startswith("OK")
        if success:
            print("✓ Moving forward")
        return success

    def move_forward_slow(self) -> bool:
        """Move robot forward at slow speed."""
        response = self._send_command("move_forward_slow")
        success = response and response.startswith("OK")
        if success:
            print("✓ Moving forward (slow)")
        return success

    def move_forward_fast(self) -> bool:
        """Move robot forward at fast speed."""
        response = self._send_command("move_forward_fast")
        success = response and response.startswith("OK")
        if success:
            print("✓ Moving forward (fast)")
        return success

    def move_backward(self) -> bool:
        """Move robot backward at normal speed."""
        response = self._send_command("move_backward_normal")
        success = response and response.startswith("OK")
        if success:
            print("✓ Moving backward")
        return success

    def move_backward_slow(self) -> bool:
        """Move robot backward at slow speed."""
        response = self._send_command("move_backward_slow")
        success = response and response.startswith("OK")
        if success:
            print("✓ Moving backward (slow)")
        return success

    def move_backward_fast(self) -> bool:
        """Move robot backward at fast speed."""
        response = self._send_command("move_backward_fast")
        success = response and response.startswith("OK")
        if success:
            print("✓ Moving backward (fast)")
        return success

    def turn_left(self) -> bool:
        """Turn robot left at normal speed."""
        response = self._send_command("turn_left_normal")
        success = response and response.startswith("OK")
        if success:
            print("✓ Turning left")
        return success

    def turn_left_slow(self) -> bool:
        """Turn robot left at slow speed."""
        response = self._send_command("turn_left_slow")
        success = response and response.startswith("OK")
        if success:
            print("✓ Turning left (slow)")
        return success

    def turn_left_fast(self) -> bool:
        """Turn robot left at fast speed."""
        response = self._send_command("turn_left_fast")
        success = response and response.startswith("OK")
        if success:
            print("✓ Turning left (fast)")
        return success

    def turn_right(self) -> bool:
        """Turn robot right at normal speed."""
        response = self._send_command("turn_right_normal")
        success = response and response.startswith("OK")
        if success:
            print("✓ Turning right")
        return success

    def turn_right_slow(self) -> bool:
        """Turn robot right at slow speed."""
        response = self._send_command("turn_right_slow")
        success = response and response.startswith("OK")
        if success:
            print("✓ Turning right (slow)")
        return success

    def turn_right_fast(self) -> bool:
        """Turn robot right at fast speed."""
        response = self._send_command("turn_right_fast")
        success = response and response.startswith("OK")
        if success:
            print("✓ Turning right (fast)")
        return success

    def stop(self) -> bool:
        """Stop all motors."""
        response = self._send_command("stop")
        success = response and response.startswith("OK")
        if success:
            print("✓ All motors stopped")
        return success

    # ========== ENCODER COMMANDS (rear-left / driver's-side-rear wheel) ==========

    def reset_distance(self) -> bool:
        """Zero the rear-left wheel encoder's pulse count."""
        response = self._send_command("RESET_DISTANCE")
        return bool(response and response.startswith("OK:DISTANCE_RESET"))

    def get_tick_count(self) -> Optional[int]:
        """Read the rear-left wheel encoder's raw pulse count since the last reset."""
        response = self._send_command("GET_RPM")
        if not response or not response.startswith("OK:RPM_COUNT:"):
            print(f"ERROR: bad GET_RPM response: {response!r}")
            return None
        return int(response.rsplit(":", 1)[1])

    # ========== SERVO COMMANDS ==========

    def move_servo(self, angle: int) -> bool:
        """Move servo to specific angle (0-180°).

        Args:
            angle: Target angle (0-180)

        Returns:
            True if successful
        """
        if angle < 0 or angle > 180:
            print(f"ERROR: Angle must be 0-180, got {angle}")
            return False

        command = f"S0:{angle}"
        response = self._send_command(command)
        success = response and response.startswith("OK:")
        if success:
            print(f"✓ Servo moved to {angle}°")
        return success

    def close_claw(self) -> bool:
        """Close claw (0°)."""
        print("Closing claw...")
        response = self._send_command("CLOSE")
        success = response and response.startswith("OK:")
        if success:
            print("✓ Claw closed")
        return success

    def open_claw(self) -> bool:
        """Open claw (180°)."""
        print("Opening claw...")
        response = self._send_command("OPEN")
        success = response and response.startswith("OK:")
        if success:
            print("✓ Claw opened")
        return success

    def neutral(self) -> bool:
        """Move claw to neutral/half-open (90°)."""
        print("Moving to neutral...")
        response = self._send_command("NEUTRAL")
        success = response and response.startswith("OK:")
        if success:
            print("✓ Claw at neutral")
        return success

    def servo_stop(self) -> bool:
        """Stop servo (hold current position)."""
        response = self._send_command("STOP")
        success = response and response.startswith("OK:")
        if success:
            print("✓ Servo stopped")
        return success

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
            try:
                self.stop()
                self.open_claw()  # Park claw in safe open position
            except Exception:
                pass
            self.serial.close()
            print("Disconnected from Arduino")
