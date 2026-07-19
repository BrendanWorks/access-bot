#!/usr/bin/env python3
"""
Test script for Molmo2-ER v2 VQA endpoint.
Fires all 5 questions against the endpoint and evaluates prompt quality.

Usage:
  python3 scripts/test_v2_prompts.py <image_path> <object_name>

Examples:
  python3 scripts/test_v2_prompts.py data/test_images/RX_Bottle.jpg "prescription bottle"
  python3 scripts/test_v2_prompts.py static/ComplexScene.jpg "socks"
"""

import sys
import time
import base64
import json
import requests
from pathlib import Path


# v2 Endpoint URL
ENDPOINT_URL = "https://brendanworks--molmo2-er-grasp-reasoning-v2-api.modal.run"
POST_URL = f"{ENDPOINT_URL}/api/grasp-reason"


# Confidence gate question (runs first)
CONFIDENCE_QUESTION = {
    "name": "Confidence Check",
    "prompt": "Look at this image. Is the target object clearly visible and identifiable? Respond with one of: Very High, High, Medium, Low, or Very Low. Then explain in 1-2 sentences why."
}

# The five VQA questions (with refined Q2 from handoff)
QUESTIONS = [
    {
        "name": "Q1: Surface & Stability",
        "prompt": "What surface is the object sitting on? Is it stable enough to be picked up without rolling or sliding?"
    },
    {
        "name": "Q2: Obstacles in Path",
        "prompt": "Are there any obstacles on the floor directly between the camera and the object, within 1 meter? Only consider objects on the floor in the immediate foreground. Ignore furniture or objects in the background or to the sides."
    },
    {
        "name": "Q3: Approach Angle",
        "prompt": "What is the safest approach angle for a robot to grasp this object? Should it approach from the front (0 degrees), side (90 degrees), back (180 degrees), or another angle?"
    },
    {
        "name": "Q4: Grasp Points",
        "prompt": "Where are the best locations to grasp this object? Describe 2-3 specific grasp points and why they would work well."
    },
    {
        "name": "Q5: Risk Assessment",
        "prompt": "What are the main risks or challenges when picking up this object? Consider tipping, fragility, weight distribution, or slipperiness."
    },
]

# Go/No Go decision question (runs last)
GO_NO_GO_QUESTION = {
    "name": "Q6: Go/No Go Decision",
    "prompt": "The target object is [OBJECT]. Based on what you can see in this image, should a robot attempt to retrieve this object? Consider whether the object is visible, accessible, and safe to grasp. Respond with Go or No Go, followed by one sentence explaining your reasoning."
}


def encode_image(image_path: str) -> str:
    """Encode image to base64."""
    with open(image_path, "rb") as f:
        return base64.b64encode(f.read()).decode()


def post_question(image_base64: str, prompt: str, object_type: str) -> dict:
    """
    POST a VQA question to the endpoint.
    Returns response with job_id and status.
    """
    payload = {
        "image_base64": image_base64,
        "prompt": prompt,
        "object_type": object_type,
    }

    try:
        resp = requests.post(POST_URL, json=payload, timeout=30)
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        return {"error": str(e), "status": "error"}


def poll_job(job_id: str, max_wait: int = 300) -> dict:
    """
    Poll the job status endpoint until complete or timeout.
    Returns the final response.
    """
    poll_url = f"{ENDPOINT_URL}/api/grasp-reason/{job_id}"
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

            # Still queued or processing
            time.sleep(1)
        except Exception as e:
            return {"error": str(e), "status": "error"}

    return {"error": "Timeout waiting for job", "status": "timeout"}


def save_raw_response(image_path: str, object_name: str, all_results: list, filename: str = "v2_raw_responses.json") -> None:
    """Append raw API responses to a log file."""
    log_file = Path(filename)

    entry = {
        "image": image_path,
        "object_name": object_name,
        "timestamp": time.time(),
        "results": all_results
    }

    # Append to file
    try:
        if log_file.exists():
            with open(log_file, "r") as f:
                data = json.load(f)
        else:
            data = []
        data.append(entry)
        with open(log_file, "w") as f:
            json.dump(data, f, indent=2)
    except Exception as e:
        print(f"Warning: Could not save raw responses: {e}")


def check_confidence(confidence_response: str) -> tuple[bool, str]:
    """
    Check if confidence level is acceptable.
    Returns (should_proceed, confidence_level)
    Extracts the confidence word from the response.
    """
    response_lower = confidence_response.lower()

    # Look for confidence keywords at the start of the response
    confidence_keywords = ["very low", "low", "medium", "high", "very high"]

    detected_level = None
    for keyword in confidence_keywords:
        if response_lower.startswith(keyword):
            detected_level = keyword
            break

    # If not found at start, search in first 50 chars
    if not detected_level:
        first_part = response_lower[:100]
        for keyword in confidence_keywords:
            if keyword in first_part:
                detected_level = keyword
                break

    if not detected_level:
        detected_level = "unknown"

    # Only reject on "low" or "very low"
    should_proceed = detected_level not in ["low", "very low"]

    return should_proceed, detected_level


