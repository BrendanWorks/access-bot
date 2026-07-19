#!/usr/bin/env python3
"""Integration test for Molmo-7B-D classifier in AccessBot pipeline.

Tests the async polling pattern and confirms Molmo-7B-D classification works
end-to-end with the two-stage grasp planning pipeline.

Usage:
    python3 -m bot.test_molmo_integration path/to/image.jpg
    python3 -m bot.test_molmo_integration data/test_images/Mug.jpg --verbose
    python3 -m bot.test_molmo_integration data/test_images/Mug.jpg --molmo-only
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from dotenv import load_dotenv


def main():
    """Main entry point for Molmo integration testing."""
    # Load environment variables from .env file FIRST
    search_paths = [
        Path.cwd() / ".env",
        Path(__file__).parent.parent / ".env",
    ]
    for path in search_paths:
        if path.exists():
            load_dotenv(path, override=True)
            break

    from .config import CONFIG
    from .inference_client import DroppedObjectClient

    parser = argparse.ArgumentParser(
        description="Test Molmo-7B-D classifier integration",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Test full pipeline with Molmo classification (requires MOLMO_CLASSIFIER_ENDPOINT)
  python3 -m bot.test_molmo_integration data/test_images/Mug.jpg

  # Test just the Molmo classifier (no grasp planning)
  python3 -m bot.test_molmo_integration data/test_images/Mug.jpg --molmo-only

  # Verbose output with timing details
  python3 -m bot.test_molmo_integration -v data/test_images/Mug.jpg
        """,
    )
    parser.add_argument(
        "image",
        nargs="?",
        help="Path to JPEG image to classify",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Print detailed debug output",
    )
    parser.add_argument(
        "--molmo-only",
        action="store_true",
        help="Test only Molmo classifier (skip grasp planning stage)",
    )

    args = parser.parse_args()

    if not args.image:
        parser.print_help()
        print("\nError: Image path required")
        return 1

    return test_molmo_integration(
        image_path=args.image,
        verbose=args.verbose,
        molmo_only=args.molmo_only,
    )


def test_molmo_integration(
    image_path: str,
    verbose: bool = False,
    molmo_only: bool = False,
) -> int:
    """Run Molmo integration test.

    Args:
        image_path: Path to JPEG image file
        verbose: Print detailed debug info
        molmo_only: Test only Molmo classifier (skip Stage 2)

    Returns:
        0 on success, 1 on failure
    """
    from pathlib import Path

    search_paths = [
        Path.cwd() / ".env",
        Path(__file__).parent.parent / ".env",
    ]
    env_file = None
    for path in search_paths:
        if path.exists():
            env_file = path
            break

    if env_file:
        load_dotenv(env_file, override=True)
    else:
        load_dotenv(override=True)

    from .config import CONFIG
    from .inference_client import DroppedObjectClient

    image_file = Path(image_path)

    # Verify image exists
    if not image_file.exists():
        print(f"❌ Image not found: {image_path}")
        return 1

    if not image_file.is_file():
        print(f"❌ Not a file: {image_path}")
        return 1

    # Load image
    print(f"📷 Loading image: {image_file.name}")
    try:
        jpeg_bytes = image_file.read_bytes()
        size_mb = len(jpeg_bytes) / (1024 * 1024)
        print(f"   Size: {size_mb:.2f} MB")
    except Exception as e:
        print(f"❌ Failed to load image: {e}")
        return 1

    # Check config
    if not CONFIG.molmo_classifier_endpoint_url:
        print("\n❌ MOLMO_CLASSIFIER_ENDPOINT not configured")
        print("   Set via environment variable or .env file")
        print("   Example: MOLMO_CLASSIFIER_ENDPOINT=https://...")
        return 1

    # Initialize client
    print("\n🤖 Initializing inference client...")
    try:
        if verbose:
            print(f"   ANTHROPIC_API_KEY: {CONFIG.anthropic_api_key[:20]}...")
            print(f"   Molmo endpoint: {CONFIG.molmo_classifier_endpoint_url}")
            if not molmo_only:
                print(f"   Modal endpoint: {CONFIG.dropped_object_endpoint_url}")
            print(f"   Poll timeout: {CONFIG.molmo_poll_timeout_sec}s")
            print(f"   Poll interval: {CONFIG.molmo_poll_interval_sec}s")

        client = DroppedObjectClient()
        print("   ✓ Client initialized")

    except RuntimeError as e:
        print(f"❌ Client initialization failed: {e}")
        return 1

    # Run inference
    print("\n🚀 Running Molmo-7B-D classification...")
    if molmo_only:
        print("   (Stage 1 only: Molmo-7B-D classifier)")
    else:
        print("   Stage 1: Molmo-7B-D classification")
        print("   Stage 2: Molmo2-ER grasp planning")

    try:
        start_time = time.time()

        if molmo_only:
            # Test just the Molmo classifier
            result = client.classify_and_grasp(jpeg_bytes, use_molmo_classifier=True)
        else:
            # Full pipeline with Molmo
            result = client.classify_and_grasp(jpeg_bytes, use_molmo_classifier=True)

        elapsed = time.time() - start_time
        print(f"   ✓ Complete in {elapsed:.1f}s ({result.latency_ms}ms total)")

    except ValueError as e:
        print(f"❌ Invalid input: {e}")
        return 1
    except RuntimeError as e:
        print(f"❌ Inference failed: {e}")
        if verbose:
            import traceback

            traceback.print_exc()
        return 1

    # Display results
    print("\n📊 Results:")
    print(f"   Object Type:   {result.object_type}")
    print(f"   Confidence:    {result.confidence:.2f}")
    if not molmo_only:
        print(f"   Location:      {result.location}")
        print(f"   Surface:       {result.surface_type}")
        print(f"   Obstacles:     {result.obstacles}")
        print(f"   Grasp Point:   {result.grasp_point}")
        print(f"   Approach:      {result.approach_angle}")
    print(f"   Reasoning:     {result.reasoning[:120]}...")

    if verbose:
        print("\n📋 Full result (JSON):")
        result_dict = {
            "object_type": result.object_type,
            "confidence": result.confidence,
            "location": result.location,
            "surface_type": result.surface_type,
            "obstacles": result.obstacles,
            "grasp_point": result.grasp_point,
            "approach_angle": result.approach_angle,
            "reasoning": result.reasoning,
            "latency_ms": result.latency_ms,
        }
        print(json.dumps(result_dict, indent=2))

    print("\n✅ Molmo-7B-D integration test successful!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
