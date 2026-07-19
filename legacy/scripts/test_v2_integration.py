#!/usr/bin/env python3
"""
End-to-end integration test: MolmoPoint → Molmo2-ER v2 (v2 with structured prompts)

Chains two endpoints:
1. MolmoPoint: Extract real pixel coordinates (x, y) for target object
2. Molmo2-ER v2: Answer 5 VQA questions + Go/No Go, with coordinates grounded in prompts

If MolmoPoint finds no object, gate and skip ER questions.

Prompts from modal_app/prompts.py with [X] and [Y] coordinate substitution.

Usage:
    python3 scripts/test_v2_integration.py

Output: v2_raw_responses_integration_v2.json
"""

import sys
import time
import base64
import json
import requests
from pathlib import Path

# Import structured prompts from modal_app
sys.path.insert(0, str(Path(__file__).parent.parent))
from modal_app.prompts import (
    SCENE_COMPLEXITY,
    OBJECT_STABILITY,
    OBSTACLES,
    APPROACH_ANGLE,
    CONFIDENCE,
    GO_NO_GO,
)

# ============================================================================
# Endpoints
# ============================================================================

MOLMOPOINT_ENDPOINT = "https://brendanworks--porch-patrol-inference-dropped-object-endpoint.modal.run"
MOLMO2ER_V2_ENDPOINT = "https://brendanworks--molmo2-er-grasp-reasoning-v2-api.modal.run"

# ============================================================================
# VQA Questions (from modal_app/prompts.py with coordinate placeholders)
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
        "name": "Q4: Approach Angle",
        "prompt_template": APPROACH_ANGLE,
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


def call_molmopoint(image_b64: str, object_type: str) -> tuple[bool, float, float, str]:
    """
    Call MolmoPoint endpoint.

    Returns:
        (success: bool, x: float, y: float, raw_response: str)

    If success is False, x and y are None and raw_response contains error details.
    """
    payload = {
        "image_b64": image_b64,
        "object_type": object_type,
    }

    try:
        print(f"  [MolmoPoint] Calling endpoint...", flush=True)
        response = requests.post(
            MOLMOPOINT_ENDPOINT,
            json=payload,
            timeout=60,
        )
        response.raise_for_status()
        data = response.json()

        print(f"  [MolmoPoint] Response keys: {list(data.keys())}", flush=True)

        # Extract coordinates from points
        points = data.get("points", [])
        if points and len(points) > 0:
            # points format: [[object_id, image_num, x, y], ...]
            x = float(points[0][2])
            y = float(points[0][3])
            print(f"  [MolmoPoint] ✅ Found object at ({x}, {y})", flush=True)
            return True, x, y, json.dumps(data)
        else:
            print(f"  [MolmoPoint] ❌ No points found", flush=True)
            return False, None, None, json.dumps(data)

    except Exception as e:
        print(f"  [MolmoPoint] ❌ Error: {e}", flush=True)
        return False, None, None, str(e)


