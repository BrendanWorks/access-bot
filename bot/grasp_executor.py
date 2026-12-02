"""Grasp execution logic: MolmoPoint + Molmo2-ER v2 VQA reasoning.

Two-stage pipeline:
1. MolmoPoint: Locate object in image (returns pixel coordinates)
2. Molmo2-ER v2: Answer VQA questions with coordinate grounding
3. Decision tree: Apply rules to determine Go/No-Go/Caution

For details, see DECISIONS.md § Inference Layer Chaining and § VQA Question Set.
"""

from typing import Optional, Dict, Tuple
import base64
import requests
import time
import math
import csv
import string
from pathlib import Path
from urllib.parse import urlparse
from datetime import datetime


# ============================================================================
# Endpoints
# ============================================================================

# URLs and proxy-auth headers come from the environment / .env (bot/endpoints.py).
from bot.endpoints import (
    MOLMOPOINT_ENDPOINT,
    MOLMO2ER_ENDPOINT as MOLMO2ER_V2_ENDPOINT,
    modal_auth_headers,
)


# ============================================================================
# Backward Compatibility: Legacy Functions (for autonomy.py)
# ============================================================================

def parse_approach_angle(semantic_angle: str) -> float:
    """Legacy function: Convert semantic angle to degrees.

    Now deprecated — approach angles are computed deterministically via atan2.
    This stub is retained for autonomy.py compatibility.
    """
    return 0.0


def parse_grasp_point(description: str, center_x: float, center_y: float) -> tuple:
    """Legacy function: Parse grasp point from description.

    Now deprecated — grasp points come directly from MolmoPoint coordinates.
    This stub is retained for autonomy.py compatibility.
    """
    return (int(center_x), int(center_y))


def is_grasp_successful(depth_before_mm: float, depth_after_mm: float, threshold_mm: float = 50.0) -> bool:
    """Legacy function: Check if grasp succeeded by depth delta.

    Now deprecated — use verify_grasp_success() for full evaluation.
    This stub is retained for autonomy.py compatibility.
    """
    if depth_before_mm is None or depth_after_mm is None:
        return False
    return (depth_after_mm - depth_before_mm) > threshold_mm


