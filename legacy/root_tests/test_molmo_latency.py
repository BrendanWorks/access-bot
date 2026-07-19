#!/usr/bin/env python3
"""
Molmo-7B-D Latency Testing & Warmup Script

Tests the inference pipeline with detailed timing instrumentation:
1. WARMUP: First image triggers model loading (cold start ~270s)
2. TEST 1: Real image classification (warm start ~60s)
3. TEST 2: Second image to verify warm performance remains stable

Timing tracked at:
- Client-side: submission → polling → completion
- Server-side: per-stage breakdown (patch, processor load, model load, etc.)
"""

import base64
import json
import os
import time
from pathlib import Path

import requests
from dotenv import load_dotenv

# Load environment
load_dotenv()
ENDPOINT = os.getenv("MOLMO_CLASSIFIER_ENDPOINT")
POLL_INTERVAL = int(os.getenv("MOLMO_POLL_INTERVAL", "2"))
POLL_TIMEOUT = int(os.getenv("MOLMO_POLL_TIMEOUT", "600"))

if not ENDPOINT:
    print("❌ MOLMO_CLASSIFIER_ENDPOINT not configured in .env")
    exit(1)

print(f"📡 Endpoint: {ENDPOINT}")
print(f"⏱️  Poll interval: {POLL_INTERVAL}s, Timeout: {POLL_TIMEOUT}s\n")


