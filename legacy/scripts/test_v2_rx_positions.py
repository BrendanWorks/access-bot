#!/usr/bin/env python3
"""
RX Position Validation: MolmoPoint + full integration test (Q1-Q3, Q5-Q6) + deterministic angle

Tests five known positions of prescription bottle with deterministic approach angle.

Usage:
    python3 scripts/test_v2_rx_positions.py

Output: v2_raw_responses_rx_positions.json
"""

import sys
import time
import base64
import json
import requests
import math
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from modal_app.prompts import (
    SCENE_COMPLEXITY,
    OBJECT_STABILITY,
    OBSTACLES,
    CONFIDENCE,
    GO_NO_GO,
)

# ============================================================================
# Endpoints
# ============================================================================

MOLMOPOINT_ENDPOINT = "https://brendanworks--porch-patrol-inference-dropped-object-endpoint.modal.run"
MOLMO2ER_V2_ENDPOINT = "https://brendanworks--molmo2-er-grasp-reasoning-v2-api.modal.run"

# ============================================================================
# VQA Questions (Q1-Q3, Q5-Q6, no Q4)
# ============================================================================

VQA_QUESTIONS = [
    {
        "name": "Q1: Scene Complexity",
        "prompt_template": SCENE_COMPLEXITY,
    },
    {
        "name": "Q2: Object Stability",
        "prompt_template": OBJECT_STABILITY,
    },
    {
        "name": "Q3: Obstacles",
        "prompt_template": OBSTACLES,
    },
    {
        "name": "Q5: Confidence",
        "prompt_template": CONFIDENCE,
    },
]

GO_NO_GO_QUESTION = {
    "name": "Q6: Go/No Go Decision",
    "prompt_template": GO_NO_GO,
}


# ============================================================================
# Helper Functions
# ============================================================================

def encode_image(image_path: str) -> str:
    """Encode image to base64."""
    with open(image_path, "rb") as f:
        return base64.b64encode(f.read()).decode()


def call_molmopoint(image_b64: str, object_type: str) -> tuple[bool, float, float, dict, int, int]:
    """Call MolmoPoint endpoint."""
    payload = {
        "image_b64": image_b64,
        "object_type": object_type,
    }

    try:
        response = requests.post(
            MOLMOPOINT_ENDPOINT,
            json=payload,
            timeout=60,
        )
        response.raise_for_status()
        data = response.json()

        points = data.get("points", [])
        img_width = data.get("image_width", 640)
        img_height = data.get("image_height", 480)

        if points and len(points) > 0:
            x = float(points[0][2])
            y = float(points[0][3])
            return True, x, y, data, img_width, img_height
        else:
            return False, None, None, data, img_width, img_height

    except Exception as e:
        return False, None, None, {"error": str(e)}, 0, 0


def calculate_approach_angle(grasp_x: float, grasp_y: float, image_width: int, image_height: int) -> float:
    """Calculate approach angle from image center to grasp point using deterministic atan2.

    Returns angle in degrees (0-359):
    - 0° = front (approaching from left, target to the right)
    - 90° = right side
    - 180° = back
    - 270° = left side
    """
    center_x = image_width / 2
    center_y = image_height / 2
    dx = grasp_x - center_x
    dy = grasp_y - center_y

    # atan2(dy, dx) returns angle in radians
    angle_rad = math.atan2(dy, dx)
    angle_deg = math.degrees(angle_rad)

    # Normalize to [0, 360)
    angle_deg = (angle_deg + 360) % 360

    return angle_deg


def post_vqa_question(image_base64: str, prompt: str, object_type: str) -> dict:
    """POST a VQA question to Molmo2-ER v2."""
    payload = {
        "image_base64": image_base64,
        "prompt": prompt,
        "object_type": object_type,
    }

    try:
        resp = requests.post(
            f"{MOLMO2ER_V2_ENDPOINT}/api/grasp-reason",
            json=payload,
            timeout=30,
        )
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        return {"error": str(e), "status": "error"}


def poll_vqa_job(job_id: str, max_wait: int = 300) -> dict:
    """Poll the job status endpoint until complete or timeout."""
    poll_url = f"{MOLMO2ER_V2_ENDPOINT}/api/grasp-reason/{job_id}"
    start = time.time()

    while time.time() - start < max_wait:
        try:
            resp = requests.get(poll_url, timeout=10)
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