def verify_grasp_success(depth_before_mm: float, depth_after_mm: float, image_b64: Optional[str] = None,
                         object_type: str = "", success_threshold_mm: float = 50.0,
                         failure_threshold_mm: float = -10.0) -> dict:
    """Legacy function: Verify grasp success via depth + optional VQA.

    Now deprecated — GraspExecutor handles full reasoning pipeline.
    This stub returns depth-based verdict for autonomy.py compatibility.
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

    if depth_delta > success_threshold_mm:
        return {
            "success": True,
            "method": "depth",
            "depth_delta_mm": depth_delta,
            "vqa_result": None,
            "vqa_reasoning": None,
            "confidence": 0.95,
        }

    if depth_delta < failure_threshold_mm:
        return {
            "success": False,
            "method": "depth",
            "depth_delta_mm": depth_delta,
            "vqa_result": None,
            "vqa_reasoning": None,
            "confidence": 0.9,
        }

    # Ambiguous: return neutral verdict
    return {
        "success": depth_delta > 0,
        "method": "depth",
        "depth_delta_mm": depth_delta,
        "vqa_result": None,
        "vqa_reasoning": None,
        "confidence": 0.5,
    }


# ============================================================================
# VQA Question Templates
# ============================================================================

def get_vqa_questions():
    """Lazy-import prompts to avoid circular dependencies at module load time."""
    from modal_app.prompts import (
        SCENE_COMPLEXITY,
        OBJECT_STABILITY,
        OBSTACLES,
        CONFIDENCE,
        GO_NO_GO,
    )

    return [
        {
            "index": 1,
            "name": "Scene Complexity",
            "prompt_template": SCENE_COMPLEXITY,
        },
        {
            "index": 2,
            "name": "Object Stability",
            "prompt_template": OBJECT_STABILITY,
        },
        {
            "index": 3,
            "name": "Obstacles",
            "prompt_template": OBSTACLES,
        },
        {
            "index": 5,
            "name": "Confidence",
            "prompt_template": CONFIDENCE,
        },
        {
            "index": 6,
            "name": "Go/No Go",
            "prompt_template": GO_NO_GO,
        },
    ]


# ============================================================================
# Helper Functions
# ============================================================================

def encode_image(image_b64_or_path: str) -> str:
    """Accept either base64 string or file path.

    Args:
        image_b64_or_path: Either a base64-encoded image string or file path

    Returns:
        Base64-encoded image string
    """
    # If string is longer than 255 chars, it's definitely base64 (file paths max ~255)
    if len(image_b64_or_path) > 255:
        return image_b64_or_path

    # Check if it's a file path that exists
    path_obj = Path(image_b64_or_path)
    if path_obj.exists() and path_obj.is_file():
        # It's a file path
        with open(image_b64_or_path, "rb") as f:
            return base64.b64encode(f.read()).decode()
    else:
        # Assume already base64 (don't try to open as file)
        return image_b64_or_path


def _endpoint_error(message: str, status_code: Optional[int] = None, retryable: bool = False) -> dict:
    """raw_data for a MolmoPoint call that failed before a usable answer came back.

    Kept separate from "no object found" so a wrong or dead endpoint is not
    reported as an empty scene. retryable is True only for failures a retry can
    fix (timeout, connection error, 5xx). A 4xx or a missing URL is config.
    """
    return {
        "error": message,
        "endpoint_error": True,
        "status_code": status_code,
        "retryable": retryable,
    }


def call_molmopoint(image_b64: str, object_type: str, frame_width: int = 1280, frame_height: int = 720) -> Tuple[bool, Optional[float], Optional[float], dict, int, int]:
    """Call MolmoPoint endpoint to locate object.

    Args:
        image_b64: Base64-encoded image
        object_type: Type of object to find (e.g., "keys", "remote control")
        frame_width: Actual encoded frame width (defaults to 1280)
        frame_height: Actual encoded frame height (defaults to 720)

    Returns:
        (success, grasp_x, grasp_y, raw_data, image_width, image_height)

        success is False both when MolmoPoint returns no point and when the
        call itself fails. In the second case raw_data has endpoint_error=True
        (see _endpoint_error).
    """
    payload = {
        "image_b64": image_b64,
        "object_type": object_type,
    }

    if not MOLMOPOINT_ENDPOINT:
        return False, None, None, _endpoint_error("DROPPED_OBJECT_ENDPOINT is not set"), frame_width, frame_height

    host = urlparse(MOLMOPOINT_ENDPOINT).netloc or MOLMOPOINT_ENDPOINT

    try:
        response = requests.post(
            MOLMOPOINT_ENDPOINT,
            json=payload,
            headers=modal_auth_headers(),
            timeout=60,
        )
    except requests.RequestException as e:
        return (False, None, None,
                _endpoint_error(f"{type(e).__name__} calling {host}", retryable=True),
                frame_width, frame_height)

    if not response.ok:
        code = response.status_code
        return (False, None, None,
                _endpoint_error(f"HTTP {code} from {host}", status_code=code, retryable=code >= 500),
                frame_width, frame_height)

    try:
        data = response.json()
        print(f"[DIAGNOSTIC-RAW] Modal MolmoPoint raw response: {data}", flush=True)

        points = data.get("points", [])
        # Use passed-in frame dimensions as source of truth; Modal response lacks image_width/height
        img_width = frame_width
        img_height = frame_height

        if points and len(points) > 0:
            x = float(points[0][2])
            y = float(points[0][3])
            return True, x, y, data, img_width, img_height
        else:
            return False, None, None, data, img_width, img_height

    except Exception as e:
        return (False, None, None,
                _endpoint_error(f"unexpected response from {host}: {e}", status_code=response.status_code),
                frame_width, frame_height)


def calculate_approach_angle(grasp_x: float, grasp_y: float, image_width: int, image_height: int) -> float:
    """Calculate approach angle using deterministic atan2.

    Image coordinates have y pointing down; negate dy to convert to standard math
    convention (y pointing up) for grip mapping.

    Returns angle in degrees (0-359):
    - 0° = front (approaching from left, target to the right)
    - 90° = right side
    - 180° = back
    - 270° = down (below center)

    Args:
        grasp_x: Grasp point X coordinate
        grasp_y: Grasp point Y coordinate
        image_width: Image width in pixels
        image_height: Image height in pixels

    Returns:
        Angle in degrees (0-359)
    """
    center_x = image_width / 2
    center_y = image_height / 2
    dx = grasp_x - center_x
    dy = grasp_y - center_y

    angle_rad = math.atan2(-dy, dx)
    angle_deg = math.degrees(angle_rad)

    # Normalize to [0, 360)
    angle_deg = (angle_deg + 360) % 360

    return angle_deg


def post_vqa_question(image_base64: str, prompt: str, object_type: str) -> dict:
    """POST a VQA question to Molmo2-ER v2.

    Args:
        image_base64: Base64-encoded image
        prompt: VQA prompt (with substitutions already done)
        object_type: Object type for logging

    Returns:
        Response dict with job_id or error
    """
    payload = {
        "image_base64": image_base64,
        "prompt": prompt,
        "object_type": object_type,
    }

    try:
        resp = requests.post(
            f"{MOLMO2ER_V2_ENDPOINT}/api/grasp-reason",
            json=payload,
            headers=modal_auth_headers(),
            timeout=30,
        )
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        return {"error": str(e), "status": "error"}


def poll_vqa_job(job_id: str, max_wait: int = 300) -> dict:
    """Poll VQA job until complete or timeout.

    Args:
        job_id: Job ID from initial POST
        max_wait: Maximum wait time in seconds

    Returns:
        Completed job result or error dict
    """
    poll_url = f"{MOLMO2ER_V2_ENDPOINT}/api/grasp-reason/{job_id}"
    start = time.time()

    while time.time() - start < max_wait:
        try:
            resp = requests.get(poll_url, headers=modal_auth_headers(), timeout=10)
            resp.raise_for_status()
            data = resp.json()

            if data.get("status") == "complete":
                return data
            elif data.get("status") == "error":
                return data

            time.sleep(1)
        except Exception as e:
            return {"error": str(e), "status": "error"}

    return {"error": "Timeout", "status": "timeout"}


def extract_vqa_response(reasoning: str) -> Tuple[str, str]:
    """Extract first token (structured value) and remainder (rationale).

    Args:
        reasoning: Full reasoning text from Molmo2-ER

    Returns:
        (first_token, rationale_sentence) with first_token normalized (punctuation and case stripped)
    """
    if not reasoning:
        return "", ""

    parts = reasoning.split(None, 1)  # Split on first whitespace
    first_token = parts[0] if parts else ""
    rationale = parts[1].strip() if len(parts) > 1 else ""

    # Normalize first_token: strip punctuation and lowercase for consistent gate comparisons
    first_token = first_token.strip(string.punctuation).lower()

    # The confidence question answers in two words ("Very Low", "Very High").
    # Keep both, or "Very Low" collapses to "very" and slips past the gate.
    if first_token == "very" and rationale:
        rest = rationale.split(None, 1)
        second = rest[0].strip(string.punctuation).lower()
        if second in ("low", "high"):
            first_token = f"very {second}"
            rationale = rest[1].strip() if len(rest) > 1 else ""

    return first_token, rationale


# ============================================================================
# Main GraspExecutor Class
# ============================================================================

class GraspExecutor:
    """Execute grasp reasoning pipeline: MolmoPoint → VQA → Decision.

    Usage:
        executor = GraspExecutor()
        result = executor.execute(image_base64, object_type)
        if result["decision"] == "GO":
            # Attempt grasp at result["grasp_point"]
            ...

    Args:
        inference_state: Optional dict to track live state during execution (for UI polling).
                        If provided, will be updated with step state and timing info.
    """

    def __init__(self, inference_state=None, frame_width=1280, frame_height=720):
        self.start_time = None
        self.vqa_questions = None
        self.inference_state = inference_state
        self.molmopoint_start = None
        self.frame_width = frame_width
        self.frame_height = frame_height

    def execute(self, image_b64: str, object_type: str) -> dict:
        """Execute full grasp reasoning pipeline.

        Args:
            image_b64: Base64-encoded image (or file path)
            object_type: Type of object to grasp (e.g., "keys", "remote control")

        Returns:
            Decision dict with grasp point, angles, VQA results, and Go/No-Go decision
        """
        self.start_time = time.time()
        self.vqa_questions = get_vqa_questions()

        # Ensure image is base64
        image_b64 = encode_image(image_b64)

        # ====================================================================
        # Stage 1: MolmoPoint
        # ====================================================================

        print(f"[grasp] Stage 1: MolmoPoint localization...", flush=True)
        self.molmopoint_start = time.time()
        mp_success, grasp_x, grasp_y, mp_data, img_width, img_height = call_molmopoint(image_b64, object_type, self.frame_width, self.frame_height)
        # None-safe: grasp_x/grasp_y are None when MolmoPoint finds no object. Using
        # :.1f here crashed before the graceful "not mp_success" return below could run.
        print(f"[DIAGNOSTIC-4a] call_molmopoint returned: success={mp_success}, grasp=({grasp_x}, {grasp_y}), img_width={img_width}, img_height={img_height}", flush=True)

        # Update inference state at MolmoPoint completion
        if self.inference_state is not None:
            if mp_success:
                molmopoint_latency = int((time.time() - self.molmopoint_start) * 1000)
                self.inference_state["steps"]["molmopoint"]["state"] = "done"
                self.inference_state["steps"]["molmopoint"]["latency_ms"] = molmopoint_latency
                self.inference_state["steps"]["molmopoint"]["grasp_point"] = [grasp_x, grasp_y]
            else:
                molmopoint_latency = int((time.time() - self.molmopoint_start) * 1000)
                self.inference_state["steps"]["molmopoint"]["state"] = "done"
                self.inference_state["steps"]["molmopoint"]["latency_ms"] = molmopoint_latency

        if not mp_success and mp_data.get("endpoint_error"):
            message = f"MolmoPoint endpoint error: {mp_data['error']}"
            print(f"[grasp] {message}", flush=True)
            if self.inference_state is not None:
                self.inference_state["steps"]["molmopoint"]["error"] = message
            return {
                "decision": "NO_GO",
                "reason": "endpoint_error",
                "error": message,
                "status_code": mp_data.get("status_code"),
                "retryable": mp_data.get("retryable", False),
                "grasp_point": None,
                "approach_angle": None,
                "scene_complexity": None,
                "object_stability": None,
                "obstacles": None,
                "confidence": None,
                "go_no_go": None,
                "latency_ms": self._elapsed_ms(),
            }

        if not mp_success:
            print(f"[grasp] MolmoPoint: No object found", flush=True)
            return {
                "decision": "NO_GO",
                "reason": "object_not_found",
                "grasp_point": None,
                "approach_angle": None,
                "scene_complexity": None,
                "object_stability": None,
                "obstacles": None,
                "confidence": None,
                "go_no_go": None,
                "latency_ms": self._elapsed_ms(),
            }

        print(f"[grasp] MolmoPoint: ({grasp_x:.1f}, {grasp_y:.1f})", flush=True)

        # ====================================================================
        # Calculate Approach Angle (Deterministic)
        # ====================================================================

        approach_angle = calculate_approach_angle(grasp_x, grasp_y, img_width, img_height)
        print(f"[grasp] Approach Angle: {approach_angle:.1f}°", flush=True)

        # ====================================================================
        # Stage 2: VQA Questions (Molmo2-ER)
        # ====================================================================

        print(f"[grasp] Stage 2: VQA reasoning...", flush=True)

        # Update inference state: Molmo2-ER now running
        if self.inference_state is not None:
            self.inference_state["steps"]["molmo2er"]["state"] = "running"
            self.inference_state["steps"]["molmo2er"]["start_time"] = time.time()

        vqa_results = {}
        for q in self.vqa_questions:
            q_index = q["index"]
            q_name = q["name"]
            prompt_template = q["prompt_template"]

            # Substitute coordinates
            prompt = (prompt_template
                      .replace("[OBJECT]", object_type)
                      .replace("[X]", str(int(grasp_x)))
                      .replace("[Y]", str(int(grasp_y))))

            # Post question
            print(f"[grasp] Q{q_index}: Posting...", flush=True)
            post_resp = post_vqa_question(image_b64, prompt, object_type)

            if "error" in post_resp or post_resp.get("status") != "queued":
                print(f"[grasp] Q{q_index}: Post failed", flush=True)
                vqa_results[q_index] = {
                    "value": None,
                    "rationale": f"Failed to post question",
                }
                continue

            job_id = post_resp.get("job_id")

            # Poll for completion
            poll_resp = poll_vqa_job(job_id)

            if poll_resp.get("status") != "complete":
                print(f"[grasp] Q{q_index}: Poll failed ({poll_resp.get('status')})", flush=True)
                vqa_results[q_index] = {
                    "value": None,
                    "rationale": f"Poll failed: {poll_resp.get('status')}",
                }
                continue

            # Extract response
            reasoning = poll_resp.get("result", {}).get("reasoning", "")
            first_token, rationale = extract_vqa_response(reasoning)

            print(f"[grasp] Q{q_index}: {first_token}", flush=True)

            vqa_results[q_index] = {
                "value": first_token,
                "rationale": rationale,
            }

        # ====================================================================
        # Decision Tree
        # ====================================================================

        print(f"[grasp] Decision tree...", flush=True)

        # If no question got an answer (Molmo2-ER down, auth rejected, every
        # poll timed out), every check below sees "" and the tree used to fall
        # through to GO. Report it as NO_GO instead.
        answered = [r for r in vqa_results.values() if r.get("value")]
        obstacles_value = vqa_results.get(3, {}).get("value", "")
        if not answered:
            decision = "NO_GO"
            reason = "molmo2er_unavailable"
            print(f"[grasp] Decision: NO_GO (molmo2er_unavailable: no VQA answers)", flush=True)

        elif obstacles_value == "yes":
            decision = "NO_GO"
            reason = "path_blocked"
            print(f"[grasp] Decision: NO_GO (path_blocked)", flush=True)

        else:
            stability_value = vqa_results.get(2, {}).get("value", "")
            if stability_value == "unstable":
                decision = "CAUTION"
                reason = "unstable_object"
                print(f"[grasp] Decision: CAUTION (unstable_object)", flush=True)

            else:
                confidence_value = vqa_results.get(5, {}).get("value", "")
                if confidence_value in ["low", "very low"]:
                    decision = "NO_GO"
                    reason = "low_confidence"
                    print(f"[grasp] Decision: NO_GO (low_confidence)", flush=True)

                else:
                    go_no_go_value = vqa_results.get(6, {}).get("value", "")
                    if go_no_go_value == "nogo":
                        decision = "NO_GO"
                        reason = "model_no_go"
                        rationale = vqa_results.get(6, {}).get("rationale", "")
                        print(f"[grasp] Decision: NO_GO (model_no_go)", flush=True)

                        return {
                            "decision": decision,
                            "reason": reason,
                            "rationale": rationale,
                            "grasp_point": [grasp_x, grasp_y],
                            "approach_angle": approach_angle,
                            "scene_complexity": vqa_results.get(1),
                            "object_stability": vqa_results.get(2),
                            "obstacles": vqa_results.get(3),
                            "confidence": vqa_results.get(5),
                            "go_no_go": vqa_results.get(6),
                            "latency_ms": self._elapsed_ms(),
                        }

                    else:
                        decision = "GO"
                        reason = "all_checks_passed"
                        print(f"[grasp] Decision: GO (all_checks_passed)", flush=True)

        print(f"[DIAGNOSTIC-4b] execute() returning: grasp_point=[{grasp_x:.1f}, {grasp_y:.1f}], img_width={img_width}, img_height={img_height}", flush=True)
        return {
            "decision": decision,
            "reason": reason,
            "grasp_point": [grasp_x, grasp_y],
            "img_width": img_width,
            "img_height": img_height,
            "approach_angle": approach_angle,
            "scene_complexity": vqa_results.get(1),
            "object_stability": vqa_results.get(2),
            "obstacles": vqa_results.get(3),
            "confidence": vqa_results.get(5),
            "go_no_go": vqa_results.get(6),
            "latency_ms": self._elapsed_ms(),
        }

    def _elapsed_ms(self) -> float:
        """Get elapsed time since execution start in milliseconds."""
        if self.start_time:
            return (time.time() - self.start_time) * 1000
        return 0.0


# ============================================================================
# Logging (preserved for compatibility)
# ============================================================================

CSV_FIELDNAMES = [
    "timestamp", "filename", "object_type", "decision", "reason",
    "grasp_point", "approach_angle", "location", "surface_type",
    "scene_complexity", "object_stability", "obstacles", "reasoning",
    "confidence", "go_no_go", "depth_delta_mm", "latency_ms", "source",
]


def _csv_value(explicit, fallback):
    """Pick the caller's value over the grasp_result one, and unwrap it.

    Molmo2-ER fields arrive as {"value": ..., ...} dicts; the same fields
    read off scan_result are already scalars.
    """
    field = explicit if explicit is not None else fallback
    if isinstance(field, dict):
        field = field.get("value", "")
    return "" if field is None else field


def log_grasp_result_to_csv(
    object_type: str,
    grasp_result: dict,
    filename: str = None,
    confidence=None,
    grasp_point=None,
    approach_angle=None,
    location: str = None,
    surface_type=None,
    obstacles=None,
    reasoning=None,
    depth_delta_mm=None,
    latency_ms=None,
    source: str = "autonomy",
) -> bool:
    """Log grasp result to demo_results.csv.

    Args:
        object_type: Object being grasped
        grasp_result: Dict returned by GraspExecutor.execute()
        filename: Original image filename (optional)
        source: Data source identifier (default "autonomy")

    Every other argument is a scan-derived override: autonomy passes what
    Molmo2-ER reported at SCAN, which is richer than what the grasp result
    carries. Anything left None falls back to grasp_result.

    Returns:
        True if successful, False otherwise
    """
    try:
        csv_path = Path(__file__).resolve().parent.parent / "results" / "demo_results.csv"
        csv_path.parent.mkdir(parents=True, exist_ok=True)

        row = {
            "timestamp": datetime.now().isoformat(),
            "filename": filename or "",
            "object_type": object_type,
            "decision": grasp_result.get("decision", ""),
            "reason": grasp_result.get("reason", ""),
            "grasp_point": _csv_value(grasp_point, grasp_result.get("grasp_point")),
            "approach_angle": _csv_value(approach_angle, grasp_result.get("approach_angle")),
            "location": location or "",
            "surface_type": _csv_value(surface_type, grasp_result.get("surface_type")),
            "scene_complexity": _csv_value(None, grasp_result.get("scene_complexity")),
            "object_stability": _csv_value(None, grasp_result.get("object_stability")),
            "obstacles": _csv_value(obstacles, grasp_result.get("obstacles")),
            "reasoning": _csv_value(reasoning, grasp_result.get("reasoning")),
            "confidence": _csv_value(confidence, grasp_result.get("confidence")),
            "go_no_go": _csv_value(None, grasp_result.get("go_no_go")),
            "depth_delta_mm": _csv_value(depth_delta_mm, grasp_result.get("depth_delta_mm")),
            "latency_ms": _csv_value(latency_ms, grasp_result.get("latency_ms")),
            "source": source,
        }

        # An older file with the pre-July-25 header would silently misalign
        # every appended row, so retire it and start a clean one.
        if csv_path.exists() and csv_path.stat().st_size > 0:
            with csv_path.open(newline="") as f:
                existing_header = next(csv.reader(f), [])
            if existing_header != CSV_FIELDNAMES:
                retired = csv_path.with_name(
                    f"demo_results.{datetime.now():%Y%m%d_%H%M%S}.csv"
                )
                csv_path.rename(retired)
                print(f"[grasp-csv] Header changed; retired old log to {retired.name}", flush=True)

        file_exists = csv_path.exists()

        with csv_path.open("a", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=CSV_FIELDNAMES)

            if not file_exists or csv_path.stat().st_size == 0:
                writer.writeheader()

            writer.writerow(row)

        print(f"[grasp-csv] Logged to {csv_path}", flush=True)
        return True

    except Exception as e:
        print(f"[grasp-csv] Failed to log result: {e}", flush=True)
        return False
