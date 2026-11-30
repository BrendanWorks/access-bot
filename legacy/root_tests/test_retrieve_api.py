#!/usr/bin/env python3
"""Test the /api/retrieve endpoint for targeted object retrieval."""

import requests
import json
import sys
import time
from datetime import datetime
from urllib.parse import quote

JETSON_IP = "<jetson-ip>"
API_BASE = f"http://{JETSON_IP}:5000"

def test_retrieve(target_name: str):
    """Test targeted object retrieval."""
    print(f"\n{'='*70}")
    print(f"Targeted Object Retrieval Test: '{target_name}'")
    print(f"Start time: {datetime.now().isoformat()}")
    print(f"{'='*70}\n")

    url = f"{API_BASE}/api/retrieve?target={quote(target_name)}"
    print(f"🔍 Calling: {url}\n")

    try:
        start = time.time()
        response = requests.get(url, timeout=120)
        elapsed = time.time() - start

        print(f"Response time: {elapsed:.2f}s")
        print(f"Status code: {response.status_code}\n")

        if response.status_code == 200:
            data = response.json()
            print("✅ SUCCESS - Object found!\n")
            print(json.dumps(data, indent=2))

            # Validate response structure
            required_fields = ["object_type", "confidence", "distance_cm",
                             "approach_angle_deg", "grasp_point", "bounding_box"]
            missing = [f for f in required_fields if f not in data]
            if missing:
                print(f"\n⚠️  Missing fields: {missing}")
            else:
                print(f"\n✅ All required fields present")

            return True
        else:
            print(f"❌ Request failed with status {response.status_code}\n")
            print(response.text)
            return False

    except requests.Timeout:
        print(f"❌ Request timed out after {elapsed:.2f}s")
        return False
    except requests.ConnectionError as e:
        print(f"❌ Connection error: {e}")
        return False
    except Exception as e:
        print(f"❌ Error: {e}")
        return False


def main():
    """Run retrieval tests."""
    # Test with different target objects
    targets = [
        "prescription bottle",
        "remote control",
        "cell phone",
        "mug",
    ]

    if len(sys.argv) > 1:
        targets = sys.argv[1:]

    results = {}
    for target in targets:
        success = test_retrieve(target)
        results[target] = "✅" if success else "❌"
        time.sleep(1)  # Brief pause between tests

    print(f"\n{'='*70}")
    print("Summary:")
    print(f"{'='*70}")
    for target, status in results.items():
        print(f"{status} {target}")

    return all(v == "✅" for v in results.values())


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
