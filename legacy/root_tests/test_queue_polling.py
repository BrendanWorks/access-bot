#!/usr/bin/env python3
"""Test RGB camera queue polling to debug frame delivery.

This standalone script:
1. Spawns the RGB camera process
2. Polls the queue for 10 seconds
3. Shows whether frames are being received
4. Helps isolate where the issue is (process, queue, or Flask polling)

Run on Jetson:
    python3 test_queue_polling.py
"""

import sys
import time
import logging
from pathlib import Path
from multiprocessing import Queue, Process
from queue import Empty

# Add bot package to path
sys.path.insert(0, str(Path(__file__).parent))

# Configure logging
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

from bot.camera_process import rgb_camera_worker


def test_queue_polling():
    """Test RGB camera process and queue polling."""

    logger.info("="*70)
    logger.info("RGB Camera Queue Polling Test")
    logger.info("="*70)

    # Create queue
    logger.info("\n📋 Creating multiprocessing.Queue (maxsize=2)...")
    camera_queue = Queue(maxsize=2)
    logger.info(f"Queue created: {camera_queue}")

    # Spawn RGB camera process
    logger.info("\n🎥 Spawning RGB camera process...")
    rgb_process = Process(target=rgb_camera_worker, args=(camera_queue,), daemon=False)
    rgb_process.start()
    logger.info(f"Process started: PID={rgb_process.pid}, alive={rgb_process.is_alive()}")

    # Give process time to initialize
    logger.info("\n⏳ Waiting 2 seconds for camera to initialize...")
    time.sleep(2)
    logger.info(f"Process alive after init: {rgb_process.is_alive()}")

    # Poll queue for 10 seconds
    logger.info("\n📊 Polling queue for 10 seconds...\n")
    start_time = time.time()
    frame_count = 0
    empty_count = 0

    while time.time() - start_time < 10.0:
        elapsed = time.time() - start_time

        try:
            # Non-blocking get
            frame = camera_queue.get_nowait()

            if frame is not None:
                frame_count += 1
                h, w = frame.shape[:2] if hasattr(frame, 'shape') else (0, 0)
                logger.info(f"[{elapsed:.1f}s] ✓ Frame {frame_count}: shape={frame.shape}, dtype={frame.dtype}")
            else:
                logger.warning(f"[{elapsed:.1f}s] ⚠️  Got None from queue")

        except Empty:
            empty_count += 1
            if empty_count % 5 == 0:  # Log every 5 empty attempts (~0.5s)
                logger.warning(f"[{elapsed:.1f}s] ⏳ Queue empty ({empty_count} attempts)")

        except Exception as e:
            logger.error(f"[{elapsed:.1f}s] ❌ Queue get error: {e}", exc_info=True)

        # Small sleep to prevent busy-waiting
        time.sleep(0.1)

    # Results summary
    logger.info("\n" + "="*70)
    logger.info("📊 TEST RESULTS")
    logger.info("="*70)
    logger.info(f"Frames received: {frame_count}")
    logger.info(f"Empty queue attempts: {empty_count}")
    logger.info(f"Success rate: {(frame_count / (frame_count + empty_count) * 100) if (frame_count + empty_count) > 0 else 0:.1f}%")
    logger.info(f"Camera process alive: {rgb_process.is_alive()}")
    logger.info(f"Queue size: {camera_queue.qsize()}")

    # Cleanup
    logger.info("\n🛑 Cleaning up...")
    if rgb_process.is_alive():
        logger.info("Terminating process...")
        rgb_process.terminate()
        rgb_process.join(timeout=5)
        if rgb_process.is_alive():
            logger.warning("Process didn't terminate, killing...")
            rgb_process.kill()
            rgb_process.join()
    logger.info("✓ Process terminated")

    # Diagnostic output
    logger.info("\n" + "="*70)
    logger.info("🔍 DIAGNOSTICS")
    logger.info("="*70)

    if frame_count == 0:
        logger.error("❌ NO FRAMES RECEIVED")
        logger.error("   Possible causes:")
        logger.error("   1. Camera process failed to initialize (check logs above)")
        logger.error("   2. Camera device not available at /dev/video0")
        logger.error("   3. Frame not being put in queue")
        logger.error("   4. Process crashed silently")
        return False
    elif frame_count < 5:
        logger.warning("⚠️  FEW FRAMES RECEIVED")
        logger.warning(f"   Expected ~100 frames at 30 FPS, got {frame_count}")
        logger.warning("   Process may be slow or frames being dropped")
        return False
    else:
        logger.info(f"✓ FRAMES BEING RECEIVED: {frame_count} frames in 10 seconds")
        logger.info("✓ Queue polling is working")
        logger.info("✓ Issue is likely in Flask app polling logic")
        return True


if __name__ == "__main__":
    try:
        success = test_queue_polling()
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        logger.info("\n⚠️  Test interrupted by user")
        sys.exit(2)
    except Exception as e:
        logger.error(f"❌ Test failed with exception: {e}", exc_info=True)
        sys.exit(1)
