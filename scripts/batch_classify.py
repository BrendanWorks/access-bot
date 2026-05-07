"""Batch-classify all images in data/test_images/ via the deployed Modal endpoint.

Useful for prompt iteration. Outputs a markdown table you can paste into a notebook.

    python scripts/batch_classify.py
"""

import base64
import os
import sys
from glob import glob

import requests


def main():
    endpoint = os.environ.get("PORCH_ENDPOINT_URL")
    if not endpoint:
        print("ERROR: set PORCH_ENDPOINT_URL.")
        sys.exit(1)

    images = sorted(glob("data/test_images/*.jpg") + glob("data/test_images/*.png"))
    if not images:
        print("No images found in data/test_images/")
        sys.exit(1)

    print(f"| Image | Classification | Confidence | Latency (ms) | Reasoning |")
    print(f"|-------|----------------|------------|--------------|-----------|")

    for path in images:
        with open(path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode("ascii")
        try:
            r = requests.post(endpoint, json={"image_b64": b64}, timeout=900)
            r.raise_for_status()
            d = r.json()
            name = os.path.basename(path)
            reasoning = d.get("reasoning", "").replace("|", "/").replace("\n", " ")
            print(
                f"| {name} | {d['classification']} | {d['confidence']} | "
                f"{d['latency_ms']} | {reasoning} |"
            )
        except Exception as e:
            print(f"| {os.path.basename(path)} | ERROR | - | - | {e} |")


if __name__ == "__main__":
    main()
