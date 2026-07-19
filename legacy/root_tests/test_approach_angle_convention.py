#!/usr/bin/env python3
"""
Approach angle convention test: Read-only validation only.

Run MolmoPoint + calculate_approach_angle against 5 test images.
Print table with: filename, MolmoPoint coords, frame center, dx, dy, raw atan2 degrees, final angle.
No code changes, no motor commands, no Molmo2-ER.
"""

import base64
import math
import sys
from pathlib import Path
from bot.grasp_executor import call_molmopoint, calculate_approach_angle

# Test image folder
TEST_IMAGE_DIR = Path("/Users/brendanworks/porch-patrol/data/test_images")

# Test images
TEST_IMAGES = [
    "RXUpperLeft.jpeg",
    "RXLowerLeft.jpeg",
    "RXUpperCenter.jpeg",
    "RX_Right.jpeg",
    "RXLowerCenter.jpeg",
]

def test_approach_angle_convention():
    """Run approach angle convention test on 5 images."""

    print("=" * 120)
    print("APPROACH ANGLE CONVENTION TEST")
    print("=" * 120)
    print()

    # Print table header
    print(f"{'Filename':<20} | {'MolmoPoint (px)':<20} | {'Frame Center':<20} | {'dx':<8} | {'dy':<8} | {'atan2(dy,dx)':<15} | {'Final Angle':<12}")
    print("-" * 120)

    for image_name in TEST_IMAGES:
        image_path = TEST_IMAGE_DIR / image_name

        if not image_path.exists():
            print(f"{image_name:<20} | ERROR: File not found")
            continue

        # Load and encode image
        try:
            with open(image_path, "rb") as f:
                image_data = f.read()
            image_b64 = base64.b64encode(image_data).decode()
        except Exception as e:
            print(f"{image_name:<20} | ERROR: {e}")
            continue

        # Call MolmoPoint
        try:
            success, grasp_x, grasp_y, raw_data, img_width, img_height = call_molmopoint(image_b64, "object")
        except Exception as e:
            print(f"{image_name:<20} | ERROR: MolmoPoint call failed: {e}")
            continue

        # Format row
        if not success or grasp_x is None or grasp_y is None:
            print(f"{image_name:<20} | NO POINT")
            continue

        # Calculate frame center
        center_x = img_width / 2
        center_y = img_height / 2

        # Calculate dx, dy
        dx = grasp_x - center_x
        dy = grasp_y - center_y

        # Calculate raw atan2 in degrees
        angle_rad = math.atan2(dy, dx)
        angle_deg_raw = math.degrees(angle_rad)

        # Calculate final angle (normalized)
        final_angle = calculate_approach_angle(grasp_x, grasp_y, img_width, img_height)

        # Format values for table
        molmopoint_str = f"({grasp_x:.1f}, {grasp_y:.1f})"
        center_str = f"({center_x:.1f}, {center_y:.1f})"
        dx_str = f"{dx:.1f}"
        dy_str = f"{dy:.1f}"
        atan2_str = f"{angle_deg_raw:.2f}°"
        final_str = f"{final_angle:.2f}°"

        print(f"{image_name:<20} | {molmopoint_str:<20} | {center_str:<20} | {dx_str:<8} | {dy_str:<8} | {atan2_str:<15} | {final_str:<12}")

    print()
    print("=" * 120)

if __name__ == "__main__":
    test_approach_angle_convention()
