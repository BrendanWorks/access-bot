"""Servo controller for Molmo2-ER grasp execution on Jetson Orin Nano.

Controls two MG996R servos via GPIO PWM:
- Servo 1 (Pan): Left-right positioning based on image X coordinate
- Servo 2 (Gripper): Open/close based on grasp sequence

Takes Molmo2-ER output (pixel coordinates + approach angle) and converts to servo commands.

Usage:
    controller = ServoController(pan_pin=17, gripper_pin=27)
    result = controller.execute_grasp_sequence(
        grasp_point={'x': 640, 'y': 480},
        approach_angle=45.0
    )
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass
from enum import Enum
from typing import Optional

# Try to import GPIO, fallback to mock if not available
try:
    import Jetson.GPIO as GPIO

    HAS_GPIO = True
except ImportError:
    HAS_GPIO = False


class ServoState(Enum):
    """State machine for gripper control."""

    IDLE = "idle"
    APPROACH = "approach"
    GRASP = "grasp"
    RETRACT = "retract"


@dataclass
class GraspPoint:
    """Pixel coordinates for target grasp location."""

    x: int  # Pixel X (0 = left edge, max = right edge)
    y: int  # Pixel Y (0 = top, max = bottom) — not currently used


@dataclass
class GraspResult:
    """Result of a grasp execution sequence."""

    success: bool
    state: ServoState
    pan_angle: float
    gripper_angle: float
    sequence_time_ms: float
    message: str


# ============================================================================
# CALIBRATION CONSTANTS — Update these after hardware wiring
# ============================================================================

# Camera sensor specifications
FOV_HORIZONTAL_DEG = 64.0  # Astra Pro RGB horizontal FOV — verify physically before demo

# Servo angle ranges (degrees)
PAN_MIN_ANGLE = 0.0  # Leftmost
PAN_MAX_ANGLE = 180.0  # Rightmost
PAN_CENTER_ANGLE = 90.0  # Neutral (straight ahead)

GRIPPER_OPEN_ANGLE = 180.0  # Fully open
GRIPPER_CLOSE_ANGLE = 0.0  # Fully closed
GRIPPER_NEUTRAL_ANGLE = 90.0  # Default position

# Camera frame dimensions (matches camera.py)
CAMERA_WIDTH = 1280
CAMERA_HEIGHT = 720


# ============================================================================
# Pixel-to-Pan-Angle Conversion (Pinhole Camera Model)
# ============================================================================

def _pixel_x_to_pan_angle(x_pixel: int) -> float:
    """Convert image X pixel coordinate to pan servo angle using pinhole camera model.

    Uses the Astra Pro RGB camera's horizontal FOV (64°) to compute the angle
    from the optical axis via proper focal length calculation.

    Args:
        x_pixel: Pixel X coordinate (0 = left edge, CAMERA_WIDTH = right edge)

    Returns:
        Pan servo angle in degrees (0° = left, 90° = center, 180° = right)
    """
    # Clamp to valid range
    x = max(0, min(CAMERA_WIDTH, x_pixel))

    # Compute focal length in pixels from FOV and sensor width
    focal_length_px = (CAMERA_WIDTH / 2.0) / math.tan(math.radians(FOV_HORIZONTAL_DEG / 2.0))

    # Compute angle from optical axis via pinhole model: atan((x - cx) / f)
    angle_rad = math.atan((x - CAMERA_WIDTH / 2.0) / focal_length_px)

    # Convert to degrees and offset by 90° (servo center)
    pan_angle_deg = math.degrees(angle_rad) + 90.0

    # Clamp to servo limits
    return max(PAN_MIN_ANGLE, min(PAN_MAX_ANGLE, pan_angle_deg))


# Timing constants (seconds)
SERVO_MOVE_TIME = 0.5  # Time for servo to reach target position
GRIPPER_DWELL_TIME = 0.3  # Time to hold gripper closed before retract
APPROACH_DWELL_TIME = 0.2  # Time to wait at approach position before grasping

# ============================================================================
# GPIO PWM Configuration
# ============================================================================

PWM_FREQUENCY = 50  # Standard servo frequency (Hz)
PWM_MIN_DUTY = 5.0  # ~1ms pulse (0°)
PWM_MAX_DUTY = 10.0  # ~2ms pulse (180°)

# Convert angle (0-180) to PWM duty cycle (5-10%)
def _angle_to_pwm_duty(angle: float) -> float:
    """Convert servo angle to PWM duty cycle percentage."""
    # 0° = 5%, 180° = 10% (standard servo control)
    angle = max(0.0, min(180.0, angle))
    duty = PWM_MIN_DUTY + (angle / 180.0) * (PWM_MAX_DUTY - PWM_MIN_DUTY)
    return duty


# ============================================================================
# ServoController Class
# ============================================================================


class ServoController:
    """Controls two MG996R servos for grasp execution."""

    def __init__(
        self,
        pan_pin: int,
        gripper_pin: int,
        verbose: bool = True,
    ):
        """Initialize servo controller.

        Args:
            pan_pin: GPIO pin number for pan servo (BCM numbering)
            gripper_pin: GPIO pin number for gripper servo
            verbose: Print debug output to console
        """
        self.pan_pin = pan_pin
        self.gripper_pin = gripper_pin
        self.verbose = verbose

        self.state = ServoState.IDLE
        self.pan_angle = PAN_CENTER_ANGLE
        self.gripper_angle = GRIPPER_NEUTRAL_ANGLE

        self._mock = not HAS_GPIO
        self._pan_pwm = None
        self._gripper_pwm = None

        if not self._mock:
            self._setup_gpio()

    def _setup_gpio(self):
        """Initialize GPIO pins and PWM."""
        if self.verbose:
            print("[servo] Setting up GPIO pins")

        GPIO.setmode(GPIO.BCM)
        GPIO.setwarnings(False)

        # Setup pins as outputs
        for pin in (self.pan_pin, self.gripper_pin):
            GPIO.setup(pin, GPIO.OUT)

        # Create PWM objects
        self._pan_pwm = GPIO.PWM(self.pan_pin, PWM_FREQUENCY)
        self._gripper_pwm = GPIO.PWM(self.gripper_pin, PWM_FREQUENCY)

        # Start with neutral positions
        self._pan_pwm.start(_angle_to_pwm_duty(PAN_CENTER_ANGLE))
        self._gripper_pwm.start(_angle_to_pwm_duty(GRIPPER_NEUTRAL_ANGLE))

        if self.verbose:
            print(f"[servo] GPIO initialized: pan_pin={self.pan_pin}, gripper_pin={self.gripper_pin}")

    def pan_to_pixel(self, x_pixel: int) -> float:
        """Convert image X pixel to pan angle and move servo.

        Args:
            x_pixel: X coordinate in image (0 = left, CAMERA_WIDTH = right)

        Returns:
            Pan angle in degrees (0-180)
        """
        angle = _pixel_x_to_pan_angle(x_pixel)
        self._set_pan_angle(angle)
        return angle

    def _set_pan_angle(self, angle: float):
        """Set pan servo to target angle."""
        angle = max(PAN_MIN_ANGLE, min(PAN_MAX_ANGLE, angle))
        self.pan_angle = angle

        duty = _angle_to_pwm_duty(angle)

        if self._mock:
            if self.verbose:
                print(f"[servo:mock] pan_angle={angle:.1f}° (duty={duty:.1f}%)")
        else:
            self._pan_pwm.ChangeDutyCycle(duty)
            if self.verbose:
                print(f"[servo:pwm] pan_angle={angle:.1f}° (duty={duty:.1f}%)")

    def gripper_open(self):
        """Open gripper fully."""
        self._set_gripper_angle(GRIPPER_OPEN_ANGLE)

    def gripper_close(self):
        """Close gripper fully."""
        self._set_gripper_angle(GRIPPER_CLOSE_ANGLE)

    def gripper_neutral(self):
        """Return gripper to neutral position."""
        self._set_gripper_angle(GRIPPER_NEUTRAL_ANGLE)

    def _set_gripper_angle(self, angle: float):
        """Set gripper servo to target angle."""
        angle = max(0.0, min(180.0, angle))
        self.gripper_angle = angle

        duty = _angle_to_pwm_duty(angle)

        if self._mock:
            if self.verbose:
                print(f"[servo:mock] gripper_angle={angle:.1f}° (duty={duty:.1f}%)")
        else:
            self._gripper_pwm.ChangeDutyCycle(duty)
            if self.verbose:
                print(f"[servo:pwm] gripper_angle={angle:.1f}° (duty={duty:.1f}%)")

    def execute_grasp_sequence(
        self,
        grasp_point: dict | GraspPoint,
        approach_angle: Optional[float] = None,
    ) -> GraspResult:
        """Execute full grasp sequence: approach → grasp → retract.

        State machine:
            IDLE → APPROACH: Pan to target X, open gripper
                  ↓
            APPROACH: Wait for servo to settle
                  ↓
            GRASP: Close gripper, dwell
                  ↓
            RETRACT: Return to neutral
                  ↓
            IDLE: Done

        Args:
            grasp_point: Dict or GraspPoint with 'x', 'y' pixel coordinates
            approach_angle: Optional approach angle (currently logged but not used)

        Returns:
            GraspResult with success status, final state, angles, and timing
        """
        t0 = time.time()

        try:
            # Parse input
            if isinstance(grasp_point, dict):
                x_pixel = grasp_point.get("x", CAMERA_WIDTH // 2)
                y_pixel = grasp_point.get("y", CAMERA_HEIGHT // 2)
            else:
                x_pixel = grasp_point.x
                y_pixel = grasp_point.y

            if self.verbose:
                print(f"\n[servo] Starting grasp sequence")
                print(f"  grasp_point: x={x_pixel}, y={y_pixel}")
                if approach_angle is not None:
                    print(f"  approach_angle: {approach_angle:.1f}°")

            # State 1: APPROACH
            self.state = ServoState.APPROACH
            if self.verbose:
                print(f"[servo] State: {self.state.value.upper()}")

            # Pan to target X position
            pan_angle = self.pan_to_pixel(x_pixel)
            if self.verbose:
                print(f"  → Panning to x={x_pixel} (angle={pan_angle:.1f}°)")

            # Open gripper
            self.gripper_open()
            if self.verbose:
                print(f"  → Opening gripper")

            # Wait for servo movement
            time.sleep(APPROACH_DWELL_TIME)

            # State 2: GRASP
            self.state = ServoState.GRASP
            if self.verbose:
                print(f"[servo] State: {self.state.value.upper()}")

            # Close gripper
            self.gripper_close()
            if self.verbose:
                print(f"  → Closing gripper")

            # Dwell with gripper closed
            time.sleep(GRIPPER_DWELL_TIME)

            # State 3: RETRACT
            self.state = ServoState.RETRACT
            if self.verbose:
                print(f"[servo] State: {self.state.value.upper()}")

            # Return to neutral
            self._set_pan_angle(PAN_CENTER_ANGLE)
            self.gripper_neutral()
            if self.verbose:
                print(f"  → Returning to neutral (pan={PAN_CENTER_ANGLE:.1f}°, gripper open)")

            # Wait for return movement
            time.sleep(SERVO_MOVE_TIME)

            # State 4: IDLE (complete)
            self.state = ServoState.IDLE
            if self.verbose:
                print(f"[servo] State: {self.state.value.upper()} (sequence complete)\n")

            latency_ms = (time.time() - t0) * 1000

            return GraspResult(
                success=True,
                state=self.state,
                pan_angle=self.pan_angle,
                gripper_angle=self.gripper_angle,
                sequence_time_ms=latency_ms,
                message="Grasp sequence completed successfully",
            )

        except Exception as e:
            latency_ms = (time.time() - t0) * 1000
            self.state = ServoState.IDLE

            return GraspResult(
                success=False,
                state=self.state,
                pan_angle=self.pan_angle,
                gripper_angle=self.gripper_angle,
                sequence_time_ms=latency_ms,
                message=f"Grasp sequence failed: {e}",
            )

    def cleanup(self):
        """Clean up GPIO resources."""
        if not self._mock:
            try:
                if self._pan_pwm:
                    self._pan_pwm.stop()
                if self._gripper_pwm:
                    self._gripper_pwm.stop()
                GPIO.cleanup()
                if self.verbose:
                    print("[servo] GPIO cleaned up")
            except Exception as e:
                print(f"[servo] Error during cleanup: {e}")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.cleanup()


# ============================================================================
# Standalone Testing
# ============================================================================

if __name__ == "__main__":
    print("Testing Servo Controller (Molmo2-ER Grasp)")
    print("=" * 60)

    # Create controller (mock mode since no GPIO available in most dev environments)
    controller = ServoController(pan_pin=17, gripper_pin=27, verbose=True)

    print("\nTest 1: Pan mapping (pixel → angle)")
    print("-" * 60)
    for x_pixel in [0, 320, 640, 960, 1280]:
        angle = controller.pan_to_pixel(x_pixel)
        print(f"  x_pixel={x_pixel:4d} → pan_angle={angle:6.1f}°")

    print("\nTest 2: Grasp sequence (centered target)")
    print("-" * 60)
    result = controller.execute_grasp_sequence(
        grasp_point={"x": 640, "y": 360},
        approach_angle=45.0,
    )
    print(f"\nSequence result:")
    print(f"  Success: {result.success}")
    print(f"  Final state: {result.state.value}")
    print(f"  Pan angle: {result.pan_angle:.1f}°")
    print(f"  Gripper angle: {result.gripper_angle:.1f}°")
    print(f"  Time: {result.sequence_time_ms:.0f}ms")

    print("\nTest 3: Grasp sequence (left target)")
    print("-" * 60)
    result = controller.execute_grasp_sequence(
        grasp_point={"x": 200, "y": 360},
        approach_angle=30.0,
    )
    print(f"\nSequence result: {result.message}")

    print("\n✓ All tests completed")
    controller.cleanup()
