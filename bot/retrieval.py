"""Targeted object retrieval pipeline using RGB+depth analysis.

Combines Molmo2-ER visual reasoning with local depth sampling to:
1. Find a specific target object in the scene
2. Locate its precise bounding box and grasp point
3. Measure distance via depth sampling
4. Compute approach angle from image center
"""

import base64
import json
import logging
import math
import re
from dataclasses import dataclass
from typing import Optional

import cv2
import numpy as np
import requests

from .config import CONFIG

logger = logging.getLogger(__name__)


@dataclass
class RetrievalResult:
    """Result from targeted object retrieval."""
    object_type: str
    confidence: float
    distance_cm: Optional[int]
    approach_angle_deg: Optional[float]
    grasp_point: tuple  # (x, y) in pixels
    bounding_box: tuple  # (x1, y1, x2, y2) in pixels
    reasoning: Optional[str] = None


def retrieve_object(
    target_name: str,
    rgb_frame: np.ndarray,
    depth_frame: Optional[object] = None,
    modal_endpoint: Optional[str] = None,
) -> Optional[RetrievalResult]:
    """Find a specific target object using visual + depth reasoning.

    Args:
        target_name: Name of object to find (e.g., "soda can")
        rgb_frame: RGB image array (H x W x 3)
        depth_frame: DepthFrame object with depth_map and camera_info, or None
        modal_endpoint: Modal inference endpoint URL, or None to use config

    Returns:
        RetrievalResult with object location and grasp info, or None if failed
    """
    if rgb_frame is None:
        logger.error("RGB frame is None")
        return None

    modal_endpoint = modal_endpoint or CONFIG.dropped_object_endpoint_url
    if not modal_endpoint:
        logger.error("Modal endpoint not configured")
        return None

    try:
        # Encode RGB as base64 JPEG
        success, jpeg_bytes = cv2.imencode('.jpg', rgb_frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
        if not success:
            logger.error("Failed to encode RGB frame as JPEG")
            return None

        rgb_b64 = base64.b64encode(jpeg_bytes).decode('utf-8')
        h, w = rgb_frame.shape[:2]
        logger.info(f"Image dimensions: {w}x{h} (width x height)")

        # MolmoPoint prompt for direct point-based localization
        prompt = f"""You are analyzing an image to help a mobile robot grasp a dropped object.

The object to retrieve: {target_name}
Image size: {w}×{h} pixels

TASK: Point to where the robot should grasp the {target_name}.

Please:
1. Look at the image and find the {target_name}
2. Point to the best grasp location on the object
3. If the object has distinctive points, point to the top and bottom for bounding box
4. Provide your reasoning for why this is a good grasp point

Confidence in your identification: rate 0.0-1.0"""

        logger.info(f"🔍 Searching for '{target_name}' with MolmoPoint localization...")
        logger.info(f"[DEBUG] Modal endpoint: {modal_endpoint}")
        logger.info(f"[DEBUG] Sending image_b64 (length={len(rgb_b64)}), object_type='{target_name}'")

        response = requests.post(
            modal_endpoint,
            json={
                "image_b64": rgb_b64,
                "object_type": target_name,
            },
            timeout=120,
        )
        response.raise_for_status()
        response_json = response.json()
        logger.info(f"[DEBUG] Modal MolmoPoint response keys: {list(response_json.keys())}")

        # MolmoPoint endpoint returns: {points, grasp_point, bounding_box, reasoning, confidence, ...}
        object_type = response_json.get("object_type", target_name)
        confidence = float(response_json.get("confidence", 0.5))
        reasoning = response_json.get("reasoning", "")

        # MolmoPoint gives us direct pixel coordinates
        grasp_point = None
        bbox = None

        # Try to use MolmoPoint's extracted points first
        points = response_json.get("points", [])
        logger.info(f"[DEBUG] points from response: {points} (type: {type(points)}, len: {len(points) if points else 'N/A'})")

        if points and len(points) > 0:
            logger.info(f"✓ MolmoPoint extracted {len(points)} points: {points}")
            # Format: [[object_id, image_num, x, y], ...]
            # Use first point as grasp location
            grasp_point = (int(points[0][2]), int(points[0][3]))
            logger.info(f"✓ MolmoPoint grasp point: {grasp_point}")

            # If we have 2+ points, use them as bounding box corners
            if len(points) >= 2:
                x_coords = [int(p[2]) for p in points[:2]]
                y_coords = [int(p[3]) for p in points[:2]]
                bbox = (min(x_coords), min(y_coords), max(x_coords), max(y_coords))
                logger.info(f"✓ MolmoPoint bounding box from points: {bbox}")

        # Fallback: use grasp_point from endpoint response if points not available
        if not grasp_point:
            gp = response_json.get("grasp_point")
            if gp and isinstance(gp, (list, tuple)) and len(gp) >= 2:
                grasp_point = (int(gp[0]), int(gp[1]))
                logger.info(f"Using endpoint grasp_point: {grasp_point}")

        # Fallback: use bounding_box from endpoint response
        if not bbox:
            bb = response_json.get("bounding_box")
            if bb and isinstance(bb, (list, tuple)) and len(bb) >= 4:
                bbox = (int(bb[0]), int(bb[1]), int(bb[2]), int(bb[3]))
                logger.info(f"Using endpoint bounding_box: {bbox}")

        # Fallback: estimate bbox from grasp point if not provided
        if bbox is None:
            if grasp_point:
                # Estimate bbox around grasp point (80x80 box)
                gx, gy = grasp_point
                bbox = (max(0, gx - 40), max(0, gy - 40),
                       min(w - 1, gx + 40), min(h - 1, gy + 40))
                logger.warning(f"No bounding box in response, estimated from grasp point")
            else:
                logger.warning("No bounding box or grasp point found in response")
                bbox = (0, 0, w - 1, h - 1)

        # Fallback: use center of bbox if grasp point not provided
        if grasp_point is None:
            x1, y1, x2, y2 = bbox
            grasp_point = ((x1 + x2) // 2, (y1 + y2) // 2)
            logger.warning(f"No grasp point in response, using bbox center")

        # Validate coordinates are within bounds
        bbox = _validate_bbox(bbox, (h, w))
        grasp_point = _validate_point(grasp_point, (h, w))

        # Sample depth at grasp point
        distance_cm = None
        if depth_frame is not None:
            try:
                distance_cm = _sample_depth_at_point(depth_frame, grasp_point, rgb_frame.shape)
            except Exception as e:
                logger.warning(f"Failed to sample depth: {e}")

        # Compute approach angle from image center
        approach_angle_deg = _compute_approach_angle(grasp_point, rgb_frame.shape)

        logger.info(
            f"✅ Found {object_type} (confidence {confidence:.2f}) "
            f"bbox {bbox}, grasp {grasp_point}, angle {approach_angle_deg:.1f}°"
        )

        return RetrievalResult(
            object_type=object_type,
            confidence=confidence,
            distance_cm=distance_cm,
            approach_angle_deg=approach_angle_deg,
            grasp_point=grasp_point,
            bounding_box=bbox,
            reasoning=reasoning,
        )

    except requests.RequestException as e:
        logger.error(f"Modal request failed: {e}")
        return None
    except Exception as e:
        logger.error(f"Retrieval failed: {e}", exc_info=True)
        return None


def _parse_bounding_box(bbox_data, image_dims: tuple) -> Optional[tuple]:
    """Parse bounding box from various formats.

    Handles: [x1, y1, x2, y2], "x1,y1,x2,y2", {"x1": x1, ...}
    """
    h, w = image_dims

    try:
        coords = None

        if isinstance(bbox_data, (list, tuple)) and len(bbox_data) >= 4:
            coords = [int(x) for x in bbox_data[:4]]
        elif isinstance(bbox_data, str):
            # Try to extract numbers from string like "[250, 150, 380, 350]" or "250,150,380,350"
            numbers = re.findall(r'-?\d+', bbox_data)
            if len(numbers) >= 4:
                coords = [int(numbers[i]) for i in range(4)]
        elif isinstance(bbox_data, dict):
            if all(k in bbox_data for k in ["x1", "y1", "x2", "y2"]):
                coords = [int(bbox_data[k]) for k in ["x1", "y1", "x2", "y2"]]

        if coords:
            x1, y1, x2, y2 = coords
            # Ensure x1 < x2 and y1 < y2
            x1, x2 = min(x1, x2), max(x1, x2)
            y1, y2 = min(y1, y2), max(y1, y2)
            return (x1, y1, x2, y2)

    except (ValueError, KeyError, TypeError, IndexError):
        pass

    return None


def _parse_grasp_point(grasp_data) -> Optional[tuple]:
    """Extract grasp point (x, y) from various formats.

    Handles: [x, y], "x,y", {"x": x, "y": y}
    """
    try:
        if isinstance(grasp_data, (list, tuple)) and len(grasp_data) >= 2:
            return (int(grasp_data[0]), int(grasp_data[1]))
        elif isinstance(grasp_data, str):
            # Extract numbers from string like "[319, 239]" or "319,239"
            numbers = re.findall(r'-?\d+', grasp_data)
            if len(numbers) >= 2:
                return (int(numbers[0]), int(numbers[1]))
        elif isinstance(grasp_data, dict):
            if "x" in grasp_data and "y" in grasp_data:
                return (int(grasp_data["x"]), int(grasp_data["y"]))
    except (ValueError, KeyError, IndexError, TypeError):
        pass

    return None


def _validate_bbox(bbox: tuple, image_dims: tuple) -> tuple:
    """Clamp bounding box to image bounds and ensure proper ordering."""
    h, w = image_dims
    x1, y1, x2, y2 = bbox
    # Clamp all coordinates to bounds first
    x1, y1 = max(0, min(x1, w - 1)), max(0, min(y1, h - 1))
    x2, y2 = max(0, min(x2, w - 1)), max(0, min(y2, h - 1))
    # Then ensure proper ordering (x1 < x2, y1 < y2)
    x1, x2 = min(x1, x2), max(x1, x2)
    y1, y2 = min(y1, y2), max(y1, y2)
    return (x1, y1, x2, y2)


def _validate_point(point: tuple, image_dims: tuple) -> tuple:
    """Clamp point to image bounds."""
    h, w = image_dims
    x, y = point
    x = max(0, min(w - 1, x))
    y = max(0, min(h - 1, y))
    return (x, y)


def _sample_depth_at_point(
    depth_frame, grasp_point: tuple, rgb_shape: tuple
) -> Optional[int]:
    """Sample depth map at grasp point and convert to cm.

    Args:
        depth_frame: DepthFrame object with depth_map (mm values)
        grasp_point: (x, y) in pixels
        rgb_shape: (H, W, C) of RGB image for bounds checking

    Returns:
        Distance in cm, or None if invalid
    """
    try:
        if not hasattr(depth_frame, 'depth_map'):
            return None

        depth_map = depth_frame.depth_map
        if depth_map is None:
            return None

        gx, gy = grasp_point
        h, w = depth_map.shape

        # Validate coordinates
        if not (0 <= gx < w and 0 <= gy < h):
            logger.warning(f"Grasp point ({gx}, {gy}) out of depth bounds ({w}, {h})")
            return None

        # Sample depth at grasp point
        depth_mm = int(depth_map[gy, gx])
        if depth_mm <= 0:
            # Point is invalid, sample nearby region
            logger.warning(f"No depth at grasp point, sampling region...")
            region = depth_map[
                max(0, gy - 5) : min(h, gy + 5),
                max(0, gx - 5) : min(w, gx + 5),
            ]
            valid_depths = region[region > 0]
            if len(valid_depths) > 0:
                depth_mm = int(np.median(valid_depths))
            else:
                logger.warning("No valid depth in region around grasp point")
                return None

        # Convert mm to cm
        distance_cm = depth_mm // 10
        return distance_cm

    except Exception as e:
        logger.warning(f"Depth sampling failed: {e}")
        return None


def _compute_approach_angle(grasp_point: tuple, rgb_shape: tuple) -> float:
    """Compute approach angle from image center to grasp point.

    Returns angle in degrees:
    - 0° = straight ahead (grasp point at image center)
    - Positive = to the right
    - Negative = to the left
    - Range: -90° to +90°
    """
    h, w = rgb_shape[:2]
    center_x, center_y = w / 2, h / 2
    gx, gy = grasp_point

    # Horizontal angle (pan)
    dx = gx - center_x
    pan_rad = math.atan2(dx, w / 2)
    pan_deg = math.degrees(pan_rad)

    return pan_deg


def _extract_bbox_from_text(text: str, image_dims: tuple) -> Optional[tuple]:
    """Extract bounding box coordinates from reasoning text."""
    if not text:
        return None

    h, w = image_dims

    # Look for [x1, y1, x2, y2] pattern
    match = re.search(r'\[\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\]', text)
    if match:
        try:
            x1, y1, x2, y2 = [int(m) for m in match.groups()]
            logger.debug(f"Found bbox pattern: [{x1}, {y1}, {x2}, {y2}] in text, image size {w}x{h}")
            # Validate: all in bounds and proper ordering
            if 0 <= x1 < w and 0 <= y1 < h and 0 <= x2 < w and 0 <= y2 < h and x1 < x2 and y1 < y2:
                logger.info(f"✓ Valid bbox from text: [{x1}, {y1}, {x2}, {y2}]")
                return (x1, y1, x2, y2)
            else:
                logger.warning(f"✗ Bbox from text invalid: [{x1}, {y1}, {x2}, {y2}] vs bounds {w}x{h}")
        except (ValueError, IndexError):
            pass

    return None


def _extract_grasp_from_text(text: str) -> Optional[tuple]:
    """Extract grasp point [x, y] from reasoning text."""
    if not text:
        return None

    # Look for [x, y] format
    match = re.search(r'(?:grasp|grip).*?\[\s*(\d+)\s*,\s*(\d+)\s*\]', text, re.IGNORECASE)
    if match:
        try:
            return (int(match.group(1)), int(match.group(2)))
        except (ValueError, IndexError):
            pass

    return None
