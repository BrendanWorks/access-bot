"""Motor controller for AccessBot mobile base with 4 drive motors.

Controls four independent motors (left pair + right pair) on Jetson Orin Nano:
- Left front motor (GPIO PWM)
- Left rear motor (GPIO PWM)
- Right front motor (GPIO PWM)
- Right rear motor (GPIO PWM)

Provides high-level drive methods (forward, backward, turn) that coordinate all motors.

Mock mode for testing on laptop (prints commands).
Real GPIO PWM mode for Jetson with Jetson.GPIO.

Usage:
    drivetrain = DriveTrain(
        left_front_pin=17, left_rear_pin=27,
        right_front_pin=22, right_rear_pin=23
    )

    drivetrain.move_forward(speed=0.5)  # 50% speed
    drivetrain.turn_left(speed=0.5)
    drivetrain.stop()
    drivetrain.cleanup()
"""

from dataclasses import dataclass
from enum import Enum
from typing import Optional

# Try to import GPIO, fallback to mock if not available
try:
    import Jetson.GPIO as GPIO
    HAS_GPIO = True
except ImportError:
    HAS_GPIO = False


# ============================================================================
# Motor Direction and State
# ============================================================================

class MotorDirection(Enum):
    """Motor rotation direction."""
    FORWARD = "forward"
    BACKWARD = "backward"
    STOPPED = "stopped"


@dataclass
class MotorState:
    """State of a single motor."""
    name: str  # "left_front", "right_rear", etc.
    direction: MotorDirection
    speed: float  # 0.0-1.0
    pwm_duty: float  # 0-100%


@dataclass
class DriveCommand:
    """Result of a drive command."""
    success: bool
    direction: str  # forward, backward, left, right, stop
    speed: float
    message: str


# ============================================================================
# Single Motor Control
# ============================================================================

class Motor:
    """Controls a single motor via GPIO PWM.

    Args:
        name: Motor identifier (e.g., 'left_front')
        pwm_pin: GPIO pin number for PWM (BCM numbering)
        direction_pin_a: GPIO pin for direction control (forward)
        direction_pin_b: GPIO pin for direction control (backward)
        verbose: Print debug output
    """

    def __init__(
        self,
        name: str,
        pwm_pin: int,
        direction_pin_a: Optional[int] = None,
        direction_pin_b: Optional[int] = None,
        verbose: bool = True,
    ):
        self.name = name
        self.pwm_pin = pwm_pin
        self.direction_pin_a = direction_pin_a  # Forward
        self.direction_pin_b = direction_pin_b  # Backward
        self.verbose = verbose

        self.direction = MotorDirection.STOPPED
        self.speed = 0.0
        self.pwm_duty = 0.0

        self._mock = not HAS_GPIO
        self._pwm = None

        if not self._mock:
            self._setup_gpio()

    def _setup_gpio(self):
        """Initialize GPIO pins for this motor."""
        if self.verbose:
            print(f"[motor:{self.name}] Setting up GPIO pins")

        GPIO.setmode(GPIO.BCM)
        GPIO.setwarnings(False)

        # Setup PWM pin
        GPIO.setup(self.pwm_pin, GPIO.OUT)
        self._pwm = GPIO.PWM(self.pwm_pin, 50)  # 50 Hz
        self._pwm.start(0)

        # Setup direction pins if provided
        if self.direction_pin_a is not None:
            GPIO.setup(self.direction_pin_a, GPIO.OUT)
            GPIO.output(self.direction_pin_a, GPIO.LOW)

        if self.direction_pin_b is not None:
            GPIO.setup(self.direction_pin_b, GPIO.OUT)
            GPIO.output(self.direction_pin_b, GPIO.LOW)

        if self.verbose:
            print(f"[motor:{self.name}] GPIO initialized (PWM pin={self.pwm_pin})")

    def set_speed(self, direction: MotorDirection, speed: float):
        """Set motor speed and direction.

        Args:
            direction: MotorDirection.FORWARD, BACKWARD, or STOPPED
            speed: 0.0 (stopped) to 1.0 (full speed)
        """
        # Clamp speed to valid range
        speed = max(0.0, min(1.0, speed))

        # Convert to PWM duty cycle (0-100%)
        pwm_duty = speed * 100.0

        self.direction = direction
        self.speed = speed
        self.pwm_duty = pwm_duty

        if self._mock:
            # Mock mode: print command
            if self.verbose:
                print(
                    f"[motor:{self.name}:mock] {direction.value.upper()} "
                    f"speed={speed:.1%} (duty={pwm_duty:.1f}%)"
                )
        else:
            # Real GPIO mode
            if self.direction_pin_a is not None and self.direction_pin_b is not None:
                # Set direction using direction pins
                if direction == MotorDirection.FORWARD:
                    GPIO.output(self.direction_pin_a, GPIO.HIGH)
                    GPIO.output(self.direction_pin_b, GPIO.LOW)
                elif direction == MotorDirection.BACKWARD:
                    GPIO.output(self.direction_pin_a, GPIO.LOW)
                    GPIO.output(self.direction_pin_b, GPIO.HIGH)
                else:  # STOPPED
                    GPIO.output(self.direction_pin_a, GPIO.LOW)
                    GPIO.output(self.direction_pin_b, GPIO.LOW)

            # Set speed via PWM
            if self._pwm:
                self._pwm.ChangeDutyCycle(pwm_duty)

            if self.verbose:
                print(
                    f"[motor:{self.name}:pwm] {direction.value.upper()} "
                    f"speed={speed:.1%} (duty={pwm_duty:.1f}%)"
                )

    def stop(self):
        """Stop motor (speed = 0)."""
        self.set_speed(MotorDirection.STOPPED, 0.0)

    def get_state(self) -> MotorState:
        """Get current motor state."""
        return MotorState(
            name=self.name,
            direction=self.direction,
            speed=self.speed,
            pwm_duty=self.pwm_duty,
        )

    def cleanup(self):
        """Clean up GPIO resources."""
        if not self._mock:
            try:
                self.stop()
                if self._pwm:
                    self._pwm.stop()
                GPIO.cleanup()
                if self.verbose:
                    print(f"[motor:{self.name}] GPIO cleaned up")
            except Exception as e:
                print(f"[motor:{self.name}] Error during cleanup: {e}")


