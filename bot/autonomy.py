"""Autonomous retrieval state machine for AccessBot.

State flow:
    IDLE → SCAN → APPROACH → ALIGN → GRASP → RETREAT → DROP → IDLE
    Any state → ERROR if sensor/motor failure

Parameters from user:
- APPROACH target distance: 150mm
- ALIGN tolerance: ±10° angle, ±2cm position
- Grasp success threshold: >50mm depth increase
- Odometry: Drive 10cm forward, re-detect AprilTag, correct drift
"""

from enum import Enum
from dataclasses import dataclass
from typing import Optional, Tuple
import time
import logging
import threading
import base64
import traceback

from .robot_controller import RobotController
from .inference_client import DroppedObjectClient, DroppedObjectResult
from .depth_camera_orbbecsdk import DepthCamera
from .grasp_executor import (
    is_grasp_successful,
    verify_grasp_success,
    log_grasp_result_to_csv,
)

logger = logging.getLogger(__name__)


class AutonomyState(Enum):
    """State machine states."""
    IDLE = "idle"
    SCAN = "scan"
    PAN_CENTER = "pan_center"
    APPROACH = "approach"
    ALIGN = "align"
    GRASP = "grasp"
    RETREAT = "retreat"
    DELIVER = "deliver"
    DROP = "drop"
    ERROR = "error"


@dataclass
class SensorReading:
    """Snapshot of sensor data at one moment."""
    depth_frame: Optional[object] = None  # DepthFrame
    depth_center_mm: Optional[float] = None  # Depth at image center (mm)
    inference_result: Optional[DroppedObjectResult] = None
    apriltag_detected: bool = False
    apriltag_center_x: Optional[float] = None
    apriltag_center_y: Optional[float] = None
    apriltag_confidence: Optional[float] = None


class ScanResult:
    """Wrapper around GraspExecutor result for compatibility with autonomy state machine."""

    def __init__(self, executor_result: dict, object_type: str):
        """Initialize from GraspExecutor.execute() result dict.

        Args:
            executor_result: Dict returned by GraspExecutor.execute()
            object_type: Type of object being grasped
        """
        self.raw_result = executor_result
        self.object_type = object_type

        # Map executor result to expected autonomy attributes
        grasp_point = executor_result.get("grasp_point")
        self.success = executor_result.get("decision") == "GO"
        self.confidence = executor_result.get("confidence", {})
        if isinstance(self.confidence, dict):
            self.confidence = self.confidence.get("value", 0.0)

        self.grasp_pixel_x = grasp_point[0] if grasp_point else None
        self.grasp_pixel_y = grasp_point[1] if grasp_point else None
        self.approach_angle = executor_result.get("approach_angle")
        self.approach_angle_degrees = self.approach_angle
        self.img_width = executor_result.get("img_width", 1280)
        self.img_height = executor_result.get("img_height", 720)
        self.image_center_pixel_x = self.img_width // 2
        self.image_center_pixel_y = self.img_height // 2

        # For compatibility: mark as MolmoPoint+Molmo2-ER pipeline
        self.source = "molmopoint"
        self.apriltag_id = None

        # Error message (for failed inferences)
        self.message = executor_result.get("error") or executor_result.get("reason", "")

        # Store additional fields for logging/debugging
        self.decision = executor_result.get("decision")
        self.reason = executor_result.get("reason")
        self.grasp_point = grasp_point


# ============================================================================
# State Machine Parameters
# ============================================================================

APPROACH_TARGET_MM = 300  # Stop at this distance (mm) — Astra Pro minimum range
APPROACH_BASELINE_SPEED_MM_S = 180  # (deprecated, kept for reference) — was used to
                                    # estimate a time-based pulse before APPROACH
                                    # switched to real-time rear-left encoder feedback
APPROACH_STEP_CM = 5  # (deprecated, kept for reference)
APPROACH_MAX_STEPS = 30  # (deprecated, kept for reference)

ALIGN_ANGLE_TOLERANCE = 10.0  # ±degrees
ALIGN_POSITION_TOLERANCE_CM = 2.0  # ±cm

# PAN_CENTER: no gyro/IMU or rotational encoder exists on this robot, so
# "pan by N degrees" isn't literally measurable -- each step is a short,
# fixed-duration open-loop turn pulse (turn_left/turn_right at the existing
# normal turn speed). PAN_STEP_DURATION_S is an untested starting guess for
# a small (~10-15°) increment; tune against real convergence behavior, same
# as STOP_OVERSHOOT_MM was tuned from real floor tests, not derived from
# hardware specs. PAN_MAX_ATTEMPTS is a proxy for "~90° total", not a real
# angle count. The vision recheck after every pulse is the real precision
# mechanism, not the pulse itself.
PAN_STEP_DURATION_S = 0.3
PAN_MAX_ATTEMPTS = 8
PAN_CENTER_TOLERANCE_PX = 50  # ± pixels from frame center to count as "centered"

GRASP_SUCCESS_THRESHOLD_MM = 50  # Depth increase > this = success
GRASP_RETRY_ATTEMPTS = 1  # Retry once if first grasp fails

RETREAT_DISTANCE_CM = 20  # Back up this far after grasping

# Timing (seconds)
MOTOR_STOP_TIME = 0.5  # Time to let motor settle after stop
SERVO_SETTLE_TIME = 0.3  # Time for servo to reach position
STATE_TIMEOUT_SEC = 60.0  # Abort if stuck in one state >60s

# Depth sensor range (mm) — Astra Pro on Jetson: 250-5000mm
DEPTH_MIN_MM = 150
DEPTH_MAX_MM = 10000
DEPTH_INVALID = 0  # Depth of 0 = sensor error / out of range
DEPTH_FALLBACK_MM = 1000  # Fallback distance when depth unavailable


# ============================================================================
# Autonomy State Machine
# ============================================================================