def test_image(image_path: str, object_name: str, test_position: str) -> dict:
    """Test single image: MolmoPoint + Q1-Q3, Q5-Q6 + deterministic angle."""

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

    molmopoint_success, grasp_x, grasp_y, mp_data, img_width, img_height = call_molmopoint(image_b64, object_name)

    if not molmopoint_success:
        print(f"  ❌ NO GO -- object not found")
        return {
            "test_position": test_position,
            "image": image_path,
            "object_name": object_name,
            "molmopoint": {"success": False},
            "approach_angle": None,
            "vqa_results": [],
        }

    print(f"  ✅ MolmoPoint: ({grasp_x:.1f}, {grasp_y:.1f})")

    # ========================================================================
    # Stage 2: Deterministic Approach Angle
    # ========================================================================

    approach_angle = calculate_approach_angle(grasp_x, grasp_y, img_width, img_height)
    print(f"  ✅ Approach Angle (deterministic): {approach_angle:.1f}°")

    # ========================================================================
    # Stage 3: VQA Questions (Q1-Q3, Q5-Q6; skip Q4)
    # ========================================================================

    print(f"\n  [VQA] Submitting questions...")

    vqa_results = []
    jobs = []

    # Post all VQA questions
    for i, q in enumerate(VQA_QUESTIONS, 1):
        # Map to actual question numbers (Q1, Q2, Q3, Q5)
        q_num = i if i <= 3 else i + 1  # Skip Q4

        # Substitute coordinates into prompt
        prompt = q['prompt_template'].replace("[OBJECT]", object_name).replace("[X]", str(int(grasp_x))).replace("[Y]", str(int(grasp_y)))

        response = post_vqa_question(image_base64, prompt, object_name)

        if "error" in response or response.get("status") != "queued":
            print(f"    Q{q_num}: Post failed")
            continue

        job_id = response.get("job_id")
        print(f"    Q{q_num}: posted")
        jobs.append((q_num, q['name'], job_id))

    # Poll all jobs
    print(f"\n  [Polling] Waiting for responses...")

    for q_num, question_name, job_id in jobs:
        result = poll_vqa_job(job_id)

        vqa_results.append({
            "question_index": q_num,
            "question_name": question_name,
            "job_id": job_id,
            "raw_response": result,
        })

        if result.get("status") == "complete":
            latency = result.get("total_latency_seconds", "unknown")
            reasoning = result.get("result", {}).get("reasoning", "")
            preview = reasoning[:80].replace("\n", " ") if reasoning else "(empty)"
            print(f"    Q{q_num}: ✅ {preview}...")
        else:
            print(f"    Q{q_num}: ❌ {result.get('status')}")

    # ========================================================================
    # Stage 4: Go/No Go (Q6)
    # ========================================================================

    print(f"\n  [Q6] Go/No Go Decision...")

    go_no_go_prompt = GO_NO_GO_QUESTION["prompt_template"].replace("[OBJECT]", object_name).replace("[X]", str(int(grasp_x))).replace("[Y]", str(int(grasp_y)))

    go_response = post_vqa_question(image_base64, go_no_go_prompt, object_name)

    if "error" not in go_response and go_response.get("status") == "queued":
        go_job_id = go_response.get("job_id")
        go_result = poll_vqa_job(go_job_id)

        vqa_results.append({
            "question_index": 6,
            "question_name": GO_NO_GO_QUESTION["name"],
            "job_id": go_job_id,
            "raw_response": go_result,
        })

        if go_result.get("status") == "complete":
            go_reasoning = go_result.get("result", {}).get("reasoning", "")
            print(f"    Q6: ✅ {go_reasoning[:80].replace(chr(10), ' ')}...")

    return {
        "test_position": test_position,
        "image": image_path,
        "object_name": object_name,
        "molmopoint": {
            "success": True,
            "grasp_x": grasp_x,
            "grasp_y": grasp_y,
            "image_width": img_width,
            "image_height": img_height,
        },
        "approach_angle": {
            "degrees": approach_angle,
            "calculation": f"atan2({grasp_y:.1f} - {img_height/2:.1f}, {grasp_x:.1f} - {img_width/2:.1f})",
        },
        "vqa_results": vqa_results,
    }


def main():
    """Run RX position validation."""

    test_cases = [
        ("RXUpperLeft", "data/test_images/RXUpperLeft.jpeg", "prescription bottle"),
        ("RXLowerLeft", "data/test_images/RXLowerLeft.jpeg", "prescription bottle"),
        ("RXUpperCenter", "data/test_images/RXUpperCenter.jpeg", "prescription bottle"),
        ("RX_Right", "data/test_images/RX_Right.jpeg", "prescription bottle"),
        ("RXLowerCenter", "data/test_images/RXLowerCenter.jpeg", "prescription bottle"),
    ]

    print("\n" + "="*70)
    print("RX Positions: Deterministic Angle Validation Across 5 Positions")
    print("="*70)

    results = []
    for test_position, image_path, object_name in test_cases:
        result = test_image(image_path, object_name, test_position)
        if result:
            results.append(result)

    # Save results
    output_file = Path("v2_raw_responses_rx_positions.json")
    with open(output_file, "w") as f:
        json.dump(results, f, indent=2)

    print(f"\n" + "="*70)
    print(f"✅ Results saved to {output_file}")
    print(f"   Tested: {len(results)} positions")
    print(f"="*70 + "\n")


if __name__ == "__main__":
    main()