# ============================================================================
# Four-Motor Drive Train
# ============================================================================

class DriveTrain:
    """Controls four-motor drive train (left pair + right pair).

    Provides high-level movement methods that coordinate all motors:
    - move_forward(speed): All motors forward
    - move_backward(speed): All motors backward
    - turn_left(speed): Left side slower, right side faster
    - turn_right(speed): Right side slower, left side faster
    - stop(): All motors stop
    """

    def __init__(
        self,
        left_front_pin: int,
        left_rear_pin: int,
        right_front_pin: int,
        right_rear_pin: int,
        left_front_dir_a: Optional[int] = None,
        left_front_dir_b: Optional[int] = None,
        left_rear_dir_a: Optional[int] = None,
        left_rear_dir_b: Optional[int] = None,
        right_front_dir_a: Optional[int] = None,
        right_front_dir_b: Optional[int] = None,
        right_rear_dir_a: Optional[int] = None,
        right_rear_dir_b: Optional[int] = None,
        verbose: bool = True,
    ):
        """Initialize four-motor drive train.

        Args:
            left_front_pin: GPIO PWM pin for left front motor
            left_rear_pin: GPIO PWM pin for left rear motor
            right_front_pin: GPIO PWM pin for right front motor
            right_rear_pin: GPIO PWM pin for right rear motor
            left_front_dir_a/b: Direction control pins (optional, for L298N driver)
            ... (same for other motors)
            verbose: Print debug output
        """
        self.verbose = verbose

        # Create motor objects
        self.left_front = Motor(
            "left_front",
            left_front_pin,
            left_front_dir_a,
            left_front_dir_b,
            verbose,
        )
        self.left_rear = Motor(
            "left_rear", left_rear_pin, left_rear_dir_a, left_rear_dir_b, verbose
        )
        self.right_front = Motor(
            "right_front",
            right_front_pin,
            right_front_dir_a,
            right_front_dir_b,
            verbose,
        )
        self.right_rear = Motor(
            "right_rear",
            right_rear_pin,
            right_rear_dir_a,
            right_rear_dir_b,
            verbose,
        )

        self.motors = [self.left_front, self.left_rear, self.right_front, self.right_rear]

        if self.verbose:
            print("[drivetrain] Four-motor drive train initialized")

    def move_forward(self, speed: float = 0.5) -> DriveCommand:
        """Move forward (all motors forward).

        Args:
            speed: 0.0 (stopped) to 1.0 (full speed)

        Returns:
            DriveCommand with success status and message
        """
        if self.verbose:
            print(f"\n[drivetrain] FORWARD @ {speed:.1%} speed")

        self.left_front.set_speed(MotorDirection.FORWARD, speed)
        self.left_rear.set_speed(MotorDirection.FORWARD, speed)
        self.right_front.set_speed(MotorDirection.FORWARD, speed)
        self.right_rear.set_speed(MotorDirection.FORWARD, speed)

        return DriveCommand(
            success=True,
            direction="forward",
            speed=speed,
            message=f"Moving forward at {speed:.1%} speed",
        )

    def move_backward(self, speed: float = 0.5) -> DriveCommand:
        """Move backward (all motors backward).

        Args:
            speed: 0.0 (stopped) to 1.0 (full speed)

        Returns:
            DriveCommand with success status and message
        """
        if self.verbose:
            print(f"\n[drivetrain] BACKWARD @ {speed:.1%} speed")

        self.left_front.set_speed(MotorDirection.BACKWARD, speed)
        self.left_rear.set_speed(MotorDirection.BACKWARD, speed)
        self.right_front.set_speed(MotorDirection.BACKWARD, speed)
        self.right_rear.set_speed(MotorDirection.BACKWARD, speed)

        return DriveCommand(
            success=True,
            direction="backward",
            speed=speed,
            message=f"Moving backward at {speed:.1%} speed",
        )

    def turn_left(self, speed: float = 0.5) -> DriveCommand:
        """Turn left (right side faster, left side slower).

        Args:
            speed: 0.0 (stopped) to 1.0 (full speed)

        Returns:
            DriveCommand with success status and message
        """
        if self.verbose:
            print(f"\n[drivetrain] TURN LEFT @ {speed:.1%} speed")

        # Left side at reduced speed (or stopped for sharp turn)
        left_speed = speed * 0.3  # Left side 30% of speed

        # Right side at full speed
        right_speed = speed

        self.left_front.set_speed(MotorDirection.FORWARD, left_speed)
        self.left_rear.set_speed(MotorDirection.FORWARD, left_speed)
        self.right_front.set_speed(MotorDirection.FORWARD, right_speed)
        self.right_rear.set_speed(MotorDirection.FORWARD, right_speed)

        return DriveCommand(
            success=True,
            direction="left",
            speed=speed,
            message=f"Turning left at {speed:.1%} speed",
        )

    def turn_right(self, speed: float = 0.5) -> DriveCommand:
        """Turn right (left side faster, right side slower).

        Args:
            speed: 0.0 (stopped) to 1.0 (full speed)

        Returns:
            DriveCommand with success status and message
        """
        if self.verbose:
            print(f"\n[drivetrain] TURN RIGHT @ {speed:.1%} speed")

        # Left side at full speed
        left_speed = speed

        # Right side at reduced speed (or stopped for sharp turn)
        right_speed = speed * 0.3  # Right side 30% of speed

        self.left_front.set_speed(MotorDirection.FORWARD, left_speed)
        self.left_rear.set_speed(MotorDirection.FORWARD, left_speed)
        self.right_front.set_speed(MotorDirection.FORWARD, right_speed)
        self.right_rear.set_speed(MotorDirection.FORWARD, right_speed)

        return DriveCommand(
            success=True,
            direction="right",
            speed=speed,
            message=f"Turning right at {speed:.1%} speed",
        )

    def stop(self) -> DriveCommand:
        """Stop all motors."""
        if self.verbose:
            print(f"\n[drivetrain] STOP")

        for motor in self.motors:
            motor.stop()

        return DriveCommand(
            success=True,
            direction="stop",
            speed=0.0,
            message="All motors stopped",
        )

    def get_state(self) -> dict:
        """Get state of all motors."""
        return {
            "left_front": self.left_front.get_state(),
            "left_rear": self.left_rear.get_state(),
            "right_front": self.right_front.get_state(),
            "right_rear": self.right_rear.get_state(),
        }

    def cleanup(self):
        """Clean up GPIO resources for all motors."""
        if self.verbose:
            print("[drivetrain] Cleaning up all motors...")
        for motor in self.motors:
            motor.cleanup()


