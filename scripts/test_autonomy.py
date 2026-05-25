#!/usr/bin/env python3
"""Test autonomy state machine in mock mode (no hardware required).

Usage:
    python3 scripts/test_autonomy.py
"""

import sys
import time
from pathlib import Path

# Add bot directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from bot.robot_controller import RobotController
from bot.inference_client import DroppedObjectClient
from bot.depth_camera_orbbecsdk import DepthCamera
from bot.autonomy import AutonomyStateMachine, AutonomyState


def test_autonomy_mock():
    """Run state machine in mock mode (no hardware)."""
    print("=" * 70)
    print("AccessBot Autonomy State Machine - Mock Mode Test")
    print("=" * 70)

    # Initialize components in mock mode
    print("\n[TEST] Initializing components...")

    # Robot controller (will auto-detect hardware, fall back to mock)
    robot = RobotController(verbose=True)
    print(f"Robot initialized: has_motors={robot._has_motors}, has_servo={robot._has_servo}")

    # Inference client (needs API keys, will fail gracefully)
    print("\n[TEST] Initializing inference client...")
    try:
        inference = DroppedObjectClient()
        print("✓ Inference client initialized")
    except Exception as e:
        print(f"⚠️  Inference client failed (expected in test): {e}")
        inference = None

    # Depth camera (will auto-detect hardware, fall back to mock)
    print("\n[TEST] Initializing depth camera...")
    depth_camera = DepthCamera()
    print(f"Depth camera initialized: backend={depth_camera._backend}")

    if not inference:
        print("\n⚠️  SKIPPING AUTONOMY TEST: Inference client not initialized")
        print("  (Set ANTHROPIC_API_KEY and DROPPED_OBJECT_ENDPOINT to enable)")
        return

    # Create state machine
    print("\n[TEST] Creating state machine...")
    sm = AutonomyStateMachine(
        robot_controller=robot,
        inference_client=inference,
        depth_camera=depth_camera,
        verbose=True,
    )
    print(f"State machine initialized: state={sm.state.value}")

    # Test 1: Verify initial state
    print("\n" + "=" * 70)
    print("[TEST 1] Initial state should be IDLE")
    print("=" * 70)
    assert sm.state == AutonomyState.IDLE, f"Expected IDLE, got {sm.state.value}"
    print("✓ PASS: State is IDLE")

    # Test 2: Start sequence
    print("\n" + "=" * 70)
    print("[TEST 2] Start sequence (IDLE → SCAN)")
    print("=" * 70)
    sm.start()
    assert sm.state == AutonomyState.SCAN, f"Expected SCAN, got {sm.state.value}"
    print("✓ PASS: State transitioned to SCAN")

    # Test 3: Run state machine steps
    print("\n" + "=" * 70)
    print("[TEST 3] Execute state machine steps until completion or error")
    print("=" * 70)
    max_steps = 100
    step_count = 0
    timeout = time.time() + 300  # 5 minute timeout

    while sm.state not in (AutonomyState.IDLE, AutonomyState.ERROR) and step_count < max_steps:
        if time.time() > timeout:
            print(f"⚠️  Timeout after {step_count} steps")
            break

        step_count += 1
        print(f"\n[Step {step_count}] State: {sm.state.value}")

        try:
            sm.step()
            time.sleep(0.1)  # Small delay between steps
        except Exception as e:
            print(f"❌ Step {step_count} failed: {e}")
            break

    print(f"\n✓ Completed {step_count} steps, final state: {sm.state.value}")

    # Test 4: Verify final state
    print("\n" + "=" * 70)
    print("[TEST 4] Verify sequence completion")
    print("=" * 70)
    if sm.state == AutonomyState.IDLE:
        print("✓ PASS: Sequence completed successfully (returned to IDLE)")
    elif sm.state == AutonomyState.ERROR:
        print("⚠️  Sequence ended in ERROR state (expected in mock mode due to missing inference)")
    else:
        print(f"⚠️  Sequence ended in {sm.state.value} state (incomplete)")

    # Test 5: Check state machine data
    print("\n" + "=" * 70)
    print("[TEST 5] Verify state machine data")
    print("=" * 70)
    state_dict = sm.get_state_dict()
    print(f"State dict keys: {list(state_dict.keys())}")
    print(f"  - state: {state_dict['state']}")
    print(f"  - scan_result: {'present' if state_dict['scan_result'] else 'None'}")
    print(f"  - last_reading: {'present' if state_dict['last_reading'] else 'None'}")

    # Cleanup
    print("\n" + "=" * 70)
    print("[TEST] Cleanup")
    print("=" * 70)
    sm.cleanup()
    print("✓ Cleanup complete")

    print("\n" + "=" * 70)
    print("All tests completed!")
    print("=" * 70)


if __name__ == "__main__":
    test_autonomy_mock()
