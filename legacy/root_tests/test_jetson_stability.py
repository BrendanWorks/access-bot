#!/usr/bin/env python3
"""Quick stability test for Jetson inference pipeline"""
import requests
import time
import json
from datetime import datetime

JETSON_IP = "<jetson-ip>"
API_BASE = f"http://{JETSON_IP}:5000"

def test_api():
    """Run quick inference tests"""
    print(f"\n{'='*60}")
    print(f"Porch Patrol Jetson Stability Test")
    print(f"Start time: {datetime.now().isoformat()}")
    print(f"{'='*60}\n")
    
    # Test /api/state first (fast, no inference)
    print("1. Testing /api/state endpoint...")
    try:
        resp = requests.get(f"{API_BASE}/api/state", timeout=5)
        if resp.status_code == 200:
            state = resp.json()
            print(f"   ✅ /api/state responded in {resp.elapsed.total_seconds():.2f}s")
            print(f"      Object type: {state.get('inference', {}).get('object_type', 'N/A')}")
            print(f"      Status: {state.get('inference', {}).get('status', 'N/A')}")
        else:
            print(f"   ❌ /api/state returned {resp.status_code}")
    except Exception as e:
        print(f"   ❌ /api/state error: {e}")
        return False
    
    # Test /api/infer (inference takes time)
    print("\n2. Testing /api/infer endpoint...")
    try:
        start = time.time()
        resp = requests.get(f"{API_BASE}/api/infer", timeout=120)
        elapsed = time.time() - start
        
        if resp.status_code == 200:
            data = resp.json()
            print(f"   ✅ /api/infer succeeded in {elapsed:.2f}s")
            print(f"      Object: {data.get('object_type')} (confidence: {data.get('confidence')})")
            print(f"      Distance: {data.get('approach_distance_cm')}cm")
            print(f"      Surface: {data.get('surface_type')}")
            print(f"      RGB frame size: {data.get('rgb_frame_shape')}")
            return True
        else:
            print(f"   ❌ /api/infer returned {resp.status_code}")
            print(f"      {resp.text[:200]}")
            return False
    except Exception as e:
        print(f"   ❌ /api/infer error: {e}")
        return False

if __name__ == "__main__":
    try:
        success = test_api()
        print(f"\n{'='*60}")
        if success:
            print("✅ SYSTEM OPERATIONAL - All endpoints responding correctly")
        else:
            print("❌ SYSTEM ISSUE - Some endpoints not responding")
        print(f"End time: {datetime.now().isoformat()}")
        print(f"{'='*60}\n")
    except KeyboardInterrupt:
        print("\n\nTest interrupted by user")
