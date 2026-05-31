"""Three-stage inference pipeline: AprilTag → Molmo-7B-D (AI2) → Molmo2-ER (AI2) grasp planning.

This client orchestrates an AI2-first architecture:
0. Stage 0: AprilTag detection - ultra-fast pose extraction
   - Detection: <100ms
   - Returns immediately if tags found (approach target = tag center)
1. Stage 1: Molmo-7B-D (AI2, PRIMARY) - detailed object classification
   - Speed: 60-270s (cold start ~270s, subsequent ~60s)
   - Fallback: Claude Opus 4.1 (DEPRECATED, 2-3s) if Molmo fails and fallback enabled
2. Stage 2: Molmo2-ER-4B (AI2, Modal) - detailed spatial reasoning & grasp planning

Latency:
- AprilTag detected: <100ms
- Molmo-7B-D + Molmo2-ER (no tag, warm): ~70-80s
- Molmo-7B-D + Molmo2-ER (no tag, cold): ~280-300s
- Claude + Molmo2-ER (fallback only): ~13-15s

Usage:
    client = DroppedObjectClient()
    result = client.classify_and_grasp(jpeg_bytes)  # Uses Molmo-7B-D by default

    if result.source == "apriltag":
        print(f"Found AprilTag {result.apriltag_id} at {result.apriltag_pose}")
    elif result.source == "molmo":
        print(f"Molmo (AI2) detected: {result.object_type}")
    elif result.source == "claude":
        print(f"Claude (DEPRECATED fallback) detected: {result.object_type}")
"""

from __future__ import annotations

import base64
import time
from dataclasses import dataclass
from typing import Optional

import anthropic
import requests

from .config import CONFIG

# Try to import AprilTag detector
try:
    from pupil_apriltags import Detector
    import cv2
    import numpy as np
    HAS_APRILTAGS = True
except ImportError:
    HAS_APRILTAGS = False


@dataclass
class DroppedObjectResult:
    """Result from three-stage pipeline: AprilTag → Claude → Molmo2-ER."""

    object_type: str
    """Identified household object (e.g., 'mug', 'phone', 'keys')."""

    confidence: float
    """Confidence score 0.0-1.0 from Molmo2-ER or AprilTag detection."""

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
    """Total round-trip time in milliseconds."""

    # Optional fields (must come after required fields)
    grasp_pixel_x: Optional[float] = None
    """Grasp point X coordinate in pixels (0-1280, from MolmoPoint)."""

    grasp_pixel_y: Optional[float] = None
    """Grasp point Y coordinate in pixels (0-720, from MolmoPoint)."""

    approach_angle_degrees: Optional[float] = None
    """Approach angle in degrees (from Molmo2-ER)."""

    source: str = "molmo"
    """Pipeline source: 'apriltag' (Stage 0, <100ms), 'molmo' (Molmo-7B-D primary, ~70-280s), or 'claude' (deprecated fallback, ~13-15s)."""

    apriltag_id: Optional[int] = None
    """AprilTag ID if detected (Stage 0 only)."""

    apriltag_pose: Optional[dict] = None
    """AprilTag 6D pose: {'position': [x, y, z], 'rotation_matrix': [...]}."""

    image_center_pixel_x: Optional[float] = None
    """Image center X coordinate of detected tag (for servo pan calculation)."""

    image_center_pixel_y: Optional[float] = None
    """Image center Y coordinate of detected tag (for servo tilt calculation)."""


