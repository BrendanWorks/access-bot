"""Camera capture for Jetson IMX219 CSI camera (or USB webcam fallback).

Uses gstreamer with nvarguscamerasrc for hardware-accelerated capture.
"""

from __future__ import annotations

import io
from typing import Optional

from .config import CONFIG

try:
    import cv2  # type: ignore
    HAS_CV2 = True
except ImportError:
    HAS_CV2 = False


def _gst_pipeline() -> str:
    return (
        f"nvarguscamerasrc sensor-id=0 ! "
        f"video/x-raw(memory:NVMM), width={CONFIG.camera_width}, "
        f"height={CONFIG.camera_height}, framerate={CONFIG.camera_framerate}/1 ! "
        f"nvvidconv flip-method={CONFIG.camera_flip} ! "
        f"video/x-raw, format=BGRx ! videoconvert ! "
        f"video/x-raw, format=BGR ! appsink drop=true max-buffers=1"
    )


class Camera:
    def __init__(self, use_csi: bool = True, device_index: int = 0, force_mock: bool = False):
        self._mock = CONFIG.mock_hardware or not HAS_CV2 or force_mock
        self._cap: Optional["cv2.VideoCapture"] = None
        if not self._mock:
            if use_csi:
                self._cap = cv2.VideoCapture(_gst_pipeline(), cv2.CAP_GSTREAMER)
            else:
                self._cap = cv2.VideoCapture(device_index)
            if not self._cap.isOpened():
                raise RuntimeError("Failed to open camera. Check CSI/USB connection.")

    def capture_jpeg(self) -> bytes:
        """Capture one frame, downscale, and return JPEG bytes."""
        if self._mock:
            return _mock_frame_jpeg()

        ok, frame = self._cap.read()
        if not ok:
            raise RuntimeError("Camera read failed.")

        h, w = frame.shape[:2]
        max_dim = CONFIG.image_max_dim
        if max(h, w) > max_dim:
            scale = max_dim / max(h, w)
            frame = cv2.resize(frame, (int(w * scale), int(h * scale)))

        ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, CONFIG.jpeg_quality])
        if not ok:
            raise RuntimeError("JPEG encode failed.")
        return buf.tobytes()

    def close(self):
        if self._cap and not self._mock:
            self._cap.release()


def _mock_frame_jpeg() -> bytes:
    """Generate a placeholder JPEG when running off-Jetson."""
    from PIL import Image

    img = Image.new("RGB", (640, 480), color=(60, 60, 60))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=CONFIG.jpeg_quality)
    return buf.getvalue()
