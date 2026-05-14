#!/usr/bin/env python3
"""Test script for dropped object detection endpoint.

Usage (local):
    python test_dropped_object.py path/to/image.jpg --local

Usage (deployed):
    export DROPPED_OBJECT_ENDPOINT=https://...modal.run
    python test_dropped_object.py path/to/image.jpg

Test at different distances, surfaces, and lighting:
    python test_dropped_object.py phone_2ft_carpet.jpg
    python test_dropped_object.py keys_5ft_hardwood.jpg
    python test_dropped_object.py glasses_under_table.jpg
"""

import base64
import json
import sys
import argparse
import os
from pathlib import Path

def test_locally(image_path: str):
    """Test using Modal local entrypoint."""
    import subprocess

    result = subprocess.run(
        [
            "modal",
            "run",
            "modal_app/inference.py::main",
            f"--image-path={image_path}",
            "--mode=dropped-object",
        ],
        capture_output=True,
        text=True,
    )

    if result.returncode != 0:
        print(f"Error: {result.stderr}")
        return None

    print(result.stdout)
    return result.stdout


def test_deployed(image_path: str, endpoint_url: str):
    """Test against deployed endpoint."""
    import requests

    with open(image_path, "rb") as f:
        image_b64 = base64.b64encode(f.read()).decode("ascii")

    payload = {"image_b64": image_b64}

    try:
        response = requests.post(endpoint_url, json=payload, timeout=60)
        response.raise_for_status()
        result = response.json()

        print("\n=== Dropped Object Detection Result ===")
        print(f"Object Type:    {result.get('object_type')}")
        print(f"Description:    {result.get('object_description')}")
        print(f"Location:       {result.get('location')}")
        print(f"Surface Type:   {result.get('surface_type')}")
        print(f"Obstacles:      {result.get('obstacles')}")
        print(f"Grasp Point:    {result.get('grasp_point')}")
        print(f"Confidence:     {result.get('confidence')}")
        print(f"Reasoning:      {result.get('reasoning')}")
        print(f"Latency:        {result.get('latency_ms')}ms")
        print(f"\nFull response:\n{json.dumps(result, indent=2)}")

        return result
    except requests.exceptions.RequestException as e:
        print(f"Error: {e}")
        return None


def main():
    parser = argparse.ArgumentParser(description="Test dropped object detection endpoint")
    parser.add_argument("image_path", help="Path to image file")
    parser.add_argument("--local", action="store_true", help="Test using local Modal entrypoint")
    parser.add_argument("--endpoint", help="Custom endpoint URL")

    args = parser.parse_args()

    if not Path(args.image_path).exists():
        print(f"Error: Image file not found: {args.image_path}")
        sys.exit(1)

    print(f"Testing: {args.image_path}")

    if args.local:
        test_locally(args.image_path)
    else:
        endpoint_url = args.endpoint or os.environ.get("DROPPED_OBJECT_ENDPOINT")
        if not endpoint_url:
            print("Error: No endpoint specified. Use --endpoint or set DROPPED_OBJECT_ENDPOINT env var")
            sys.exit(1)
        test_deployed(args.image_path, endpoint_url)


if __name__ == "__main__":
    main()
