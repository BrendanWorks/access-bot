"""Motor controller for Jetson → Mega communication.

Sends high-level movement and grasp commands to Arduino Mega2560 over USB serial.
Mega handles all PWM/motor logic; this module provides command interface.

Usage:
    controller = MotorController()
    controller.move_forward()
    controller.turn_left()
    controller.stop()
    controller.close()
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from enum import Enum

import serial


class CommandStatus(Enum):
    """Response status from motor controller."""

    OK = "OK"
    ERROR = "ERROR"
    TIMEOUT = "TIMEOUT"
    DISCONNECTED = "DISCONNECTED"


@dataclass
class CommandResult:
    """Result of a motor command."""

    status: CommandStatus
    message: str = ""


class MotorController:
    """Serial interface to Arduino Mega motor controller.

    Manages movement commands (forward, backward, turn, stop) sent over USB serial
    to the Mega. Mega executes motor control; this class provides the command API.
    """

    def __init__(self, port: str = "/dev/ttyUSB0", baudrate: int = 9600, timeout: float = 5.0):
        """Initialize motor controller.

        Args:
            port: Serial port path (default: /dev/ttyUSB0)
            baudrate: Serial baud rate (default: 9600)
            timeout: Response timeout in seconds (default: 5.0)

        Raises:
            RuntimeError: Failed to open serial port
        """
        self.port = port
        self.baudrate = baudrate
        self.timeout = timeout
        self.serial = None

        try:
            self.serial = serial.Serial(
                port=port, baudrate=baudrate, timeout=timeout, write_timeout=timeout
            )
            time.sleep(0.5)  # Wait for Mega to be ready

            # Read initial READY message from Mega
            if self.serial.in_waiting > 0:
                response = self.serial.readline().decode("utf-8", errors="ignore").strip()
                if response != "READY":
                    print(f"Warning: Expected READY, got: {response}")
            else:
                print("Warning: No READY message from Mega (may not be connected)")

        except serial.SerialException as e:
            raise RuntimeError(f"Failed to open motor controller on {port}: {e}")

    def _send_command(self, command: str) -> CommandResult:
        """Send command to Mega and wait for response.

        Args:
            command: Command string (e.g., "move_forward")

        Returns:
            CommandResult with status and optional message
        """
        if not self.serial or not self.serial.is_open:
            return CommandResult(CommandStatus.DISCONNECTED, "Serial port not open")

        try:
            # Send command with newline
            self.serial.write(f"{command}\n".encode("utf-8"))
            self.serial.flush()

            # Read response with timeout
            start = time.time()
            response = ""
            while time.time() - start < self.timeout:
                if self.serial.in_waiting > 0:
                    response = self.serial.readline().decode("utf-8", errors="ignore").strip()
                    break
                time.sleep(0.01)

            if not response:
                return CommandResult(CommandStatus.TIMEOUT, f"No response after {self.timeout}s")

            # Parse response
            if response.startswith("OK"):
                return CommandResult(CommandStatus.OK)
            elif response.startswith("ERROR"):
                return CommandResult(CommandStatus.ERROR, response)
            else:
                return CommandResult(CommandStatus.ERROR, f"Unexpected response: {response}")

        except serial.SerialException as e:
            return CommandResult(CommandStatus.ERROR, f"Serial error: {e}")
        except Exception as e:
            return CommandResult(CommandStatus.ERROR, f"Unexpected error: {e}")

    def move_forward(self) -> CommandResult:
        """Move robot forward."""
        return self._send_command("move_forward")

    def move_backward(self) -> CommandResult:
        """Move robot backward."""
        return self._send_command("move_backward")

    def turn_left(self) -> CommandResult:
        """Rotate robot left."""
        return self._send_command("turn_left")

    def turn_right(self) -> CommandResult:
        """Rotate robot right."""
        return self._send_command("turn_right")

    def stop(self) -> CommandResult:
        """Stop all motors."""
        return self._send_command("stop")

    def close(self) -> None:
        """Close serial connection."""
        if self.serial and self.serial.is_open:
            self.stop()
            self.serial.close()

    def __enter__(self):
        """Context manager entry."""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.close()