class DroppedObjectClient:
    """AI2-first vision pipeline client using Molmo models on Modal.

    Stage 1 (Molmo-7B-D, AI2): Identifies object type and environment.
    Stage 2 (Molmo2-ER-4B, AI2): Plans optimal grasp strategy.
    Fallback (Claude): Only used if Molmo fails and fallback enabled (DEPRECATED).
    """

    def __init__(
        self,
        anthropic_api_key: str | None = None,
        modal_endpoint: str | None = None,
        modal_timeout_sec: float = 60.0,
        molmo_classifier_endpoint: str | None = None,
        use_apriltags: bool = True,
    ):
        """Initialize three-stage pipeline client (AprilTag → Claude → Molmo2-ER).

        Args:
            anthropic_api_key: Claude API key (defaults to env var ANTHROPIC_API_KEY)
            modal_endpoint: Modal dropped-object (grasp planning) endpoint URL
            modal_timeout_sec: Timeout for Modal requests (default: 60s)
            molmo_classifier_endpoint: Molmo-7B-D classifier endpoint URL (async polling)
            use_apriltags: Enable AprilTag detection (Stage 0). Default: True.
                          Requires pupil-apriltags package.

        Raises:
            RuntimeError: If required environment variables are not set.
        """
        # Initialize Claude client (optional — only needed if use_claude_fallback=True)
        api_key = anthropic_api_key or CONFIG.anthropic_api_key
        self.anthropic_client = None
        if api_key:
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

        # Initialize AprilTag detector (Stage 0)
        self.use_apriltags = use_apriltags and HAS_APRILTAGS
        self.apriltag_detector = None
        if self.use_apriltags:
            try:
                # Initialize Pupil AprilTag detector with 36h11 family
                self.apriltag_detector = Detector(families="tag36h11")
            except Exception as e:
                print(f"[inference] AprilTag detector init failed: {e}")
                self.use_apriltags = False

    def classify_and_grasp(
        self, jpeg_bytes: bytes, use_molmo_classifier: bool = True, use_claude_fallback: bool = True
    ) -> DroppedObjectResult:
        """Run three-stage pipeline: AprilTag (Stage 0) → classify (Stage 1) → grasp (Stage 2).

        If AprilTag detected (Stage 0), returns immediately with tag pose as approach target.
        Otherwise uses Molmo-7B-D (primary, AI2) classification + Molmo2-ER grasp planning.
        Falls back to Claude only if Molmo fails and fallback enabled.

        This is a synchronous, blocking call.

        Args:
            jpeg_bytes: Raw JPEG image data (< 20 MB for Molmo)
            use_molmo_classifier: If True, use Molmo-7B-D (AI2, primary). Default: True.
                                  If False, use Claude Opus 4.1 (deprecated fallback).
            use_claude_fallback: If Molmo classification fails, retry with Claude. Default: True.

        Returns:
            DroppedObjectResult with:
            - source='apriltag' if AprilTag detected (Stage 0, <100ms)
            - source='molmo' if using Molmo classification+grasp (Stages 1-2, ~70-280s)
            - source='claude' if using deprecated Claude classifier (Stages 1-2, ~13-15s)

        Raises:
            ValueError: Image exceeds size limit.
            RuntimeError: Classification or grasp planning API error.
        """
        t0 = time.time()

        # Encode image to base64
        image_b64 = base64.b64encode(jpeg_bytes).decode("ascii")
        size_mb = len(image_b64) / (1024 * 1024)

        # Validate image size based on classifier choice
        if not use_molmo_classifier and size_mb > 5.0:
            raise ValueError(
                f"Image too large: {size_mb:.1f} MB exceeds 5 MB limit for Claude. "
                f"Compress the image before sending."
            )
        elif use_molmo_classifier and size_mb > 20.0:
            raise ValueError(
                f"Image too large: {size_mb:.1f} MB exceeds 20 MB limit. "
                f"Compress the image before sending."
            )

        # Stage 0: Try AprilTag detection (ultra-fast, <100ms)
        if self.use_apriltags:
            try:
                apriltag_result = self._stage0_detect_apriltag(jpeg_bytes)
                if apriltag_result:
                    latency_ms = (time.time() - t0) * 1000
                    apriltag_result.latency_ms = round(latency_ms, 1)
                    apriltag_result.source = "apriltag"
                    return apriltag_result
            except Exception as e:
                # Fall through to Molmo pipeline if AprilTag detection fails
                print(f"[inference] AprilTag detection failed: {e}")

        # Stage 1: Classify object (Molmo-7B-D primary, Claude fallback if enabled)
        object_type = None
        molmo_surface = ""
        molmo_obstacles = ""
        molmo_reasoning = None
        classification_error = None
        used_classifier = "molmo"  # Track which classifier was used

        # Try primary classifier (Molmo-7B-D, AI2)
        if use_molmo_classifier:
            try:
                if not self.molmo_classifier_endpoint:
                    raise RuntimeError(
                        "MOLMO_CLASSIFIER_ENDPOINT not configured. "
                        "Set via environment variable or constructor."
                    )
                object_type, molmo_surface, molmo_obstacles, molmo_reasoning = self._stage1_classify_molmo(image_b64)
            except Exception as e:
                classification_error = e
                if use_claude_fallback:
                    print(f"[inference] Molmo classification failed, falling back to Claude: {e}")
                else:
                    raise RuntimeError(f"Stage 1 (Molmo classification) failed and fallback disabled: {e}")

        # Fall back to Claude if Molmo failed and fallback enabled
        if object_type is None and use_claude_fallback:
            try:
                object_type = self._stage1_classify(image_b64)
                molmo_reasoning = None
                molmo_surface = ""
                molmo_obstacles = ""
                used_classifier = "claude"
                print("[inference] Using Claude classifier (DEPRECATED fallback)")
            except Exception as e:
                raise RuntimeError(f"Stage 1 (both Molmo and Claude classification) failed: {e}")

        if object_type is None:
            raise RuntimeError(f"Stage 1 (classification) failed: {classification_error}")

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
            surface_type=molmo_surface or grasp_result.get("surface_type", "unknown"),
            obstacles=molmo_obstacles or grasp_result.get("obstacles", ""),
            grasp_point=grasp_result.get("grasp_point", ""),
            grasp_pixel_x=grasp_result.get("grasp_pixel_x"),  # From MolmoPoint
            grasp_pixel_y=grasp_result.get("grasp_pixel_y"),  # From MolmoPoint
            approach_angle=grasp_result.get("approach_angle", ""),
            approach_angle_degrees=grasp_result.get("approach_angle_degrees"),  # From Molmo2-ER
            reasoning=reasoning,
            latency_ms=round(latency_ms, 1),
            source=used_classifier,
        )

    def _stage0_detect_apriltag(self, jpeg_bytes: bytes) -> Optional[DroppedObjectResult]:
        """Stage 0: Detect AprilTag and extract pose (ultra-fast, <100ms).

        If AprilTag detected, use its center position as approach target and
        return immediately (skip Molmo stages). Falls back to Molmo if no tags found.

        Args:
            jpeg_bytes: Raw JPEG image data

        Returns:
            DroppedObjectResult with tag position and ID, or None if no tag detected.

        Raises:
            Exception: Image decode error (caught and suppressed in caller).
        """
        if not self.apriltag_detector:
            return None

        # Decode JPEG to numpy array
        import io
        from PIL import Image

        try:
            image_pil = Image.open(io.BytesIO(jpeg_bytes))
            image_np = np.array(image_pil)

            # Convert to grayscale if needed
            if len(image_np.shape) == 3:
                if image_np.shape[2] == 4:  # RGBA
                    image_np = cv2.cvtColor(image_np, cv2.COLOR_RGBA2GRAY)
                else:  # RGB
                    image_np = cv2.cvtColor(image_np, cv2.COLOR_RGB2GRAY)

            # Detect AprilTags
            tags = self.apriltag_detector.detect(image_np)

            if not tags:
                # No tags found, fall through to Molmo pipeline
                return None

            # Found tag(s), use the first one
            best_tag = tags[0]

            # Extract tag center (image coordinates)
            center_x = float(best_tag.center[0])
            center_y = float(best_tag.center[1])

            # Extract 6D pose (position + rotation)
            pose_dict = {
                "position": [float(x) for x in best_tag.pose_t.flatten().tolist()],
                "rotation_matrix": best_tag.pose_R.flatten().tolist()
                if hasattr(best_tag, "pose_R")
                else None,
            }

            # Estimate distance from tag size
            # AprilTag 36h11 standard size: 10cm
            tag_size_meters = 0.10
            focal_length = 500  # Approximate for typical camera
            distance_mm = (tag_size_meters * focal_length * 1000) / (
                best_tag.decision_margin + 1e-6
            )

            # Create object location string
            location_str = f"AprilTag {best_tag.tag_id}, ~{distance_mm:.0f}mm from camera"

            return DroppedObjectResult(
                object_type=f"apriltag_{best_tag.tag_id}",
                confidence=min(1.0, best_tag.decision_margin / 50.0),  # Normalize confidence
                location=location_str,
                surface_type="detected",
                obstacles="none",
                grasp_point="center",
                approach_angle="frontal",
                reasoning=f"AprilTag {best_tag.tag_id} detected with high confidence. Direct approach to tag center.",
                latency_ms=0.0,  # Will be set by caller
                source="apriltag",
                apriltag_id=best_tag.tag_id,
                apriltag_pose=pose_dict,
                image_center_pixel_x=center_x,
                image_center_pixel_y=center_y,
            )

        except Exception as e:
            # Silently fail and fall back to Molmo
            return None

    def _stage1_classify(self, image_b64: str) -> str:
        """Stage 1: Claude Opus 4.1 - Identify object type.

        Args:
            image_b64: Base64-encoded JPEG image

        Returns:
            Object type string (e.g., 'mug', 'phone', 'keys')

        Raises:
            RuntimeError: API error or invalid response format
        """
        if self.anthropic_client is None:
            return None  # Skip Claude if API key not available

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

    def _stage1_classify_molmo(self, image_b64: str) -> tuple[str, str, str, str]:
        """Stage 1 (Alternative): Molmo-7B-D - Classify object with detailed reasoning.

        Uses async polling pattern: submit job, poll until complete.
        Parses response format: "(1) [object]\n(2) [surface]\n(3) [obstacles]"

        Args:
            image_b64: Base64-encoded JPEG image

        Returns:
            Tuple of (object_type, surface_type, obstacles, reasoning_text)

        Raises:
            RuntimeError: Modal endpoint error or polling timeout
        """
        try:
            # Submit job
            print(f"[inference] Molmo classifier endpoint: {self.molmo_classifier_endpoint}")
            print(f"[inference] Submitting Molmo job with image_base64 size: {len(image_b64)} chars")

            submit_response = requests.post(
                f"{self.molmo_classifier_endpoint}/api/classify",
                json={"image_base64": image_b64},
                timeout=10.0,
            )
            print(f"[inference] Molmo submit response status: {submit_response.status_code}")

            submit_response.raise_for_status()
            submit_data = submit_response.json()

            job_id = submit_data.get("job_id")
            if not job_id:
                raise RuntimeError(
                    f"No job_id in submission response: {submit_data}"
                )

            print(f"[inference] Molmo job_id: {job_id}")

            # Poll for completion
            object_type, surface_type, obstacles, reasoning = self._poll_for_molmo_job(job_id)
            print(f"[inference] Molmo job complete: object_type={object_type}")
            return object_type, surface_type, obstacles, reasoning

        except requests.RequestException as e:
            raise RuntimeError(f"Molmo submission failed: {e}")
        except ValueError as e:
            raise RuntimeError(f"Invalid response from Molmo endpoint: {e}")

    def _parse_molmo_response(self, reasoning: str) -> tuple[str, str, str, str]:
        """Extract object type, surface, obstacles, and full reasoning from Molmo-7B-D response.

        Response format: "(1) [object type]\n(2) [surface]\n(3) [obstacles]"

        Args:
            reasoning: Full reasoning text from Molmo

        Returns:
            Tuple of (object_type, surface_type, obstacles, reasoning)
            Returns "unknown"/"" for missing fields
        """
        lines = reasoning.strip().split("\n")

        object_type = "unknown"
        surface_type = ""
        obstacles = ""

        # Parse numbered fields
        for line in lines:
            line_stripped = line.strip()

            # (1) Object type
            if line_stripped.startswith("(1)"):
                obj = line_stripped.replace("(1)", "").strip()
                obj = obj.rstrip(".,;:!?'\"")
                if obj:
                    object_type = obj

            # (2) Surface
            elif line_stripped.startswith("(2)"):
                surf = line_stripped.replace("(2)", "").strip()
                surf = surf.rstrip(".,;:!?'\"")
                if surf:
                    surface_type = surf

            # (3) Obstacles
            elif line_stripped.startswith("(3)"):
                obs = line_stripped.replace("(3)", "").strip()
                obs = obs.rstrip(".,;:!?'\"")
                if obs:
                    obstacles = obs

        # Fallback: if no (1) found, try to extract first meaningful word
        if object_type == "unknown" and lines:
            first_line = lines[0].strip()
            for prefix in ["(1)", "(1) ", "-", "• "]:
                if first_line.startswith(prefix):
                    first_line = first_line[len(prefix):].strip()
            if first_line:
                object_type = first_line.rstrip(".,;:!?'\"")

        return object_type, surface_type, obstacles, reasoning

    def _poll_for_molmo_job(self, job_id: str) -> tuple[str, str, str, str]:
        """Poll Molmo-7B-D job until completion.

        Args:
            job_id: Job ID from submission response

        Returns:
            Tuple of (object_type, surface_type, obstacles, reasoning_text).
            Parses all fields from reasoning using _parse_molmo_response.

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
                    # Parse all fields from the reasoning text
                    object_type, surface_type, obstacles, full_reasoning = self._parse_molmo_response(reasoning)
                    return object_type, surface_type, obstacles, reasoning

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
            print(f"[inference] Calling Modal endpoint: {self.modal_endpoint}")
            print(f"[inference] Request object_type: {object_type}")
            print(f"[inference] Request image_b64 size: {len(image_b64)} chars")

            response = requests.post(
                self.modal_endpoint,
                json={"image_b64": image_b64, "object_type": object_type},
                timeout=self.modal_timeout_sec,
            )
            print(f"[inference] Modal response status: {response.status_code}")

            response.raise_for_status()
            data = response.json()

            print(f"[inference] Modal response keys: {list(data.keys())}")
            print(f"[inference] Modal response: {data}")

            if "error" in data:
                raise RuntimeError(f"Modal error: {data['error']}")

            return data

        except requests.RequestException as e:
            raise RuntimeError(f"Modal endpoint request failed: {e}")
        except ValueError as e:
            raise RuntimeError(f"Invalid JSON response from Modal: {e}")
