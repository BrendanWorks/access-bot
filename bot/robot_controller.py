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
import math
import time
from typing import Optional, Tuple

from .arduino_unified import ArduinoUnified
from .config import CONFIG
from .servo_controller import _pixel_x_to_pan_angle, PAN_CENTER_ANGLE

# Claw hold angle for grasping (0=open, 90=neutral, 180=full close).
# Calibrated on the bottle July 25 2026 by sweeping 60/80/100/120/140/160
# with the grippy jaw wrap fitted: it holds from 60, and everything above
# 80 was stall force with no gain in grip. 65 is the lowest angle that
# held on a tug test, plus a margin.
#
# LOWERED 65 -> 30 on July 25 2026. The sweep above is superseded, and the
# relationship it implies is BACKWARDS. Read this before "fixing" the angle up.
#
# The sweep measured static grip on a tug test and picked the lowest angle that
# resisted a pull. But the failure mode is not the bottle pulling free. It is the
# servo going limp: commanded angle held, nothing sent, and the jaws drift open
# on their own. Verified with an empty claw — at 65 the servo could not hold an
# UNLOADED position for five seconds, so no amount of clamping was ever the fix.
#
# What actually predicts failure is stall current. A higher command means the
# servo strains harder against the object, draws more from the shared LM2596 5V
# rail (Jetson + Astra Pro are on it too), browns out, and releases. Measured
# the same afternoon:
#   65  -> released ~10cm into RETREAT; on the bench, drifted open in ~5s
#   80  -> released at the same ~10cm, i.e. +23% force changed nothing
#   30  -> held the bottle through ~12m of driving and 8 in-place turns
# In-place turns are the highest-current maneuver, but the drive motors run on
# their own battery pack, not this rail, so turns do not load it. The 12m run
# shows the grip holds under motion, not that the rail has headroom.
#
# So: if grip fails, go DOWN, not up. The floor is where the jaws stop touching
# the object at all. The real fix is a separate regulator for the servo with a
# common ground; until then 30 is the working value. See
# docs/archive/HANDOFF_07252026_GRIP_CALIBRATION.md.
#
# This only sets the autonomy grasp. The UI's manual claw button still
# goes through the CLOSE alias, which the firmware hardcodes to 180.
GRASP_CLAW_ANGLE = 30

# Rear-left wheel encoder calibration (see bot/m2_motor_controller/.../
# m2_motor_servo_controller.ino v4.3 and the accessbot_rear_left_encoder memory).
# Bench-calibrated via bot/encoder_distance_test.py against tape measurements.
ENCODER_WHEEL_DIAMETER_MM = 67.5
ENCODER_PPR = 10
ENCODER_MM_PER_TICK = math.pi * ENCODER_WHEEL_DIAMETER_MM / ENCODER_PPR  # ~21.21mm/tick

