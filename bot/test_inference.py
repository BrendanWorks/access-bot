#!/usr/bin/env python3
"""Standalone test of two-stage inference pipeline.

Tests the DroppedObjectClient without requiring full bot hardware setup.
Useful for local development, CI/CD, and pre-deployment validation.

Usage:
    python3 -m bot.test_inference path/to/image.jpg
    python3 -m bot.test_inference data/test_images/Mug.jpg
    PORCH_MOCK=1 python3 -m bot.test_inference data/test_images/Mug.jpg
    python3 -m bot.test_inference --help
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from dotenv import load_dotenv


def main():
    """Main entry point for inference testing."""
    # Load environment variables from .env file FIRST, before importing modules
    # Search from: current directory, then project root (parent of bot/)
    search_paths = [
        Path.cwd() / ".env",
        Path(__file__).parent.parent / ".env",  # project root
    ]
    for path in search_paths:
        if path.exists():
            load_dotenv(path, override=True)
            break

    # Now import modules that depend on environment variables
    from .config import CONFIG
    from .inference_client import DroppedObjectClient

    parser = argparse.ArgumentParser(
        description="Test two-stage inference pipeline (Claude + Molmo2-ER)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Test with real APIs (requires .env with ANTHROPIC_API_KEY)
  python3 -m bot.test_inference data/test_images/Mug.jpg

  # Test with mock hardware (no API keys needed)
  PORCH_MOCK=1 python3 -m bot.test_inference data/test_images/Mug.jpg

  # Verbose output
  python3 -m bot.test_inference -v data/test_images/Mug.jpg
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
        "--mock",
        action="store_true",
        help="Force mock mode (ignores real API keys)",
    )

    args = parser.parse_args()

    # Show help if no image provided
    if not args.image:
        parser.print_help()
        print("\nError: Image path required")
        return 1

    # Test the pipeline
    return test_inference_pipeline(
        image_path=args.image,
        verbose=args.verbose,
        mock=args.mock,
    )


def test_inference_pipeline(
    image_path: str,
    verbose: bool = False,
    mock: bool = False,
) -> int:
    """Run inference pipeline test.

    Args:
        image_path: Path to JPEG image file
        verbose: Print detailed debug info
        mock: Force mock mode

    Returns:
        0 on success, 1 on failure
    """
    # Load environment variables from .env file
    # Search from: current directory, then project root (parent of bot/)
    from pathlib import Path
    search_paths = [
        Path.cwd() / ".env",
        Path(__file__).parent.parent / ".env",  # project root
    ]
    env_file = None
    for path in search_paths:
        if path.exists():
            env_file = path
            break

    if env_file:
        load_dotenv(env_file, override=True)
    else:
        load_dotenv(override=True)  # Fallback: let load_dotenv search automatically

    # Now import modules that depend on environment variables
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
        print(f"   Size: {len(jpeg_bytes) / 1024:.1f} KB")
    except Exception as e:
        print(f"❌ Failed to load image: {e}")
        return 1

    # Initialize client
    print("\n🤖 Initializing inference client...")
    try:
        if verbose:
            print(f"   ANTHROPIC_API_KEY: {CONFIG.anthropic_api_key[:20]}...")
            print(f"   Modal endpoint: {CONFIG.dropped_object_endpoint_url}")

        client = DroppedObjectClient()
        print("   ✓ Client initialized")

        if verbose:
            print(f"   Claude client: {client.anthropic_client}")
            print(f"   Modal endpoint: {client.modal_endpoint}")
            print(f"   Timeout: {client.modal_timeout_sec}s")

    except RuntimeError as e:
        print(f"❌ Client initialization failed: {e}")
        print("\nMake sure to set environment variables:")
        print("  export ANTHROPIC_API_KEY=sk-ant-...")
        print("  export DROPPED_OBJECT_ENDPOINT=https://...")
        print("\nOr use mock mode:")
        print("  PORCH_MOCK=1 python3 -m bot.test_inference image.jpg")
        return 1

    # Run inference
    print("\n🚀 Running two-stage pipeline...")
    print("   Stage 1: Claude vision classification (2-3s)")
    print("   Stage 2: Molmo2-ER grasp planning (10-11s)")
    try:
        result = client.classify_and_grasp(jpeg_bytes)
        print(f"   ✓ Complete in {result.latency_ms}ms")

    except ValueError as e:
        print(f"❌ Invalid input: {e}")
        return 1
    except RuntimeError as e:
        print(f"❌ Inference failed: {e}")
        return 1

    # Display results
    print("\n📊 Results:")
    print(f"   Object Type:   {result.object_type}")
    print(f"   Confidence:    {result.confidence:.2f}")
    print(f"   Location:      {result.location}")
    print(f"   Surface:       {result.surface_type}")
    print(f"   Obstacles:     {result.obstacles}")
    print(f"   Grasp Point:   {result.grasp_point}")
    print(f"   Approach:      {result.approach_angle}")
    print(f"   Reasoning:     {result.reasoning[:100]}...")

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

    print("\n✅ Inference pipeline test successful!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
