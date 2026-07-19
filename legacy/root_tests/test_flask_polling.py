#!/usr/bin/env python3
"""Test Flask app's queue polling logic directly.

This script:
1. Spawns both RGB and depth camera processes
2. Simulates the Flask app's poll_camera_queues() function
3. Shows whether frames are being transferred to latest_frame/latest_depth_frame
4. Identifies if the issue is in the polling logic

Run on Jetson:
    python3 test_flask_polling.py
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
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

from bot.camera_process import rgb_camera_worker
from bot.depth_process import depth_camera_worker


def poll_camera_queues(camera_rgb_queue, depth_frame_queue):
    """Simulate Flask's poll_camera_queues() function."""
    latest_frame = None
    latest_depth_frame = None

    # Poll RGB camera
    if camera_rgb_queue is not None:
        try:
            frame = camera_rgb_queue.get_nowait()
            if frame is not None:
                latest_frame = frame
        except Empty:
            pass

    # Poll depth camera
    if depth_frame_queue is not None:
        try:
            depth_frame = depth_frame_queue.get_nowait()
            if depth_frame is not None:
                latest_depth_frame = depth_frame
        except Empty:
            pass

    return latest_frame, latest_depth_frame


def test_flask_polling():
    """Test Flask polling logic with real camera processes."""

    logger.info("="*70)
    logger.info("Flask App Queue Polling Test")
    logger.info("="*70)

    # Create queues
    logger.info("\n📋 Creating queues...")
    camera_rgb_queue = Queue(maxsize=2)
    depth_frame_queue = Queue(maxsize=1)
    logger.info("Queues created")

    # Spawn processes
    logger.info("\n🎥 Spawning RGB camera process...")
    rgb_process = Process(target=rgb_camera_worker, args=(camera_rgb_queue,), daemon=False)
    rgb_process.start()

    logger.info("📡 Spawning depth camera process...")
    depth_process = Process(target=depth_camera_worker, args=(depth_frame_queue,), daemon=False)
    depth_process.start()

    logger.info("⏳ Waiting 2 seconds for processes to initialize...")
    time.sleep(2)

    # Poll for 10 seconds
    logger.info("\n📊 Polling queues for 10 seconds (like Flask does)...\n")
    start_time = time.time()
    rgb_count = 0
    depth_count = 0
    poll_count = 0

    while time.time() - start_time < 10.0:
        elapsed = time.time() - start_time
        poll_count += 1

        # Simulate Flask polling
        latest_frame, latest_depth_frame = poll_camera_queues(camera_rgb_queue, depth_frame_queue)

        # Report results
        if latest_frame is not None:
            rgb_count += 1
            h, w = latest_frame.shape[:2]
            logger.info(f"[{elapsed:.1f}s] RGB ✓ frame {rgb_count}: {w}x{h}")

        if latest_depth_frame is not None:
            depth_count += 1
            h, w = latest_depth_frame.depth_map.shape[:2]
            logger.info(f"[{elapsed:.1f}s] Depth ✓ frame {depth_count}: {w}x{h}")

        if rgb_count == 0 and depth_count == 0 and poll_count % 10 == 0:
            logger.warning(f"[{elapsed:.1f}s] ⏳ Still waiting for frames... (polled {poll_count} times)")

        time.sleep(0.1)

    # Summary
    logger.info("\n" + "="*70)
    logger.info("📊 POLLING RESULTS")
    logger.info("="*70)
    logger.info(f"Total polls: {poll_count}")
    logger.info(f"RGB frames received: {rgb_count}")
    logger.info(f"Depth frames received: {depth_count}")
    logger.info(f"RGB poll success rate: {(rgb_count / poll_count * 100):.1f}%")
    logger.info(f"Depth poll success rate: {(depth_count / poll_count * 100):.1f}%")

    # Cleanup
    logger.info("\n🛑 Cleaning up...")
    for proc in [rgb_process, depth_process]:
        if proc.is_alive():
            proc.terminate()
            proc.join(timeout=5)
            if proc.is_alive():
                proc.kill()
    logger.info("✓ Processes terminated")

    # Diagnosis
    logger.info("\n" + "="*70)
    logger.info("🔍 DIAGNOSIS")
    logger.info("="*70)

    if rgb_count == 0 and depth_count == 0:
        logger.error("❌ NO FRAMES FROM ANY CAMERA")
        logger.error("   Problem: Camera processes not putting frames in queues")
        logger.error("   Next step: Run test_queue_polling.py for RGB only")
        logger.error("   Next step: Run depth_only.py for depth only")
        return False
    elif rgb_count == 0:
        logger.error("❌ NO RGB FRAMES")
        logger.error("   Problem: RGB camera process not working")
        logger.error("   Next step: Run rgb_only.py to debug")
        return False
    elif depth_count == 0:
        logger.warning("⚠️  NO DEPTH FRAMES (but RGB working)")
        logger.warning("   This is OK - depth is optional")
        return True
    else:
        logger.info("✅ BOTH CAMERAS WORKING")
        logger.info("   Flask polling logic is correct")
        logger.info("   Issue must be in app.py startup or initialization")
        return True


if __name__ == "__main__":
    try:
        success = test_flask_polling()
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        logger.info("\n⚠️  Test interrupted")
        sys.exit(2)
    except Exception as e:
        logger.error(f"❌ Test failed: {e}", exc_info=True)
        sys.exit(1)
