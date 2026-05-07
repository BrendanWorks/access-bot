"""Test the deployed Modal endpoint with a local image.

Usage:
    python scripts/test_inference.py data/test_images/example.jpg
"""

import base64
import json
import os
import sys

import requests


def main():
    if len(sys.argv) < 2:
        print("Usage: python scripts/test_inference.py <image_path>")
        sys.exit(1)

    image_path = sys.argv[1]
    endpoint_url = os.environ.get("PORCH_ENDPOINT_URL")

    if not endpoint_url:
        print("ERROR: set PORCH_ENDPOINT_URL to the URL printed by `modal deploy`.")
        sys.exit(1)

    with open(image_path, "rb") as f:
        image_b64 = base64.b64encode(f.read()).decode("ascii")

    print(f"POSTing {image_path} to {endpoint_url}...")
    print("(First call after deploy may take 3-10 min for cold start + model download.)")
    response = requests.post(endpoint_url, json={"image_b64": image_b64}, timeout=900)
    response.raise_for_status()
    result = response.json()

    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