# ============================================================================
# Standalone Testing
# ============================================================================

if __name__ == "__main__":
    print("Testing Motor Controller (4-Motor Drive Train)")
    print("=" * 60)

    # Create drive train (mock mode since no GPIO on laptop)
    drivetrain = DriveTrain(
        left_front_pin=17,
        left_rear_pin=27,
        right_front_pin=22,
        right_rear_pin=23,
        verbose=True,
    )

    print("\nTest 1: Forward movement")
    print("-" * 60)
    drivetrain.move_forward(speed=0.5)

    print("\nTest 2: Backward movement")
    print("-" * 60)
    drivetrain.move_backward(speed=0.5)

    print("\nTest 3: Turn left")
    print("-" * 60)
    drivetrain.turn_left(speed=0.5)

    print("\nTest 4: Turn right")
    print("-" * 60)
    drivetrain.turn_right(speed=0.5)

    print("\nTest 5: Stop")
    print("-" * 60)
    drivetrain.stop()

    print("\nTest 6: Motor state")
    print("-" * 60)
    state = drivetrain.get_state()
    for motor_name, motor_state in state.items():
        print(
            f"  {motor_name}: {motor_state.direction.value} @ {motor_state.speed:.1%}"
        )

    drivetrain.cleanup()
    print("\n✓ All tests completed")
