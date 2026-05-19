"""Two-stage inference pipeline: Claude vision + Molmo2-ER grasp planning.

This client orchestrates:
1. Stage 1: Claude Opus 4.1 or Molmo-7B-D - fast object classification
   - Claude: 2-3s (low latency, accurate)
   - Molmo-7B-D: 60-270s (cold start ~270s, subsequent ~60s, detailed reasoning)
2. Stage 2: Molmo2-ER-4B on Modal - detailed spatial reasoning (10-11s)

Total latency: ~13.5s with Claude, ~70-280s with Molmo-7B-D per image

Usage:
    client = DroppedObjectClient()
    result = client.classify_and_grasp(jpeg_bytes)  # Uses Claude (fast)
    result = client.classify_and_grasp(jpeg_bytes, use_molmo_classifier=True)  # Uses Molmo (detailed)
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
        molmo_classifier_endpoint: str | None = None,
    ):
        """Initialize two-stage pipeline client.

        Args:
            anthropic_api_key: Claude API key (defaults to env var ANTHROPIC_API_KEY)
            modal_endpoint: Modal dropped-object (grasp planning) endpoint URL
            modal_timeout_sec: Timeout for Modal requests (default: 60s)
            molmo_classifier_endpoint: Molmo-7B-D classifier endpoint URL (async polling)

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

        # Initialize Molmo-7B-D classifier endpoint (optional)
        self.molmo_classifier_endpoint = (
            molmo_classifier_endpoint or CONFIG.molmo_classifier_endpoint_url
        )
        self.molmo_poll_timeout_sec = CONFIG.molmo_poll_timeout_sec
        self.molmo_poll_interval_sec = CONFIG.molmo_poll_interval_sec

    def classify_and_grasp(
        self, jpeg_bytes: bytes, use_molmo_classifier: bool = False
    ) -> DroppedObjectResult:
        """Run two-stage pipeline: classify object, then plan grasp.

        This is a synchronous, blocking call that completes both stages before
        returning.

        Args:
            jpeg_bytes: Raw JPEG image data (must be < 5 MB for Claude)
            use_molmo_classifier: If True, use Molmo-7B-D for classification (slower but more detailed).
                                  If False, use Claude Opus 4.1 (faster, 2-3s). Default: False.

        Returns:
            DroppedObjectResult with object_type, grasp_point, confidence, etc.

        Raises:
            ValueError: Image exceeds 5 MB size limit.
            RuntimeError: Classification or grasp planning API error.
        """
        t0 = time.time()

        # Encode image to base64
        image_b64 = base64.b64encode(jpeg_bytes).decode("ascii")
        size_mb = len(image_b64) / (1024 * 1024)

        # Validate image size based on classifier choice
        if not use_molmo_classifier and size_mb > 5.0:
            # Claude has a 5 MB limit
            raise ValueError(
                f"Image too large: {size_mb:.1f} MB exceeds 5 MB limit for Claude. "
                f"Compress the image before sending."
            )
        elif use_molmo_classifier and size_mb > 20.0:
            # Molmo can handle larger images, but not unlimited
            raise ValueError(
                f"Image too large: {size_mb:.1f} MB exceeds 20 MB limit. "
                f"Compress the image before sending."
            )

        # Stage 1: Classify object (Claude or Molmo-7B-D)
        try:
            if use_molmo_classifier:
                if not self.molmo_classifier_endpoint:
                    raise RuntimeError(
                        "MOLMO_CLASSIFIER_ENDPOINT not configured. "
                        "Set via environment variable or constructor."
                    )
                object_type, molmo_reasoning = self._stage1_classify_molmo(image_b64)
            else:
                object_type = self._stage1_classify(image_b64)
                molmo_reasoning = None
        except Exception as e:
            raise RuntimeError(f"Stage 1 (classification) failed: {e}")

        # Stage 2: Molmo2-ER - Plan grasp strategy
        try:
            grasp_result = self._stage2_grasp_plan(image_b64, object_type)
        except Exception as e:
            raise RuntimeError(f"Stage 2 (grasp planning) failed: {e}")

        latency_ms = (time.time() - t0) * 1000

        # Prefer detailed reasoning from Molmo-7B-D if available
        reasoning = molmo_reasoning or grasp_result.get("reasoning", "")

        return DroppedObjectResult(
            object_type=grasp_result.get("object_type", object_type),
            confidence=grasp_result.get("confidence", 0.0),
            location=grasp_result.get("location", ""),
            surface_type=grasp_result.get("surface_type", "unknown"),
            obstacles=grasp_result.get("obstacles", ""),
            grasp_point=grasp_result.get("grasp_point", ""),
            approach_angle=grasp_result.get("approach_angle", ""),
            reasoning=reasoning,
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

    def _stage1_classify_molmo(self, image_b64: str) -> tuple[str, str]:
        """Stage 1 (Alternative): Molmo-7B-D - Classify object with detailed reasoning.

        Uses async polling pattern: submit job, poll until complete.
        Parses response format: "(1) [object]\n(2) [surface]\n(3) [obstacles]"

        Args:
            image_b64: Base64-encoded JPEG image

        Returns:
            Tuple of (object_type, reasoning_text)

        Raises:
            RuntimeError: Modal endpoint error or polling timeout
        """
        try:
            # Submit job
            submit_response = requests.post(
                f"{self.molmo_classifier_endpoint}/api/classify",
                json={"image_base64": image_b64},
                timeout=10.0,
            )
            submit_response.raise_for_status()
            submit_data = submit_response.json()

            job_id = submit_data.get("job_id")
            if not job_id:
                raise RuntimeError(
                    f"No job_id in submission response: {submit_data}"
                )

            # Poll for completion
            object_type, reasoning = self._poll_for_molmo_job(job_id)
            return object_type, reasoning

        except requests.RequestException as e:
            raise RuntimeError(f"Molmo submission failed: {e}")
        except ValueError as e:
            raise RuntimeError(f"Invalid response from Molmo endpoint: {e}")

    def _parse_molmo_response(self, reasoning: str) -> str:
        """Extract object type from Molmo-7B-D reasoning response.

        Response format: "(1) [object type]\n(2) [surface]\n(3) [obstacles]"

        Args:
            reasoning: Full reasoning text from Molmo

        Returns:
            Extracted object type, or "unknown" if parsing fails
        """
        lines = reasoning.strip().split("\n")

        # Look for line starting with "(1)" — this is the object type
        for line in lines:
            if line.strip().startswith("(1)"):
                # Extract text after "(1) "
                obj = line.replace("(1)", "").strip()
                # Clean up common trailing punctuation
                obj = obj.rstrip(".,;:!?'\"")
                return obj if obj else "unknown"

        # Fallback: if no (1) found, try to extract first meaningful word
        # (this handles variations in response format)
        if lines:
            first_line = lines[0].strip()
            # Remove numbering if present
            for prefix in ["(1)", "(1) ", "-", "• "]:
                if first_line.startswith(prefix):
                    first_line = first_line[len(prefix):].strip()
            return first_line.rstrip(".,;:!?'\"") if first_line else "unknown"

        return "unknown"

    def _poll_for_molmo_job(self, job_id: str) -> tuple[str, str]:
        """Poll Molmo-7B-D job until completion.

        Args:
            job_id: Job ID from submission response

        Returns:
            Tuple of (object_type, reasoning_text). Object type is extracted
            from reasoning using _parse_molmo_response.

        Raises:
            RuntimeError: Polling timeout, error status, or API failure
        """
        poll_start = time.time()
        last_status_update = time.time()

        while time.time() - poll_start < self.molmo_poll_timeout_sec:
            try:
                response = requests.get(
                    f"{self.molmo_classifier_endpoint}/api/classify/{job_id}",
                    timeout=10.0,
                )
                response.raise_for_status()
                data = response.json()

                status = data.get("status")

                if status == "complete":
                    result = data.get("result", {})
                    reasoning = result.get("reasoning", "")
                    # Parse object type from the reasoning text
                    object_type = self._parse_molmo_response(reasoning)
                    return object_type, reasoning

                elif status == "error":
                    error = data.get("error", "Unknown error")
                    traceback_info = data.get("traceback", "")
                    raise RuntimeError(
                        f"Molmo job failed: {error}\n{traceback_info[-500:]}"
                    )

                elif status in ("queued", "running"):
                    now = time.time()
                    if now - last_status_update > 10:
                        elapsed = now - poll_start
                        print(f"[Molmo] {status.upper()} for {elapsed:.0f}s...")
                        last_status_update = now
                    time.sleep(self.molmo_poll_interval_sec)
                    continue

                else:
                    raise RuntimeError(
                        f"Unknown job status: {status}. Job data: {data}"
                    )

            except requests.RequestException as e:
                raise RuntimeError(f"Poll request failed: {e}")
            except ValueError as e:
                raise RuntimeError(f"Invalid JSON in poll response: {e}")

        # Timeout
        elapsed = time.time() - poll_start
        raise RuntimeError(
            f"Molmo polling timeout after {elapsed:.1f}s "
            f"(max {self.molmo_poll_timeout_sec}s)"
        )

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
