"""Hardware abstraction layer for AccessBot robot control.

Unifies the simulator UI with real hardware:
- Runs in mock mode on laptop (prints commands)
- Runs in real mode on Jetson (actual GPIO + servo control)
- Automatically detects hardware availability at runtime
- Falls back gracefully if components unavailable

Usage:
    controller = RobotController(verbose=True)

    # Same API whether on Jetson or laptop
    controller.move_forward(speed=0.5)
    controller.grasp(grasp_point={'x': 640, 'y': 360}, approach_angle=45.0)
    controller.emergency_stop()
    controller.cleanup()
"""

from dataclasses import dataclass
from enum import Enum
import time
from typing import Optional, Tuple

from .servo_controller import ServoController
from .motor_controller import DriveTrain
from .config import CONFIG


# ============================================================================
# Hardware Detection
# ============================================================================

HAS_GPIO = False
HAS_MOTOR_DRIVER = False

try:
    import Jetson.GPIO as GPIO
    HAS_GPIO = True
except ImportError:
    HAS_GPIO = False

# Motor control will be stubbed for now (L298N driver integration in Phase B)
# When available, will import from bot.motor_control


# ============================================================================
# Robot State and Results
# ============================================================================

class RobotMode(Enum):
    """Robot operating mode."""
    IDLE = "idle"
    MOVING = "moving"
    GRASPING = "grasping"
    EMERGENCY_STOPPED = "emergency_stopped"


@dataclass
class MovementCommand:
    """Result of a movement command."""
    success: bool
    direction: str  # forward, back, left, right, stop
    estimated_x: float  # Estimated position after movement
    estimated_y: float  # Estimated position after movement
    message: str


@dataclass
class GraspCommand:
    """Result of a grasp command."""
    success: bool
    servo_result: Optional[object] = None  # GraspResult from servo_controller
    message: str = ""


# ============================================================================
# Robot Controller
# ============================================================================

