#!/usr/bin/env python3
"""
Test script for CSV logging endpoint

Usage:
    python3 test_csv_logging.py

Or send manual requests:
    curl -X POST http://localhost:5000/api/log-result \
         -H "Content-Type: application/json" \
         -d '{
            "filename": "test.jpg",
            "object_type": "mug",
            "confidence": 0.85,
            "grasp_point": "handle",
            "approach_angle": "45°",
            "location": "center of image",
            "success_notes": "Good lighting"
         }'
"""

import requests
import json
from pathlib import Path

# Flask server URL
BASE_URL = "http://localhost:5000"
LOG_ENDPOINT = f"{BASE_URL}/api/log-result"
RESULTS_CSV = Path.home() / "porch-patrol" / "results" / "demo_results.csv"

# Test data
test_cases = [
    {
        "filename": "test_mug_001.jpg",
        "object_type": "mug",
        "confidence": 0.92,
        "grasp_point": "handle",
        "approach_angle": "45°",
        "location": "center of image, approximately 1 foot from camera",
        "success": True,
        "success_notes": "Clear object, good lighting"
    },
    {
        "filename": "test_box_002.jpg",
        "object_type": "box",
        "confidence": 0.78,
        "grasp_point": "top edge",
        "approach_angle": "90°",
        "location": "right side of frame, 18 inches away",
        "success": True,
        "success_notes": "Slight shadows but detectable"
    },
    {
        "filename": "test_ambiguous_003.jpg",
        "object_type": "unknown",
        "confidence": 0.45,
        "grasp_point": "N/A",
        "approach_angle": "N/A",
        "location": "background clutter",
        "success": False,
        "success_notes": "Low confidence, cluttered background"
    },
]

def test_logging():
    """Test the CSV logging endpoint"""
    print("=" * 70)
    print("Testing CSV Logging Endpoint")
    print("=" * 70)
    print()

    if not RESULTS_CSV.exists():
        print(f"⚠️  Results CSV not found at {RESULTS_CSV}")
        print("Make sure Flask server is running first")
        return False

    print(f"✓ Results CSV exists: {RESULTS_CSV}")
    print()

    success_count = 0

    for i, test_data in enumerate(test_cases, 1):
        print(f"Test {i}: {test_data['object_type']} ({test_data['confidence']:.0%})")

        try:
            response = requests.post(
                LOG_ENDPOINT,
                json=test_data,
                timeout=5
            )

            if response.status_code in [200, 201]:
                result = response.json()
                print(f"  ✓ Success: {result.get('message', 'Logged')}")
                success_count += 1
            else:
                print(f"  ❌ Failed: {response.status_code}")
                print(f"     {response.text}")

        except requests.exceptions.ConnectionError:
            print(f"  ❌ Connection failed - Flask server not running?")
            return False
        except Exception as e:
            print(f"  ❌ Error: {e}")

        print()

    # Display CSV contents
    print("=" * 70)
    print("CSV Contents:")
    print("=" * 70)

    if RESULTS_CSV.exists():
        with open(RESULTS_CSV, 'r') as f:
            for line_num, line in enumerate(f, 1):
                if line_num == 1:
                    print(f"Headers: {line.strip()}")
                    print("-" * 70)
                else:
                    print(f"Row {line_num-1}: {line.strip()}")

    print()
    print("=" * 70)
    print(f"Results: {success_count}/{len(test_cases)} logged successfully")
    print(f"CSV: {RESULTS_CSV}")
    print("=" * 70)

    return success_count == len(test_cases)

if __name__ == "__main__":
    success = test_logging()
    exit(0 if success else 1)
