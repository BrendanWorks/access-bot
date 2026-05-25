#!/usr/bin/env python3
"""
End-to-end MolmoPoint test through retrieval pipeline.
Simulates what Jetson robot will do.
"""

import os
os.environ["DROPPED_OBJECT_ENDPOINT"] = "https://brendanworks--porch-patrol-inference-dropped-object-endpoint.modal.run"

from bot.retrieval import retrieve_object
from PIL import Image
import numpy as np

def test_molmopoint_e2e():
    """Test MolmoPoint through the full retrieval pipeline."""

    print("=" * 70)
    print("MolmoPoint E2E Test - Full Retrieval Pipeline")
    print("=" * 70)

    # Load test image as numpy array
    test_image = "data/test_images/RX_Bottle.jpg"
    print(f"\n📸 Loading: {test_image}")

    img = Image.open(test_image).convert("RGB")
    rgb_frame = np.array(img)

    print(f"   Image shape: {rgb_frame.shape} (H x W x C)")
    print(f"   Image size: {img.size} (W x H)")

    # Call retrieve_object (what the robot does)
    print(f"\n🔍 Retrieving: prescription bottle")
    result = retrieve_object(
        target_name="prescription bottle",
        rgb_frame=rgb_frame,
        depth_frame=None,  # No depth for this test
    )

    if result is None:
        print("❌ Retrieval failed")
        return False

    print(f"\n✅ Retrieval succeeded!")
    print(f"   Object: {result.object_type}")
    print(f"   Confidence: {result.confidence:.2f}")
    print(f"   Grasp point: {result.grasp_point}")
    print(f"   Bounding box: {result.bounding_box}")
    print(f"   Distance: {result.distance_cm} cm")
    print(f"   Approach angle: {result.approach_angle_deg:.1f}°")

    # Verify grasp point is not at image center
    center_x, center_y = img.width // 2, img.height // 2
    gx, gy = result.grasp_point
    distance_from_center = ((gx - center_x)**2 + (gy - center_y)**2) ** 0.5

    print(f"\n📊 Analysis:")
    print(f"   Image center: ({center_x}, {center_y})")
    print(f"   Grasp point: ({gx}, {gy})")
    print(f"   Distance from center: {distance_from_center:.0f} pixels")

    if distance_from_center > 50:
        print(f"   ✅ Grasp point is NOT at image center (good!)")
        return True
    else:
        print(f"   ⚠️  Grasp point is near image center (unexpected)")
        return False

if __name__ == "__main__":
    import sys
    success = test_molmopoint_e2e()

    print(f"\n" + "=" * 70)
    if success:
        print("✅ SUCCESS: MolmoPoint ready for robot integration")
    else:
        print("❌ ISSUE: Check grasp point calculation")
    print("=" * 70)

    sys.exit(0 if success else 1)