# Bench tests (500/1000/2000/3000mm, July 3 2026) showed a flat ~80mm overshoot
# regardless of target distance — the signature of a fixed stop-latency/coast
# effect at the one speed move_forward_distance() drives at, not a wrong
# mm/tick constant. Compensate by stopping the tick-poll loop this much early.
# NOTE: calibrated at that fixed speed only — re-bench if drive speed changes.
#
# Re-calibrated July 4 2026 after fixing two unrelated hardware faults (a
# loose/slipping rear-left wheel, and an intermittent motor-driver channel
# that could ignore stop entirely): with 80mm of compensation, 5 consecutive
# 1000mm floor runs landed consistently ~40-50mm over target. Bumping to
# 125mm overcorrected to ~35mm under -- steeper than 1:1, likely because
# stopping the tick-poll loop earlier catches the robot before it's fully
# ramped up to cruising speed, so it carries less momentum/coasts less.
# 105mm landed within ~1cm over at 1000mm; nudged to 110mm and validated
# across the full range: 1000mm within ~1cm, 2000mm ~2cm over (x3), 3000mm
# ~2.5-3cm over then dead-on (x3). Holds well from 1-3m at this drive speed.
STOP_OVERSHOOT_MM = 110.0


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
        pan_pin: int = 12,
        gripper_pin: int = 13,
        left_front_pin: int = 17,
        left_rear_pin: int = 27,
        right_front_pin: int = 22,
        right_rear_pin: int = 23,
        verbose: bool = True,
        motor_controller=None,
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
            motor_controller: Optional existing MotorController to reuse
                (shares Flask's serial connection instead of opening a new one)
        """
        self.verbose = verbose
        self.mode = RobotMode.IDLE
        self.emergency_stopped = False

        # Position tracking (normalized 0-1)
        self.position_x = 0.5
        self.position_y = 0.8

        # Hardware availability (unified: Arduino handles both motors and servo)
        self._has_arduino = False

        # Hardware object (single connection for motors + servo)
        self._arduino = None
        self._owns_arduino = False  # Track if we created it (and should close it)

        # Initialize unified Arduino controller (motors + servo on same Arduino)
        if motor_controller is not None:
            # Reuse the existing connection from Flask (e.g. /dev/ttyACM1) instead
            # of opening a second connection to the same Arduino.
            self._arduino = motor_controller
            self._has_arduino = True
            self._owns_arduino = False  # ← Don't close shared resource
            if self.verbose:
                print("[robot] Reusing existing MotorController connection (no new Arduino connection opened)")
        else:
            try:
                self._arduino = ArduinoUnified()
                self._has_arduino = True
                self._owns_arduino = True  # ← We created it, we close it
                if self.verbose:
                    print("[robot] Unified Arduino controller initialized (motors + servo)")
            except Exception as e:
                if self.verbose:
                    print(f"[robot] Arduino init failed, using mock: {e}")
                self._has_arduino = False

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

        # Send motor command via Arduino
        message = ""
        if self._has_arduino:
            success = self._arduino.move_forward()
            message = "Moving forward" if success else "Forward command failed"
        else:
            if self.verbose:
                print(f"[robot:mock] forward speed={speed:.1%}")
            message = f"Moving forward at {speed:.1%} speed (mock)"

        # Update position estimate (0-1 normalized canvas)
        move_distance = 0.05 * speed
        self.position_y = max(0.1, self.position_y - move_distance)

        return MovementCommand(
            success=True,
            direction="forward",
            estimated_x=self.position_x,
            estimated_y=self.position_y,
            message=message,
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

        # Send motor command via Arduino
        message = ""
        if self._has_arduino:
            success = self._arduino.move_backward()
            message = "Moving backward" if success else "Backward command failed"
        else:
            if self.verbose:
                print(f"[robot:mock] backward speed={speed:.1%}")
            message = f"Moving backward at {speed:.1%} speed (mock)"

        # Update position estimate (0-1 normalized canvas)
        move_distance = 0.05 * speed
        self.position_y = min(0.9, self.position_y + move_distance)

        return MovementCommand(
            success=True,
            direction="back",
            estimated_x=self.position_x,
            estimated_y=self.position_y,
            message=message,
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

        # Send motor command via Arduino
        message = ""
        if self._has_arduino:
            success = self._arduino.turn_left()
            message = "Turning left" if success else "Left turn command failed"
        else:
            if self.verbose:
                print(f"[robot:mock] left speed={speed:.1%}")
            message = f"Moving left at {speed:.1%} speed (mock)"

        # Update position estimate (0-1 normalized canvas)
        move_distance = 0.05 * speed
        self.position_x = max(0.1, self.position_x - move_distance)

        return MovementCommand(
            success=True,
            direction="left",
            estimated_x=self.position_x,
            estimated_y=self.position_y,
            message=message,
        )

    def move_left_fast(self) -> MovementCommand:
        """Turn robot left at fast speed (PWM 240) -- turn_left()/move_left()
        above are hardcoded to the "normal" preset (PWM 160) regardless of
        any speed argument, which isn't enough torque to actually rotate the
        chassis for some in-place turns (confirmed live: normal-speed turns
        stalled -- motor audibly straining with zero measured rotation --
        while the manual control UI's turn buttons, which have always called
        turn_left_fast()/turn_right_fast() directly, work fine). Use this
        instead of move_left() wherever an in-place turn actually needs to
        move the chassis, not just bump it.
        """
        if self.emergency_stopped:
            return MovementCommand(
                success=False,
                direction="left",
                estimated_x=self.position_x,
                estimated_y=self.position_y,
                message="Emergency stop active",
            )

        self.mode = RobotMode.MOVING

        message = ""
        if self._has_arduino:
            success = self._arduino.turn_left_fast()
            message = "Turning left (fast)" if success else "Left turn (fast) command failed"
        else:
            if self.verbose:
                print(f"[robot:mock] left (fast)")
            message = "Moving left at fast speed (mock)"

        move_distance = 0.05
        self.position_x = max(0.1, self.position_x - move_distance)

        return MovementCommand(
            success=True,
            direction="left",
            estimated_x=self.position_x,
            estimated_y=self.position_y,
            message=message,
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

        # Send motor command via Arduino
        message = ""
        if self._has_arduino:
            success = self._arduino.turn_right()
            message = "Turning right" if success else "Right turn command failed"
        else:
            if self.verbose:
                print(f"[robot:mock] right speed={speed:.1%}")
            message = f"Moving right at {speed:.1%} speed (mock)"

        # Update position estimate (0-1 normalized canvas)
        move_distance = 0.05 * speed
        self.position_x = min(0.9, self.position_x + move_distance)

        return MovementCommand(
            success=True,
            direction="right",
            estimated_x=self.position_x,
            estimated_y=self.position_y,
            message=message,
        )

    def move_right_fast(self) -> MovementCommand:
        """Turn robot right at fast speed (PWM 240) -- see move_left_fast()
        for why this exists instead of move_right(speed=...)."""
        if self.emergency_stopped:
            return MovementCommand(
                success=False,
                direction="right",
                estimated_x=self.position_x,
                estimated_y=self.position_y,
                message="Emergency stop active",
            )

        self.mode = RobotMode.MOVING

        message = ""
        if self._has_arduino:
            success = self._arduino.turn_right_fast()
            message = "Turning right (fast)" if success else "Right turn (fast) command failed"
        else:
            if self.verbose:
                print(f"[robot:mock] right (fast)")
            message = "Moving right at fast speed (mock)"

        move_distance = 0.05
        self.position_x = min(0.9, self.position_x + move_distance)

        return MovementCommand(
            success=True,
            direction="right",
            estimated_x=self.position_x,
            estimated_y=self.position_y,
            message=message,
        )

    def _stop_verified(self, max_resends: int = 5) -> int:
        """Stop and verify via encoder that motion actually ceased.

        The motor driver intermittently ignores stop commands; resend until
        the tick count stops advancing. Returns the number of resends used.
        """
        self._arduino.stop()
        resends = 0
        last_ticks = self._arduino.get_tick_count()
        for _ in range(max_resends):
            time.sleep(0.3)
            ticks = self._arduino.get_tick_count()
            if ticks is None or last_ticks is None or ticks == last_ticks:
                break
            resends += 1
            if self.verbose:
                print(f"[robot] ⚠ Still moving after stop ({last_ticks}→{ticks} ticks), resending stop ({resends}/{max_resends})")
            self._arduino.stop()
            last_ticks = ticks
        return resends

    def move_forward_distance(
        self,
        distance_mm: float,
        poll_interval_s: float = 0.1,
        timeout_s: float = 30.0,
    ) -> MovementCommand:
        """Drive forward until the rear-left wheel encoder reports distance_mm
        traveled, polling real-time tick counts instead of estimating a fixed
        time pulse from an assumed speed. Falls back to a time-based estimate
        in mock mode (no Arduino/encoder available).
        """
        if self.emergency_stopped:
            return MovementCommand(
                success=False,
                direction="forward",
                estimated_x=self.position_x,
                estimated_y=self.position_y,
                message="Emergency stop active",
            )

        if not self._has_arduino:
            fallback_speed_mm_s = 180.0
            move_time = distance_mm / fallback_speed_mm_s
            if self.verbose:
                print(f"[robot:mock] forward {distance_mm:.0f}mm (~{move_time:.2f}s, no encoder)")
            time.sleep(move_time)
            self.position_y = max(0.1, self.position_y - 0.05)
            return MovementCommand(
                success=True,
                direction="forward",
                estimated_x=self.position_x,
                estimated_y=self.position_y,
                message=f"Moved ~{distance_mm:.0f}mm (mock, time-estimated)",
            )

        self.mode = RobotMode.MOVING

        # Coast/stop-latency overshoot is flat regardless of distance (see
        # STOP_OVERSHOOT_MM comment), so stop the poll loop this much early.
        # If the remaining distance is already within the coast margin, don't
        # drive at all — moving would just add more overshoot on top of it.
        effective_target_mm = max(distance_mm - STOP_OVERSHOOT_MM, 0.0)
        if effective_target_mm <= 0.0:
            message = (
                f"Requested {distance_mm:.0f}mm is within the "
                f"{STOP_OVERSHOOT_MM:.0f}mm stop-coast margin — not moving"
            )
            if self.verbose:
                print(f"[robot] move_forward_distance: {message}")
            return MovementCommand(
                success=True,
                direction="forward",
                estimated_x=self.position_x,
                estimated_y=self.position_y,
                message=message,
            )

        if not self._arduino.reset_distance():
            return MovementCommand(
                success=False,
                direction="forward",
                estimated_x=self.position_x,
                estimated_y=self.position_y,
                message="Failed to reset encoder before move",
            )

        if not self._arduino.move_forward():
            return MovementCommand(
                success=False,
                direction="forward",
                estimated_x=self.position_x,
                estimated_y=self.position_y,
                message="Failed to start forward motor command",
            )

        start_time = time.time()
        traveled_mm = 0.0
        ticks = 0
        timed_out = False

        while traveled_mm < effective_target_mm:
            if time.time() - start_time > timeout_s:
                timed_out = True
                break
            reading = self._arduino.get_tick_count()
            if reading is not None:
                ticks = reading
                traveled_mm = ticks * ENCODER_MM_PER_TICK
            time.sleep(poll_interval_s)

        self._stop_verified()

        message = (
            f"Traveled {traveled_mm:.0f}mm toward {distance_mm:.0f}mm target "
            f"(stopped {STOP_OVERSHOOT_MM:.0f}mm early for coast margin, {ticks} ticks)"
            + (" — TIMED OUT" if timed_out else "")
        )
        if self.verbose:
            print(f"[robot] move_forward_distance: {message}")

        self.position_y = max(0.1, self.position_y - 0.05 * min(traveled_mm / max(distance_mm, 1), 1))

        return MovementCommand(
            success=not timed_out,
            direction="forward",
            estimated_x=self.position_x,
            estimated_y=self.position_y,
            message=message,
        )

    def move_backward_distance(
        self,
        distance_mm: float,
        poll_interval_s: float = 0.1,
        timeout_s: float = 30.0,
    ) -> MovementCommand:
        """Drive backward until the rear-left wheel encoder reports distance_mm
        traveled. Mirror of move_forward_distance (the encoder reports tick
        magnitude regardless of direction).
        """
        if self.emergency_stopped:
            return MovementCommand(
                success=False,
                direction="backward",
                estimated_x=self.position_x,
                estimated_y=self.position_y,
                message="Emergency stop active",
            )

        if not self._has_arduino:
            fallback_speed_mm_s = 180.0
            move_time = distance_mm / fallback_speed_mm_s
            if self.verbose:
                print(f"[robot:mock] backward {distance_mm:.0f}mm (~{move_time:.2f}s, no encoder)")
            time.sleep(move_time)
            self.position_y = min(0.9, self.position_y + 0.05)
            return MovementCommand(
                success=True,
                direction="backward",
                estimated_x=self.position_x,
                estimated_y=self.position_y,
                message=f"Moved ~{distance_mm:.0f}mm (mock, time-estimated)",
            )

        self.mode = RobotMode.MOVING

        effective_target_mm = max(distance_mm - STOP_OVERSHOOT_MM, 0.0)
        if effective_target_mm <= 0.0:
            message = (
                f"Requested {distance_mm:.0f}mm is within the "
                f"{STOP_OVERSHOOT_MM:.0f}mm stop-coast margin — not moving"
            )
            if self.verbose:
                print(f"[robot] move_backward_distance: {message}")
            return MovementCommand(
                success=True,
                direction="backward",
                estimated_x=self.position_x,
                estimated_y=self.position_y,
                message=message,
            )

        if not self._arduino.reset_distance():
            return MovementCommand(
                success=False,
                direction="backward",
                estimated_x=self.position_x,
                estimated_y=self.position_y,
                message="Failed to reset encoder before move",
            )

        if not self._arduino.move_backward():
            return MovementCommand(
                success=False,
                direction="backward",
                estimated_x=self.position_x,
                estimated_y=self.position_y,
                message="Failed to start backward motor command",
            )

        start_time = time.time()
        traveled_mm = 0.0
        ticks = 0
        timed_out = False

        while traveled_mm < effective_target_mm:
            if time.time() - start_time > timeout_s:
                timed_out = True
                break
            reading = self._arduino.get_tick_count()
            if reading is not None:
                ticks = reading
                traveled_mm = ticks * ENCODER_MM_PER_TICK
            time.sleep(poll_interval_s)

        self._stop_verified()

        message = (
            f"Traveled {traveled_mm:.0f}mm toward {distance_mm:.0f}mm target "
            f"(stopped {STOP_OVERSHOOT_MM:.0f}mm early for coast margin, {ticks} ticks)"
            + (" — TIMED OUT" if timed_out else "")
        )
        if self.verbose:
            print(f"[robot] move_backward_distance: {message}")

        self.position_y = min(0.9, self.position_y + 0.05 * min(traveled_mm / max(distance_mm, 1), 1))

        return MovementCommand(
            success=not timed_out,
            direction="backward",
            estimated_x=self.position_x,
            estimated_y=self.position_y,
            message=message,
        )

    def stop(self) -> MovementCommand:
        """Stop all movement."""
        self.mode = RobotMode.IDLE

        # Send stop command via Arduino
        message = ""
        if self._has_arduino:
            success = self._arduino.stop()
            message = "Robot stopped" if success else "Stop command failed"
        else:
            if self.verbose:
                print(f"[robot:mock] stop → position=({self.position_x:.2f}, {self.position_y:.2f})")
            message = "Robot stopped (mock)"

        return MovementCommand(
            success=True,
            direction="stop",
            estimated_x=self.position_x,
            estimated_y=self.position_y,
            message=message,
        )

    def open_claw(self) -> GraspCommand:
        """Open claw (release gripper).

        Returns:
            GraspCommand with success status
        """
        if self.emergency_stopped:
            return GraspCommand(
                success=False,
                message="Emergency stop active",
            )

        if self._has_arduino:
            try:
                result = self._arduino.open_claw()
                if self.verbose:
                    print("[robot] Claw opened")
                return GraspCommand(
                    success=result.success if hasattr(result, 'success') else result,
                    message=result.message if hasattr(result, 'message') else "Claw opened",
                )
            except Exception as e:
                if self.verbose:
                    print(f"[robot] Claw open error: {e}")
                return GraspCommand(
                    success=False,
                    message=f"Claw open error: {e}",
                )
        else:
            if self.verbose:
                print("[robot:mock] Claw opened")
            return GraspCommand(
                success=True,
                message="Claw opened (mock mode)",
            )

    def close_claw(self) -> GraspCommand:
        """Close claw (grip object).

        Returns:
            GraspCommand with success status
        """
        if self.emergency_stopped:
            return GraspCommand(
                success=False,
                message="Emergency stop active",
            )

        if self._has_arduino:
            try:
                result = self._arduino.close_claw()
                if self.verbose:
                    print("[robot] Claw closed")
                return GraspCommand(
                    success=result.success if hasattr(result, 'success') else result,
                    message=result.message if hasattr(result, 'message') else "Claw closed",
                )
            except Exception as e:
                if self.verbose:
                    print(f"[robot] Claw close error: {e}")
                return GraspCommand(
                    success=False,
                    message=f"Claw close error: {e}",
                )
        else:
            if self.verbose:
                print("[robot:mock] Claw closed")
            return GraspCommand(
                success=True,
                message="Claw closed (mock mode)",
            )

    def move_servo(self, angle: int) -> GraspCommand:
        """Move pan servo to angle (0-180°).

        Args:
            angle: Target angle in degrees (0-180)

        Returns:
            GraspCommand with success status
        """
        if self.emergency_stopped:
            return GraspCommand(
                success=False,
                message="Emergency stop active",
            )

        if angle < 0 or angle > 180:
            return GraspCommand(
                success=False,
                message=f"Angle must be 0-180, got {angle}",
            )

        if self._has_arduino:
            try:
                result = self._arduino.move_servo(angle)
                if self.verbose:
                    print(f"[robot] Servo moved to {angle}°")
                return GraspCommand(
                    success=result.success if hasattr(result, 'success') else result,
                    message=result.message if hasattr(result, 'message') else f"Servo moved to {angle}°",
                )
            except Exception as e:
                if self.verbose:
                    print(f"[robot] Servo move error: {e}")
                return GraspCommand(
                    success=False,
                    message=f"Servo move error: {e}",
                )
        else:
            if self.verbose:
                print(f"[robot:mock] Servo moved to {angle}°")
            return GraspCommand(
                success=True,
                message=f"Servo moved to {angle}° (mock mode)",
            )

    def open_gripper(self) -> GraspCommand:
        """Open gripper fully (claw to 180°).

        Returns:
            GraspCommand with success status
        """
        if self.emergency_stopped:
            return GraspCommand(
                success=False,
                message="Emergency stop active",
            )

        if self._has_arduino:
            try:
                success = self._arduino.open_claw()
                if self.verbose:
                    print("[robot] Gripper opened")
                return GraspCommand(
                    success=success,
                    message="Gripper opened" if success else "Failed to open gripper",
                )
            except Exception as e:
                if self.verbose:
                    print(f"[robot] Servo error: {e}")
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
        """Execute grasp sequence using Arduino servo controller.

        Args:
            grasp_point: Dict with 'x', 'y' pixel coordinates (optional, for logging)
            approach_angle: Approach angle in degrees (optional, for logging)

        Returns:
            GraspCommand with success status
        """
        if self.emergency_stopped:
            return GraspCommand(
                success=False,
                message="Emergency stop active",
            )

        if grasp_point is None:
            grasp_point = {"x": 640, "y": 360}  # Center of frame

        self.mode = RobotMode.GRASPING

        if self._has_arduino:
            try:
                if self.verbose:
                    print(f"[robot] Starting grasp sequence")
                    print(f"  grasp_point: x={grasp_point.get('x', 640)}, y={grasp_point.get('y', 360)}")
                    if approach_angle:
                        print(f"  approach_angle: {approach_angle:.1f}°")

                # Compute pan angle from grasp point X coordinate, or fall back to center
                grasp_x = grasp_point.get('x') if grasp_point else None
                if grasp_x is not None:
                    pan_angle = _pixel_x_to_pan_angle(int(grasp_x))
                else:
                    pan_angle = PAN_CENTER_ANGLE

                if self.verbose:
                    print(f"  computed pan_angle: {pan_angle:.1f}°")

                # Execute grasp: pan → close. Claw stays closed so the object
                # is held through RETREAT; DROP opens it via open_gripper().
                # NOTE: do NOT write pan_angle here. Pan and gripper are the
                # same physical servo, so a pan write opens the claw — on a
                # retry that drops the object the previous attempt grasped.
                self._arduino.move_servo(GRASP_CLAW_ANGLE)
                if self.verbose:
                    print(f"  [robot] Claw gripping at angle {GRASP_CLAW_ANGLE}")
                time.sleep(0.5)

                self.mode = RobotMode.IDLE

                if self.verbose:
                    print(f"  [robot] Grasp sequence complete\n")

                return GraspCommand(
                    success=True,
                    message="Grasp sequence completed",
                )
            except Exception as e:
                self.mode = RobotMode.IDLE
                if self.verbose:
                    print(f"[robot] Servo error: {e}")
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

                # Compute pan angle from grasp point X coordinate, or fall back to center
                grasp_x = grasp_point.get('x') if grasp_point else None
                if grasp_x is not None:
                    pan_angle = _pixel_x_to_pan_angle(int(grasp_x))
                else:
                    pan_angle = PAN_CENTER_ANGLE

                print(f"  computed pan_angle: {pan_angle:.1f}°")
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
        if self._has_arduino:
            try:
                self._arduino.stop()
                if self.verbose:
                    print("[robot] EMERGENCY STOP - all motors disabled")
            except Exception as e:
                if self.verbose:
                    print(f"[robot] Emergency stop error: {e}")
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
            "has_arduino": self._has_arduino,
        }

    def cleanup(self):
        """Clean up hardware resources."""
        if self._arduino and self._owns_arduino:
            # Only close if we created it (not a shared resource from Flask)
            try:
                self._arduino.close()
                if self.verbose:
                    print("[robot] Closed Arduino connection")
            except Exception as e:
                if self.verbose:
                    print(f"[robot] Error closing Arduino: {e}")
        elif self._arduino:
            # Shared resource: don't close, just log
            if self.verbose:
                print("[robot] Skipping close (shared MotorController from Flask)")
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
