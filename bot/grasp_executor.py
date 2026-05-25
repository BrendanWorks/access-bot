"""Grasp execution logic: Convert MolmoPoint outputs to servo commands.

MolmoPoint outputs special tokens that decode to pixel coordinates [x, y],
eliminating unreliable text parsing and bounding box defaults.

For details, see AUTONOMY_README.md § MolmoPoint Integration.
"""

from typing import Tuple


# Semantic approach angle → degrees lookup table
# Front-on = 0°, right = +degrees, left = -degrees
APPROACH_ANGLE_MAP = {
    "front-on": 0.0,
    "front-on, slightly angled right": 20.0,
    "front-on, slightly angled left": -20.0,
    "front-on, angled right": 30.0,
    "front-on, angled left": -30.0,
    "side approach": 90.0,
    "side approach, right": 95.0,
    "side approach, left": -95.0,
    "top-down": 0.0,  # Gripper looks down
    "angled approach": 15.0,  # Default angle if unspecified
}


def parse_approach_angle(semantic_angle: str) -> float:
    """Convert Molmo2-ER semantic angle description to degrees.

    Args:
        semantic_angle: String like "front-on, slightly angled right"

    Returns:
        Angle in degrees (-180 to 180)

    Logs unrecognized angles as "angled approach" (15°).
    """
    if not semantic_angle or not semantic_angle.strip():
        return 0.0  # Default: front-on

    semantic = semantic_angle.lower().strip()

    # Try exact match first
    if semantic in APPROACH_ANGLE_MAP:
        return APPROACH_ANGLE_MAP[semantic]

    # Try prefix match (e.g., "front-on" matches "front-on, slightly angled")
    for key, angle in APPROACH_ANGLE_MAP.items():
        if semantic.startswith(key):
            return angle

    # Unrecognized, default to slightly angled
    print(f"[grasp] Unrecognized approach angle '{semantic_angle}', defaulting to 15°")
    return 15.0


def parse_grasp_point(
    molmo_grasp_description: str,
    apriltag_center_pixel_x: float,
    apriltag_center_pixel_y: float,
) -> Tuple[int, int]:
    """LEGACY: Convert semantic description to pixel coordinates.

    MolmoPoint now outputs direct pixel coordinates [x, y] from the inference
    endpoint, eliminating the need for text parsing. This function is retained
    for compatibility but is no longer the primary grasp point source.

    See modal_app/inference.py::dropped_object_endpoint() for current flow.

    Args:
        molmo_grasp_description: (ignored) Previously used for text parsing
        apriltag_center_pixel_x: Tag center X in image coordinates
        apriltag_center_pixel_y: Tag center Y in image coordinates

    Returns:
        (pixel_x, pixel_y) tuple for servo pan/tilt control
    """
    return (int(apriltag_center_pixel_x), int(apriltag_center_pixel_y))


def is_grasp_successful(
    depth_before_mm: float,
    depth_after_mm: float,
    success_threshold_mm: float = 50.0,
) -> bool:
    """Detect grasp success by comparing depth maps.

    If object was lifted (depth increased), grasp succeeded.

    Args:
        depth_before_mm: Depth at grasp point before closing claw (mm)
        depth_after_mm: Depth at grasp point after closing claw (mm)
        success_threshold_mm: Minimum depth increase to call it success (mm)

    Returns:
        True if object was lifted (depth_after > depth_before + threshold)
    """
    if depth_before_mm is None or depth_after_mm is None:
        return False

    depth_increase = depth_after_mm - depth_before_mm
    return depth_increase > success_threshold_mm
