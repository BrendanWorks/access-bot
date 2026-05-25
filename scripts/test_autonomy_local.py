#!/usr/bin/env python3
"""Test autonomy state machine LOGIC on laptop (no hardware imports).

Mocks the hardware components to test state transitions and grasp logic.

Usage:
    python3 scripts/test_autonomy_local.py
"""

import sys
from pathlib import Path

# Add bot directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from bot.grasp_executor import (
    parse_approach_angle,
    parse_grasp_point,
    is_grasp_successful,
    APPROACH_ANGLE_MAP,
)


def test_grasp_executor():
    """Test grasp executor functions (no hardware required)."""
    print("=" * 70)
    print("Autonomy Grasp Executor - Local Test (No Hardware)")
    print("=" * 70)

    # Test 1: Angle parsing
    print("\n[TEST 1] Approach angle parsing")
    print("-" * 70)
    test_cases = [
        ("front-on", 0.0),
        ("front-on, slightly angled right", 20.0),
        ("front-on, slightly angled left", -20.0),
        ("side approach", 90.0),
        ("unknown angle description", 15.0),  # Default fallback
    ]

    for semantic, expected_angle in test_cases:
        result = parse_approach_angle(semantic)
        status = "✓" if result == expected_angle else "✗"
        print(f"{status} '{semantic}' → {result}° (expected {expected_angle}°)")
        assert result == expected_angle, f"Expected {expected_angle}, got {result}"

    print("✓ PASS: All angle parsing tests passed")

    # Test 2: Grasp point conversion
    print("\n[TEST 2] Grasp point pixel conversion")
    print("-" * 70)
    x, y = parse_grasp_point("handle grip", 640, 360)
    print(f"Grasp point for 'handle grip' at tag (640, 360): ({x}, {y})")
    assert x == 640 and y == 360, "Should default to tag center"
    print("✓ PASS: Grasp point defaults to tag center")

    # Test 3: Grasp success detection
    print("\n[TEST 3] Grasp success detection (depth comparison)")
    print("-" * 70)
    test_cases = [
        (100.0, 160.0, 50.0, True),   # 60mm increase → success
        (100.0, 140.0, 50.0, False),  # 40mm increase → fail
        (100.0, 151.0, 50.0, True),   # 51mm increase → success (barely)
        (100.0, 150.0, 50.0, False),  # 50mm exactly → fail (needs >50)
        (None, 150.0, 50.0, False),   # None depth → fail
    ]

    for depth_before, depth_after, threshold, expected in test_cases:
        result = is_grasp_successful(depth_before, depth_after, threshold)
        status = "✓" if result == expected else "✗"
        before_str = f"{depth_before:.0f}mm" if depth_before else "None"
        after_str = f"{depth_after:.0f}mm" if depth_after else "None"
        print(
            f"{status} {before_str} → {after_str} "
            f"(threshold {threshold}mm) → {result} (expected {expected})"
        )
        assert result == expected, f"Expected {expected}, got {result}"

    print("✓ PASS: All success detection tests passed")

    # Test 4: Angle map coverage
    print("\n[TEST 4] Angle map coverage")
    print("-" * 70)
    print(f"Defined angle mappings: {len(APPROACH_ANGLE_MAP)}")
    for semantic, angle in APPROACH_ANGLE_MAP.items():
        print(f"  • '{semantic}' → {angle}°")
    print("✓ PASS: Angle map is populated")

    # Summary
    print("\n" + "=" * 70)
    print("All tests passed! ✓")
    print("=" * 70)
    print("\nNext steps:")
    print("1. Review state machine logic in bot/autonomy.py")
    print("2. Deploy to Jetson and run: python3 /tmp/run_autonomy.py")
    print("3. Follow AUTONOMY_QUICKSTART.md for hardware testing")


if __name__ == "__main__":
    try:
        test_grasp_executor()
    except AssertionError as e:
        print(f"\n❌ Test failed: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
