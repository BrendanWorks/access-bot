"""Production-grade depth and RGB camera process.

Runs in a separate process to capture both depth and RGB frames from Astra Pro / OAK-D
via the OrbbecSDK wrapper. Handles USB errors gracefully without crashing the main process.

Usage:
    from multiprocessing import Queue, Process
    depth_q = Queue(maxsize=1)
    rgb_q = Queue(maxsize=2)
    proc = Process(target=depth_camera_worker, args=(depth_q, rgb_q))
    proc.start()

    # In main loop:
    try:
        depth_frame = depth_q.get_nowait()  # Non-blocking poll
        rgb_frame = rgb_q.get_nowait()
    except Empty:
        pass  # Use last frame
"""

from multiprocessing import Queue
import logging
import time

logger = logging.getLogger(__name__)


def depth_camera_worker(depth_queue: Queue, rgb_queue: Queue = None):
    """Depth and RGB camera capture worker process.

    Captures frames from Astra Pro / OAK-D via OrbbecSDK wrapper and outputs to queues.
    Runs until process is terminated.

    Args:
        depth_queue: multiprocessing.Queue to output DepthFrame objects (maxsize=1)
        rgb_queue: multiprocessing.Queue to output RGB frames (maxsize=2), optional
    """
    logger.info("📡 Depth camera process starting...")

    # Import here so this process has its own instance
    from .depth_camera_orbbecsdk import DepthCamera

    depth_camera = None
    depth_frame_count = 0
    rgb_frame_count = 0

    try:
        # Initialize with exponential backoff retry (USB handshake timing issue)
        max_retries = 5
        for attempt in range(max_retries):
            try:
                logger.info(f"🔄 Initializing Astra Pro depth/RGB camera (attempt {attempt + 1}/{max_retries})...")
                depth_camera = DepthCamera()
                logger.info("✓ Depth/RGB camera initialized successfully")
                break
            except Exception as e:
                logger.warning(f"⚠️  Attempt {attempt + 1} failed: {str(e)}")
                if attempt < max_retries - 1:
                    wait_time = 2 ** attempt
                    logger.info(f"⏳ Waiting {wait_time}s before retry...")
                    time.sleep(wait_time)
                else:
                    logger.error("❌ All retries exhausted, falling back to mock mode")
                    depth_camera = DepthCamera()  # This will initialize with mock backend

        if depth_camera._backend is None:
            logger.warning("⚠️  Depth camera in mock mode")
        else:
            logger.info(f"✓ Depth/RGB camera initialized: {depth_camera._backend}")

        # Main capture loop with auto-restart on wrapper crash
        consecutive_failures = 0
        max_consecutive_failures = 10

        while True:
            try:
                # Capture depth frame
                depth_frame = depth_camera.capture_depth()

                if depth_frame:
                    depth_frame_count += 1
                    consecutive_failures = 0

                    # Put depth frame in queue (non-blocking, drop oldest if full)
                    try:
                        depth_queue.put_nowait(depth_frame)
                        if depth_frame_count % 10 == 0:
                            logger.info(f"📤 Depth Frame {depth_frame_count} queued (ID: {depth_frame.frame_id})")
                    except Exception as e:
                        logger.warning(f"⚠️  Depth Frame {depth_frame_count} DROPPED (queue full): {e}")

                    # Capture RGB frame if rgb_queue is provided
                    if rgb_queue:
                        try:
                            rgb_frame = depth_camera.capture_rgb()
                            if rgb_frame and hasattr(rgb_frame, 'rgb_image'):
                                rgb_image = rgb_frame.rgb_image
                                # Validate RGB image is a valid numpy array
                                if rgb_image is not None and hasattr(rgb_image, 'shape') and rgb_image.size > 0:
                                    rgb_frame_count += 1
                                    try:
                                        rgb_queue.put_nowait(rgb_image)
                                        if rgb_frame_count % 10 == 0:
                                            logger.info(f"📤 RGB Frame {rgb_frame_count} queued (ID: {rgb_frame.frame_id})")
                                    except Exception as e:
                                        logger.warning(f"⚠️  RGB Frame {rgb_frame_count} DROPPED (queue full): {e}")
                                else:
                                    logger.warning(f"⚠️  RGB image invalid: type={type(rgb_image)}, skipping")
                            elif not rgb_frame:
                                pass  # capture_rgb returned None, normal when camera not ready
                            else:
                                logger.warning(f"⚠️  RGB frame missing rgb_image attribute")
                        except Exception as e:
                            logger.warning(f"⚠️  RGB capture error: {e}")

                    # Log every 50 depth frames with stats
                    if depth_frame_count % 50 == 0:
                        if rgb_queue:
                            logger.info(f"✓ {depth_frame_count} depth + {rgb_frame_count} RGB frames captured")
                        else:
                            logger.info(f"✓ {depth_frame_count} frames captured")
                else:
                    consecutive_failures += 1
                    logger.warning(f"⚠️  capture_depth() returned None (reader thread may have crashed) - failure #{consecutive_failures}")

                    # Detect persistent wrapper crashes and restart
                    if consecutive_failures >= max_consecutive_failures:
                        logger.error(f"❌ Wrapper process appears dead after {consecutive_failures} failures, attempting restart...")
                        depth_camera.close()
                        time.sleep(1)

                        # Restart the camera
                        try:
                            depth_camera = DepthCamera()
                            if depth_camera._backend:
                                logger.info(f"✓ Depth/RGB camera restarted: {depth_camera._backend}")
                                consecutive_failures = 0
                            else:
                                logger.warning("⚠️  Restarted camera in mock mode")
                                consecutive_failures = 0
                        except Exception as e:
                            logger.error(f"❌ Failed to restart camera: {e}")
                            consecutive_failures += 1

                # Small sleep to prevent busy-waiting
                time.sleep(0.01)

            except RuntimeError as e:
                logger.error(f"⚠️  Depth capture error: {e}")
                logger.warning("Retrying depth capture in 1s...")
                time.sleep(1)
            except Exception as e:
                logger.error(f"❌ Unexpected depth error: {e}", exc_info=True)
                time.sleep(1)

    except Exception as e:
        logger.error(f"❌ Depth camera initialization failed: {e}", exc_info=True)

    finally:
        if depth_camera:
            try:
                depth_camera.close()
            except:
                pass
        logger.info("📡 Depth camera process stopped")


def test_depth_camera():
    """Test depth camera independently."""
    from multiprocessing import Process, Queue

    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )

    logger.info("Starting depth camera test...")
    q = Queue(maxsize=1)
    proc = Process(target=depth_camera_worker, args=(q,))
    proc.daemon = True
    proc.start()

    try:
        for i in range(10):
            try:
                frame = q.get(timeout=2.0)
                if frame is not None:
                    h, w = frame.depth_map.shape[:2]
                    min_d = int(frame.depth_map.min())
                    max_d = int(frame.depth_map.max())
                    logger.info(f"Frame {i+1}: {w}x{h} depth, range {min_d}-{max_d}mm")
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
        logger.info("Depth camera test complete")


if __name__ == "__main__":
    test_depth_camera()
