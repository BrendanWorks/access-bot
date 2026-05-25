#!/usr/bin/env python3
"""Test autonomy state machine in mock mode (no hardware required).

Simulates the full retrieval sequence: SCAN → APPROACH → ALIGN → GRASP → RETREAT → DROP
with mock sensor readings that progress realistically through the states.

Usage:
    python3 scripts/test_autonomy_mock.py
"""

import sys
import time
from pathlib import Path
from dataclasses import dataclass
from typing import Optional
from unittest.mock import MagicMock

# Mock numpy and cv2 before importing bot modules
class MockArray:
    """Mock 2D array that supports numpy-like indexing."""
    def __init__(self, height, width, value):
        self.data = [[value for _ in range(width)] for _ in range(height)]
        self.shape = (height, width)

    def __getitem__(self, idx):
        """Support both [h, w] and [h][w] indexing."""
        if isinstance(idx, tuple):
            h, w = idx
            return self.data[h][w]
        else:
            return self.data[idx]

class MockNumpy:
    """Minimal numpy mock for testing."""
    def zeros(self, shape, dtype=None):
        h, w, c = shape if len(shape) == 3 else (*shape, 1)
        return MockArray(h, w, 0)

    uint8 = int

sys.modules['numpy'] = MockNumpy()

# Mock cv2 with proper imencode return
class MockCV2:
    def imencode(self, format, image):
        """Mock imencode that returns (success, encoded_data)."""
        class FakeEncodedImage:
            def tobytes(self):
                return b'fake_jpeg_data'
        return (True, FakeEncodedImage())

sys.modules['cv2'] = MockCV2()

# Add bot directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from bot.robot_controller import RobotController
from bot import autonomy
from bot.autonomy import AutonomyStateMachine, AutonomyState

# Patch APPROACH_TARGET_MM to be reachable with sensor (300mm minimum)
autonomy.APPROACH_TARGET_MM = 350  # Slightly above sensor minimum for safety margin


# ============================================================================
# Mock Inference Client
# ============================================================================

@dataclass
class MockInferenceResult:
    """Mock inference result (AprilTag detection)."""
    source: str = "apriltag"
    apriltag_id: int = 123
    image_center_pixel_x: float = 640.0
    image_center_pixel_y: float = 360.0
    confidence: float = 0.95
    object_type: str = "bottle"
    approach_angle: str = "front-on"
    grasp_point: str = "center"
    message: str = "AprilTag detected"


class MockInferenceClient:
    """Mock inference client that returns pre-defined results."""

    def classify_and_grasp(self, jpeg_bytes: bytes) -> Optional[MockInferenceResult]:
        """Return a mock AprilTag detection result."""
        return MockInferenceResult()


# ============================================================================
# Mock Depth Camera
# ============================================================================

class MockDepthFrame:
    """Mock depth frame with 2D depth map."""
    def __init__(self, depth_value):
        self.depth_map = MockArray(720, 1280, depth_value)


class MockDepthCamera:
    """Mock depth camera that simulates approach and retreat."""

    def __init__(self):
        self.read_count = 0  # Track number of reads
        self._backend = True  # Pretend we have a backend

    def capture_depth(self):
        """Simulate depth readings that change during approach, retreat, and grasp."""
        # Read count progression (each step may call capture_depth multiple times):
        # Reads 0-15:  APPROACH (2 reads/step × 8 steps) — 1500→300mm
        # Read 16:     ALIGN (1 read) — 300mm
        # Reads 17-20: GRASP (2 reads × 2 attempts) — 300→350mm (simulating gripper close)
        # Reads 21+:   RETREAT (2 reads/step) — increasing from 350mm

        if self.read_count < 16:
            # APPROACH: linear decrease from 1500 to 300 over 16 reads
            depth = max(300, 1500 - (self.read_count * 75))
        elif self.read_count < 17:
            depth = 300  # ALIGN
        elif self.read_count < 21:
            # GRASP: depth increases as gripper closes over object
            # Simulate: 300 → 320 → 330 → 340 → 350
            grasp_progress = (self.read_count - 17) * 12.5
            depth = max(300, 300 + grasp_progress)
        else:
            # RETREAT: depth increases as robot backs away
            retreat_progress = (self.read_count - 21) * 20  # 20mm per read
            depth = min(600, 350 + retreat_progress)

        self.read_count += 1
        return MockDepthFrame(int(depth))

    def capture_rgb(self) -> None:
        """Mock RGB capture (not used in autonomy, just returns None)."""
        return None

    def close(self):
        """Mock cleanup."""
        pass


