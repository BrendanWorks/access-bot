"""Two-stage inference pipeline: Claude vision + Molmo2-ER grasp planning.

This client orchestrates:
1. Stage 1: Claude Opus 4.1 - fast, accurate object classification (2-3s)
2. Stage 2: Molmo2-ER-4B on Modal - detailed spatial reasoning (10-11s)

Total latency: ~13.5s per image (acceptable for demo)

Usage:
    client = DroppedObjectClient()
    result = client.classify_and_grasp(jpeg_bytes)
    print(f"Object: {result.object_type}, Grasp: {result.grasp_point}")
"""

from __future__ import annotations

import base64
import time
from dataclasses import dataclass

import anthropic
import requests

from .config import CONFIG


@dataclass
class DroppedObjectResult:
    """Result from two-stage classification + grasp planning pipeline."""

    object_type: str
    """Identified household object (e.g., 'mug', 'phone', 'keys')."""

    confidence: float
    """Confidence score 0.0-1.0 from Molmo2-ER."""

    location: str
    """Position of object (e.g., 'center, 1 foot from camera')."""

    surface_type: str
    """Surface material (e.g., 'tile', 'hardwood')."""

    obstacles: str
    """Any obstacles blocking access."""

    grasp_point: str
    """Recommended gripper approach (e.g., 'handle grip')."""

    approach_angle: str
    """Direction to approach from (e.g., 'front-on, slightly angled')."""

    reasoning: str
    """Why this grasp strategy was chosen."""

    latency_ms: float
    """Total round-trip time (Stage 1 + Stage 2) in milliseconds."""


