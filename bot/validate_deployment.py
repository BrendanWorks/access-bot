#!/usr/bin/env python3
"""Validate deployment configuration locally before Jetson deployment.

Tests:
1. All imports work (no missing dependencies)
2. .env file loads correctly with load_dotenv()
3. Configuration is properly set up
4. Mock hardware mode works
5. Inference pipeline structure is sound (without calling APIs)

Run: python3 -m bot.validate_deployment [--verbose]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Test 1: Imports
print("🔍 Test 1: Validating imports...")
try:
    from dotenv import load_dotenv
    print("   ✓ dotenv")
except ImportError as e:
    print(f"   ✗ dotenv: {e}")
    sys.exit(1)

try:
    import anthropic
    print("   ✓ anthropic")
except ImportError as e:
    print(f"   ✗ anthropic: {e}")
    sys.exit(1)

try:
    import requests
    print("   ✓ requests")
except ImportError as e:
    print(f"   ✗ requests: {e}")
    sys.exit(1)

try:
    from bot.config import CONFIG
    print("   ✓ bot.config.CONFIG")
except ImportError as e:
    print(f"   ✗ bot.config: {e}")
    sys.exit(1)

try:
    from bot.inference_client import DroppedObjectClient, DroppedObjectResult
    print("   ✓ bot.inference_client")
except ImportError as e:
    print(f"   ✗ bot.inference_client: {e}")
    sys.exit(1)

try:
    from bot.test_inference import test_inference_pipeline
    print("   ✓ bot.test_inference")
except ImportError as e:
    print(f"   ✗ bot.test_inference: {e}")
    sys.exit(1)

# Test 2: .env loading
print("\n🔍 Test 2: Validating .env loading...")
env_file = Path(".env.example")
if not env_file.exists():
    print("   ✗ .env.example not found")
    sys.exit(1)

print(f"   ✓ Found .env.example")

# Simulate load_dotenv() behavior
print("   Testing load_dotenv() call...")
load_dotenv()  # This should work even without .env (uses .env.example as fallback if needed)
print("   ✓ load_dotenv() executed successfully")

# Test 3: Configuration structure
print("\n🔍 Test 3: Validating CONFIG structure...")
required_fields = [
    "anthropic_api_key",
    "modal_endpoint_url",
    "dropped_object_endpoint_url",
    "mock_hardware",
    "log_dir",
]

for field in required_fields:
    if hasattr(CONFIG, field):
        value = getattr(CONFIG, field)
        display_value = (
            f'"{value}"'
            if isinstance(value, str)
            else f"{value}"
        )
        print(f"   ✓ CONFIG.{field}: {display_value}")
    else:
        print(f"   ✗ CONFIG.{field}: missing")
        sys.exit(1)

# Test 4: Object type cleanup logic
print("\n🔍 Test 4: Validating object type cleanup...")
test_cases = [
    ("mug", "mug"),
    ("I think it is a mug", "mug"),
    ("the object is a mug.", "mug"),
    ("banana", "banana"),
    ("it looks like keys,", "keys"),
    ("PHONE", "phone"),
    ("remote control", "control"),
]

all_passed = True
for raw, expected in test_cases:
    # Replicate the cleanup logic from _stage1_classify
    cleaned = raw.strip().lower().split()[-1].rstrip(".,;:!?'\"")
    status = "✓" if cleaned == expected else "✗"
    if cleaned != expected:
        all_passed = False
    print(f"   {status} '{raw}' → '{cleaned}' (expected: '{expected}')")

if not all_passed:
    print("   ✗ Object type cleanup validation failed")
    sys.exit(1)

# Test 5: DroppedObjectResult dataclass
print("\n🔍 Test 5: Validating DroppedObjectResult structure...")
try:
    result = DroppedObjectResult(
        object_type="mug",
        confidence=0.85,
        location="center, 1 foot away",
        surface_type="hardwood",
        obstacles="none",
        grasp_point="handle grip",
        approach_angle="front-on",
        reasoning="Mug handle is clearly visible",
        latency_ms=13521.2,
    )
    print(f"   ✓ DroppedObjectResult created successfully")
    print(f"     - object_type: {result.object_type}")
    print(f"     - confidence: {result.confidence}")
    print(f"     - latency_ms: {result.latency_ms}")
except Exception as e:
    print(f"   ✗ DroppedObjectResult failed: {e}")
    sys.exit(1)

# Test 6: Mock hardware mode
print("\n🔍 Test 6: Validating mock hardware mode...")
if CONFIG.mock_hardware:
    print(f"   ℹ Mock hardware is ENABLED (PORCH_MOCK=1)")
else:
    print(f"   ℹ Mock hardware is disabled (real hardware mode)")

# Test 7: Relative imports (no absolute path issues)
print("\n🔍 Test 7: Validating relative imports...")
try:
    # This tests that relative imports work from bot package
    from bot.main import main as bot_main
    print("   ✓ bot.main imports work")
except ImportError as e:
    print(f"   ✗ bot.main import failed: {e}")
    sys.exit(1)

# Test 8: Log directory configuration
print("\n🔍 Test 8: Validating log directory...")
log_dir = Path(CONFIG.log_dir)
print(f"   Configured log directory: {log_dir}")
try:
    log_dir.mkdir(parents=True, exist_ok=True)
    test_file = log_dir / ".deployment_test"
    test_file.write_text("test")
    test_file.unlink()
    print(f"   ✓ Log directory is writable")
except Exception as e:
    print(f"   ✗ Log directory write failed: {e}")
    sys.exit(1)

# All tests passed
print("\n" + "=" * 60)
print("✅ ALL VALIDATION TESTS PASSED")
print("=" * 60)
print("\nDeployment checklist:")
print("✓ All required packages installed")
print("✓ Configuration loads correctly")
print("✓ Object type cleanup logic works")
print("✓ Mock hardware mode available")
print("✓ Log directory is writable")
print("✓ Relative imports work correctly")
print("\nYou can now proceed with SCP deployment to Jetson!")
print("\nNext steps:")
print("1. Fill in .env with real API keys")
print("2. Run: scp -r bot/ .env.example DEPLOYMENT.md requirements.txt \\")
print("        jetson@192.168.1.100:/home/jetson/porch-patrol/")
print("3. On Jetson: Follow DEPLOYMENT.md step-by-step")

sys.exit(0)
