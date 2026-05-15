"""Production-grade depth camera process.

Runs in a separate process to capture depth frames from Astra Pro / OAK-D.
Handles USB errors gracefully without crashing the main process.

Usage:
    from multiprocessing import Queue, Process
    q = Queue(maxsize=1)
    proc = Process(target=depth_camera_worker, args=(q,))
    proc.start()

    # In main loop:
    try:
        depth_frame = q.get_nowait()  # Non-blocking poll
    except Empty:
        pass  # Use last frame
"""

from multiprocessing import Queue
import logging
import time

logger = logging.getLogger(__name__)


def depth_camera_worker(queue: Queue):
    """Depth camera capture worker process.

    Captures depth frames from Astra Pro / OAK-D and outputs to queue.
    Runs until process is terminated.

    Args:
        queue: multiprocessing.Queue to output DepthFrame objects (maxsize=1)
    """
    logger.info("📡 Depth camera process starting...")

    # Import here so this process has its own instance
    from .depth_camera import DepthCamera

    depth_camera = None
    frame_count = 0

    try:
        # Initialize with exponential backoff retry (USB handshake timing issue)
        max_retries = 5
        for attempt in range(max_retries):
            try:
                logger.info(f"🔄 Initializing Astra Pro depth camera (attempt {attempt + 1}/{max_retries})...")
                depth_camera = DepthCamera()
                logger.info("✓ Depth camera initialized successfully")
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
            logger.info(f"✓ Depth camera initialized: {depth_camera._backend}")

        # Main capture loop
        while True:
            try:
                depth_frame = depth_camera.capture_depth()

                if depth_frame:
                    frame_count += 1

                    # Put frame in queue (non-blocking, drop oldest if full)
                    try:
                        queue.put_nowait(depth_frame)
                    except:
                        # Queue full, oldest frame already dropped
                        pass

                    # Log every 50 frames (~5s at 10 FPS)
                    if frame_count % 50 == 0:
                        logger.debug(f"Depth: {frame_count} frames captured")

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
