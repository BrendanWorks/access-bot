#!/usr/bin/env python3
"""Integration test: Convert Molmo2-ER grasp output to servo commands.

This script demonstrates how to:
1. Get Molmo2-ER grasp planning output (pixel coords + approach angle)
2. Convert to servo controller commands
3. Execute the grasp sequence

Run with:
    python3 test_servo_grasp_integration.py
"""

from bot.servo_controller import ServoController, GraspResult
from bot.inference_client import DroppedObjectClient


def test_servo_with_mock_molmo_output():
    """Test servo controller with mock Molmo2-ER output."""

    print("=" * 70)
    print("Integration Test: Molmo2-ER → Servo Commands")
    print("=" * 70)

    # Initialize servo controller (GPIO pins to be determined by Will)
    print("\n[1] Initializing servo controller...")
    controller = ServoController(pan_pin=17, gripper_pin=27, verbose=True)

    # Simulate Molmo2-ER grasp planning output
    # (In production, this comes from DroppedObjectClient.classify_and_grasp())
    print("\n[2] Simulating Molmo2-ER grasp output...")
    molmo_output = {
        "object_type": "mug",
        "grasp_point": {
            "x": 650,  # Pixel X coordinate from image
            "y": 400,  # Pixel Y coordinate from image (not currently used)
            "description": "handle grip",
        },
        "approach_angle": 45.0,  # Degrees from horizontal
        "approach_direction": "front-on",
        "confidence": 0.92,
        "reasoning": "Ceramic mug with clear handle. Approach from front at 45° angle.",
    }

    print(f"  Object: {molmo_output['object_type']}")
    print(f"  Grasp point: ({molmo_output['grasp_point']['x']}, {molmo_output['grasp_point']['y']})")
    print(f"  Approach angle: {molmo_output['approach_angle']}°")
    print(f"  Confidence: {molmo_output['confidence']:.0%}")

    # Execute grasp sequence
    print("\n[3] Executing grasp sequence...")
    result: GraspResult = controller.execute_grasp_sequence(
        grasp_point=molmo_output["grasp_point"],
        approach_angle=molmo_output["approach_angle"],
    )

    # Report results
    print("\n[4] Results:")
    print(f"  Success: {result.success}")
    print(f"  Final state: {result.state.value}")
    print(f"  Pan angle: {result.pan_angle:.1f}°")
    print(f"  Gripper angle: {result.gripper_angle:.1f}°")
    print(f"  Sequence time: {result.sequence_time_ms:.0f}ms")
    print(f"  Message: {result.message}")

    # Show pixel-to-angle mapping
    print("\n[5] Pixel-to-angle mapping examples:")
    test_pixels = [0, 200, 400, 640, 800, 1000, 1280]
    for x_pixel in test_pixels:
        # Note: pan_to_pixel also moves the servo, we just want the angle
        # So we calculate it directly
        from bot.servo_controller import _pixel_x_to_pan_angle
        angle = _pixel_x_to_pan_angle(x_pixel)
        print(f"  x_pixel={x_pixel:4d} → pan_angle={angle:6.1f}°")

    controller.cleanup()

    print("\n" + "=" * 70)
    print("✓ Integration test completed")
    print("=" * 70)


def test_servo_with_real_molmo_output():
    """Test servo controller with real Molmo2-ER output (if endpoints available).

    This requires:
    - DROPPED_OBJECT_ENDPOINT environment variable set
    - ANTHROPIC_API_KEY environment variable set
    - A test image to pass to the inference pipeline
    """
    import os

    if not os.environ.get("DROPPED_OBJECT_ENDPOINT"):
        print("\n[SKIPPED] Real Molmo2-ER test (no DROPPED_OBJECT_ENDPOINT set)")
        return

    print("\n" + "=" * 70)
    print("Real Inference Test: Image → Molmo2-ER → Servo Commands")
    print("=" * 70)

    # Load test image
    test_image_path = "data/test_images/Mug.jpg"
    if not os.path.exists(test_image_path):
        print(f"[SKIPPED] Test image not found: {test_image_path}")
        return

    print(f"\n[1] Loading test image: {test_image_path}")
    with open(test_image_path, "rb") as f:
        jpeg_bytes = f.read()
    print(f"  Image size: {len(jpeg_bytes) / 1024:.1f} KB")

    # Get Molmo2-ER grasp output
    print("\n[2] Running Molmo2-ER inference...")
    try:
        client = DroppedObjectClient()
        molmo_result = client.classify_and_grasp(jpeg_bytes)
        print(f"  Object: {molmo_result.object_type}")
        print(f"  Grasp point: {molmo_result.grasp_point}")
        print(f"  Approach angle: {molmo_result.approach_angle}")
        print(f"  Confidence: {molmo_result.confidence:.0%}")
        print(f"  Latency: {molmo_result.latency_ms:.0f}ms")
    except Exception as e:
        print(f"[ERROR] Inference failed: {e}")
        print("[NOTE] Make sure Modal endpoints are deployed and ANTHROPIC_API_KEY is set")
        return

    # Execute grasp
    print("\n[3] Executing grasp sequence...")
    controller = ServoController(pan_pin=17, gripper_pin=27, verbose=False)

    # Note: grasp_point from Molmo2-ER is a string description, not pixel coordinates
    # For now, we'll use center of image as a placeholder
    # In production, you'd either:
    # - Parse the grasp_point string to extract coordinates
    # - Use a separate visual localization module
    # - Have Molmo output pixel coordinates directly
    result = controller.execute_grasp_sequence(
        grasp_point={"x": 640, "y": 360},  # Placeholder: center of 1280x720 image
        approach_angle=None,
    )

    print(f"  Success: {result.success}")
    print(f"  Sequence time: {result.sequence_time_ms:.0f}ms")

    controller.cleanup()

    print("\n" + "=" * 70)
    print("✓ Real inference test completed")
    print("=" * 70)


if __name__ == "__main__":
    # Test 1: Mock Molmo output (always works)
    test_servo_with_mock_molmo_output()

    # Test 2: Real Molmo output (requires endpoints to be deployed)
    test_servo_with_real_molmo_output()
