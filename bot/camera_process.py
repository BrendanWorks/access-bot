"""Production-grade RGB camera process using OpenCV.

Runs in a separate process to capture RGB frames at configurable resolution/FPS.
Uses cv2.VideoCapture for compatibility across Jetson variants.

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

logger = logging.getLogger(__name__)


def rgb_camera_worker(queue: Queue):
    """RGB camera capture worker process.

    Captures frames from Astra Pro RGB stream (/dev/videoN) using OpenCV.
    Tries multiple devices if /dev/video0 isn't ready or working.
    Runs until process is terminated.

    Args:
        queue: multiprocessing.Queue to output frames (maxsize=2, drops oldest)
    """
    logger.info("🎥 RGB camera process starting...")

    cap = None
    frame_count = 0
    successful_device = None

    try:
        # Try multiple video devices - Astra Pro might be on any of them
        devices_to_try = [0, 2, 1, 3, 4]  # Prioritize 0, then 2 (common for multi-camera setups)
        max_retries = 5

        for device_id in devices_to_try:
            logger.info(f"🔍 Trying /dev/video{device_id}...")
            for attempt in range(max_retries):
                try:
                    logger.info(f"📹 Attempting to open /dev/video{device_id} (attempt {attempt + 1}/{max_retries})...")
                    cap = cv2.VideoCapture(device_id)

                    if cap.isOpened():
                        # Check if we got valid dimensions
                        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

                        if width > 0 and height > 0:
                            # Try to read a frame to confirm it's working
                            ret, test_frame = cap.read()
                            if ret and test_frame is not None:
                                logger.info(f"✓ Camera opened successfully at /dev/video{device_id}: {width}x{height}")
                                successful_device = device_id
                                break
                            else:
                                logger.warning(f"⚠️  /dev/video{device_id} opened but can't read frames")
                                cap.release()
                                cap = None
                        else:
                            logger.warning(f"⚠️  /dev/video{device_id} opened but resolution is {width}x{height}")
                            cap.release()
                            cap = None
                    else:
                        logger.warning(f"⚠️  /dev/video{device_id}: Camera not ready")
                        cap = None

                except Exception as e:
                    logger.warning(f"⚠️  Attempt {attempt + 1} failed: {e}")
                    cap = None

                if successful_device is not None:
                    break

                if attempt < max_retries - 1:
                    time.sleep(1)  # Wait 1 second before retry

            if successful_device is not None:
                break

        if cap is None or successful_device is None:
            raise RuntimeError("Failed to open RGB camera from any /dev/video* device")

        # Set resolution and FPS (may not be honored by device)
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
        cap.set(cv2.CAP_PROP_FPS, 30)

        # Verify what we got (device may ignore requested values)
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        fps = cap.get(cv2.CAP_PROP_FPS)
        logger.info(f"✓ RGB camera (device {successful_device}): {width}x{height} @ {fps} FPS")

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
                # Queue full, oldest frame already dropped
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