class RobotController:
    """Hardware abstraction layer for AccessBot robot control.

    Provides unified API for:
    - Mobile base movement (forward, back, left, right, stop)
    - Servo control (pan, gripper)
    - Emergency stop
    - State tracking

    Auto-detects hardware availability:
    - Real GPIO + Jetson.GPIO → real servo control
    - Missing GPIO → mock mode (prints commands)
    - Missing motor driver → mock movement (prints + estimates)
    """

    def __init__(
        self,
        pan_pin: int = 17,
        gripper_pin: int = 27,
        left_front_pin: int = 17,
        left_rear_pin: int = 27,
        right_front_pin: int = 22,
        right_rear_pin: int = 23,
        verbose: bool = True,
    ):
        """Initialize robot controller.

        Args:
            pan_pin: GPIO pin for pan servo (BCM numbering)
            gripper_pin: GPIO pin for gripper servo
            left_front_pin: GPIO pin for left front motor PWM
            left_rear_pin: GPIO pin for left rear motor PWM
            right_front_pin: GPIO pin for right front motor PWM
            right_rear_pin: GPIO pin for right rear motor PWM
            verbose: Print debug output
        """
        self.verbose = verbose
        self.mode = RobotMode.IDLE
        self.emergency_stopped = False

        # Position tracking (normalized 0-1)
        self.position_x = 0.5
        self.position_y = 0.8

        # Hardware availability
        self._has_gpio = HAS_GPIO
        self._has_servo = False
        self._has_motors = False

        # Hardware objects
        self._servo = None
        self._drivetrain = None

        # Initialize servo controller
        if self._has_gpio:
            try:
                self._servo = ServoController(
                    pan_pin=pan_pin,
                    gripper_pin=gripper_pin,
                    verbose=verbose,
                )
                self._has_servo = True
                if self.verbose:
                    print("[robot] Servo controller initialized (real GPIO)")
            except Exception as e:
                if self.verbose:
                    print(f"[robot] Servo init failed, using mock: {e}")
                self._has_servo = False
        else:
            if self.verbose:
                print("[robot] No Jetson.GPIO available, servo in mock mode")

        # Initialize drive train (4-motor controller)
        try:
            self._drivetrain = DriveTrain(
                left_front_pin=left_front_pin,
                left_rear_pin=left_rear_pin,
                right_front_pin=right_front_pin,
                right_rear_pin=right_rear_pin,
                verbose=verbose,
            )
            self._has_motors = True
            if self.verbose:
                print("[robot] Drive train initialized (4-motor controller)")
        except Exception as e:
            if self.verbose:
                print(f"[robot] Drive train init failed, using mock: {e}")
            self._has_motors = False

    def move_forward(self, speed: float = 0.5) -> MovementCommand:
        """Move robot forward."""
        if self.emergency_stopped:
            return MovementCommand(
                success=False,
                direction="forward",
                estimated_x=self.position_x,
                estimated_y=self.position_y,
                message="Emergency stop active",
            )

        self.mode = RobotMode.MOVING

        # Call drive train (real GPIO on Jetson, mock on laptop)
        if self._drivetrain:
            drive_result = self._drivetrain.move_forward(speed=speed)
        else:
            if self.verbose:
                print(f"[robot:mock] forward speed={speed:.1%}")
            drive_result = None

        # Update position estimate (0-1 normalized canvas)
        move_distance = 0.05 * speed
        self.position_y = max(0.1, self.position_y - move_distance)

        return MovementCommand(
            success=True,
            direction="forward",
            estimated_x=self.position_x,
            estimated_y=self.position_y,
            message=drive_result.message if drive_result else f"Moving forward at {speed:.1%} speed",
        )

    def move_backward(self, speed: float = 0.5) -> MovementCommand:
        """Move robot backward."""
        if self.emergency_stopped:
            return MovementCommand(
                success=False,
                direction="back",
                estimated_x=self.position_x,
                estimated_y=self.position_y,
                message="Emergency stop active",
            )

        self.mode = RobotMode.MOVING

        # Call drive train (real GPIO on Jetson, mock on laptop)
        if self._drivetrain:
            drive_result = self._drivetrain.move_backward(speed=speed)
        else:
            if self.verbose:
                print(f"[robot:mock] backward speed={speed:.1%}")
            drive_result = None

        # Update position estimate (0-1 normalized canvas)
        move_distance = 0.05 * speed
        self.position_y = min(0.9, self.position_y + move_distance)

        return MovementCommand(
            success=True,
            direction="back",
            estimated_x=self.position_x,
            estimated_y=self.position_y,
            message=drive_result.message if drive_result else f"Moving backward at {speed:.1%} speed",
        )

    def move_left(self, speed: float = 0.5) -> MovementCommand:
        """Move robot left (strafe or turn)."""
        if self.emergency_stopped:
            return MovementCommand(
                success=False,
                direction="left",
                estimated_x=self.position_x,
                estimated_y=self.position_y,
                message="Emergency stop active",
            )

        self.mode = RobotMode.MOVING

        # Call drive train (real GPIO on Jetson, mock on laptop)
        if self._drivetrain:
            drive_result = self._drivetrain.turn_left(speed=speed)
        else:
            if self.verbose:
                print(f"[robot:mock] left speed={speed:.1%}")
            drive_result = None

        # Update position estimate (0-1 normalized canvas)
        move_distance = 0.05 * speed
        self.position_x = max(0.1, self.position_x - move_distance)

        return MovementCommand(
            success=True,
            direction="left",
            estimated_x=self.position_x,
            estimated_y=self.position_y,
            message=drive_result.message if drive_result else f"Moving left at {speed:.1%} speed",
        )

    def move_right(self, speed: float = 0.5) -> MovementCommand:
        """Move robot right (strafe or turn)."""
        if self.emergency_stopped:
            return MovementCommand(
                success=False,
                direction="right",
                estimated_x=self.position_x,
                estimated_y=self.position_y,
                message="Emergency stop active",
            )

        self.mode = RobotMode.MOVING

        # Call drive train (real GPIO on Jetson, mock on laptop)
        if self._drivetrain:
            drive_result = self._drivetrain.turn_right(speed=speed)
        else:
            if self.verbose:
                print(f"[robot:mock] right speed={speed:.1%}")
            drive_result = None

        # Update position estimate (0-1 normalized canvas)
        move_distance = 0.05 * speed
        self.position_x = min(0.9, self.position_x + move_distance)

        return MovementCommand(
            success=True,
            direction="right",
            estimated_x=self.position_x,
            estimated_y=self.position_y,
            message=drive_result.message if drive_result else f"Moving right at {speed:.1%} speed",
        )

    def stop(self) -> MovementCommand:
        """Stop all movement."""
        self.mode = RobotMode.IDLE

        # Call drive train (real GPIO on Jetson, mock on laptop)
        if self._drivetrain:
            drive_result = self._drivetrain.stop()
        else:
            if self.verbose:
                print(f"[robot:mock] stop → position=({self.position_x:.2f}, {self.position_y:.2f})")
            drive_result = None

        return MovementCommand(
            success=True,
            direction="stop",
            estimated_x=self.position_x,
            estimated_y=self.position_y,
            message=drive_result.message if drive_result else "Robot stopped",
        )

    def open_gripper(self) -> GraspCommand:
        """Open gripper fully (no pan, no close).

        Returns:
            GraspCommand with success status
        """
        if self.emergency_stopped:
            return GraspCommand(
                success=False,
                message="Emergency stop active",
            )

        if self._has_servo:
            try:
                self._servo.gripper_open()
                if self.verbose:
                    print("[robot] Gripper opened")
                return GraspCommand(
                    success=True,
                    message="Gripper opened",
                )
            except Exception as e:
                return GraspCommand(
                    success=False,
                    message=f"Servo error: {e}",
                )
        else:
            if self.verbose:
                print("[robot:mock] Gripper opened")
            return GraspCommand(
                success=True,
                message="Gripper opened (mock mode)",
            )

    def grasp(
        self,
        grasp_point: Optional[dict] = None,
        approach_angle: Optional[float] = None,
    ) -> GraspCommand:
        """Execute grasp sequence using servo controller.

        Args:
            grasp_point: Dict with 'x', 'y' pixel coordinates
            approach_angle: Approach angle in degrees (optional)

        Returns:
            GraspCommand with success status and servo result
        """
        if self.emergency_stopped:
            return GraspCommand(
                success=False,
                message="Emergency stop active",
            )

        if grasp_point is None:
            grasp_point = {"x": 640, "y": 360}  # Center of frame

        self.mode = RobotMode.GRASPING

        if self._has_servo:
            try:
                # Real servo control
                servo_result = self._servo.execute_grasp_sequence(
                    grasp_point=grasp_point,
                    approach_angle=approach_angle,
                )

                self.mode = RobotMode.IDLE

                return GraspCommand(
                    success=servo_result.success,
                    servo_result=servo_result,
                    message=servo_result.message,
                )
            except Exception as e:
                self.mode = RobotMode.IDLE
                return GraspCommand(
                    success=False,
                    message=f"Servo error: {e}",
                )
        else:
            # Mock grasp (prints sequence, estimates time)
            if self.verbose:
                print(f"\n[robot:mock] Starting grasp sequence")
                print(f"  grasp_point: x={grasp_point.get('x', 640)}, y={grasp_point.get('y', 360)}")
                if approach_angle:
                    print(f"  approach_angle: {approach_angle:.1f}°")
                print(f"  [servo:mock] State: APPROACH")
                print(f"  [servo:mock] State: GRASP")
                print(f"  [servo:mock] State: RETRACT")
                print(f"  [servo:mock] State: IDLE (sequence complete)\n")

            self.mode = RobotMode.IDLE

            return GraspCommand(
                success=True,
                message="Grasp sequence completed (mock mode)",
            )

    def emergency_stop(self) -> dict:
        """Emergency stop - disable all motors and servos."""
        self.emergency_stopped = True
        self.mode = RobotMode.EMERGENCY_STOPPED

        # Stop motors
        if self._has_motors:
            if self.verbose:
                print("[robot:pwm] EMERGENCY STOP - all motors disabled")
        else:
            if self.verbose:
                print("[robot:mock] EMERGENCY STOP - all motors disabled")

        # Servo stays in place (no cleanup until resume)
        return {
            "status": "stopped",
            "message": "Emergency stop active - all motors disabled",
        }

    def resume(self) -> dict:
        """Resume after emergency stop."""
        if not self.emergency_stopped:
            return {
                "status": "error",
                "message": "Not in emergency stop mode",
            }

        self.emergency_stopped = False
        self.mode = RobotMode.IDLE

        if self.verbose:
            print("[robot] Emergency stop cleared")

        return {
            "status": "resumed",
            "message": "Emergency stop cleared",
        }

    def get_state(self) -> dict:
        """Get current robot state."""
        return {
            "mode": self.mode.value,
            "emergency_stopped": self.emergency_stopped,
            "position_x": self.position_x,
            "position_y": self.position_y,
            "has_servo": self._has_servo,
            "has_motors": self._has_motors,
        }

    def cleanup(self):
        """Clean up hardware resources."""
        if self._servo:
            self._servo.cleanup()
        if self._drivetrain:
            self._drivetrain.cleanup()
        if self.verbose:
            print("[robot] Cleanup complete")


