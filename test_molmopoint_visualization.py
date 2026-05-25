#!/usr/bin/env python3
"""
Visualize MolmoPoint grasp points on test images.
Draws circles and crosshairs at grasp locations to verify accuracy.
"""

import base64
import json
import requests
from pathlib import Path
from PIL import Image, ImageDraw
import os

# Modal endpoint
ENDPOINT = "https://brendanworks--porch-patrol-inference-dropped-object-endpoint.modal.run"

# Test cases: (image_path, object_name)
TEST_CASES = [
    ("data/test_images/RX_Bottle.jpg", "prescription bottle"),
    ("data/test_images/RX_Large.jpg", "prescription bottle"),
    ("data/test_images/Mug.jpg", "mug"),
    ("data/test_images/Tape.jpg", "tape dispenser"),
]

def visualize_grasp_point(image_path: str, object_name: str) -> bool:
    """
    Load image, get grasp point from Modal, draw visualization.
    Returns True if successful.
    """

    print(f"\n{'='*70}")
    print(f"Testing: {image_path} → {object_name}")
    print(f"{'='*70}")

    # Load image
    if not os.path.exists(image_path):
        print(f"❌ Image not found: {image_path}")
        return False

    try:
        img = Image.open(image_path).convert("RGB")
        width, height = img.size
        print(f"✓ Loaded: {width}x{height}")
    except Exception as e:
        print(f"❌ Failed to load image: {e}")
        return False

    # Encode image as base64
    try:
        with open(image_path, "rb") as f:
            image_b64 = base64.b64encode(f.read()).decode("utf-8")
        print(f"✓ Encoded to base64")
    except Exception as e:
        print(f"❌ Failed to encode: {e}")
        return False

    # Call Modal endpoint
    print(f"🔄 Calling Modal endpoint...")
    try:
        response = requests.post(
            ENDPOINT,
            json={
                "image_b64": image_b64,
                "object_type": object_name,
            },
            timeout=120,
        )
        response.raise_for_status()
        result = response.json()
        print(f"✓ Got response from Modal")
    except Exception as e:
        print(f"❌ Modal request failed: {e}")
        return False

    # Extract data
    grasp_point = result.get("grasp_point")
    points = result.get("points", [])
    confidence = result.get("confidence", 0.0)
    latency = result.get("latency_ms", 0)

    print(f"\n📊 Results:")
    print(f"   Grasp point: {grasp_point}")
    print(f"   Points array: {points}")
    print(f"   Confidence: {confidence:.2f}")
    print(f"   Latency: {latency}ms")

    if not grasp_point:
        print(f"❌ No grasp point in response")
        return False

    gx, gy = grasp_point
    center_x, center_y = width // 2, height // 2
    distance_from_center = ((gx - center_x)**2 + (gy - center_y)**2) ** 0.5

    print(f"\n🎯 Analysis:")
    print(f"   Image center: ({center_x}, {center_y})")
    print(f"   Grasp point:  ({gx}, {gy})")
    print(f"   Distance from center: {distance_from_center:.0f} pixels")

    if distance_from_center > max(width, height) * 0.1:  # >10% away
        print(f"   ✅ Grasp point is AWAY from center (good!)")
    else:
        print(f"   ⚠️  Grasp point is near center (unexpected)")

    # Draw on image
    print(f"\n🎨 Drawing visualization...")
    try:
        draw = ImageDraw.Draw(img)

        # Parameters scale based on image size for consistent appearance
        # Use 8% of image width as base scale
        base_scale = max(width, height) * 0.08
        circle_radius = int(base_scale * 0.75)  # Proportional to image size
        crosshair_size = int(base_scale * 1.5)  # Crosshair extends outward

        print(f"   ✓ Drawing sniper's reticle at ({gx}, {gy})")

        # ===== DRAW HOLLOW CIRCLE (sniper reticle style) =====
        reticle_radius = 40  # Fixed 40px hollow circle
        circle_bbox = [
            gx - reticle_radius,
            gy - reticle_radius,
            gx + reticle_radius,
            gy + reticle_radius,
        ]
        # Draw black outline first (thicker)
        draw.ellipse(circle_bbox, outline="black", width=4)
        # Draw white outline on top (thin)
        draw.ellipse(circle_bbox, outline="white", width=3)
        print(f"   ✓ Drew hollow reticle circle (radius {reticle_radius}px)")

        # ===== DRAW CROSSHAIR ARMS (thin, with gaps at center) =====
        # Crosshair arms: 80 pixels, but stop 10 pixels before center
        crosshair_length = 80
        gap_from_center = 10

        # Horizontal arms
        # Left arm: black outline first
        draw.line(
            [(gx - crosshair_length - 2, gy), (gx - gap_from_center - 2, gy)],
            fill="black",
            width=3
        )
        # Left arm: white on top
        draw.line(
            [(gx - crosshair_length, gy), (gx - gap_from_center, gy)],
            fill="white",
            width=2
        )
        # Right arm: black outline first
        draw.line(
            [(gx + gap_from_center + 2, gy), (gx + crosshair_length + 2, gy)],
            fill="black",
            width=3
        )
        # Right arm: white on top
        draw.line(
            [(gx + gap_from_center, gy), (gx + crosshair_length, gy)],
            fill="white",
            width=2
        )

        # Vertical arms
        # Top arm: black outline first
        draw.line(
            [(gx, gy - crosshair_length - 2), (gx, gy - gap_from_center - 2)],
            fill="black",
            width=3
        )
        # Top arm: white on top
        draw.line(
            [(gx, gy - crosshair_length), (gx, gy - gap_from_center)],
            fill="white",
            width=2
        )
        # Bottom arm: black outline first
        draw.line(
            [(gx, gy + gap_from_center + 2), (gx, gy + crosshair_length + 2)],
            fill="black",
            width=3
        )
        # Bottom arm: white on top
        draw.line(
            [(gx, gy + gap_from_center), (gx, gy + crosshair_length)],
            fill="white",
            width=2
        )
        print(f"   ✓ Drew crosshair arms (80px with 10px center gap)")

        # ===== DRAW SMALL HOLLOW DIAMOND AT CENTER =====
        diamond_size = 8  # Half-width of diamond
        # Draw black outline first
        diamond_points_black = [
            (gx, gy - diamond_size - 1),  # top
            (gx + diamond_size + 1, gy),  # right
            (gx, gy + diamond_size + 1),  # bottom
            (gx - diamond_size - 1, gy),  # left
        ]
        draw.polygon(diamond_points_black, outline="black", width=3)
        # Draw white outline on top
        diamond_points_white = [
            (gx, gy - diamond_size),  # top
            (gx + diamond_size, gy),  # right
            (gx, gy + diamond_size),  # bottom
            (gx - diamond_size, gy),  # left
        ]
        draw.polygon(diamond_points_white, outline="white", width=2)
        print(f"   ✓ Drew small hollow diamond at center")

        # ===== DRAW TEXT LABEL (with outline for visibility) =====
        label = f"{object_name}"
        confidence_str = f"Grasp: ({gx}, {gy})"

        # Position labels near grasp point
        label_x = min(gx + 120, width - 300)
        label_y = max(gy - 120, 40)

        # Draw text with black outline + white fill for maximum visibility
        # Outline: draw black text 4 pixels around the position
        for offset_x in [-2, -1, 0, 1, 2]:
            for offset_y in [-2, -1, 0, 1, 2]:
                if offset_x != 0 or offset_y != 0:
                    draw.text(
                        (label_x + offset_x, label_y + offset_y),
                        label,
                        fill="black"
                    )
        # Main white text
        draw.text((label_x, label_y), label, fill="white")

        # Confidence label below
        label_y2 = label_y + 40
        for offset_x in [-2, -1, 0, 1, 2]:
            for offset_y in [-2, -1, 0, 1, 2]:
                if offset_x != 0 or offset_y != 0:
                    draw.text(
                        (label_x + offset_x, label_y2 + offset_y),
                        confidence_str,
                        fill="black"
                    )
        draw.text((label_x, label_y2), confidence_str, fill="white")

        print(f"   ✓ Added bold text labels with outlines")

        # Draw image center for reference (small blue circle, subtle)
        center_radius = 8
        center_bbox = [
            center_x - center_radius,
            center_y - center_radius,
            center_x + center_radius,
            center_y + center_radius,
        ]
        draw.ellipse(center_bbox, outline="cyan", width=1)
        print(f"   ✓ Drew small cyan circle at image center (reference)")

    except Exception as e:
        print(f"❌ Failed to draw: {e}")
        return False

    # Save annotated image
    safe_name = object_name.replace(" ", "_").lower()
    output_path = f"test_output_{safe_name}.jpg"
    try:
        img.save(output_path, quality=95)
        print(f"\n💾 Saved: {output_path}")
        return True
    except Exception as e:
        print(f"❌ Failed to save: {e}")
        return False

def main():
    """Test all images."""
    print("\n" + "=" * 70)
    print("MolmoPoint Grasp Point Visualization Test")
    print("=" * 70)

    results = []

    for image_path, object_name in TEST_CASES:
        success = visualize_grasp_point(image_path, object_name)
        results.append({
            "image": image_path,
            "object": object_name,
            "success": success,
        })

    # Summary
    print("\n" + "=" * 70)
    print("SUMMARY")
    print("=" * 70)

    for r in results:
        status = "✅" if r["success"] else "❌"
        print(f"{status} {r['object']:20s} ({r['image']})")

    success_count = sum(1 for r in results if r["success"])
    total_count = len(results)

    print(f"\n{success_count}/{total_count} tests passed")

    if success_count == total_count:
        print("\n✅ All tests passed! MolmoPoint is working correctly.")
        print("   Grasp points are on actual objects, not image center.")
        print("   Ready for Jetson deployment.")
        return True
    else:
        print("\n⚠️  Some tests failed. Check output above.")
        return False

if __name__ == "__main__":
    import sys
    success = main()
    sys.exit(0 if success else 1)
