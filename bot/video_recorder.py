"""Video recorder for AccessBot autonomous retrieval sequences.

Captures RGB frames with real-time overlays:
- Timecode (HH:MM:SS.mmm)
- Autonomy state (SCAN, APPROACH, ALIGN, etc.)
- Inference results (object type, confidence, distance)
- Object bounding box

Writes to MP4 file (H.264 codec, 30 FPS) with timestamp filename.

Usage:
    recorder = VideoRecorder()
    recorder.start()

    # ... capture frames in a loop ...
    recorder.write_frame(
        frame=rgb_frame,
        state="APPROACH",
        inference_result=result,
        distance_mm=500,
    )

    # ... sequence ends ...
    output_path = recorder.stop()
    print(f"Video saved to {output_path}")
"""

import cv2
import time
from pathlib import Path
from typing import Optional, Tuple
from datetime import datetime
from dataclasses import dataclass


@dataclass
class InferenceOverlay:
    """Inference result for video overlay."""
    object_type: str  # e.g., "bottle", "package"
    confidence: float  # 0.0-1.0
    apriltag_id: Optional[int] = None
    image_center_x: Optional[float] = None  # Pixel X of detected object
    image_center_y: Optional[float] = None  # Pixel Y of detected object


class VideoRecorder:
    """Real-time video recorder with overlay support.

    Captures RGB frames, writes MP4 with:
    - Timecode overlay (HH:MM:SS.mmm format)
    - Autonomy state overlay (SCAN, APPROACH, ALIGN, GRASP, RETREAT, DROP)
    - Inference results overlay (object type, confidence)
    - Distance measurement overlay
    - Object bounding box
    """

    # Codec and format
    CODEC = "mp4v"  # H.264 compatible with cv2.VideoWriter
    FPS = 30
    FRAME_WIDTH = 1280
    FRAME_HEIGHT = 720

    # Overlay colors (BGR format for OpenCV)
    COLOR_TIMECODE = (0, 255, 255)    # Cyan
    COLOR_STATE = (0, 255, 0)          # Green
    COLOR_INFERENCE = (255, 128, 0)    # Blue (OpenCV uses BGR)
    COLOR_DISTANCE = (0, 165, 255)     # Orange
    COLOR_BBOX = (0, 255, 0)           # Green
    COLOR_ERROR = (0, 0, 255)          # Red

    # Font
    FONT = cv2.FONT_HERSHEY_SIMPLEX
    FONT_SCALE = 0.6
    FONT_THICKNESS = 2

    def __init__(self, output_dir: Optional[str] = None):
        """Initialize video recorder.

        Args:
            output_dir: Directory to save videos. Defaults to data/videos/
        """
        if output_dir is None:
            output_dir = str(Path(__file__).parent.parent / "data" / "videos")

        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

        self.is_recording = False
        self.writer: Optional[cv2.VideoWriter] = None
        self.output_path: Optional[Path] = None
        self.start_time: Optional[float] = None
        self.frame_count = 0

    def start(self) -> Path:
        """Start recording a new video.

        Returns:
            Path object for the output video file
        """
        if self.is_recording:
            raise RuntimeError("Already recording. Call stop() first.")

        # Create timestamped filename
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"demo_run_{timestamp}.mp4"
        self.output_path = self.output_dir / filename

        # Initialize video writer
        fourcc = cv2.VideoWriter_fourcc(*self.CODEC)
        self.writer = cv2.VideoWriter(
            str(self.output_path),
            fourcc,
            self.FPS,
            (self.FRAME_WIDTH, self.FRAME_HEIGHT),
        )

        if not self.writer.isOpened():
            raise RuntimeError(f"Failed to open video writer for {self.output_path}")

        self.is_recording = True
        self.start_time = time.time()
        self.frame_count = 0

        print(f"[video] Recording started: {filename}")
        return self.output_path

    def stop(self) -> Optional[Path]:
        """Stop recording and save video file.

        Returns:
            Path to saved video file, or None if not recording
        """
        if not self.is_recording or self.writer is None:
            return None

        self.writer.release()
        self.is_recording = False

        total_time = time.time() - self.start_time
        print(
            f"[video] Recording stopped: {self.output_path.name} "
            f"({self.frame_count} frames, {total_time:.1f}s)"
        )

        return self.output_path

    def write_frame(
        self,
        frame,  # OpenCV frame (BGR, 3-channel, uint8)
        state: str = "IDLE",
        inference_result: Optional[InferenceOverlay] = None,
        distance_mm: Optional[float] = None,
    ) -> bool:
        """Write a frame with overlays to the video file.

        Args:
            frame: OpenCV BGR frame (H×W×3 uint8)
            state: Autonomy state string (SCAN, APPROACH, ALIGN, etc.)
            inference_result: InferenceOverlay object with detection results
            distance_mm: Distance to object in millimeters (from depth sensor)

        Returns:
            True if frame written successfully, False if not recording
        """
        if not self.is_recording or self.writer is None:
            return False

        # Ensure frame is correct size
        if frame.shape != (self.FRAME_HEIGHT, self.FRAME_WIDTH, 3):
            frame = cv2.resize(frame, (self.FRAME_WIDTH, self.FRAME_HEIGHT))

        # Make a copy to avoid modifying input
        frame = frame.copy()

        # Draw overlays
        self._draw_timecode(frame)
        self._draw_state(frame, state)

        if inference_result:
            self._draw_inference(frame, inference_result)

            # Draw bounding box around detected object
            if (inference_result.image_center_x is not None and
                inference_result.image_center_y is not None):
                self._draw_object_bbox(
                    frame,
                    inference_result.image_center_x,
                    inference_result.image_center_y,
                )

        if distance_mm is not None:
            self._draw_distance(frame, distance_mm)

        # Write frame to video
        self.writer.write(frame)
        self.frame_count += 1

        return True

    def _draw_timecode(self, frame):
        """Draw timecode in bottom-left corner (HH:MM:SS.mmm format)."""
        if self.start_time is None:
            return

        elapsed = time.time() - self.start_time
        hours = int(elapsed // 3600)
        minutes = int((elapsed % 3600) // 60)
        seconds = int(elapsed % 60)
        millis = int((elapsed % 1.0) * 1000)

        timecode = f"{hours:02d}:{minutes:02d}:{seconds:02d}.{millis:03d}"

        # Position: bottom-left with margin
        x, y = 10, frame.shape[0] - 20

        # Draw text with background for readability
        cv2.putText(
            frame, timecode,
            (x, y),
            self.FONT,
            self.FONT_SCALE,
            self.COLOR_TIMECODE,
            self.FONT_THICKNESS,
        )

    def _draw_state(self, frame, state: str):
        """Draw autonomy state in top-left corner."""
        # Map state to color
        color = self.COLOR_STATE
        if state == "ERROR":
            color = self.COLOR_ERROR

        text = f"State: {state.upper()}"
        x, y = 10, 30

        cv2.putText(
            frame, text,
            (x, y),
            self.FONT,
            self.FONT_SCALE,
            color,
            self.FONT_THICKNESS,
        )

    def _draw_inference(self, frame, result: InferenceOverlay):
        """Draw inference results in top-right corner."""
        lines = [f"Target: {result.object_type}"]
        # Confidence may be a float (0-1) or the model's own word ("very").
        # Render whatever it actually is; never fabricate precision.
        if isinstance(result.confidence, (int, float)):
            lines.append(f"Confidence: {result.confidence:.0%}")
        elif result.confidence:
            lines.append(f"Confidence: {result.confidence}")

        if result.apriltag_id is not None:
            lines.append(f"AprilTag: {result.apriltag_id}")

        # Position: top-right
        x = frame.shape[1] - 420
        y = 30
        line_height = 25

        for i, line in enumerate(lines):
            cv2.putText(
                frame, line,
                (x, y + i * line_height),
                self.FONT,
                self.FONT_SCALE,
                self.COLOR_INFERENCE,
                self.FONT_THICKNESS,
            )

    def _draw_distance(self, frame, distance_mm: float):
        """Draw distance measurement."""
        text = f"Distance: {distance_mm:.0f}mm"

        # Position: right side, middle
        x = frame.shape[1] - 200
        y = frame.shape[0] // 2

        cv2.putText(
            frame, text,
            (x, y),
            self.FONT,
            self.FONT_SCALE,
            self.COLOR_DISTANCE,
            self.FONT_THICKNESS,
        )

    def _draw_object_bbox(
        self,
        frame,
        center_x: float,
        center_y: float,
        box_size: int = 80,
    ):
        """Draw bounding box around detected object center.

        Args:
            frame: OpenCV frame to draw on
            center_x: X pixel coordinate of object center
            center_y: Y pixel coordinate of object center
            box_size: Half-width of bounding box (pixels)
        """
        x1 = max(0, int(center_x) - box_size)
        y1 = max(0, int(center_y) - box_size)
        x2 = min(frame.shape[1], int(center_x) + box_size)
        y2 = min(frame.shape[0], int(center_y) + box_size)

        # Draw box
        cv2.rectangle(frame, (x1, y1), (x2, y2), self.COLOR_BBOX, 2)

        # Draw center crosshair
        crosshair_size = 10
        cv2.line(
            frame,
            (int(center_x) - crosshair_size, int(center_y)),
            (int(center_x) + crosshair_size, int(center_y)),
            self.COLOR_BBOX,
            2,
        )
        cv2.line(
            frame,
            (int(center_x), int(center_y) - crosshair_size),
            (int(center_x), int(center_y) + crosshair_size),
            self.COLOR_BBOX,
            2,
        )


# ============================================================================
# Flask Routes (attach to existing Flask app)
# ============================================================================

# Global recorder instance
_recorder: Optional[VideoRecorder] = None


def init_video_recorder(app):
    """Initialize video recorder Flask routes on an existing Flask app.

    Usage (in your Flask app file):
        from bot.video_recorder import init_video_recorder
        app = Flask(__name__)
        init_video_recorder(app)
    """
    global _recorder
    _recorder = VideoRecorder()

    @app.route("/api/record/start", methods=["POST"])
    def start_recording():
        """Start a new video recording."""
        global _recorder
        try:
            output_path = _recorder.start()
            return {
                "status": "recording",
                "file": output_path.name,
                "path": str(output_path),
            }
        except RuntimeError as e:
            return {"status": "error", "message": str(e)}, 409

    @app.route("/api/record/stop", methods=["POST"])
    def stop_recording():
        """Stop the current recording and save file."""
        global _recorder
        output_path = _recorder.stop()
        if output_path is None:
            return {"status": "error", "message": "Not recording"}, 400

        return {
            "status": "stopped",
            "file": output_path.name,
            "path": str(output_path),
            "frames": _recorder.frame_count,
        }

    @app.route("/api/record/status", methods=["GET"])
    def record_status():
        """Get current recording status."""
        global _recorder
        return {
            "is_recording": _recorder.is_recording,
            "file": _recorder.output_path.name if _recorder.output_path else None,
            "frames": _recorder.frame_count,
        }


def get_recorder() -> VideoRecorder:
    """Get the global recorder instance."""
    global _recorder
    if _recorder is None:
        _recorder = VideoRecorder()
    return _recorder
