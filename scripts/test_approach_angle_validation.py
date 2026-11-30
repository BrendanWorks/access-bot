#!/usr/bin/env python3
"""
Approach angle validation: MolmoPoint + Q4 (Approach Angle) only.

Tests approach angle reasoning across 5 prescription bottle positions.
Extracts degree value from first token of response.

Usage:
    python3 scripts/test_approach_angle_validation.py

Output: v2_approach_angle_validation.json
"""

import sys
import time
import base64
import json
import requests
import re
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from modal_app.prompts import APPROACH_ANGLE

# ============================================================================
# Endpoints
# ============================================================================

from bot.endpoints import (
    MOLMOPOINT_ENDPOINT,
    MOLMO2ER_ENDPOINT as MOLMO2ER_V2_ENDPOINT,
    modal_auth_headers,
)

# ============================================================================
# Helper Functions
# ============================================================================

def encode_image(image_path: str) -> str:
    """Encode image to base64."""
    with open(image_path, "rb") as f:
        return base64.b64encode(f.read()).decode()


def call_molmopoint(image_b64: str, object_type: str) -> tuple[bool, float, float, dict]:
    """Call MolmoPoint endpoint."""
    payload = {
        "image_b64": image_b64,
        "object_type": object_type,
    }

    try:
        response = requests.post(
            MOLMOPOINT_ENDPOINT,
            json=payload,
            headers=modal_auth_headers(),
            timeout=60,
        )
        response.raise_for_status()
        data = response.json()

        points = data.get("points", [])
        if points and len(points) > 0:
            x = float(points[0][2])
            y = float(points[0][3])
            return True, x, y, data
        else:
            return False, None, None, data

    except Exception as e:
        return False, None, None, {"error": str(e)}


def post_q4(image_base64: str, prompt: str, object_type: str) -> dict:
    """POST Q4 (Approach Angle) question."""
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


def poll_q4(job_id: str, max_wait: int = 300) -> dict:
    """Poll Q4 job until completion."""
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


def extract_degree(reasoning: str) -> float | None:
    """Extract degree value from reasoning (first token).

    Format: "312\n..." or "312 degrees..." or similar.
    Returns the first numeric value that looks like a degree (0-359).
    """
    if not reasoning:
        return None

    # Split by whitespace and newlines
    tokens = reasoning.split()

    for token in tokens:
        # Remove trailing punctuation
        token_clean = token.rstrip(".,!?;:")

        try:
            degree = float(token_clean)
            # Valid range: 0-359
            if 0 <= degree <= 359:
                return degree
        except ValueError:
            continue

    return None


def test_image(image_path: str, object_name: str, test_position: str) -> dict:
    """Test single image: MolmoPoint + Q4 only."""

    # Verify image exists
    path_obj = Path(image_path)
    if not path_obj.exists():
        print(f"❌ Image not found: {image_path}")
        return None

    print(f"\n{test_position}")
    print(f"  Image: {image_path}")

    # Encode image
    image_b64 = encode_image(image_path)
    image_base64 = image_b64

    # ========================================================================
    # Stage 1: MolmoPoint
    # ========================================================================

    molmopoint_success, grasp_x, grasp_y, mp_data = call_molmopoint(image_b64, object_name)

    if not molmopoint_success:
        print(f"  ❌ MolmoPoint: No points found")
        return {
            "test_position": test_position,
            "image": image_path,
            "molmopoint": {"success": False},
            "q4": None,
        }

    print(f"  ✅ MolmoPoint: ({grasp_x:.1f}, {grasp_y:.1f})")

    # ========================================================================
    # Stage 2: Q4 Only
    # ========================================================================

    # Substitute coordinates into prompt
    q4_prompt = APPROACH_ANGLE.replace("[OBJECT]", object_name).replace("[X]", str(int(grasp_x))).replace("[Y]", str(int(grasp_y)))

    # Post Q4
    q4_response = post_q4(image_base64, q4_prompt, object_name)

    if "error" in q4_response or q4_response.get("status") != "queued":
        print(f"  ❌ Q4: Post failed")
        return {
            "test_position": test_position,
            "image": image_path,
            "molmopoint": {"success": True, "grasp_x": grasp_x, "grasp_y": grasp_y},
            "q4": {"error": q4_response.get("error", "Unknown error")},
        }

    job_id = q4_response.get("job_id")
    print(f"  📤 Q4 job posted: {job_id}")

    # Poll Q4
    q4_result = poll_q4(job_id)

    if q4_result.get("status") != "complete":
        print(f"  ❌ Q4: Poll failed ({q4_result.get('status')})")
        return {
            "test_position": test_position,
            "image": image_path,
            "molmopoint": {"success": True, "grasp_x": grasp_x, "grasp_y": grasp_y},
            "q4": {"status": q4_result.get("status"), "error": q4_result.get("error")},
        }

    # Extract reasoning and degree
    reasoning = q4_result.get("result", {}).get("reasoning", "")
    degree = extract_degree(reasoning)
    latency = q4_result.get("total_latency_seconds", 0)

    print(f"  ✅ Q4 complete ({latency}s): {degree}° degrees")
    if reasoning:
        preview = reasoning[:100].replace("\n", " ")
        print(f"     Response: {preview}...")

    return {
        "test_position": test_position,
        "image": image_path,
        "molmopoint": {
            "success": True,
            "grasp_x": grasp_x,
            "grasp_y": grasp_y,
        },
        "q4": {
            "job_id": job_id,
            "status": q4_result.get("status"),
            "latency_seconds": latency,
            "reasoning": reasoning,
            "extracted_degree": degree,
            "raw_response": q4_result,
        },
    }


def main():
    """Run approach angle validation on 5 images."""

    test_cases = [
        ("RXUpperLeft", "data/test_images/RXUpperLeft.jpeg", "prescription bottle"),
        ("RXLowerLeft", "data/test_images/RXLowerLeft.jpeg", "prescription bottle"),
        ("RXUpperCenter", "data/test_images/RXUpperCenter.jpeg", "prescription bottle"),
        ("RX_Right", "data/test_images/RX_Right.jpeg", "prescription bottle"),
        ("RXLowerCenter", "data/test_images/RXLowerCenter.jpeg", "prescription bottle"),
    ]

    print("\n" + "="*70)
    print("Approach Angle Validation: Q4 Only Across 5 Positions")
    print("="*70)

    results = []
    for test_position, image_path, object_name in test_cases:
        result = test_image(image_path, object_name, test_position)
        if result:
            results.append(result)

    # Save results
    output_file = Path("v2_approach_angle_validation.json")
    with open(output_file, "w") as f:
        json.dump(results, f, indent=2)

    print(f"\n" + "="*70)
    print(f"✅ Results saved to {output_file}")
    print(f"   Tested: {len(results)} images")
    print(f"="*70 + "\n")


if __name__ == "__main__":
    main()