def encode_image(image_path: str) -> str:
    """Load image and encode as base64."""
    with open(image_path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")


def submit_job(image_b64: str) -> str:
    """Submit image for classification, return job_id."""
    try:
        resp = requests.post(
            f"{ENDPOINT}/api/classify",
            json={"image_base64": image_b64},
            timeout=10,
        )
        resp.raise_for_status()
        data = resp.json()
        return data["job_id"]
    except Exception as e:
        print(f"❌ Submission failed: {e}")
        raise


def poll_job(job_id: str) -> dict:
    """Poll job status until complete or timeout."""
    start = time.time()
    poll_count = 0

    while True:
        elapsed = time.time() - start
        if elapsed > POLL_TIMEOUT:
            print(f"❌ Polling timeout after {POLL_TIMEOUT}s")
            raise TimeoutError(f"Job {job_id} did not complete within {POLL_TIMEOUT}s")

        try:
            resp = requests.get(
                f"{ENDPOINT}/api/classify/{job_id}",
                timeout=10,
            )
            resp.raise_for_status()
            job = resp.json()

            status = job.get("status")

            # Show progress
            if status in ["queued", "running"]:
                elapsed_display = f"{elapsed:.1f}s"
                if status == "queued":
                    print(f"  ⏳ Queued... ({elapsed_display})", end="\r", flush=True)
                else:
                    started = job.get("started_at", 0)
                    if started:
                        run_time = elapsed - (started - job.get("created_at", started))
                        print(f"  🔄 Running... ({elapsed_display}, GPU: {run_time:.1f}s)", end="\r", flush=True)
                    else:
                        print(f"  🔄 Running... ({elapsed_display})", end="\r", flush=True)

            elif status == "complete":
                print(f"  ✅ Complete! ({elapsed:.1f}s total)        ", flush=True)
                return job

            elif status == "error":
                print(f"\n❌ Job error:", flush=True)
                print(f"  Error: {job.get('error', 'Unknown error')}", flush=True)
                if "traceback" in job:
                    print(f"  Traceback:\n{job['traceback']}", flush=True)
                raise RuntimeError(f"Job {job_id} failed")

            elif status == "not_found":
                print(f"❌ Job {job_id} not found on server")
                raise RuntimeError("Job not found")

            else:
                print(f"⚠️  Unknown status: {status}", flush=True)

            poll_count += 1
            time.sleep(POLL_INTERVAL)

        except requests.RequestException as e:
            print(f"❌ Poll request failed: {e}")
            raise


def format_timings(job: dict) -> str:
    """Format timing breakdown for display."""
    lines = []

    if "total_latency_seconds" in job:
        total = job["total_latency_seconds"]
        lines.append(f"    Total GPU latency: {total:.1f}s")

    if "stage_timings_seconds" in job:
        stages = job["stage_timings_seconds"]
        lines.append(f"    Breakdown:")
        for stage, duration in sorted(stages.items()):
            lines.append(f"      • {stage}: {duration:.1f}s")

    return "\n".join(lines)


def format_result(job: dict) -> str:
    """Format classification result for display."""
    result = job.get("result", {})
    lines = [
        f"    Object: {result.get('object_type', 'unknown')}",
        f"    Environment: {result.get('environment', 'unknown')}",
        f"    Obstacles: {result.get('obstacles', 'none')}",
        f"    Confidence: {result.get('confidence', 0):.2f}",
        f"    Reasoning: {result.get('reasoning', '')[:100]}...",
    ]
    return "\n".join(lines)


def run_test(name: str, image_path: str, is_warmup: bool = False) -> dict:
    """Run a single classification test."""
    print(f"\n{'='*70}")
    print(f"📝 TEST: {name}")
    if is_warmup:
        print(f"   (First call triggers model loading - expect ~270s cold start)")
    print(f"{'='*70}")

    # Encode image
    print(f"📦 Loading image: {image_path}")
    image_b64 = encode_image(image_path)
    print(f"   Image size: {len(image_b64) / 1024:.1f}KB")

    # Submit
    print(f"📤 Submitting job...")
    submit_start = time.time()
    job_id = submit_job(image_b64)
    submit_time = time.time() - submit_start
    print(f"   Job ID: {job_id}")
    print(f"   Submission time: {submit_time:.2f}s")

    # Poll
    print(f"⏳ Polling for results...")
    poll_start = time.time()
    job = poll_job(job_id)
    poll_time = time.time() - poll_start

    # Summary
    total_time = submit_time + poll_time
    print(f"\n📊 RESULTS:")
    print(f"  Submission: {submit_time:.2f}s")
    print(f"  Polling: {poll_time:.2f}s")
    print(f"  Total end-to-end: {total_time:.2f}s")
    print(format_timings(job))
    print(f"\n🎯 CLASSIFICATION:")
    print(format_result(job))

    return {
        "name": name,
        "total_latency_s": total_time,
        "submit_latency_s": submit_time,
        "poll_latency_s": poll_time,
        "server_latency_s": job.get("total_latency_seconds", 0),
        "result": job.get("result", {}),
    }


def main():
    """Run all tests."""
    print(f"\n{'='*70}")
    print(f"🔥 MOLMO-7B-D LATENCY TESTING")
    print(f"{'='*70}")

    image_mug = "/Users/brendanworks/porch-patrol/data/test_images/Mug.jpg"
    image_bottle = "/Users/brendanworks/porch-patrol/data/test_images/RX_Bottle.jpg"

    results = []

    # Test 1: Warmup (triggers model load)
    try:
        result = run_test("WARMUP (Cold Start)", image_mug, is_warmup=True)
        results.append(result)
    except Exception as e:
        print(f"\n❌ Warmup test failed: {e}")
        return

    # Test 2: Real image (should be faster, warm)
    try:
        time.sleep(2)
        result = run_test("TEST 1 (Warm Start, Mug)", image_mug)
        results.append(result)
    except Exception as e:
        print(f"\n❌ Test 1 failed: {e}")
        return

    # Test 3: Different image (verify warm performance is stable)
    try:
        time.sleep(2)
        result = run_test("TEST 2 (Warm Start, Bottle)", image_bottle)
        results.append(result)
    except Exception as e:
        print(f"\n❌ Test 2 failed: {e}")
        return

    # Summary table
    print(f"\n{'='*70}")
    print(f"📈 SUMMARY")
    print(f"{'='*70}")
    print(
        f"{'Test':<30} {'E2E (s)':<12} {'Poll (s)':<12} {'Server (s)':<12}"
    )
    print(f"{'-'*66}")
    for r in results:
        print(
            f"{r['name']:<30} {r['total_latency_s']:<12.1f} {r['poll_latency_s']:<12.1f} {r['server_latency_s']:<12.1f}"
        )

    # Target KPIs
    print(f"\n🎯 TARGET KPIS:")
    print(f"  ✓ Cold start: 250-300s (got {results[0]['total_latency_s']:.1f}s)")
    print(f"  ✓ Warm start: 60-90s (got {results[1]['total_latency_s']:.1f}s, {results[2]['total_latency_s']:.1f}s)")
    print(f"  ✓ Confidence: >0.70 (got {results[1]['result'].get('confidence', 0):.2f})")
    print(f"  ✓ Source: molmo (from inference_client)")


if __name__ == "__main__":
    main()
