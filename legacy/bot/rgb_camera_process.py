"""RGB camera relay process (reads from depth_process's rgb_queue).

The depth_process creates a single DepthCamera instance that streams both
depth and RGB from the OrbbecSDK wrapper. This process reads RGB frames
that depth_process has already extracted and relays them to the app.

This avoids device conflicts by ensuring only ONE wrapper instance exists.

Usage:
    from multiprocessing import Queue, Process
    from bot.rgb_camera_process import rgb_camera_worker

    rgb_q = Queue(maxsize=2)  # Populated by depth_process
    proc = Process(target=rgb_camera_worker, args=(rgb_q,))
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

logger = logging.getLogger(__name__)


def rgb_camera_worker(input_queue: Queue, output_queue: Queue = None):
    """RGB camera relay worker process.

    Reads RGB frames from input queue (populated by depth_process) and optionally
    outputs to an output queue for the main Flask app. If no output queue provided,
    frames are just relayed.

    Args:
        input_queue: multiprocessing.Queue with RGB frames from depth_process
        output_queue: optional Queue to output frames to main app
    """
    logger.info("🎥 RGB camera relay process starting...")

    frame_count = 0

    try:
        logger.info("✓ RGB relay initialized, waiting for frames from depth_process...")

        # Main relay loop
        while True:
            try:
                # Get RGB frame from depth_process's output
                frame = input_queue.get(timeout=1.0)

                if frame is not None:
                    frame_count += 1

                    # Relay to output queue if provided
                    if output_queue:
                        try:
                            output_queue.put_nowait(frame)
                        except:
                            # Output queue full, drop oldest frame
                            pass

                    # Log every 100 frames (~3s at 30 FPS)
                    if frame_count % 100 == 0:
                        logger.debug(f"RGB: {frame_count} frames relayed, shape: {frame.shape}")

            except:
                # Timeout waiting for frame - this is normal, just continue
                pass

    except Exception as e:
        logger.error(f"❌ RGB relay error: {e}", exc_info=True)

    finally:
        logger.info("🎥 RGB camera relay process stopped")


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
