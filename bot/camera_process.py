"""Production-grade RGB camera process using GStreamer.

Runs in a separate process to capture IMX219 RGB frames at 1280x720 @ 30FPS.
Uses GStreamer pipeline for hardware-accelerated encoding on Jetson.

Usage:
    from multiprocessing import Queue, Process
    q = Queue(maxsize=2)
    proc = Process(target=rgb_camera_worker, args=(q,))
    proc.start()

    # In main loop:
    try:
        frame = q.get_nowait()  # Non-blocking poll
    except Empty:
        pass  # Use last frame
"""

from multiprocessing import Queue
import logging
import time
import cv2
import numpy as np

logger = logging.getLogger(__name__)


def rgb_camera_worker(queue: Queue):
    """RGB camera capture worker process.

    Captures frames from IMX219 using GStreamer pipeline and outputs to queue.
    Runs until process is terminated.

    Args:
        queue: multiprocessing.Queue to output frames (maxsize=2, drops oldest)
    """
    logger.info("🎥 RGB camera process starting...")

    cap = None
    frame_count = 0

    try:
        # GStreamer pipeline optimized for Jetson Orin Nano
        # nvarguscamerasrc: Hardware-accelerated ISP (sensor-id=0 for IMX219)
        # NV12 in NVMM (GPU) → RGB conversion → appsink
        pipeline = (
            "nvarguscamerasrc sensor-id=0 "
            "! video/x-raw(memory:NVMM),width=1280,height=720,framerate=30/1,format=NV12 "
            "! nvvidconv "
            "! video/x-raw,format=BGRx "
            "! videoconvert "
            "! video/x-raw,format=BGR "
            "! appsink drop=true max-buffers=2"
        )

        logger.info(f"Opening GStreamer pipeline:\n{pipeline}")
        cap = cv2.VideoCapture(pipeline, cv2.CAP_GSTREAMER)

        if not cap.isOpened():
            raise RuntimeError(
                "Failed to open GStreamer pipeline. "
                "Ensure JetPack has GStreamer + nvarguscamerasrc + nvvidconv support."
            )

        # Verify resolution
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        fps = cap.get(cv2.CAP_PROP_FPS)
        logger.info(f"✓ RGB camera opened: {width}x{height} @ {fps} FPS")

        # Main capture loop
        while True:
            ret, frame = cap.read()

            if not ret:
                logger.warning("Failed to read frame, retrying...")
                time.sleep(0.1)
                continue

            frame_count += 1

            # Put frame in queue (non-blocking, drop oldest if full)
            try:
                queue.put_nowait(frame.copy())
            except:
                # Queue full, oldest frame already dropped by drop=True
                pass

            # Log every 100 frames (~3s at 30 FPS)
            if frame_count % 100 == 0:
                logger.debug(f"RGB: {frame_count} frames captured")

    except Exception as e:
        logger.error(f"❌ RGB camera error: {e}", exc_info=True)

    finally:
        if cap:
            cap.release()
        logger.info("🎥 RGB camera process stopped")


def test_rgb_camera():
    """Test RGB camera independently."""
    from multiprocessing import Process, Queue

    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )

    logger.info("Starting RGB camera test...")
    q = Queue(maxsize=2)
    proc = Process(target=rgb_camera_worker, args=(q,))
    proc.daemon = True
    proc.start()

    try:
        for i in range(10):
            try:
                frame = q.get(timeout=1.0)
                if frame is not None:
                    h, w = frame.shape[:2]
                    logger.info(f"Frame {i+1}: {w}x{h} BGR")
            except:
                logger.warning(f"Frame {i+1}: Timeout")
            time.sleep(0.1)
    except KeyboardInterrupt:
        logger.info("Test interrupted")
    finally:
        proc.terminate()
        proc.join(timeout=5)
        if proc.is_alive():
            proc.kill()
        logger.info("RGB camera test complete")


if __name__ == "__main__":
    test_rgb_camera()