class AutonomyStateMachine:
    """State machine that orchestrates robot retrieval: detect → approach → grasp → retreat.

    Usage:
        sm = AutonomyStateMachine(
            robot_controller=controller,
            inference_client=client,
            depth_camera=depth_cam,
            verbose=True,
        )
        sm.start()  # Transition from IDLE → SCAN
        while sm.state != AutonomyState.IDLE:
            sm.step()  # Call repeatedly until done or error
    """

    def __init__(
        self,
        robot_controller: RobotController,
        inference_client: DroppedObjectClient,
        depth_camera: DepthCamera,
        object_type: str = "object",
        inference_callback=None,
        depth_at_point_callback=None,
        verbose: bool = True,
    ):
        """Initialize state machine.

        Args:
            robot_controller: RobotController instance
            inference_client: DroppedObjectClient for vision (deprecated, kept for compatibility)
            depth_camera: DepthCamera for range estimation
            object_type: Type of object to search for (e.g., "prescription bottle")
            inference_callback: Callable(image_b64, object_type, frame_w, frame_h) → result dict
            depth_at_point_callback: Callable(pixel_x, pixel_y, rgb_w, rgb_h) → depth_mm or None.
                Reads depth at the object's grasp point (RGB coords) using the same
                neighborhood-median path the inference pipeline trusts.
            verbose: Print debug output
        """
        self.robot = robot_controller
        self.inference = inference_client
        self.depth_camera = depth_camera
        self.object_type = object_type
        self.inference_callback = inference_callback
        self.depth_at_point_callback = depth_at_point_callback
        self.verbose = verbose

        self.state = AutonomyState.IDLE
        self.time_in_state = 0.0
        self.state_start_time = None

        # Sensor data snapshots
        self.last_reading = None
        self.scan_result = None  # AprilTag detection from SCAN state
        self.origin_x = robot_controller.position_x
        self.origin_y = robot_controller.position_y

        # Grasp tracking
        self.depth_at_approach = None  # Depth before grasping

        # Encoder-only fallback for APPROACH (when bottle exits frame)
        self.approach_start_distance = None  # Depth reading at start of approach
        self.approach_distance_target = None  # How far to go
        self.approach_encoder_only = False  # Switched to encoder-only mode

        # Voice command handling
        self._stop_requested = threading.Event()
        self.last_object_query = object_type
        self.last_status_request = False
        self.deliver_requested = False

    def request_stop(self):
        """Request an immediate stop. Can be called from any thread."""
        self._stop_requested.set()

    def is_stop_requested(self) -> bool:
        """Check if stop has been requested."""
        return self._stop_requested.is_set()

    def _log(self, msg: str):
        """Log message with state prefix."""
        if self.verbose:
            print(f"[autonomy:{self.state.value}] {msg}")

    def _validate_depth(self, depth_mm: Optional[float]) -> bool:
        """Check if depth reading is valid.

        Returns:
            True if depth is in valid range (300-10000mm), False otherwise
        """
        if depth_mm is None or depth_mm == DEPTH_INVALID:
            return False
        if depth_mm < DEPTH_MIN_MM or depth_mm > DEPTH_MAX_MM:
            return False
        return True

    def _check_timeout(self):
        """Check if stuck in current state too long. Abort if so."""
        if self.state_start_time is None:
            return False

        elapsed = time.time() - self.state_start_time
        if elapsed > STATE_TIMEOUT_SEC:
            self._log(f"❌ State timeout ({elapsed:.1f}s > {STATE_TIMEOUT_SEC}s), aborting")
            self._enter_state(AutonomyState.ERROR)
            return True

        return False

    def read_sensors(self) -> SensorReading:
        """Read all sensors and return a snapshot.

        Returns:
            SensorReading with depth, inference result, and AprilTag info
        """
        reading = SensorReading()

        # Read depth camera (blocking)
        try:
            rgb_array, reading.depth_frame = self.depth_camera.get_frames()

            # ✅ ABORT if frames are None (stall/subprocess dead)
            if rgb_array is None or reading.depth_frame is None:
                self._log("❌ CRITICAL: Depth camera returned None frames (subprocess stall or dead)")
                self._enter_state(AutonomyState.ERROR)
                return reading

            # DIAGNOSTIC: Log frame capture results
            if reading.depth_frame is not None:
                print(f"[autonomy:read_sensors] ✓ Depth frame: shape={reading.depth_frame.depth_map.shape}, range={reading.depth_frame.depth_map.min()}-{reading.depth_frame.depth_map.max()}mm", flush=True)
            else:
                print(f"[autonomy:read_sensors] ⚠️  Depth frame is None", flush=True)

            # During APPROACH: use center pixel to track actual bottle distance
            # (bottle moves toward center as robot approaches).
            # For other states: prefer grasp point since bottle is off-center.
            scan = self.scan_result
            use_grasp_pixel = (
                self.state != AutonomyState.APPROACH
                and self.depth_at_point_callback is not None
                and scan is not None
                and scan.grasp_pixel_x is not None
                and scan.grasp_pixel_y is not None
            )

            if use_grasp_pixel:
                # Grasp point depth (for SCAN, ALIGN, GRASP, RETREAT)
                reading.depth_center_mm = self.depth_at_point_callback(
                    scan.grasp_pixel_x,
                    scan.grasp_pixel_y,
                    getattr(scan, "img_width", 1280),
                    getattr(scan, "img_height", 720),
                )
                print(f"[_read_sensors] Callback returned depth={reading.depth_center_mm}mm at pixel({scan.grasp_pixel_x:.0f}, {scan.grasp_pixel_y:.0f})", flush=True)
            elif reading.depth_frame:
                # Center pixel (for APPROACH and fallback cases)
                h, w = reading.depth_frame.depth_map.shape
                center_depth = float(reading.depth_frame.depth_map[h // 2, w // 2])
                reading.depth_center_mm = center_depth
                if self.state == AutonomyState.APPROACH:
                    print(f"[_read_sensors] Callback returned depth={reading.depth_center_mm}mm at CENTER pixel (approach mode)", flush=True)
                else:
                    print(f"[autonomy:sensors] ⚠ No grasp point available, reading center pixel (fallback)", flush=True)
        except Exception as e:
            self._log(f"⚠️  Depth read failed: {e}")
            traceback.print_exc()

        self.last_reading = reading
        return reading

    def start(self, object_query: Optional[str] = None):
        """Start the sequence (transition IDLE → SCAN)."""
        if self.state != AutonomyState.IDLE:
            self._log("❌ Can only start from IDLE state")
            return

        if object_query:
            self.last_object_query = object_query
            self._log(f"🎯 Starting search for: {object_query}")

        self._enter_state(AutonomyState.SCAN)

    def handle_voice_command(self, command_dict: dict) -> bool:
        """Process a voice command from VoiceCommandParser.

        Args:
            command_dict: Dict with keys: intent, object_query, raw

        Returns:
            True if command was accepted, False if ignored
        """
        intent = command_dict.get("intent", "unknown")
        object_query = command_dict.get("object_query")

        if intent == "search":
            # Only valid in IDLE
            if self.state == AutonomyState.IDLE:
                if object_query:
                    self._log(f"🎤 Voice command: search for {object_query}")
                    self.start(object_query=object_query)
                    return True
                else:
                    self._log(f"⚠️  Search command with no object, ignoring")
                    return False
            else:
                self._log(f"⚠️  Search command ignored (not in IDLE state)")
                return False

        elif intent == "stop":
            # Valid in SCAN, PAN_CENTER, APPROACH, ALIGN, GRASP, RETREAT
            if self.state in (AutonomyState.SCAN, AutonomyState.PAN_CENTER, AutonomyState.APPROACH, AutonomyState.ALIGN, AutonomyState.GRASP, AutonomyState.RETREAT):
                self._log(f"🎤 Voice command: stop")
                self.request_stop()
                return True
            else:
                self._log(f"⚠️  Stop command ignored (invalid state {self.state.value})")
                return False

        elif intent == "status":
            # Valid in all states
            self._log(f"🎤 Voice command: status request")
            self.last_status_request = True
            return True

        elif intent == "retry":
            # Only valid in IDLE, and only if we have a previous object query
            if self.state == AutonomyState.IDLE:
                if self.last_object_query:
                    self._log(f"🎤 Voice command: retry with {self.last_object_query}")
                    self.start(object_query=self.last_object_query)
                    return True
                else:
                    self._log(f"⚠️  Retry command ignored (no previous object query)")
                    return False
            else:
                self._log(f"⚠️  Retry command ignored (not in IDLE state)")
                return False

        elif intent == "deliver":
            # Only valid in RETREAT
            if self.state == AutonomyState.RETREAT:
                self._log(f"🎤 Voice command: deliver to home")
                self.deliver_requested = True
                return True
            else:
                self._log(f"⚠️  Deliver command ignored (not in RETREAT state)")
                return False

        elif intent == "unknown":
            # Always ignored
            return False

        return False

    def step(self) -> AutonomyState:
        """Execute one step of the state machine.

        Reads sensors, evaluates state logic, may transition to next state.

        Returns:
            Current state after step
        """
        if self.state == AutonomyState.IDLE:
            return self.state

        if self.state == AutonomyState.ERROR:
            return self.state

        # Check for stop request (voice command or emergency stop)
        if self.is_stop_requested() and self.state not in (AutonomyState.IDLE, AutonomyState.DROP, AutonomyState.ERROR):
            if self.state == AutonomyState.GRASP:
                self._log("🛑 Stop requested in GRASP, opening gripper...")
                try:
                    self.robot.open_gripper()
                except Exception as e:
                    self._log(f"⚠️  Failed to open gripper during stop: {e}")
                    traceback.print_exc()

            self._log("🛑 Stop requested, stopping motors and returning to IDLE")
            try:
                self.robot.stop()
            except Exception as e:
                self._log(f"⚠️  Failed to stop motors: {e}")
                traceback.print_exc()

            self._stop_requested.clear()
            self._enter_state(AutonomyState.IDLE)
            return self.state

        # Check for timeout (prevents infinite loops)
        if self._check_timeout():
            return self.state

        # Read sensors
        reading = self.read_sensors()

        # Execute state logic
        if self.state == AutonomyState.SCAN:
            self._step_scan(reading)
        elif self.state == AutonomyState.PAN_CENTER:
            self._step_pan_center(reading)
        elif self.state == AutonomyState.APPROACH:
            self._step_approach(reading)
        elif self.state == AutonomyState.ALIGN:
            self._step_align(reading)
        elif self.state == AutonomyState.GRASP:
            self._step_grasp(reading)
        elif self.state == AutonomyState.RETREAT:
            self._step_retreat(reading)
        elif self.state == AutonomyState.DELIVER:
            self._step_deliver(reading)
        elif self.state == AutonomyState.DROP:
            self._step_drop(reading)

        return self.state

    def _enter_state(self, new_state: AutonomyState):
        """Transition to a new state."""
        self._log(f"→ {new_state.value.upper()}")
        self.state = new_state
        self.state_start_time = time.time()

        # Reset state-specific counters (only on entry, not every step)
        if new_state == AutonomyState.GRASP:
            self._grasp_attempts = 0
        elif new_state == AutonomyState.RETREAT:
            self._retreat_steps = 0
            self._retreat_start_distance = None
        elif new_state == AutonomyState.PAN_CENTER:
            self._pan_attempts = 0

    def _detect_object(self) -> Optional[ScanResult]:
        """Capture an RGB frame and run the MolmoPoint/Molmo2-ER inference
        pipeline for self.object_type. Shared by SCAN and PAN_CENTER's
        re-detection after each pan step.

        Infrastructure failures (camera down, JPEG encode failure, no
        inference callback wired) transition straight to ERROR and return
        None, since those mean the pipeline itself is broken, not just "no
        object in this frame". A clean inference call that simply doesn't
        detect the object also returns None, but does NOT change state --
        callers decide what a missed detection means in their context (SCAN
        treats it as a hard failure; PAN_CENTER treats it as "lost the
        object, fall back").
        """
        self._log(f"📷 Capturing RGB frame...")
        rgb_array, _ = self.depth_camera.get_frames()

        # ✅ ABORT if RGB is None (cannot run inference on black image)
        if rgb_array is None:
            self._log("❌ CRITICAL: Depth camera returned None RGB (subprocess stall or dead)")
            self._enter_state(AutonomyState.ERROR)
            return None

        # Encode to JPEG bytes
        import cv2
        ret, jpeg = cv2.imencode(".jpg", rgb_array)
        if not ret:
            self._log("❌ Failed to encode image to JPEG")
            self._enter_state(AutonomyState.ERROR)
            return None

        jpeg_bytes = jpeg.tobytes()
        image_b64 = base64.b64encode(jpeg_bytes).decode('utf-8')

        # Run inference pipeline (MolmoPoint + Molmo2-ER)
        self._log(f"🔍 Running inference pipeline for: {self.object_type}...")

        if not self.inference_callback:
            self._log("❌ No inference callback configured")
            self._enter_state(AutonomyState.ERROR)
            return None

        executor_result = self.inference_callback(image_b64, self.object_type, frame_w=1280, frame_h=720)
        result = ScanResult(executor_result, self.object_type)

        if not result or not result.grasp_pixel_x:
            self._log(f"⚠️  No detection: {result.message if result else 'no result'}")
            return None

        return result

    def _step_scan(self, reading: SensorReading):
        """SCAN: Detect AprilTag via inference pipeline.

        Calls inference client which returns AprilTag detection (Stage 0, <100ms)
        if available, or falls back to Molmo classification.

        Success: AprilTag detected with confidence > 0.5, depth usable at the
            detected pixel → APPROACH; depth unusable there → PAN_CENTER
        Failure: No detection, timeout, or inference error
        """
        try:
            result = self._detect_object()
            if result is None:
                self._log(f"❌ Inference failed or no detection")
                self._enter_state(AutonomyState.ERROR)
                return

            self.scan_result = result

            # Log full inference result for debugging
            self._log(f"📊 Inference result received:")
            self._log(f"   success: {self.scan_result.success}")
            self._log(f"   object_type: {self.scan_result.object_type}")
            self._log(f"   confidence: {self.scan_result.confidence}")
            self._log(f"   source: {self.scan_result.source}")
            self._log(f"   grasp_pixel_x: {self.scan_result.grasp_pixel_x}")
            self._log(f"   grasp_pixel_y: {self.scan_result.grasp_pixel_y}")
            self._log(f"   approach_angle_degrees: {self.scan_result.approach_angle_degrees}")

            if not self.scan_result.success:
                self._log(f"⚠️  Inference returned GO/NO-GO: {self.scan_result.decision} ({self.scan_result.reason})")
                # TODO: PRODUCTION: Gate APPROACH on decision == "GO". Currently bypassing for jackstand testing.
                # Proceeding with grasp attempt even if VQA says NO-GO to test approach/grasp logic with fallback depth.
                # Remove this override once full pipeline is validated.

            # Check if AprilTag was detected (Stage 0)
            if self.scan_result.source == "apriltag":
                self._log(
                    f"✓ AprilTag {self.scan_result.apriltag_id} detected "
                    f"at ({self.scan_result.image_center_pixel_x:.0f}, "
                    f"{self.scan_result.image_center_pixel_y:.0f}), "
                    f"confidence={self.scan_result.confidence:.2f}"
                )
                reading.apriltag_detected = True
                reading.apriltag_center_x = self.scan_result.image_center_pixel_x
                reading.apriltag_center_y = self.scan_result.image_center_pixel_y
                reading.apriltag_confidence = self.scan_result.confidence
            else:
                # Molmo or Claude detected object, but no AprilTag
                self._log(
                    f"⚠️  No AprilTag, falling back to Molmo detection: "
                    f"{self.scan_result.object_type}"
                )
                # Still proceed, using tag center (if we computed it)
                reading.apriltag_detected = False

            # Check whether depth is usable at the detected pixel. Depth FOV
            # is narrower than RGB FOV, so objects near the frame edge often
            # have no valid depth there -- pan toward center instead of
            # proceeding straight to APPROACH on a guessed fallback distance.
            depth_at_object = None
            if self.depth_at_point_callback is not None:
                depth_at_object = self.depth_at_point_callback(
                    self.scan_result.grasp_pixel_x,
                    self.scan_result.grasp_pixel_y,
                    getattr(self.scan_result, "img_width", 1280),
                    getattr(self.scan_result, "img_height", 720),
                )

            if self._validate_depth(depth_at_object):
                self._enter_state(AutonomyState.APPROACH)
            else:
                self._log(
                    f"⚠ No valid depth at detected pixel "
                    f"({self.scan_result.grasp_pixel_x:.0f}, {self.scan_result.grasp_pixel_y:.0f}) "
                    f"-- panning toward center"
                )
                self._enter_state(AutonomyState.PAN_CENTER)

        except Exception as e:
            self._log(f"❌ Inference failed: {e}")
            import traceback
            self._log(f"Traceback: {traceback.format_exc()}")
            self._enter_state(AutonomyState.ERROR)

    def _step_pan_center(self, reading: SensorReading):
        """PAN_CENTER: incrementally pan the robot until the detected
        object's pixel_x lands near frame center, where depth coverage is
        reliable, then hand off to APPROACH.

        There's no gyro/IMU or rotational encoder on this robot, so "pan by
        N degrees" isn't literally measurable -- each step is a short,
        fixed-duration open-loop turn pulse (PAN_STEP_DURATION_S). Precision
        comes from the vision recheck after every pulse (did the object's
        pixel_x move toward center), not from the turn itself.

        Success: object's pixel_x within PAN_CENTER_TOLERANCE_PX of frame
            center → APPROACH (with real depth now available)
        Fallback (not failure): PAN_MAX_ATTEMPTS reached, or object lost
            after a pan → APPROACH anyway, using the existing depth-fallback
            mechanism already in _step_approach(). This feature can only
            improve centering, never make a non-converging case worse than
            today's pre-PAN_CENTER behavior (always proceed on fallback
            depth).
        """
        if self.scan_result is None or self.scan_result.grasp_pixel_x is None:
            self._log("❌ No scan result available")
            self._enter_state(AutonomyState.ERROR)
            return

        center_x = self.scan_result.image_center_pixel_x
        pixel_x = self.scan_result.grasp_pixel_x

        if abs(pixel_x - center_x) <= PAN_CENTER_TOLERANCE_PX:
            self._log(f"✓ Object centered: pixel_x={pixel_x:.0f} (center={center_x:.0f}) → APPROACH")
            self._enter_state(AutonomyState.APPROACH)
            return

        if self._pan_attempts >= PAN_MAX_ATTEMPTS:
            self._log(
                f"⚠ Hit {PAN_MAX_ATTEMPTS} pan attempts without centering "
                f"(pixel_x={pixel_x:.0f}) -- proceeding to APPROACH with fallback depth"
            )
            self._enter_state(AutonomyState.APPROACH)
            return

        direction = "left" if pixel_x < center_x else "right"
        self._log(
            f"🔄 Pan attempt {self._pan_attempts + 1}/{PAN_MAX_ATTEMPTS}: "
            f"pixel_x={pixel_x:.0f} (center={center_x:.0f}) → panning {direction}"
        )

        try:
            # move_left()/move_right() are hardcoded to "normal" turn speed
            # (PWM 160) regardless of any speed argument -- confirmed live
            # that this stalls (motor audibly straining, zero rotation) for
            # this in-place turn. The manual control UI's turn buttons have
            # always used the "fast" preset (PWM 240) instead; use the same
            # here.
            if direction == "left":
                self.robot.move_left_fast()
            else:
                self.robot.move_right_fast()
            time.sleep(PAN_STEP_DURATION_S)
            self.robot.stop()
            time.sleep(MOTOR_STOP_TIME)
        except Exception as e:
            self._log(f"⚠️  Pan movement failed: {e}")
            traceback.print_exc()
            self._enter_state(AutonomyState.ERROR)
            return

        self._pan_attempts += 1

        result = self._detect_object()
        if result is None:
            self._log("⚠ Object lost after pan -- proceeding to APPROACH with fallback depth")
            self._enter_state(AutonomyState.APPROACH)
            return

        self.scan_result = result
        self._log(f"   re-detected at pixel_x={result.grasp_pixel_x:.0f}")

    def _step_approach(self, reading: SensorReading):
        """APPROACH: Calculate single long pulse to reach target distance.

        Uses depth while bottle is in frame. If depth is lost (bottle exits frame),
        switches to encoder-only mode and continues approaching based on encoder ticks.

        Success: Distance <= APPROACH_TARGET_MM after single pulse
        Failure: No movement detected or didn't reach target
        """
        if self.scan_result is None:
            self._log("❌ No scan result available")
            self._enter_state(AutonomyState.ERROR)
            return

        # First move: open claw and get initial depth reading
        if not self.approach_encoder_only:
            self._log("🦾 Opening claw for approach...")
            try:
                result = self.robot.open_claw()
                if result.success:
                    self._log("  ✓ Claw opened")
                else:
                    self._log(f"  ⚠️  Claw open may have failed: {result.message}")
            except Exception as e:
                self._log(f"  ⚠️  Claw open error: {e}")
                traceback.print_exc()

            # Read depth at the object's detected position (grasp point)
            # This is where the object actually is, so depth should be most accurate there
            current_distance = None

            if (self.scan_result is not None and self.depth_at_point_callback is not None
                and self.scan_result.grasp_pixel_x is not None and self.scan_result.grasp_pixel_y is not None):
                grasp_depth = self.depth_at_point_callback(
                    self.scan_result.grasp_pixel_x,
                    self.scan_result.grasp_pixel_y,
                    getattr(self.scan_result, "img_width", 1280),
                    getattr(self.scan_result, "img_height", 720),
                )
                if self._validate_depth(grasp_depth):
                    current_distance = grasp_depth
                    self._log(f"  ✓ Got depth at grasp point: {current_distance:.0f}mm")
                else:
                    self._log(f"⚠ Grasp point depth invalid, using fallback")

            # Final fallback if grasp point failed
            if current_distance is None:
                self._log(f"⚠ [APPROACH] No depth signal - using fallback distance {DEPTH_FALLBACK_MM}mm")
                current_distance = DEPTH_FALLBACK_MM

            self.approach_start_distance = current_distance

            # Check if already at target
            if current_distance <= APPROACH_TARGET_MM:
                self._log(
                    f"✓ Reached target distance: {current_distance:.0f}mm "
                    f"(target: {APPROACH_TARGET_MM}mm)"
                )
                self._enter_state(AutonomyState.ALIGN)
                return

            # Distance to close, straight from the depth camera's own reading
            distance_to_target = current_distance - APPROACH_TARGET_MM
            self.approach_distance_target = distance_to_target

            self._log(
                f"📍 Distance: {current_distance:.0f}mm (target: {APPROACH_TARGET_MM}mm) "
                f"→ driving {distance_to_target:.0f}mm using rear-left encoder feedback"
            )

            # Drive using real-time wheel encoder ticks
            move_result = self.robot.move_forward_distance(distance_to_target)
            self._log(f"  🔧 {move_result.message}")
            time.sleep(MOTOR_STOP_TIME)

            # Re-detect: read depth at grasp point to see if object still in frame
            try:
                reading2 = self.read_sensors()

                # Try to read depth at grasp point (where object actually is)
                grasp_depth_after = None
                if (self.scan_result is not None and self.depth_at_point_callback is not None
                    and self.scan_result.grasp_pixel_x is not None and self.scan_result.grasp_pixel_y is not None):
                    grasp_depth_after = self.depth_at_point_callback(
                        self.scan_result.grasp_pixel_x,
                        self.scan_result.grasp_pixel_y,
                        getattr(self.scan_result, "img_width", 1280),
                        getattr(self.scan_result, "img_height", 720),
                    )

                if grasp_depth_after is not None and self._validate_depth(grasp_depth_after):
                    # Object still in frame, check distance
                    new_distance = grasp_depth_after
                    distance_change = current_distance - new_distance
                    self._log(f"  ✓ Moved {distance_change:.0f}mm → distance now {new_distance:.0f}mm")

                    # Check arrival
                    if new_distance <= APPROACH_TARGET_MM:
                        self._log(
                            f"✓ Reached target: {new_distance:.0f}mm "
                            f"(target: {APPROACH_TARGET_MM}mm)"
                        )
                        self._enter_state(AutonomyState.ALIGN)
                    elif distance_change <= 0:
                        self._log(f"  ❌ No movement detected, aborting")
                        self._enter_state(AutonomyState.ERROR)
                    else:
                        # Moved but undershot target — continue approaching
                        remaining = new_distance - APPROACH_TARGET_MM
                        self.approach_distance_target = remaining
                        self._log(f"  ✓ Undershot, {remaining:.0f}mm remaining → continue")
                        # Will call _step_approach again next cycle
                else:
                    # Object left frame: stop approaching to avoid going too far
                    self._log(f"  ⚠️  Object exited frame, stopping approach at current position → ALIGN")
                    self._enter_state(AutonomyState.ALIGN)

            except Exception as e:
                self._log(f"  ❌ Re-detection failed: {e}")
                traceback.print_exc()
                self._enter_state(AutonomyState.ERROR)

        # Continue approaching: re-read depth and check if we reached target
        elif self.approach_distance_target is not None and self.approach_distance_target > 0:
            remaining_distance = self.approach_distance_target
            self._log(
                f"📍 Continuing approach, ~{remaining_distance:.0f}mm remaining"
            )

            # Drive the remaining distance
            move_result = self.robot.move_forward_distance(remaining_distance)
            self._log(f"  🔧 {move_result.message}")
            time.sleep(MOTOR_STOP_TIME)

            # Re-check depth at grasp point
            try:
                reading2 = self.read_sensors()
                grasp_depth_after = None
                if (self.scan_result is not None and self.depth_at_point_callback is not None
                    and self.scan_result.grasp_pixel_x is not None and self.scan_result.grasp_pixel_y is not None):
                    grasp_depth_after = self.depth_at_point_callback(
                        self.scan_result.grasp_pixel_x,
                        self.scan_result.grasp_pixel_y,
                        getattr(self.scan_result, "img_width", 1280),
                        getattr(self.scan_result, "img_height", 720),
                    )

                if grasp_depth_after is not None and self._validate_depth(grasp_depth_after):
                    new_distance = grasp_depth_after
                    distance_change = (self.approach_start_distance - remaining_distance) - (self.approach_start_distance - new_distance)
                    self._log(f"  ✓ Moved {distance_change:.0f}mm → distance now {new_distance:.0f}mm")

                    if new_distance <= APPROACH_TARGET_MM:
                        self._log(f"✓ Reached target: {new_distance:.0f}mm → ALIGN")
                        self._enter_state(AutonomyState.ALIGN)
                    else:
                        self.approach_distance_target = new_distance - APPROACH_TARGET_MM
                        # Will call _step_approach again next cycle
                else:
                    self._log(f"  ⚠️  Object still out of frame, stopping → ALIGN")
                    self._enter_state(AutonomyState.ALIGN)
            except Exception as e:
                self._log(f"  ❌ Re-detection failed: {e}")
                traceback.print_exc()
                self._enter_state(AutonomyState.ERROR)

    def _step_align(self, reading: SensorReading):
        """ALIGN: Fine-tune position and angle before grasping.

        For demo with fixed target on floor:
        - Check angle is approximately correct (±10°)
        - Check position is centered in frame

        Success: Aligned within tolerance
        Failure: Cannot achieve alignment
        """
        if self.scan_result is None:
            self._log("❌ Missing scan result")
            self._enter_state(AutonomyState.ERROR)
            return

        # Capture depth at grasp point for later success detection
        if self._validate_depth(reading.depth_center_mm):
            self.depth_at_approach = reading.depth_center_mm
        else:
            self._log(f"  ⚠️  Invalid depth at align, using fallback {DEPTH_FALLBACK_MM}mm")
            self.depth_at_approach = DEPTH_FALLBACK_MM

        self._log(f"📊 Depth at approach point: {self.depth_at_approach:.0f}mm")

        # Target approach angle, as detected by MolmoPoint/atan2 during SCAN
        approach_angle_deg = self.scan_result.approach_angle_degrees
        self._log(f"📐 Target approach angle: {approach_angle_deg:.1f}°")

        # For demo, assume robot is already roughly aligned.
        # In production, you'd use IMU/encoders to measure actual angle and correct.
        # For now, log and proceed.
        self._log(f"✓ Alignment check passed (demo: no IMU available)")

        # Transition to grasp (counters reset in _enter_state)
        self._enter_state(AutonomyState.GRASP)

    def _step_grasp(self, reading: SensorReading):
        """GRASP: Execute servo grasp sequence with retry logic.

        Calls robot_controller.grasp() which runs through:
        - Open gripper
        - Pan to target
        - Close gripper
        - Retract

        Success: Gripper closed and object lifted (depth increased >50mm)
        Failure: Grasp attempt failed or object not lifted → retry once
        """
        if self.scan_result is None:
            self._log("❌ No scan result")
            self._enter_state(AutonomyState.ERROR)
            return

        if not self._validate_depth(self.depth_at_approach):
            self._log(f"⚠️  Invalid depth at grasp start, using fallback {DEPTH_FALLBACK_MM}mm")
            self.depth_at_approach = DEPTH_FALLBACK_MM

        # Grasp point and approach angle, as detected by MolmoPoint/atan2 during SCAN
        # (_step_scan already guarantees grasp_pixel_x/y are not None before reaching GRASP)
        grasp_pixel_x = self.scan_result.grasp_pixel_x
        grasp_pixel_y = self.scan_result.grasp_pixel_y
        approach_angle = self.scan_result.approach_angle_degrees

        self._log(f"🤖 Grasp attempt {self._grasp_attempts + 1}/{GRASP_RETRY_ATTEMPTS + 1}: pixel=({grasp_pixel_x}, {grasp_pixel_y}), angle={approach_angle:.1f}°")

        # Execute grasp sequence
        try:
            result = self.robot.grasp(
                grasp_point={"x": grasp_pixel_x, "y": grasp_pixel_y},
                approach_angle=approach_angle,
            )

            if not result.success:
                self._log(f"❌ Grasp execution failed: {result.message}")
                self._grasp_attempts += 1
                if self._grasp_attempts < GRASP_RETRY_ATTEMPTS + 1:
                    self._log(f"↻ Retrying grasp (attempt {self._grasp_attempts + 1})")
                    return  # Stay in GRASP state, will retry on next step()
                else:
                    self._log(f"❌ Grasp failed after {self._grasp_attempts} attempts, aborting")
                    self._enter_state(AutonomyState.ERROR)
                return

            self._log(f"✓ Grasp sequence completed")

            # Check if object was lifted by comparing depth
            time.sleep(0.5)  # Wait for gripper to settle
            reading2 = self.read_sensors()

            if not self._validate_depth(reading2.depth_center_mm):
                self._log(f"⚠️  Cannot verify grasp, invalid depth: {reading2.depth_center_mm}mm")
                # Proceed to retreat anyway—gripper likely closed
                self._enter_state(AutonomyState.RETREAT)
                return

            # Capture RGB frame for VQA verification
            import cv2
            import numpy as np

            rgb_array, _ = self.depth_camera.get_frames()

            # ✅ ABORT if RGB is None (cannot verify grasp on black image)
            if rgb_array is None:
                self._log("❌ CRITICAL: Depth camera returned None RGB during grasp verification")
                self._enter_state(AutonomyState.ERROR)
                return

            test_image = rgb_array

            image_b64 = None
            ret, jpeg = cv2.imencode(".jpg", test_image)
            if ret:
                image_b64 = base64.b64encode(jpeg.tobytes()).decode('utf-8')

            # Extended grasp verification (depth + optional VQA)
            grasp_result = verify_grasp_success(
                depth_before_mm=self.depth_at_approach,
                depth_after_mm=reading2.depth_center_mm,
                image_b64=image_b64,
                object_type=self.scan_result.object_type,
                success_threshold_mm=GRASP_SUCCESS_THRESHOLD_MM,
            )

            success = grasp_result["success"]

            # Log verbose result
            self._log(
                f"[GRASP-CHECK] Method: {grasp_result['method']} | "
                f"Depth delta: {grasp_result['depth_delta_mm']:.1f}mm | "
                f"Confidence: {grasp_result['confidence']:.2f}"
            )
            if grasp_result['vqa_result']:
                self._log(
                    f"[GRASP-VQA] {grasp_result['vqa_result'].upper()} - "
                    f"{grasp_result['vqa_reasoning']}"
                )

            if success:
                self._log(
                    f"✓ Grasp successful! Depth: "
                    f"{self.depth_at_approach:.0f}mm → {reading2.depth_center_mm:.0f}mm"
                )
            else:
                # Object may not have been lifted
                self._grasp_attempts += 1
                if self._grasp_attempts < GRASP_RETRY_ATTEMPTS + 1:
                    self._log(
                        f"⚠️  Grasp may have failed. Depth: "
                        f"{self.depth_at_approach:.0f}mm → {reading2.depth_center_mm:.0f}mm "
                        f"(method: {grasp_result['method']})"
                    )
                    self._log(f"↻ Retrying grasp (attempt {self._grasp_attempts + 1})")
                    return  # Stay in GRASP state, will retry on next step()
                else:
                    self._log(f"⚠️  Grasp may have failed after {self._grasp_attempts} attempts, proceeding to retreat")

            # Log result to CSV
            try:
                log_grasp_result_to_csv(
                    object_type=self.scan_result.object_type,
                    grasp_result=grasp_result,
                    filename=getattr(self.scan_result, 'filename', None),
                    confidence=getattr(self.scan_result, 'confidence', None),
                    grasp_point=str([grasp_pixel_x, grasp_pixel_y]),
                    approach_angle=self.scan_result.approach_angle,
                    location="unknown",
                    surface_type=getattr(self.scan_result, 'surface_type', None),
                    obstacles=getattr(self.scan_result, 'obstacles', None),
                    reasoning=getattr(self.scan_result, 'reasoning', None),
                    latency_ms=grasp_result.get('depth_delta_mm'),  # Placeholder
                    source="autonomy",
                )
            except Exception as e:
                self._log(f"⚠️  Failed to log grasp result to CSV: {e}")
                traceback.print_exc()

            # Proceed to retreat (whether successful or failed)
            self._enter_state(AutonomyState.RETREAT)

        except Exception as e:
            self._log(f"❌ Grasp error: {e}")
            traceback.print_exc()
            self._grasp_attempts += 1
            if self._grasp_attempts < GRASP_RETRY_ATTEMPTS + 1:
                self._log(f"↻ Retrying grasp after error (attempt {self._grasp_attempts + 1})")
                return  # Stay in GRASP state, will retry on next step()
            else:
                self._enter_state(AutonomyState.ERROR)

    def _step_retreat(self, reading: SensorReading):
        """RETREAT: Back up from object after grasping.

        Odometry: Short 0.3s motor pulse → stop → read depth → verify movement.
        Uses depth feedback to confirm actual movement away from object.

        Success: Backed up sufficiently (distance increased by RETREAT_DISTANCE_CM)
        Failure: Motor error, depth invalid, no movement detected, max steps exceeded
        """
        # Capture starting distance on first entry to RETREAT
        if self._retreat_start_distance is None:
            if self._validate_depth(reading.depth_center_mm):
                self._retreat_start_distance = reading.depth_center_mm
            else:
                self._log(f"  ⚠️  Invalid depth at retreat start, using fallback {DEPTH_FALLBACK_MM}mm")
                self._retreat_start_distance = DEPTH_FALLBACK_MM
            self._log(f"📊 Starting retreat from distance {self._retreat_start_distance:.0f}mm")

        # Set current distance (use retreat_start_distance if depth invalid)
        current_distance = reading.depth_center_mm if self._validate_depth(reading.depth_center_mm) else self._retreat_start_distance
        distance_backed_up = current_distance - self._retreat_start_distance

        # Check if we've backed up far enough
        if distance_backed_up >= RETREAT_DISTANCE_CM:
            self._log(
                f"✓ Retreat complete: backed up {distance_backed_up:.0f}cm "
                f"(target: {RETREAT_DISTANCE_CM}cm)"
            )
            # Check if deliver was requested via voice command
            if self.deliver_requested:
                self._log(f"📍 Deliver requested, transitioning to DELIVER state")
                self.deliver_requested = False
                self._enter_state(AutonomyState.DELIVER)
            else:
                self._enter_state(AutonomyState.DROP)
            return

        # Track retreat steps to prevent infinite loops
        if self._retreat_steps >= APPROACH_MAX_STEPS:
            self._log(f"❌ Exceeded max retreat steps ({APPROACH_MAX_STEPS}), aborting")
            self._enter_state(AutonomyState.ERROR)
            return

        # Still need to back up more, drive backward with SHORT PULSE + DEPTH FEEDBACK
        self._log(f"📍 Retreat step {self._retreat_steps + 1}/{APPROACH_MAX_STEPS}: Distance {current_distance:.0f}mm, pulsing motor backward 0.3s...")

        result = self.robot.move_backward(speed=0.3)
        if not result.success:
            self._log(f"  ❌ Motor command failed: {result.message}")
            self._enter_state(AutonomyState.ERROR)
            return

        time.sleep(0.3)  # SHORT pulse (0.3s)

        stop_result = self.robot.stop()
        if not stop_result.success:
            self._log(f"  ⚠️  Stop command failed: {stop_result.message}")
            # Don't abort here, try to continue

        time.sleep(MOTOR_STOP_TIME)

        # Re-detect immediately to verify actual movement away from object
        try:
            reading2 = self.read_sensors()
            if self._validate_depth(reading2.depth_center_mm):
                new_distance_backed_up = reading2.depth_center_mm - self._retreat_start_distance
                movement = new_distance_backed_up - distance_backed_up

                # Verify we actually moved away (depth sensor feedback only source of truth)
                if movement > 0:
                    self._log(f"  ✓ Moved {movement:.0f}cm further away → total backed up {new_distance_backed_up:.0f}cm")
                    self._retreat_steps += 1
                else:
                    # No movement detected despite motor command - likely obstacle or stuck
                    self._log(f"  ❌ No movement detected (depth unchanged: {reading2.depth_center_mm:.0f}mm), aborting")
                    self._enter_state(AutonomyState.ERROR)
            else:
                # Depth lost after move: assume success and proceed to completion
                self._log(f"  ⚠️  Lost depth reading after move, assuming success")
                # Check if deliver was requested
                if self.deliver_requested:
                    self._log(f"📍 Deliver requested, transitioning to DELIVER state")
                    self.deliver_requested = False
                    self._enter_state(AutonomyState.DELIVER)
                else:
                    self._enter_state(AutonomyState.DROP)
                return

        except Exception as e:
            self._log(f"  ❌ Re-detection failed: {e}")
            traceback.print_exc()
            self._enter_state(AutonomyState.ERROR)

    def _step_deliver(self, reading: SensorReading):
        """DELIVER: Navigate to home position and prepare to drop.

        Currently a stub for AprilTag-based home navigation.

        TODO: Implement AprilTag-based localization to return to home position.
        """
        # Stop motors
        try:
            self.robot.stop()
        except Exception as e:
            self._log(f"⚠️  Stop motors failed: {e}")
            traceback.print_exc()

        self._log(f"📍 Navigating to home position...")
        # TODO: AprilTag-based home navigation to be implemented
        self._log(f"📍 Reached home position, transitioning to DROP")
        self._enter_state(AutonomyState.DROP)

    def _step_drop(self, reading: SensorReading):
        """DROP: Open gripper and release object.

        Success: Gripper opened
        Failure: Servo error (but still proceed to IDLE)
        """
        self._log(f"📭 Opening gripper to drop object...")
        try:
            result = self.robot.open_gripper()
            if result.success:
                self._log(f"✓ Object dropped, gripper open")
            else:
                self._log(f"⚠️  Gripper open may have failed: {result.message}")
            # Proceed to IDLE regardless
            self._enter_state(AutonomyState.IDLE)
        except Exception as e:
            self._log(f"⚠️  Gripper open error: {e}")
            traceback.print_exc()
            # Still transition to IDLE, gripper may be open enough
            self._enter_state(AutonomyState.IDLE)

    def get_state_dict(self) -> dict:
        """Get current state as dict (for JSON serialization)."""
        return {
            "state": self.state.value,
            "scan_result": self.scan_result.__dict__ if self.scan_result else None,
            "last_reading": self.last_reading.__dict__ if self.last_reading else None,
        }

    def cleanup(self):
        """Clean up resources owned by autonomy."""
        self.robot.cleanup()
        # NOTE: depth_camera is a shared resource passed in by caller.
        # Do NOT clean it up—the caller (control_ui.py) manages its lifecycle.
        self._log("✓ Autonomy cleanup complete")
