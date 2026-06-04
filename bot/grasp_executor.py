"""Grasp execution logic: Convert MolmoPoint outputs to servo commands.

MolmoPoint outputs special tokens that decode to pixel coordinates [x, y],
eliminating unreliable text parsing and bounding box defaults.

For details, see AUTONOMY_README.md § MolmoPoint Integration.
"""

from typing import Tuple, Optional
import base64
import requests
import time
import csv
from pathlib import Path
from datetime import datetime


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


def verify_grasp_success(
    depth_before_mm: float,
    depth_after_mm: float,
    image_b64: Optional[str],
    object_type: str,
    success_threshold_mm: float = 50.0,
    failure_threshold_mm: float = -10.0,
) -> dict:
    """Extended grasp success detection: depth + optional Molmo2-ER VQA.

    Step 1: Check depth delta
      - If depth_after > depth_before + success_threshold → success (high confidence)
      - If depth_after < depth_before + failure_threshold → failure (high confidence)
      - Otherwise → ambiguous (call VQA)

    Step 2: If ambiguous or failed, call Molmo2-ER VQA endpoint for visual verification

    Args:
        depth_before_mm: Depth at grasp point before closing claw (mm)
        depth_after_mm: Depth at grasp point after closing claw (mm)
        image_b64: Current camera frame as base64 JPEG string (or None)
        object_type: Object being grasped (e.g., "banana", "mug")
        success_threshold_mm: Depth increase to call success (default 50)
        failure_threshold_mm: Depth decrease to call failure (default -10)

    Returns:
        {
            "success": bool,              # Final verdict
            "method": "depth" | "molmo_vqa" | "fused",  # How determined
            "depth_delta_mm": float,      # Depth change
            "vqa_result": "yes" | "no" | None,  # VQA answer if called
            "vqa_reasoning": str | None,  # VQA explanation
            "confidence": float           # 0.0-1.0 confidence score
        }
    """
    if depth_before_mm is None or depth_after_mm is None:
        return {
            "success": False,
            "method": "none",
            "depth_delta_mm": 0,
            "vqa_result": None,
            "vqa_reasoning": None,
            "confidence": 0.0,
        }

    depth_delta = depth_after_mm - depth_before_mm

    # Step 1: Depth-based classification
    if depth_delta > success_threshold_mm:
        # Clear success: object lifted
        return {
            "success": True,
            "method": "depth",
            "depth_delta_mm": depth_delta,
            "vqa_result": None,
            "vqa_reasoning": None,
            "confidence": 0.95,  # High confidence from depth alone
        }

    if depth_delta < failure_threshold_mm:
        # Clear failure: object dropped or gripper empty
        return {
            "success": False,
            "method": "depth",
            "depth_delta_mm": depth_delta,
            "vqa_result": None,
            "vqa_reasoning": None,
            "confidence": 0.9,  # High confidence from depth alone
        }

    # Step 2: Ambiguous depth → call VQA
    vqa_result = None
    vqa_reasoning = None

    if image_b64:
        try:
            print(f"[grasp] Depth ambiguous ({depth_delta:.1f}mm), calling Molmo2-ER VQA...", flush=True)
            vqa_result, vqa_reasoning = _call_molmo2er_vqa(image_b64, object_type)

            if vqa_result == "yes":
                return {
                    "success": True,
                    "method": "molmo_vqa",
                    "depth_delta_mm": depth_delta,
                    "vqa_result": "yes",
                    "vqa_reasoning": vqa_reasoning,
                    "confidence": 0.85,  # Slightly lower than pure depth
                }
            else:  # "no" or failed VQA
                return {
                    "success": False,
                    "method": "molmo_vqa",
                    "depth_delta_mm": depth_delta,
                    "vqa_result": "no" if vqa_result else None,
                    "vqa_reasoning": vqa_reasoning,
                    "confidence": 0.75,  # Lower confidence when VQA fails
                }

        except Exception as e:
            print(f"[grasp] VQA error: {e}, falling back to depth threshold", flush=True)
            # Fall through to depth-based decision below

    # Default: use depth threshold when VQA unavailable or failed
    success = depth_delta > 0  # Anything positive is optimistic
    return {
        "success": success,
        "method": "depth",  # Fallback to depth-only
        "depth_delta_mm": depth_delta,
        "vqa_result": None,
        "vqa_reasoning": None,
        "confidence": 0.5,  # Low confidence for ambiguous case
    }