class DroppedObjectClient:
    """Synchronous two-stage vision pipeline client.

    Stage 1 (Claude): Identifies object type from image.
    Stage 2 (Modal): Plans optimal grasp strategy for that object type.
    """

    def __init__(
        self,
        anthropic_api_key: str | None = None,
        modal_endpoint: str | None = None,
        modal_timeout_sec: float = 60.0,
    ):
        """Initialize two-stage pipeline client.

        Args:
            anthropic_api_key: Claude API key (defaults to env var ANTHROPIC_API_KEY)
            modal_endpoint: Modal dropped-object endpoint URL
            modal_timeout_sec: Timeout for Modal requests (default: 900s)

        Raises:
            RuntimeError: If required environment variables are not set.
        """
        # Initialize Claude client
        api_key = anthropic_api_key or CONFIG.anthropic_api_key
        if not api_key:
            raise RuntimeError(
                "ANTHROPIC_API_KEY not set. Set via environment variable or constructor."
            )
        self.anthropic_client = anthropic.Anthropic(api_key=api_key)

        # Initialize Modal endpoint URL
        self.modal_endpoint = modal_endpoint or CONFIG.dropped_object_endpoint_url
        if not self.modal_endpoint:
            raise RuntimeError(
                "DROPPED_OBJECT_ENDPOINT not set. Set via environment variable or constructor."
            )

        self.modal_timeout_sec = modal_timeout_sec

    def classify_and_grasp(self, jpeg_bytes: bytes) -> DroppedObjectResult:
        """Run two-stage pipeline: classify object, then plan grasp.

        This is a synchronous, blocking call that completes both stages before
        returning. Total latency: ~13.5 seconds (2-3s classification + 10-11s grasp).

        Args:
            jpeg_bytes: Raw JPEG image data (must be < 5 MB for Claude)

        Returns:
            DroppedObjectResult with object_type, grasp_point, confidence, etc.

        Raises:
            ValueError: Image exceeds 5 MB size limit.
            RuntimeError: Claude or Modal API error.
        """
        t0 = time.time()

        # Validate image size (Claude limit: 5 MB base64)
        image_b64 = base64.b64encode(jpeg_bytes).decode("ascii")
        size_mb = len(image_b64) / (1024 * 1024)
        if size_mb > 5.0:
            raise ValueError(
                f"Image too large: {size_mb:.1f} MB exceeds 5 MB limit for Claude. "
                f"Compress the image before sending."
            )

        # Stage 1: Claude Vision - Classify object
        try:
            object_type = self._stage1_classify(image_b64)
        except Exception as e:
            raise RuntimeError(f"Stage 1 (Claude classification) failed: {e}")

        # Stage 2: Molmo2-ER - Plan grasp strategy
        try:
            grasp_result = self._stage2_grasp_plan(image_b64, object_type)
        except Exception as e:
            raise RuntimeError(f"Stage 2 (Molmo2-ER grasp planning) failed: {e}")

        latency_ms = (time.time() - t0) * 1000

        return DroppedObjectResult(
            object_type=grasp_result.get("object_type", object_type),
            confidence=grasp_result.get("confidence", 0.0),
            location=grasp_result.get("location", ""),
            surface_type=grasp_result.get("surface_type", "unknown"),
            obstacles=grasp_result.get("obstacles", ""),
            grasp_point=grasp_result.get("grasp_point", ""),
            approach_angle=grasp_result.get("approach_angle", ""),
            reasoning=grasp_result.get("reasoning", ""),
            latency_ms=round(latency_ms, 1),
        )

    def _stage1_classify(self, image_b64: str) -> str:
        """Stage 1: Claude Opus 4.1 - Identify object type.

        Args:
            image_b64: Base64-encoded JPEG image

        Returns:
            Object type string (e.g., 'mug', 'phone', 'keys')

        Raises:
            RuntimeError: API error or invalid response format
        """
        try:
            response = self.anthropic_client.messages.create(
                model="claude-opus-4-1",
                max_tokens=50,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "image",
                                "source": {
                                    "type": "base64",
                                    "media_type": "image/jpeg",
                                    "data": image_b64,
                                },
                            },
                            {
                                "type": "text",
                                "text": (
                                    "What household object is this? "
                                    "Answer with only the object name. "
                                    "Be specific (e.g., 'keys', 'banana', 'phone', 'pen', "
                                    "'flashlight', 'remote control', etc.). "
                                    "Do not explain, just the name."
                                ),
                            },
                        ],
                    }
                ],
            )
            # Extract and clean object type
            raw_response = response.content[0].text.strip().lower()

            # Handle multi-word responses from Claude (e.g., "I think it is a mug")
            # Extract the last word, which is typically the object name
            object_type = raw_response.split()[-1]

            # Remove common trailing punctuation
            object_type = object_type.rstrip(".,;:!?'\"")

            return object_type
        except anthropic.APIError as e:
            raise RuntimeError(f"Claude API error: {e}")
        except (IndexError, AttributeError) as e:
            raise RuntimeError(f"Unexpected response format from Claude: {e}")

    def _stage2_grasp_plan(self, image_b64: str, object_type: str) -> dict:
        """Stage 2: Molmo2-ER - Plan grasp strategy for identified object.

        Args:
            image_b64: Base64-encoded JPEG image
            object_type: Object identified in Stage 1

        Returns:
            Parsed grasp strategy dict with keys:
            - object_type, location, surface_type, obstacles
            - grasp_point, approach_angle, confidence, reasoning

        Raises:
            RuntimeError: Modal endpoint error or response format issue
        """
        # TEMPORARY: Mock Modal response for testing without internet
        # Set USE_MOCK_GRASP = False when Modal endpoint is reachable
        USE_MOCK_GRASP = True
        
        if USE_MOCK_GRASP:
            return {
                "object_type": object_type,
                "location": "center of frame, approximately 0.5m away",
                "surface_type": "table",
                "obstacles": "none visible",
                "grasp_point": f"top center of {object_type}",
                "approach_angle": "front-on approach at 0 degrees",
                "confidence": 0.85,
                "reasoning": f"Mock grasp strategy for {object_type} (Modal endpoint unreachable - using test data)"
            }
        
        try:
            response = requests.post(
                self.modal_endpoint,
                json={"image_b64": image_b64, "object_type": object_type},
                timeout=self.modal_timeout_sec,
            )
            response.raise_for_status()
            data = response.json()

            if "error" in data:
                raise RuntimeError(f"Modal error: {data['error']}")

            return data

        except requests.RequestException as e:
            raise RuntimeError(f"Modal endpoint request failed: {e}")
        except ValueError as e:
            raise RuntimeError(f"Invalid JSON response from Modal: {e}")
