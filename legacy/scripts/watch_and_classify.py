"""Watch data/test_images/ for new images, classify them via Modal, maintain a running results file.

Usage:
    # Continuous watch mode (polls every 30s)
    python scripts/watch_and_classify.py

    # One-shot: process new files and exit
    python scripts/watch_and_classify.py --once

    # Force re-process everything
    python scripts/watch_and_classify.py --reprocess-all

Outputs:
    data/processed.json       — { filename: result_dict } cache to avoid re-classifying
    data/results_running.md   — current markdown table of all results
"""

from __future__ import annotations

import argparse
import base64
import csv
import json
import os
import sys
import time
from datetime import datetime
from glob import glob
from pathlib import Path

import requests

WATCH_DIR = "data/test_images"
PROCESSED_FILE = "data/processed.json"
RESULTS_FILE = "data/results_running.md"
LABELS_FILE = "data/labels.csv"
POLL_INTERVAL_SEC = 30
REQUEST_TIMEOUT_SEC = 900  # 15 min — covers cold-start
EXTENSIONS = (".jpg", ".jpeg", ".png")


def load_processed() -> dict:
    if not os.path.exists(PROCESSED_FILE):
        return {}
    with open(PROCESSED_FILE) as f:
        return json.load(f)


def save_processed(processed: dict):
    os.makedirs(os.path.dirname(PROCESSED_FILE), exist_ok=True)
    with open(PROCESSED_FILE, "w") as f:
        json.dump(processed, f, indent=2)


def load_labels() -> dict[str, dict]:
    """Returns {filename: {ground_truth, is_staged, notes}}."""
    if not os.path.exists(LABELS_FILE):
        return {}
    out = {}
    with open(LABELS_FILE) as f:
        reader = csv.DictReader(f)
        for row in reader:
            out[row["filename"]] = row
    return out


def find_images() -> list[str]:
    paths = []
    for ext in EXTENSIONS:
        paths.extend(glob(os.path.join(WATCH_DIR, f"*{ext}")))
        paths.extend(glob(os.path.join(WATCH_DIR, f"*{ext.upper()}")))
    return sorted(set(paths))


def classify(endpoint: str, image_path: str) -> dict:
    with open(image_path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("ascii")
    response = requests.post(
        endpoint, json={"image_b64": b64}, timeout=REQUEST_TIMEOUT_SEC
    )
    response.raise_for_status()
    return response.json()


def write_results_md(processed: dict, labels: dict):
    """Render a current markdown report from the processed cache + labels."""
    rows = []
    for filename in sorted(processed):
        result = processed[filename]
        label = labels.get(filename, {})
        gt = label.get("ground_truth", "—")
        staged = label.get("is_staged", "")
        match = ""
        if gt and gt != "—" and gt != "UNKNOWN":
            match = "✅" if result["classification"] == gt else "❌"
        reasoning = (result.get("reasoning") or "").replace("|", "/").replace("\n", " ")
        rows.append(
            f"| {filename} | {result['classification']} | {result['confidence']} "
            f"| {gt} | {match} | {staged} | {result['latency_ms']} | {reasoning} |"
        )

    # Tally accuracy excluding unknown / staged-only entries
    correct = 0
    evaluated = 0
    for filename, result in processed.items():
        gt = labels.get(filename, {}).get("ground_truth", "")
        if gt and gt not in ("", "—", "UNKNOWN"):
            evaluated += 1
            if result["classification"] == gt:
                correct += 1
    accuracy_line = (
        f"**Accuracy: {correct}/{evaluated} = {100 * correct / evaluated:.1f}%**"
        if evaluated
        else "**Accuracy: no labeled images yet**"
    )

    body = [
        "# Porch Patrol — Running Results",
        "",
        f"_Last updated: {datetime.now():%Y-%m-%d %H:%M:%S}_",
        "",
        accuracy_line,
        "",
        "| Image | Predicted | Confidence | Ground Truth | Match | Staged | Latency (ms) | Reasoning |",
        "|-------|-----------|------------|--------------|-------|--------|--------------|-----------|",
        *rows,
        "",
        f"_Total images processed: {len(processed)}_",
    ]
    with open(RESULTS_FILE, "w") as f:
        f.write("\n".join(body) + "\n")


def process_new_images(endpoint: str, processed: dict, labels: dict) -> int:
    images = find_images()
    new = [p for p in images if os.path.basename(p) not in processed]
    if not new:
        return 0

    print(f"\n[{datetime.now():%H:%M:%S}] Found {len(new)} new image(s).")
    for path in new:
        name = os.path.basename(path)
        print(f"  → {name} ... ", end="", flush=True)
        try:
            result = classify(endpoint, path)
            processed[name] = result
            print(
                f"{result['classification']} ({result['confidence']}) "
                f"[{result['latency_ms']}ms]"
            )
        except Exception as e:
            print(f"ERROR: {e}")
            continue
        save_processed(processed)
        write_results_md(processed, labels)
    return len(new)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true", help="Process new files and exit")
    parser.add_argument(
        "--reprocess-all",
        action="store_true",
        help="Clear cache and reclassify everything",
    )
    parser.add_argument(
        "--interval",
        type=int,
        default=POLL_INTERVAL_SEC,
        help=f"Polling interval in seconds (default {POLL_INTERVAL_SEC})",
    )
    args = parser.parse_args()

    endpoint = os.environ.get("PORCH_ENDPOINT_URL")
    if not endpoint:
        print("ERROR: set PORCH_ENDPOINT_URL.", file=sys.stderr)
        sys.exit(1)

    if args.reprocess_all and os.path.exists(PROCESSED_FILE):
        print(f"Clearing {PROCESSED_FILE}")
        os.remove(PROCESSED_FILE)

    processed = load_processed()
    labels = load_labels()
    print(f"Loaded {len(processed)} previously processed image(s).")
    print(f"Loaded {len(labels)} labels from {LABELS_FILE}.")
    print(f"Endpoint: {endpoint}")
    print(f"Watching: {WATCH_DIR}/")

    if args.once:
        n = process_new_images(endpoint, processed, labels)
        print(f"\nProcessed {n} new image(s). See {RESULTS_FILE}.")
        return

    print(f"Polling every {args.interval}s. Press Ctrl+C to stop.\n")
    try:
        while True:
            n = process_new_images(endpoint, processed, labels)
            if n == 0:
                print(f"[{datetime.now():%H:%M:%S}] No new images.", end="\r")
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print("\n\nStopping watcher.")
        print(f"Total processed: {len(processed)}")
        print(f"See {RESULTS_FILE}")


if __name__ == "__main__":
    main()