def _call_molmo2er_vqa(image_b64: str, object_type: str) -> Tuple[Optional[str], Optional[str]]:
    """Call Molmo2-ER VQA endpoint with a yes/no question about grasp success.

    Args:
        image_b64: Image as base64 string
        object_type: Object being grasped

    Returns:
        Tuple of (vqa_result, vqa_reasoning) where vqa_result is "yes" or "no"
    """
    molmo2er_url = "https://brendanworks--molmo2-er-grasp-reasoning-fastapi-app.modal.run"

    # Prepare VQA prompt
    prompt = f"The robot has just closed its gripper on the {object_type}. Is the object securely held in the gripper with no obvious slipping or dropping? Answer yes or no and explain briefly."

    payload = {
        "image_base64": image_b64,
        "prompt": prompt,
        "object_type": object_type,
    }

    try:
        # Start the VQA job
        job_resp = requests.post(
            f"{molmo2er_url}/api/grasp-reason",
            json=payload,
            timeout=30,
        )
        job_resp.raise_for_status()
        job_data = job_resp.json()
        job_id = job_data.get("job_id")

        if not job_id:
            print(f"[grasp-vqa] No job_id in response", flush=True)
            return None, None

        print(f"[grasp-vqa] Job started: {job_id}", flush=True)

        # Poll for completion (max 60 seconds)
        max_poll_time = 60
        poll_interval = 2
        elapsed = 0

        while elapsed < max_poll_time:
            time.sleep(poll_interval)
            elapsed += poll_interval

            poll_resp = requests.get(
                f"{molmo2er_url}/api/grasp-reason/{job_id}",
                timeout=30,
            )
            poll_resp.raise_for_status()
            poll_data = poll_resp.json()
            status = poll_data.get("status")

            if status == "complete":
                result = poll_data.get("result", {})
                reasoning = result.get("reasoning", "")

                # Extract yes/no from reasoning (simple heuristic)
                reasoning_lower = reasoning.lower()
                if "yes" in reasoning_lower or "successfully" in reasoning_lower or "securely" in reasoning_lower:
                    vqa_result = "yes"
                elif "no" in reasoning_lower or "fail" in reasoning_lower or "drop" in reasoning_lower:
                    vqa_result = "no"
                else:
                    # Default based on first word
                    vqa_result = "yes" if reasoning_lower.startswith("yes") else "no"

                print(f"[grasp-vqa] Complete: {vqa_result} ({elapsed}s)", flush=True)
                return vqa_result, reasoning

            elif status == "error":
                error_msg = poll_data.get("message", "Unknown error")
                print(f"[grasp-vqa] Job error: {error_msg}", flush=True)
                return None, None

            print(f"[grasp-vqa] Status: {status} (elapsed: {elapsed}s)", flush=True)

        print(f"[grasp-vqa] Timeout after {max_poll_time}s", flush=True)
        return None, None

    except Exception as e:
        print(f"[grasp-vqa] Request failed: {e}", flush=True)
        raise


def log_grasp_result_to_csv(
    object_type: str,
    grasp_result: dict,
    filename: str = None,
    confidence: float = None,
    grasp_point: str = None,
    approach_angle: str = None,
    location: str = None,
    surface_type: str = None,
    obstacles: str = None,
    reasoning: str = None,
    latency_ms: float = None,
    source: str = "autonomy",
) -> bool:
    """Log grasp result to demo_results.csv with extended columns.

    Args:
        object_type: Object being grasped
        grasp_result: Dict returned by verify_grasp_success()
        filename: Original image filename (optional)
        confidence: Detection confidence (optional)
        grasp_point: Grasp coordinates as string (optional)
        approach_angle: Approach angle description (optional)
        location: Object location in frame (optional)
        surface_type: Surface type (optional)
        obstacles: Obstacle description (optional)
        reasoning: Reasoning text (optional)
        latency_ms: Total latency in milliseconds (optional)
        source: Data source identifier (default "autonomy")

    Returns:
        True if successful, False otherwise
    """
    try:
        csv_path = Path.home() / "porch-patrol" / "results" / "demo_results.csv"
        csv_path.parent.mkdir(parents=True, exist_ok=True)

        # Define all columns (old + new)
        fieldnames = [
            "timestamp", "filename", "object_type", "confidence", "grasp_point",
            "approach_angle", "location", "surface_type", "obstacles", "reasoning",
            "success", "latency_ms", "source", "grasp_method", "vqa_result",
        ]

        # Prepare row
        row = {
            "timestamp": datetime.now().isoformat(),
            "filename": filename or "",
            "object_type": object_type,
            "confidence": confidence or "",
            "grasp_point": grasp_point or "",
            "approach_angle": approach_angle or "",
            "location": location or "",
            "surface_type": surface_type or "",
            "obstacles": obstacles or "",
            "reasoning": reasoning or "",
            "success": "Yes" if grasp_result.get("success") else "No",
            "latency_ms": latency_ms or "",
            "source": source,
            "grasp_method": grasp_result.get("method", ""),
            "vqa_result": grasp_result.get("vqa_result", ""),
        }

        # Check if file exists and has headers
        file_exists = csv_path.exists()

        with csv_path.open("a", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)

            # Write header only if file is new
            if not file_exists or csv_path.stat().st_size == 0:
                writer.writeheader()

            writer.writerow(row)

        print(f"[grasp-csv] Logged to {csv_path}", flush=True)
        return True

    except Exception as e:
        print(f"[grasp-csv] Failed to log result: {e}", flush=True)
        return False
