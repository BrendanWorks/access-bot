"""Dual-frame inference client that handles both RGB and depth streams.

This module extends the inference pipeline to work with concurrent RGB+depth capture:
- Fetches both streams from Flask /capture endpoint
- Decodes RGB frame back to numpy array (BGR format)
- Stores depth frame locally for Phase 2 integration
- Maintains backward compatibility with single-image inference

Usage:
    client = DualFrameInferenceClient('http://localhost:5000')
    rgb_array, depth_array, result = client.inference_with_depth(
        force_molmo=True
    )
    print(f"RGB shape: {rgb_array.shape}")
    print(f"Depth shape: {depth_array.shape}")
    print(f"Object: {result.object_type}")
"""

import base64
import io
import time
from pathlib import Path
from typing import Optional, Tuple

import cv2
import numpy as np
import requests

from .inference_client import DroppedObjectClient, DroppedObjectResult


class DualFrameInferenceClient:
    """Inference client for concurrent RGB+depth capture from Flask app."""

    def __init__(
        self,
        flask_url: str = "http://localhost:5000",
        anthropic_api_key: Optional[str] = None,
        modal_endpoint: Optional[str] = None,
        modal_timeout_sec: float = 60.0,
        molmo_classifier_endpoint: Optional[str] = None,
        use_apriltags: bool = True,
    ):
        """Initialize dual-frame inference client.

        Args:
            flask_url: URL of Flask app (default: http://localhost:5000)
            anthropic_api_key: Claude API key (passed to DroppedObjectClient)
            modal_endpoint: Modal endpoint URL (passed to DroppedObjectClient)
            modal_timeout_sec: Timeout for Modal requests (default: 60s)
            molmo_classifier_endpoint: Molmo classifier endpoint
            use_apriltags: Enable AprilTag detection

        Raises:
            RuntimeError: If Flask app is unreachable or inference client init fails
        """
        self.flask_url = flask_url.rstrip("/")
        self.capture_endpoint = f"{self.flask_url}/api/capture"

        # Initialize underlying inference client
        self.inference_client = DroppedObjectClient(
            anthropic_api_key=anthropic_api_key,
            modal_endpoint=modal_endpoint,
            modal_timeout_sec=modal_timeout_sec,
            molmo_classifier_endpoint=molmo_classifier_endpoint,
            use_apriltags=use_apriltags,
        )

        # Verify Flask app is reachable
        try:
            response = requests.get(f"{self.flask_url}/", timeout=2)
            if response.status_code != 200:
                raise RuntimeError(f"Flask app returned status {response.status_code}")
        except requests.exceptions.RequestException as e:
            raise RuntimeError(f"Cannot reach Flask app at {self.flask_url}: {e}")

        # Storage for latest frames
        self.latest_rgb_frame = None
        self.latest_depth_frame = None
        self.latest_capture_time = None

    def _decode_hex_frame(self, hex_str: str, dtype=np.uint8) -> Optional[np.ndarray]:
        """Decode hex-encoded frame data back to numpy array.

        Args:
            hex_str: Hex-encoded frame data
            dtype: numpy data type (uint8 for RGB, uint16 for depth)

        Returns:
            numpy array or None if decode fails
        """
        try:
            if not hex_str:
                return None

            # Convert hex string to bytes
            frame_bytes = bytes.fromhex(hex_str)

            # Convert bytes to numpy array
            frame_array = np.frombuffer(frame_bytes, dtype=dtype)
            return frame_array
        except Exception as e:
            print(f"[dual_frame] Error decoding frame: {e}")
            return None

    def fetch_frames(
        self, timeout: float = 5.0
    ) -> Tuple[Optional[np.ndarray], Optional[np.ndarray], Optional[dict]]:
        """Fetch both RGB and depth frames from Flask /capture endpoint.

        Args:
            timeout: Request timeout in seconds

        Returns:
            Tuple of (rgb_frame, depth_frame, metadata):
            - rgb_frame: numpy array (BGR, uint8, shape HxWx3) or None
            - depth_frame: numpy array (uint16, shape HxW) or None
            - metadata: dict with timestamp and frame counts or None

        Raises:
            requests.RequestException: If Flask request fails
            ValueError: If response format is invalid
        """
        try:
            response = requests.get(self.capture_endpoint, timeout=timeout)
            response.raise_for_status()
        except requests.exceptions.RequestException as e:
            raise requests.RequestException(f"Failed to fetch frames from {self.capture_endpoint}: {e}")

        try:
            data = response.json()
        except ValueError as e:
            raise ValueError(f"Invalid JSON response from /capture endpoint: {e}")

        # Validate response structure
        if "color_frame" not in data:
            raise ValueError("Response missing 'color_frame' field")

        # Decode RGB frame
        rgb_frame = None
        rgb_shape = None
        if data.get("color_frame"):
            rgb_hex = data["color_frame"].get("data")
            rgb_shape_list = data["color_frame"].get("shape")

            if rgb_hex and rgb_shape_list:
                rgb_array = self._decode_hex_frame(rgb_hex, dtype=np.uint8)

                if rgb_array is not None and len(rgb_shape_list) >= 2:
                    try:
                        rgb_shape = tuple(rgb_shape_list)
                        rgb_frame = rgb_array.reshape(rgb_shape)
                    except ValueError as e:
                        print(f"[dual_frame] Error reshaping RGB frame to {rgb_shape}: {e}")

        # Decode depth frame (if available)
        depth_frame = None
        depth_shape = None
        if data.get("depth_frame"):
            depth_hex = data["depth_frame"].get("data")
            depth_shape_list = data["depth_frame"].get("shape")

            if depth_hex and depth_shape_list:
                depth_array = self._decode_hex_frame(depth_hex, dtype=np.uint16)

                if depth_array is not None and len(depth_shape_list) >= 2:
                    try:
                        depth_shape = tuple(depth_shape_list)
                        depth_frame = depth_array.reshape(depth_shape)
                    except ValueError as e:
                        print(f"[dual_frame] Error reshaping depth frame to {depth_shape}: {e}")

        # Store frames locally
        self.latest_rgb_frame = rgb_frame
        self.latest_depth_frame = depth_frame
        self.latest_capture_time = time.time()

        # Build metadata
        metadata = {
            "rgb_shape": rgb_shape,
            "depth_shape": depth_shape,
            "rgb_timestamp": data.get("rgb_timestamp"),
            "depth_timestamp": data.get("depth_timestamp"),
            "capture_time": self.latest_capture_time,
        }

        return rgb_frame, depth_frame, metadata

    def inference_with_depth(
        self,
        use_molmo: bool = True,
        use_claude_fallback: bool = True,
        save_frames: bool = False,
        output_dir: Optional[str] = None,
    ) -> Tuple[Optional[np.ndarray], Optional[np.ndarray], DroppedObjectResult]:
        """Run inference on current RGB frame (depth stored for Phase 2).

        Fetches both RGB and depth frames from Flask app, converts RGB to JPEG,
        and runs inference pipeline. Depth frame is stored locally but not yet
        passed to inference (reserved for Phase 2).

        Args:
            use_molmo: Use Molmo-7B-D classifier (default: True)
            use_claude_fallback: Fall back to Claude if Molmo fails (default: True)
            save_frames: Save RGB and depth frames to disk (default: False)
            output_dir: Directory to save frames (default: current directory)

        Returns:
            Tuple of (rgb_frame, depth_frame, inference_result):
            - rgb_frame: numpy array (BGR, uint8) or None
            - depth_frame: numpy array (uint16) or None
            - inference_result: DroppedObjectResult from Modal inference

        Raises:
            RuntimeError: If fetch_frames or inference fails
        """
        output_dir = output_dir or "."
        output_path = Path(output_dir)

        # Fetch both frames from Flask app
        try:
            rgb_frame, depth_frame, metadata = self.fetch_frames()
        except Exception as e:
            raise RuntimeError(f"Failed to fetch frames from Flask app: {e}")

        if rgb_frame is None:
            raise RuntimeError("No RGB frame available from Flask app")

        print(f"[dual_frame] Fetched frames:")
        print(f"  RGB shape: {rgb_frame.shape}, dtype: {rgb_frame.dtype}")
        if depth_frame is not None:
            print(f"  Depth shape: {depth_frame.shape}, dtype: {depth_frame.dtype}")
        else:
            print(f"  Depth: Not available")

        # Save frames if requested
        if save_frames:
            try:
                # Save RGB frame as JPEG
                rgb_filename = output_path / f"rgb_{int(self.latest_capture_time * 1000)}.jpg"
                cv2.imwrite(str(rgb_filename), rgb_frame)
                print(f"[dual_frame] Saved RGB frame to {rgb_filename}")

                # Save depth frame as numpy file
                if depth_frame is not None:
                    depth_filename = output_path / f"depth_{int(self.latest_capture_time * 1000)}.npy"
                    np.save(str(depth_filename), depth_frame)
                    print(f"[dual_frame] Saved depth frame to {depth_filename}")
            except Exception as e:
                print(f"[dual_frame] Error saving frames: {e}")

        # Convert RGB frame to JPEG for Modal inference
        try:
            _, jpeg_bytes = cv2.imencode(".jpg", rgb_frame, [cv2.IMWRITE_JPEG_QUALITY, 90])
            jpeg_data = jpeg_bytes.tobytes()
        except Exception as e:
            raise RuntimeError(f"Failed to encode RGB frame to JPEG: {e}")

        # Run inference on RGB frame via Modal
        try:
            result = self.inference_client.classify_and_grasp(
                jpeg_bytes=jpeg_data,
                use_molmo_classifier=use_molmo,
                use_claude_fallback=use_claude_fallback,
            )
            return rgb_frame, depth_frame, result
        except Exception as e:
            raise RuntimeError(f"Inference pipeline failed: {e}")