# ============================================================================
# Test Runner
# ============================================================================

def test_autonomy_mock():
    """Run state machine in mock mode and print state transitions."""
    print("=" * 80)
    print("Autonomy State Machine - Mock Mode Test (No Hardware)")
    print("=" * 80)

    # Initialize mock components
    print("\n[INIT] Creating mock components...")
    robot = RobotController(verbose=False)  # Mock mode auto-detected
    inference = MockInferenceClient()
    depth_camera = MockDepthCamera()

    print(f"  ✓ RobotController initialized (has_motors={robot._has_motors}, has_servo={robot._has_servo})")
    print(f"  ✓ MockInferenceClient ready")
    print(f"  ✓ MockDepthCamera ready")

    # Create state machine
    print("\n[INIT] Creating AutonomyStateMachine...")
    sm = AutonomyStateMachine(
        robot_controller=robot,
        inference_client=inference,
        depth_camera=depth_camera,
        verbose=True,
    )
    print(f"  ✓ State machine initialized at {sm.state.value}")

    # Run state machine
    print("\n[RUN] Starting autonomous sequence...")
    print("=" * 80)

    sm.start()  # IDLE → SCAN

    max_steps = 100
    step = 0
    state_transitions = []
    last_state = sm.state

    while step < max_steps:
        step += 1

        # Track state transitions
        if sm.state != last_state:
            state_transitions.append((last_state.value, sm.state.value))
            last_state = sm.state

        # Step the state machine
        sm.step()

        # Print current state and sensor reading
        if sm.last_reading:
            depth_str = f"{sm.last_reading.depth_center_mm:.0f}mm" if sm.last_reading.depth_center_mm else "None"
            print(f"[{step:2d}] {sm.state.value:12s} | Depth: {depth_str:8s}")
        else:
            print(f"[{step:2d}] {sm.state.value:12s} | Depth: unknown")

        # Stop at terminal states
        if sm.state in (AutonomyState.IDLE, AutonomyState.ERROR):
            print("=" * 80)
            print(f"\n[DONE] State machine reached {sm.state.value.upper()} after {step} steps")
            break

        # Small delay for readability
        time.sleep(0.05)

    # Print summary
    print("\n[SUMMARY] State Transitions:")
    print("-" * 80)
    for i, (from_state, to_state) in enumerate(state_transitions, 1):
        print(f"  {i}. {from_state:15s} → {to_state:15s}")

    print("\n[SUMMARY] Final Robot State:")
    print("-" * 80)
    robot_state = robot.get_state()
    for key, value in robot_state.items():
        print(f"  {key:20s}: {value}")

    print("\n" + "=" * 80)
    if sm.state == AutonomyState.IDLE:
        print("✓ SEQUENCE COMPLETED SUCCESSFULLY")
        print("  Robot returned to IDLE after full retrieval cycle")
        return 0
    elif sm.state == AutonomyState.ERROR:
        print("✗ SEQUENCE FAILED")
        print("  State machine entered ERROR state (check logs above)")
        return 1
    else:
        print("⚠ SEQUENCE INCOMPLETE")
        print(f"  State machine stopped at {sm.state.value} (max {max_steps} steps reached)")
        return 2


if __name__ == "__main__":
    try:
        exit_code = test_autonomy_mock()
        sys.exit(exit_code)
    except Exception as e:
        print(f"\n❌ Test failed with exception: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(3)