def test_image(image_path: str, object_name: str, batch_filename: str = "v2_raw_responses_batch2.json") -> None:
    """Test all 6 questions on a single image, with confidence gating."""

    # Verify image exists
    path_obj = Path(image_path)
    if not path_obj.exists():
        print(f"ERROR: Image not found: {image_path}")
        return

    print(f"\n{'='*70}")
    print(f"Testing: {image_path}")
    print(f"Object: {object_name}")
    print(f"{'='*70}\n")

    # Encode once
    image_base64 = encode_image(image_path)
    print(f"Image encoded ({len(image_base64)} bytes)")

    all_results = []

    # ---- STEP 1: Confidence Check (runs first) ----
    print(f"\n[CONFIDENCE] Posting Confidence Check...", end=" ", flush=True)
    conf_response = post_question(image_base64, CONFIDENCE_QUESTION["prompt"], object_name)

    if "error" in conf_response:
        print(f"FAILED: {conf_response['error']}")
        return

    conf_job_id = conf_response.get("job_id")
    print(f"queued (job_id: {conf_job_id})")

    print(f"[CONFIDENCE] Polling...", end=" ", flush=True)
    conf_result = poll_job(conf_job_id)

    conf_reasoning = conf_result.get("result", {}).get("reasoning", "")
    print(f"COMPLETE")
    print(f"    Response: {conf_reasoning[:150]}")

    all_results.append({
        "question_index": 0,
        "question_name": CONFIDENCE_QUESTION["name"],
        "job_id": conf_job_id,
        "raw_response": conf_result
    })

    # Check confidence level
    should_proceed, conf_level = check_confidence(conf_reasoning)

    if not should_proceed:
        print(f"\n❌ NO GO -- low confidence ({conf_level})")
        print(f"Reason: {conf_reasoning}")
        print(f"Skipping remaining questions.\n")
        # Save just the confidence result
        save_raw_response(image_path, object_name, all_results, batch_filename)
        return

    print(f"✅ Confidence acceptable ({conf_level}) - proceeding with grasp analysis\n")

    # ---- STEP 2: Run the 5 grasp questions ----
    jobs = []
    for i, q in enumerate(QUESTIONS, 1):
        print(f"[{i}/5] Posting {q['name']}...", end=" ", flush=True)

        response = post_question(image_base64, q["prompt"], object_name)

        if "error" in response:
            print(f"FAILED: {response['error']}")
            continue

        if response.get("status") == "queued":
            job_id = response.get("job_id")
            print(f"queued (job_id: {job_id})")
            jobs.append((i, q["name"], job_id))
        else:
            print(f"ERROR: {response}")

    # Poll all 5 questions
    print(f"\n{'Polling results...':^70}\n")

    for idx, question_name, job_id in jobs:
        print(f"[{idx}] {question_name}", end="", flush=True)
        print(f" [job: {job_id}]")

        result = poll_job(job_id)
        all_results.append({
            "question_index": idx,
            "question_name": question_name,
            "job_id": job_id,
            "raw_response": result
        })

        if result.get("status") == "complete":
            latency = result.get("total_latency_seconds", "unknown")
            print(f"    Status: ✅ COMPLETE ({latency}s)")

            reasoning = result.get("result", {}).get("reasoning", "")
            if reasoning:
                preview = reasoning[:200].replace("\n", " ")
                if len(reasoning) > 200:
                    preview += "..."
                print(f"    Response: {preview}")
            else:
                print(f"    Response: (empty)")

            timings = result.get("stage_timings_seconds", {})
            if timings:
                print(f"    Timings: decode={timings.get('decode_image', '?')}s, "
                      f"prepare={timings.get('prepare_inputs', '?')}s, "
                      f"inference={timings.get('inference', '?')}s")

        elif result.get("status") == "error":
            print(f"    Status: ❌ ERROR")
            print(f"    Message: {result.get('error', 'unknown')}")

        elif result.get("status") == "timeout":
            print(f"    Status: ⏱️  TIMEOUT")

        else:
            print(f"    Status: ❓ {result.get('status', 'unknown')}")

        print()

    # ---- STEP 3: Go/No Go Decision ----
    go_no_go_prompt = GO_NO_GO_QUESTION["prompt"].replace("[OBJECT]", object_name)

    print(f"[Q6] Posting {GO_NO_GO_QUESTION['name']}...", end=" ", flush=True)
    go_response = post_question(image_base64, go_no_go_prompt, object_name)

    if "error" not in go_response and go_response.get("status") == "queued":
        go_job_id = go_response.get("job_id")
        print(f"queued (job_id: {go_job_id})")

        go_result = poll_job(go_job_id)
        all_results.append({
            "question_index": 6,
            "question_name": GO_NO_GO_QUESTION["name"],
            "job_id": go_job_id,
            "raw_response": go_result
        })

        if go_result.get("status") == "complete":
            latency = go_result.get("total_latency_seconds", "unknown")
            print(f"    Status: ✅ COMPLETE ({latency}s)")

            go_reasoning = go_result.get("result", {}).get("reasoning", "")
            print(f"    Response: {go_reasoning[:200]}")
        else:
            print(f"    Status: ❌ {go_result.get('status', 'ERROR')}")
        print()

    # Save all results
    save_raw_response(image_path, object_name, all_results, batch_filename)


def main():
    if len(sys.argv) < 3:
        print("Usage: python3 scripts/test_v2_prompts.py <image_path> <object_name> [batch_filename]")
        print("\nExample:")
        print('  python3 scripts/test_v2_prompts.py data/test_images/RX_Bottle.jpg "prescription bottle"')
        print('  python3 scripts/test_v2_prompts.py data/test_images/iPhoneTable.jpg "phone" v2_raw_responses_batch2.json')
        sys.exit(1)

    image_path = sys.argv[1]
    object_name = sys.argv[2]
    batch_filename = sys.argv[3] if len(sys.argv) > 3 else "v2_raw_responses_batch2.json"

    test_image(image_path, object_name, batch_filename)


if __name__ == "__main__":
    main()