def test_dual_frame_capture(
    flask_url: str = "http://localhost:5000",
    num_captures: int = 3,
    save_output: bool = False,
):
    """Test dual-frame capture and verify shapes are correctly retrieved.

    Args:
        flask_url: Flask app URL
        num_captures: Number of frames to capture
        save_output: Save frames to disk

    Returns:
        List of (rgb_shape, depth_shape) tuples for captured frames
    """
    print("=" * 70)
    print(f"Testing Dual-Frame Inference Client")
    print(f"Flask URL: {flask_url}")
    print("=" * 70)

    try:
        client = DualFrameInferenceClient(flask_url)
        print("✓ DualFrameInferenceClient initialized")
    except Exception as e:
        print(f"✗ Failed to initialize client: {e}")
        return []

    results = []

    for i in range(num_captures):
        print(f"\n[Frame {i+1}/{num_captures}] Fetching frames...")

        try:
            rgb_frame, depth_frame, metadata = client.fetch_frames()

            rgb_shape = rgb_frame.shape if rgb_frame is not None else None
            depth_shape = depth_frame.shape if depth_frame is not None else None

            print(f"  RGB: {rgb_shape}, dtype={rgb_frame.dtype if rgb_frame is not None else 'N/A'}")
            print(f"  Depth: {depth_shape}, dtype={depth_frame.dtype if depth_frame is not None else 'N/A'}")

            if metadata:
                print(f"  RGB timestamp: {metadata.get('rgb_timestamp'):.3f}")
                print(f"  Depth timestamp: {metadata.get('depth_timestamp'):.3f}")
                if metadata.get("depth_timestamp") and metadata.get("rgb_timestamp"):
                    gap_ms = (metadata["depth_timestamp"] - metadata["rgb_timestamp"]) * 1000
                    print(f"  Sync gap: {gap_ms:.2f}ms")

            results.append((rgb_shape, depth_shape))

        except Exception as e:
            print(f"  ✗ Error fetching frame: {e}")
            continue

        # Small delay between captures
        if i < num_captures - 1:
            time.sleep(0.5)

    # Summary
    print("\n" + "=" * 70)
    print("Capture Summary:")
    print("=" * 70)

    for i, (rgb_shape, depth_shape) in enumerate(results, 1):
        print(f"Frame {i}: RGB {rgb_shape} | Depth {depth_shape}")

    if results:
        # Check consistency
        rgb_shapes = [r[0] for r in results if r[0]]
        depth_shapes = [r[1] for r in results if r[1]]

        if len(set(str(s) for s in rgb_shapes)) == 1:
            print(f"\n✓ RGB shapes consistent: {rgb_shapes[0]}")
        else:
            print(f"\n⚠️  RGB shapes inconsistent: {set(rgb_shapes)}")

        if depth_shapes and len(set(str(s) for s in depth_shapes)) == 1:
            print(f"✓ Depth shapes consistent: {depth_shapes[0]}")
        elif depth_shapes:
            print(f"⚠️  Depth shapes inconsistent: {set(depth_shapes)}")
        else:
            print("⚠️  No depth frames captured")

    print("=" * 70)
    return results


if __name__ == "__main__":
    # Test the dual-frame client
    import sys

    flask_url = "http://localhost:5000" if len(sys.argv) < 2 else sys.argv[1]
    test_dual_frame_capture(flask_url, num_captures=3, save_output=False)