def post_vqa_question(image_base64: str, prompt: str, object_type: str) -> dict:
    """
    POST a VQA question to Molmo2-ER v2.
    Returns response with job_id and status.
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
            timeout=30,
        )
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        return {"error": str(e), "status": "error"}


def poll_vqa_job(job_id: str, max_wait: int = 300) -> dict:
    """
    Poll the job status endpoint until complete or timeout.
    Returns the final response.
    """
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

    return {"error": "Timeout waiting for job", "status": "timeout"}


def save_results(test_case: str, object_name: str, image_path: str, molmopoint_result: dict, vqa_results: list, filename: str = "v2_raw_responses_integration_v2.json") -> None:
    """Save results to specified JSON file."""
    log_file = Path(filename)

    entry = {
        "test_case": test_case,
        "image": image_path,
        "object_name": object_name,
        "timestamp": time.time(),
        "molmopoint": molmopoint_result,
        "vqa_results": vqa_results,
    }

    try:
        if log_file.exists():
            with open(log_file, "r") as f:
                data = json.load(f)
        else:
            data = []
        data.append(entry)
        with open(log_file, "w") as f:
            json.dump(data, f, indent=2)
        print(f"  Saved results to {log_file}", flush=True)
    except Exception as e:
        print(f"  Warning: Could not save results: {e}")


# ============================================================================
# Main Test Function
# ============================================================================

def test_image(image_path: str, object_name: str, test_case: str) -> None:
    """Test single image: MolmoPoint → Molmo2-ER v2 pipeline."""

    # Verify image exists
    path_obj = Path(image_path)
    if not path_obj.exists():
        print(f"ERROR: Image not found: {image_path}")
        return

    print(f"\n{'='*70}")
    print(f"Test Case: {test_case}")
    print(f"Image: {image_path}")
    print(f"Object: {object_name}")
    print(f"{'='*70}\n")

    # Encode image once
    image_b64 = encode_image(image_path)
    image_base64 = image_b64  # For v2 endpoint which uses image_base64 field name
    print(f"Image encoded ({len(image_b64)} bytes)\n")

    # ========================================================================
    # Stage 1: MolmoPoint
    # ========================================================================

    print(f"[STAGE 1] MolmoPoint: Locate object")
    molmopoint_success, grasp_x, grasp_y, molmopoint_raw = call_molmopoint(image_b64, object_name)

    molmopoint_result = {
        "success": molmopoint_success,
        "grasp_x": grasp_x,
        "grasp_y": grasp_y,
        "raw_response": molmopoint_raw,
    }

    if not molmopoint_success:
        print(f"\n❌ NO GO -- MolmoPoint found no object")
        print(f"Skipping Molmo2-ER v2 questions.\n")
        save_results(test_case, object_name, image_path, molmopoint_result, [])
        return

    print(f"\n✅ MolmoPoint success: ({grasp_x}, {grasp_y})")

    # ========================================================================
    # Stage 2: Molmo2-ER v2 with coordinate grounding
    # ========================================================================

    print(f"\n[STAGE 2] Molmo2-ER v2: Answer VQA questions with coordinate grounding\n")

    vqa_results = []
    jobs = []

    # Post all 5 VQA questions
    for i, q in enumerate(VQA_QUESTIONS, 1):
        # Substitute [OBJECT], [X], [Y] in the prompt template
        prompt = q['prompt_template'].replace("[OBJECT]", object_name).replace("[X]", str(int(grasp_x))).replace("[Y]", str(int(grasp_y)))

        print(f"[{i}/5] Posting {q['name']}...", end=" ", flush=True)

        response = post_vqa_question(image_base64, prompt, object_name)

        if "error" in response:
            print(f"FAILED: {response['error']}")
            continue

        if response.get("status") == "queued":
            job_id = response.get("job_id")
            print(f"queued (job_id: {job_id})")
            jobs.append((i, q["name"], job_id))
        else:
            print(f"ERROR: {response}")

    # Poll all jobs
    print(f"\n{'Polling results...':^70}\n")

    for idx, question_name, job_id in jobs:
        print(f"[{idx}] {question_name} [job: {job_id}]")

        result = poll_vqa_job(job_id)

        vqa_results.append({
            "question_index": idx,
            "question_name": question_name,
            "job_id": job_id,
            "raw_response": result,
        })

        if result.get("status") == "complete":
            latency = result.get("total_latency_seconds", "unknown")
            print(f"    Status: ✅ COMPLETE ({latency}s)")

            reasoning = result.get("result", {}).get("reasoning", "")
            if reasoning:
                preview = reasoning[:150].replace("\n", " ")
                if len(reasoning) > 150:
                    preview += "..."
                print(f"    Response: {preview}")
            else:
                print(f"    Response: (empty)")

        elif result.get("status") == "error":
            print(f"    Status: ❌ ERROR")
            print(f"    Message: {result.get('error', 'unknown')}")

        elif result.get("status") == "timeout":
            print(f"    Status: ⏱️  TIMEOUT")

        else:
            print(f"    Status: ❓ {result.get('status', 'unknown')}")

        print()

    # ========================================================================
    # Stage 3: Go/No Go Decision
    # ========================================================================

    print(f"[Q6] Posting {GO_NO_GO_QUESTION['name']}...", end=" ", flush=True)

    go_no_go_prompt = GO_NO_GO_QUESTION["prompt_template"].replace("[OBJECT]", object_name).replace("[X]", str(int(grasp_x))).replace("[Y]", str(int(grasp_y)))

    go_response = post_vqa_question(image_base64, go_no_go_prompt, object_name)

    if "error" not in go_response and go_response.get("status") == "queued":
        go_job_id = go_response.get("job_id")
        print(f"queued (job_id: {go_job_id})")

        go_result = poll_vqa_job(go_job_id)

        vqa_results.append({
            "question_index": 6,
            "question_name": GO_NO_GO_QUESTION["name"],
            "job_id": go_job_id,
            "raw_response": go_result,
        })

        if go_result.get("status") == "complete":
            latency = go_result.get("total_latency_seconds", "unknown")
            print(f"    Status: ✅ COMPLETE ({latency}s)")

            go_reasoning = go_result.get("result", {}).get("reasoning", "")
            print(f"    Response: {go_reasoning[:150]}")
        else:
            print(f"    Status: ❌ {go_result.get('status', 'ERROR')}")
        print()

    # Save results
    save_results(test_case, object_name, image_path, molmopoint_result, vqa_results)


# ============================================================================
# Main
# ============================================================================

def main():
    """Run integration tests on three images."""
    test_cases = [
        ("iPhoneTable", "data/test_images/iPhoneTable.jpg", "phone", "Test 1: iPhone on table (should succeed)"),
        ("Prescription_spilled", "data/test_images/Prescription_spilled.jpg", "prescription bottle", "Test 2: Spilled pills (should succeed)"),
        ("Kitchen_No_Object", "data/test_images/Kitchen_No_Object.jpg", "phone", "Test 3: Kitchen with NO phone (should gate at MolmoPoint)"),
    ]

    for test_name, image_path, object_name, description in test_cases:
        print(f"\n\n{'#'*70}")
        print(f"# {description}")
        print(f"{'#'*70}")
        test_image(image_path, object_name, test_name)

    print(f"\n\n{'='*70}")
    print(f"All tests complete. Results saved to v2_raw_responses_integration.json")
    print(f"{'='*70}\n")


if __name__ == "__main__":
    main()