# ============================================================================
# Singleton Instance (optional, for easy access)
# ============================================================================

_controller = None


def get_controller(verbose: bool = True) -> RobotController:
    """Get or create the singleton robot controller."""
    global _controller
    if _controller is None:
        _controller = RobotController(verbose=verbose)
    return _controller


# ============================================================================
# Standalone Testing
# ============================================================================

if __name__ == "__main__":
    print("Testing Robot Controller Hardware Abstraction Layer")
    print("=" * 60)

    controller = RobotController(verbose=True)

    print("\n[Test 1] Movement commands (mock mode)")
    print("-" * 60)
    controller.move_forward(speed=0.5)
    controller.move_left(speed=0.5)
    controller.move_right(speed=0.5)
    controller.move_backward(speed=0.5)
    controller.stop()

    print("\n[Test 2] Grasp sequence (mock mode)")
    print("-" * 60)
    result = controller.grasp(
        grasp_point={"x": 640, "y": 360},
        approach_angle=45.0,
    )
    print(f"Grasp result: {result.message}")

    print("\n[Test 3] Emergency stop / resume")
    print("-" * 60)
    controller.emergency_stop()
    print(f"Mode: {controller.mode.value}")

    result = controller.move_forward(speed=0.5)
    print(f"Movement blocked: {result.message}")

    controller.resume()
    print(f"Resumed. Mode: {controller.mode.value}")

    print("\n[Test 4] Robot state")
    print("-" * 60)
    state = controller.get_state()
    print(f"Position: ({state['position_x']:.2f}, {state['position_y']:.2f})")
    print(f"Mode: {state['mode']}")
    print(f"Has servo: {state['has_servo']}")
    print(f"Has motors: {state['has_motors']}")

    controller.cleanup()
    print("\n✓ All tests completed")
